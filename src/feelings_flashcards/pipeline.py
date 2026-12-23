"""Durchgängige Pipeline: Fotos → Referenzfiguren → Texte → Bilder → Karten → PDF (T4.3, T4.4).

Alles Erzeugte liegt unter `output/<lauf-id>/`, abgelegt nach einem Schlüssel aus den Eingaben
(Hash). Ein erneuter Lauf mit gleichen Eingaben findet alles wieder und ruft keinen Dienst auf.

Regeln für Anfragen an Vertex AI (vereinbart):
- Derselbe Prompt wird nie automatisch erneut gesendet.
- Feste Pause zwischen zwei Bildanfragen (Standard 60 s), auch bei paralleler Erzeugung.
- 429 (Quota): weiter mit dem nächsten Bild; nach 3 Quota-Fehlern in Folge Stopp.
- Blockade (Entscheidung vom 21.12.2026): weiter mit den übrigen Karten. Erst wenn alle Karten
  einmal versucht wurden, werden die blockierten automatisch mit Prompt-Fassung 1 angefragt,
  danach die weiterhin blockierten mit Fassung 2 (höchstens 3 verschiedene Prompts je Bild).
- Anderer Fehler: Standard ist Stopp ohne weitere Anfragen (`weiter_bei_fehler=True` lässt die
  übrigen Karten weiterlaufen).
- Ein fehlgeschlagenes Bild wird auch in späteren Läufen nicht von selbst erneut angefragt,
  sondern erst nach ausdrücklichem `regenerieren`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .altersstufen import altersstufe_fuer
from .assignment import assign
from .fotos import GesichtsErkenner, haar_erkenner, pruefe_und_zuschneiden
from .layout import baue_bogen_pdf
from .models import Altersstufe, EmotionSet, PrintSettings, Run, Style
from .prompts import (
    MAX_PROMPT_FASSUNG,
    Kontext,
    build_emotion_prompt,
    build_reference_prompt,
    build_text_prompt,
)
from .providers.image_base import ImageBlockedError, ImageGenerationError, ImageProvider
from .providers.text import TextGenerator
from .render import LAYOUT_VERSION, Texte, render_back, render_front

log = logging.getLogger("feelings_flashcards.pipeline")

SEITENVERHAELTNIS = "3:4"
PDF_NAME = "gefuehlskarten.pdf"
MANIFEST_NAME = "manifest.json"
MAX_QUOTA_IN_FOLGE = 3
LAUF_ID_MUSTER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

Freigabe = Callable[[int, Path], str]  # Antwort: "freigeben" | "neu" | "abbrechen"
Fortschritt = Callable[[str, int, int, str], None]  # Stufe, aktuell, gesamt, Text


class LaufAbgebrochen(Exception):
    """Der Lauf wurde bei der Freigabe abgebrochen."""


class LaufFehler(ValueError):
    """Ungültige Angaben zum Lauf (Lauf-ID, unbekannte Gefühls-ID …)."""


# --- Manifest -----------------------------------------------------------------


class PersonEintrag(BaseModel):
    nr: int
    alter: int
    geschlecht: str
    altersstufe: str
    foto_hash: str
    zuschnitt_hash: str
    hobbys: list[str] = Field(default_factory=list)
    umfeld: str | None = None
    referenz_variante: int = 0
    referenz_schluessel: str | None = None
    referenz_freigegeben: str | None = None  # Schlüssel der freigegebenen Referenz


class TextManuell(BaseModel):
    beschreibung: str
    beispiel: str


class KartenEintrag(BaseModel):
    nr: int  # Position im Set, 1 … 32
    person: int
    bild_variante: int = 0  # wird beim Neuerzeugen des Bildes erhöht
    prompt_fassung: int = 0  # andere Prompt-Fassung nach einer Blockade (prompts.py)
    text_variante: int = 0  # wird beim Neuerzeugen des Textes erhöht
    text_manuell: TextManuell | None = None  # von Hand bearbeiteter Text, hat Vorrang
    bild_schluessel: str | None = None
    text_schluessel: str | None = None
    text_quelle: str | None = None  # modell | kuerzung | fallback
    render_schluessel: str | None = None
    vorne: str | None = None
    hinten: str | None = None
    status: Literal["offen", "fertig", "fehlt"] = "offen"
    grund: str = ""


class Fehlschlag(BaseModel):
    art: Literal["quota", "blockiert", "fehler"]
    grund: str
    zeit: str


class Manifest(BaseModel):
    lauf_id: str
    stil: str
    gefuehle_set: str
    bildmodell: str
    textmodell: str
    hobbys: list[str] = Field(default_factory=list)
    umfeld: str | None = None
    personen: list[PersonEintrag] = Field(default_factory=list)
    zuweisung: dict[str, int] = Field(default_factory=dict)
    manuelle_zuweisungen: dict[str, int] = Field(default_factory=dict)
    karten: dict[str, KartenEintrag] = Field(default_factory=dict)
    fehlschlaege: dict[str, Fehlschlag] = Field(default_factory=dict)
    probe_freigegeben: bool = False  # Probekarten in der Web-Oberfläche angesehen und ok
    pdf: str | None = None
    aktualisiert: str = ""


def lade_manifest(ordner: Path) -> Manifest | None:
    pfad = ordner / MANIFEST_NAME
    if not pfad.exists():
        return None
    return Manifest.model_validate_json(pfad.read_text(encoding="utf-8"))


# Unter Windows schlägt das Ersetzen fehl („Zugriff verweigert“), solange ein anderer Prozess
# manifest.json gerade liest, z. B. die Web-Oberfläche beim Anzeigen des Fortschritts oder ein
# Virenscanner. Dann kurz warten und erneut versuchen.
ERSETZEN_VERSUCHE = 20
ERSETZEN_PAUSE_S = 0.1


def _ersetzen(tmp: Path, ziel: Path, sleep: Callable[[float], None] = time.sleep) -> None:
    for versuch in range(1, ERSETZEN_VERSUCHE + 1):
        try:
            tmp.replace(ziel)
            return
        except PermissionError:
            if versuch == ERSETZEN_VERSUCHE:
                raise
            sleep(ERSETZEN_PAUSE_S)


def speichere_manifest(ordner: Path, manifest: Manifest) -> None:
    manifest.aktualisiert = _jetzt()
    ziel = ordner / MANIFEST_NAME
    # Eigene Zwischendatei je Thread, damit sich Pipeline und Oberfläche nicht in die Quere kommen
    tmp = ziel.with_suffix(f".{threading.get_ident()}.tmp")
    tmp.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    try:
        _ersetzen(tmp, ziel)
    finally:
        tmp.unlink(missing_ok=True)


# --- Hilfen -------------------------------------------------------------------


def _jetzt() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def schluessel(*teile: object) -> str:
    """Kurzer, stabiler Hash über alle Teile (Strings, Bytes, Zahlen)."""
    h = hashlib.sha256()
    for teil in teile:
        daten = teil if isinstance(teil, bytes) else str(teil).encode("utf-8")
        h.update(len(daten).to_bytes(8, "big"))
        h.update(daten)
    return h.hexdigest()[:20]


def lauf_ordner(ausgabe: Path, lauf_id: str) -> Path:
    if not LAUF_ID_MUSTER.match(lauf_id):
        raise LaufFehler(
            f"Ungültige Lauf-ID '{lauf_id}': erlaubt sind Buchstaben, Ziffern, '-' und '_'."
        )
    return ausgabe / lauf_id


EINGABE_ORDNER = "eingabe"  # hochgeladene Fotos der Web-Oberfläche (Kopien)


def loesche_fotos(ordner: Path) -> bool:
    """Entfernt Zuschnitte und hochgeladene Fotos im Laufordner; Referenzfiguren bleiben.

    Fotos außerhalb des Laufordners (z. B. die Originale bei `flashcards create`) werden nie
    angefasst.
    """
    geloescht = False
    for name in ("fotos", EINGABE_ORDNER):
        if (ordner / name).exists():
            shutil.rmtree(ordner / name)
            geloescht = True
    return geloescht


def purge(ordner: Path) -> None:
    """Löscht einen kompletten Lauf. Nur Ordner mit manifest.json werden gelöscht."""
    if not (ordner / MANIFEST_NAME).exists():
        raise LaufFehler(f"{ordner} ist kein Laufordner (manifest.json fehlt).")
    shutil.rmtree(ordner)


def _manifest_oder_fehler(ordner: Path) -> Manifest:
    m = lade_manifest(ordner)
    if m is None:
        raise LaufFehler(f"{ordner} ist kein Laufordner (manifest.json fehlt).")
    return m


def referenz_freigeben(ordner: Path, nr: int) -> None:
    """Gibt die aktuelle Referenzfigur von Person `nr` frei (für die Web-Oberfläche)."""
    m = _manifest_oder_fehler(ordner)
    p = m.personen[nr - 1]
    if not p.referenz_schluessel:
        raise LaufFehler(f"Person {nr} hat noch keine Referenzfigur.")
    p.referenz_freigegeben = p.referenz_schluessel
    speichere_manifest(ordner, m)


def bild_blockiert(m: Manifest, emotion_id: str) -> bool:
    """True, wenn das Bild der Karte mit ihrem aktuellen Prompt blockiert wurde."""
    grund = m.karten[emotion_id].grund
    return grund.startswith(("blockiert:", "früher blockiert:"))


def andere_prompt_fassung_moeglich(m: Manifest, emotion_id: str) -> bool:
    """Blockiert und es gibt noch eine ungenutzte Prompt-Fassung."""
    karte = m.karten[emotion_id]
    return bild_blockiert(m, emotion_id) and karte.prompt_fassung < MAX_PROMPT_FASSUNG


def naechste_prompt_fassung(ordner: Path, emotion_id: str) -> int:
    """Stellt eine blockierte Karte auf die nächste Prompt-Fassung um (Web-Oberfläche).

    Der blockierte Prompt wird damit nie erneut gesendet; der nächste Lauf fragt das Bild mit
    der neuen Fassung an.
    """
    m = _manifest_oder_fehler(ordner)
    if emotion_id not in m.karten:
        raise LaufFehler(f"Unbekanntes Gefühl: {emotion_id}")
    if not bild_blockiert(m, emotion_id):
        raise LaufFehler("Eine andere Prompt-Fassung gibt es nur für blockierte Bilder.")
    karte = m.karten[emotion_id]
    if karte.prompt_fassung >= MAX_PROMPT_FASSUNG:
        raise LaufFehler("Alle Prompt-Fassungen für dieses Bild sind ausgeschöpft.")
    karte.prompt_fassung += 1
    karte.grund = ""
    speichere_manifest(ordner, m)
    return karte.prompt_fassung


PROBE_ANZAHL = 2


def probe_auswahl(m: Manifest) -> list[str]:
    """Gefühle für die Probekarten: bei mehreren Personen die erste Karte von Person 1 und 2,
    sonst die ersten beiden Karten des Sets (sie stammen aus verschiedenen Gruppen)."""
    reihenfolge = sorted(m.karten, key=lambda eid: m.karten[eid].nr)
    if len(m.personen) >= PROBE_ANZAHL:
        return [
            next(eid for eid in reihenfolge if m.karten[eid].person == nr)
            for nr in range(1, PROBE_ANZAHL + 1)
        ]
    return reihenfolge[:PROBE_ANZAHL]


def probe_freigeben(ordner: Path) -> None:
    """Merkt vor, dass die Probekarten passen; danach dürfen alle Karten erzeugt werden."""
    m = _manifest_oder_fehler(ordner)
    m.probe_freigegeben = True
    speichere_manifest(ordner, m)


def referenz_neu_anfordern(ordner: Path, nr: int) -> None:
    """Merkt vor, dass Person `nr` beim nächsten Lauf eine neue Referenzfigur bekommt."""
    m = _manifest_oder_fehler(ordner)
    m.personen[nr - 1].referenz_variante += 1
    speichere_manifest(ordner, m)


def setze_text(ordner: Path, emotion_id: str, texte: Texte | None) -> None:
    """Speichert einen von Hand bearbeiteten Text (None: zurück zum erzeugten Text)."""
    m = _manifest_oder_fehler(ordner)
    if emotion_id not in m.karten:
        raise LaufFehler(f"Unbekannte Gefühls-ID: {emotion_id}.")
    m.karten[emotion_id].text_manuell = (
        TextManuell(beschreibung=texte.beschreibung, beispiel=texte.beispiel) if texte else None
    )
    speichere_manifest(ordner, m)


def lies_text(ordner: Path, karte: KartenEintrag) -> Texte | None:
    """Der Text, der auf der Karte steht: von Hand bearbeitet oder erzeugt."""
    if karte.text_manuell:
        return Texte(karte.text_manuell.beschreibung, karte.text_manuell.beispiel)
    if not karte.text_schluessel:
        return None
    datei = ordner / "texte" / f"{karte.text_schluessel}.json"
    if not datei.exists():
        return None
    daten = json.loads(datei.read_text(encoding="utf-8"))
    return Texte(daten["beschreibung"], daten["beispiel"])


class Takt:
    """Feste Mindestpause zwischen zwei Bildanfragen, auch über Threads hinweg."""

    def __init__(self, pause_s: float, sleep: Callable[[float], object] = time.sleep):
        self.pause_s = pause_s
        self._sleep = sleep
        self._lock = threading.Lock()
        self._letzter: float | None = None

    def warte(self) -> None:
        with self._lock:
            if self._letzter is not None:
                rest = self._letzter + self.pause_s - time.monotonic()
                if rest > 0:
                    self._sleep(rest)
            self._letzter = time.monotonic()


@dataclass
class LaufErgebnis:
    ordner: Path
    pdf: Path | None
    fehlend: dict[str, str] = field(default_factory=dict)  # gefühl_id → Grund
    standardtexte: list[str] = field(default_factory=list)  # Karten mit Fallback-Text
    bild_aufrufe: int = 0
    text_aufrufe: int = 0
    gestoppt: str = ""  # Grund, falls keine weiteren Anfragen gesendet wurden

    @property
    def fertig(self) -> bool:
        return self.pdf is not None and not self.fehlend


# --- Pipeline -------------------------------------------------------------------


class Pipeline:
    def __init__(
        self,
        run: Run,
        ordner: Path,
        bild_provider: ImageProvider,
        text_generator: TextGenerator,
        style: Style,
        emotion_set: EmotionSet,
        settings: PrintSettings,
        stufen: Iterable[Altersstufe] | None = None,
        erkenner: GesichtsErkenner = haar_erkenner,
        pause_s: float = 60.0,
        parallel: int = 1,
        weiter_bei_fehler: bool = False,
        freigabe: Freigabe | None = None,
        fortschritt: Fortschritt | None = None,
        sleep: Callable[[float], object] = time.sleep,
    ):
        if parallel < 1:
            raise LaufFehler("parallel muss mindestens 1 sein.")
        self.run = run
        self.ordner = ordner
        self.bild = bild_provider
        self.texte = text_generator
        self.style = style
        self.emotion_set = emotion_set
        self.settings = settings
        self.stufen = list(stufen) if stufen is not None else None
        self.erkenner = erkenner
        self.parallel = parallel
        self.weiter_bei_fehler = weiter_bei_fehler
        self.freigabe = freigabe
        self._fortschritt = fortschritt or (lambda *_: None)
        self._takt = Takt(pause_s, sleep)
        self._lock = threading.RLock()
        self._stopp = threading.Event()
        self._quota_in_folge = 0
        self.ergebnis = LaufErgebnis(ordner=ordner, pdf=None)
        self.manifest: Manifest | None = None
        self._auswahl: set[str] | None = None  # nur diese Karten erzeugen (Probekarten)
        self._style_hash = schluessel(style.model_dump_json())

    # -- Ablauf

    def stoppen(self, grund: str = "vom Nutzer gestoppt") -> None:
        """Keine weiteren Anfragen senden; laufende Anfragen werden noch beendet."""
        with self._lock:
            self._stoppe(grund)

    def ausfuehren(
        self,
        regenerieren: Iterable[str] = (),
        bilder_neu: Iterable[str] = (),
        texte_neu: Iterable[str] = (),
        nur_referenzen: bool = False,
        nur_karten: Iterable[str] | None = None,
    ) -> LaufErgebnis:
        """Führt den Lauf aus.

        regenerieren: Gefühls-IDs, deren Bild und Text neu erzeugt werden.
        bilder_neu / texte_neu: nur Bild bzw. nur Text neu erzeugen.
        nur_referenzen: nach den Referenzfiguren aufhören (Web-Oberfläche: Freigabe danach).
        nur_karten: nur Text, Bild und Karte dieser Gefühle erzeugen, ohne PDF (Probekarten).
        """
        self.ordner.mkdir(parents=True, exist_ok=True)
        alt = lade_manifest(self.ordner)
        zuschnitte = self._stufe_fotos(alt)
        regenerieren = set(regenerieren)
        self.manifest = self._baue_manifest(
            alt, zuschnitte, regenerieren | set(bilder_neu), regenerieren | set(texte_neu)
        )
        if nur_karten is not None:
            self._auswahl = set(nur_karten)
            unbekannt = sorted(self._auswahl - set(self.manifest.karten))
            if unbekannt:
                raise LaufFehler(f"Unbekannte Gefühls-ID: {', '.join(unbekannt)}.")
        self._speichern()
        self._stufe_referenzen(zuschnitte)
        if nur_referenzen:
            return self.ergebnis
        self._stufe_texte()
        self._stufe_bilder()
        self._stufe_karten()
        return self.ergebnis

    def _speichern(self) -> None:
        with self._lock:
            assert self.manifest is not None
            speichere_manifest(self.ordner, self.manifest)

    def _stufe_fotos(self, alt: Manifest | None) -> dict[int, tuple[bytes | None, str, str]]:
        """Prüft alle Fotos, bevor irgendetwas an Vertex geht. FotoFehler bricht ab.

        Liefert je Person (Zuschnitt, Foto-Hash, Zuschnitt-Hash). Wurde das Foto nach einem
        früheren Lauf gelöscht, gelten die gespeicherten Hashes; der Zuschnitt ist dann None
        (Karten lassen sich aus der Referenzfigur weiter erzeugen).
        """
        n = len(self.run.personen)
        alte = {p.nr: p for p in alt.personen} if alt else {}
        zuschnitte: dict[int, tuple[bytes | None, str, str]] = {}
        for nr, person in enumerate(self.run.personen, 1):
            self._fortschritt("Fotos prüfen", nr, n, f"Person {nr}")
            if not person.foto.exists() and nr in alte:
                zuschnitte[nr] = (None, alte[nr].foto_hash, alte[nr].zuschnitt_hash)
                continue
            gespeichert = self.ordner / "fotos" / f"person_{nr}.jpg"
            foto_hash = schluessel(person.foto.read_bytes())
            vorher = alte.get(nr)
            if vorher and vorher.foto_hash == foto_hash and gespeichert.exists():
                jpeg = gespeichert.read_bytes()
                if schluessel(jpeg) == vorher.zuschnitt_hash:  # Foto unverändert, schon geprüft
                    zuschnitte[nr] = (jpeg, foto_hash, vorher.zuschnitt_hash)
                    continue
            jpeg = pruefe_und_zuschneiden(person.foto, nr, self.erkenner)
            gespeichert.parent.mkdir(exist_ok=True)
            gespeichert.write_bytes(jpeg)
            zuschnitte[nr] = (jpeg, foto_hash, schluessel(jpeg))
        return zuschnitte

    def _stufe_von(self, nr: int) -> Altersstufe:
        return altersstufe_fuer(self.run.personen[nr - 1].alter, self.stufen)

    def _kontext_von(self, nr: int) -> Kontext:
        """Hobbys und Umfeld der Person; ohne eigene Angabe gilt die Vorgabe des Laufs."""
        person = self.run.personen[nr - 1]
        umfeld = person.umfeld or self.run.umfeld
        return Kontext(
            hobbys=tuple(person.hobbys or self.run.hobbys),
            umfeld=umfeld.value if umfeld else None,
        )

    def _baue_manifest(
        self,
        alt: Manifest | None,
        zuschnitte: dict[int, tuple[bytes | None, str, str]],
        bilder_neu: set[str],
        texte_neu: set[str],
    ) -> Manifest:
        ids = [g.id for g in self.emotion_set.gefuehle]
        unbekannt = sorted((bilder_neu | texte_neu) - set(ids))
        if unbekannt:
            raise LaufFehler(f"Unbekannte Gefühls-ID: {', '.join(unbekannt)}.")
        zuteilung = assign(ids, len(self.run.personen), self.run.zuweisungen)
        m = Manifest(
            lauf_id=self.ordner.name,
            stil=self.style.id,
            gefuehle_set=self.run.gefuehle_set,
            bildmodell=self.bild.modell,
            textmodell=self.texte.provider.modell,
            hobbys=list(self.run.hobbys),
            umfeld=self.run.umfeld.value if self.run.umfeld else None,
            zuweisung=zuteilung,
            manuelle_zuweisungen=dict(self.run.zuweisungen),
            fehlschlaege=dict(alt.fehlschlaege) if alt else {},
            probe_freigegeben=alt.probe_freigegeben if alt else False,
        )
        alte_personen = {p.nr: p for p in alt.personen} if alt else {}
        for nr, person in enumerate(self.run.personen, 1):
            _, foto_hash, zuschnitt_hash = zuschnitte[nr]
            vorher = alte_personen.get(nr)
            kontext = self._kontext_von(nr)
            m.personen.append(
                PersonEintrag(
                    nr=nr,
                    alter=person.alter,
                    geschlecht=person.geschlecht.value,
                    altersstufe=self._stufe_von(nr).name,
                    foto_hash=foto_hash,
                    zuschnitt_hash=zuschnitt_hash,
                    hobbys=list(kontext.hobbys),
                    umfeld=kontext.umfeld,
                    referenz_variante=vorher.referenz_variante if vorher else 0,
                    referenz_freigegeben=vorher.referenz_freigegeben if vorher else None,
                )
            )
        for pos, eid in enumerate(ids, 1):
            vorher_k = alt.karten.get(eid) if alt else None
            karte = KartenEintrag(nr=pos, person=zuteilung[eid])
            if vorher_k:
                karte.bild_variante = vorher_k.bild_variante
                karte.prompt_fassung = vorher_k.prompt_fassung
                karte.text_variante = vorher_k.text_variante
                karte.render_schluessel = vorher_k.render_schluessel
                # Ein von Hand bearbeiteter Text gilt nur für dieselbe Person.
                if vorher_k.person == karte.person:
                    karte.text_manuell = vorher_k.text_manuell
            if eid in bilder_neu:
                karte.bild_variante += 1
            if eid in texte_neu:
                karte.text_variante += 1
                karte.text_manuell = None
            m.karten[eid] = karte
        return m

    # -- Bildanfragen

    def _bild_anfragen(
        self, key: str, prompt: str, refs: list[bytes], ziel: Path, seed: int | None = None
    ) -> bool:
        """Eine Bildanfrage nach den vereinbarten Regeln. True, wenn das Bild gespeichert ist."""
        if self._stopp.is_set():
            return False
        self._takt.warte()
        if self._stopp.is_set():
            return False
        with self._lock:
            self.ergebnis.bild_aufrufe += 1
        try:
            png = self.bild.generate(prompt, refs, SEITENVERHAELTNIS, seed)
        except ImageGenerationError as exc:
            art = "quota" if exc.ist_quota else "fehler"
            self._fehlschlag(key, art, str(exc))
            return False
        except ImageBlockedError as exc:
            self._fehlschlag(key, "blockiert", exc.begruendung)
            return False
        except Exception as exc:  # noqa: BLE001 - jeder Fehler wird erfasst, nie wiederholt
            self._fehlschlag(key, "fehler", f"{type(exc).__name__}: {exc}")
            return False
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(png)
        with self._lock:
            self._quota_in_folge = 0
            assert self.manifest is not None
            self.manifest.fehlschlaege.pop(key, None)
        self._speichern()
        return True

    def _fehlschlag(self, key: str, art: str, grund: str) -> None:
        with self._lock:
            assert self.manifest is not None
            self.manifest.fehlschlaege[key] = Fehlschlag(art=art, grund=grund, zeit=_jetzt())
            if art == "quota":
                self._quota_in_folge += 1
                if self._quota_in_folge >= MAX_QUOTA_IN_FOLGE:
                    self._stoppe(f"{MAX_QUOTA_IN_FOLGE} Quota-Fehler (429) in Folge")
            else:
                self._quota_in_folge = 0
                # Blockaden betreffen nur diesen Prompt: die übrigen Karten laufen weiter.
                if art != "blockiert" and not self.weiter_bei_fehler:
                    self._stoppe(f"Bild {art}: {grund}")
        log.warning("bild %s: %s (%s)", key, art, grund)
        self._speichern()

    def _stoppe(self, grund: str) -> None:
        if not self._stopp.is_set():
            self._stopp.set()
            self.ergebnis.gestoppt = grund

    def _frueher_gescheitert(self, key: str) -> str | None:
        """Grund, falls der Schlüssel früher blockiert war oder fehlschlug (nicht Quota)."""
        assert self.manifest is not None
        f = self.manifest.fehlschlaege.get(key)
        if f and f.art != "quota":
            return f"früher {f.art}: {f.grund}"
        return None

    # -- Stufe 2: Referenzfiguren und Freigabe

    def _referenz_schluessel(self, p: PersonEintrag) -> str:
        # Alter und Geschlecht gehen bewusst nicht ein: Änderungen daran betreffen nur Texte.
        return schluessel(
            "referenz", p.zuschnitt_hash, self._style_hash, self.bild.modell, p.referenz_variante
        )

    def _stufe_referenzen(self, zuschnitte: dict[int, tuple[bytes | None, str, str]]) -> None:
        """Erzeugt fehlende Referenzfiguren und fragt nach der Freigabe.

        Antworten der Freigabe: "freigeben", "neu", "abbrechen" oder "offen" (später
        entscheiden, z. B. in der Web-Oberfläche; die Karten der Person warten dann).
        """
        assert self.manifest is not None
        n = len(self.manifest.personen)
        for p in self.manifest.personen:
            self._fortschritt("Referenzfiguren", p.nr, n, f"Person {p.nr}")
            person = self.run.personen[p.nr - 1]
            while True:
                key = self._referenz_schluessel(p)
                datei = self.ordner / "referenzen" / f"{key}.png"
                if not datei.exists():
                    zuschnitt = zuschnitte[p.nr][0]
                    if self._frueher_gescheitert(key) or zuschnitt is None:
                        break
                    prompt = build_reference_prompt(self.style, person)
                    seed = p.referenz_variante or None
                    if not self._bild_anfragen(key, prompt, [zuschnitt], datei, seed):
                        break
                p.referenz_schluessel = key
                self._speichern()
                if p.referenz_freigegeben == key:
                    break
                antwort = self.freigabe(p.nr, datei) if self.freigabe else "freigeben"
                if antwort == "freigeben":
                    p.referenz_freigegeben = key
                    self._speichern()
                    break
                if antwort == "offen":
                    break
                if antwort == "neu":
                    p.referenz_variante += 1
                    continue
                self._speichern()
                raise LaufAbgebrochen(f"Abgebrochen bei der Referenz von Person {p.nr}.")

    def _referenz_bereit(self, nr: int) -> tuple[Path | None, str]:
        assert self.manifest is not None
        p = self.manifest.personen[nr - 1]
        key = self._referenz_schluessel(p)
        datei = self.ordner / "referenzen" / f"{key}.png"
        if not datei.exists():
            grund = self._frueher_gescheitert(key) or "nicht erzeugt"
            return None, f"Referenzfigur von Person {nr} fehlt ({grund})"
        if p.referenz_freigegeben != key:
            return None, f"Referenzfigur von Person {nr} ist nicht freigegeben"
        return datei, ""

    def _karten(self) -> list[tuple[str, KartenEintrag]]:
        """Die Karten dieses Laufs: alle oder nur die Auswahl (Probekarten)."""
        assert self.manifest is not None
        return [(eid, k) for eid, k in self.manifest.karten.items()
                if self._auswahl is None or eid in self._auswahl]  # fmt: skip

    # -- Stufe 3: Texte

    def _stufe_texte(self) -> None:
        assert self.manifest is not None
        karten = self._karten()
        for i, (eid, karte) in enumerate(karten, 1):
            self._fortschritt("Texte", i, len(karten), eid)
            person = self.run.personen[karte.person - 1]
            stufe = self._stufe_von(karte.person)
            kontext = self._kontext_von(karte.person)
            emotion = self.emotion_set.nach_id(eid)
            prompt = build_text_prompt(person, stufe, emotion, kontext)
            key = schluessel("text", prompt, self.texte.provider.modell, karte.text_variante)
            datei = self.ordner / "texte" / f"{key}.json"
            if not datei.exists():
                if self._stopp.is_set():
                    continue
                with self._lock:
                    self.ergebnis.text_aufrufe += 1
                erg = self.texte.erzeuge(person, stufe, emotion, kontext)
                datei.parent.mkdir(exist_ok=True)
                datei.write_text(
                    json.dumps(
                        {
                            "beschreibung": erg.texte.beschreibung,
                            "beispiel": erg.texte.beispiel,
                            "quelle": erg.quelle,
                            "grund": erg.grund,
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            daten = json.loads(datei.read_text(encoding="utf-8"))
            karte.text_schluessel = key
            karte.text_quelle = daten["quelle"]
            self._speichern()

    # -- Stufe 4: Bilder (parallel, im Takt)

    def _bild_schluessel(self, eid: str, karte: KartenEintrag, ref: Path) -> str:
        teile: list[object] = [
            "bild",
            ref.stem,
            self._style_hash,
            self.emotion_set.nach_id(eid).pose,
            self.bild.modell,
            karte.bild_variante,
        ]
        if karte.prompt_fassung:  # Fassung 0 hält bestehende Schlüssel unverändert
            teile.append(f"fassung{karte.prompt_fassung}")
        return schluessel(*teile)

    def _stufe_bilder(self) -> None:
        """Erst alle Karten einmal, dann die blockierten mit Fassung 1, dann mit Fassung 2."""
        assert self.manifest is not None
        karten = self._karten()
        for runde in range(MAX_PROMPT_FASSUNG + 1):
            if runde:
                if self._stopp.is_set():
                    break
                karten = self._naechste_fassung_fuer_blockierte()
                if not karten:
                    break
                log.info("Runde %d: %d blockierte Bilder mit Prompt-Fassung", runde, len(karten))
            self._bilder_runde(karten, runde)
        self._speichern()

    def _naechste_fassung_fuer_blockierte(self) -> list[tuple[str, KartenEintrag]]:
        """Stellt blockierte Karten auf die nächste Prompt-Fassung um (nie derselbe Prompt)."""
        assert self.manifest is not None
        weiter = []
        for eid, karte in self._karten():
            ref, _ = self._referenz_bereit(karte.person)
            if ref is None or karte.prompt_fassung >= MAX_PROMPT_FASSUNG:
                continue
            f = self.manifest.fehlschlaege.get(self._bild_schluessel(eid, karte, ref))
            if f and f.art == "blockiert":
                karte.prompt_fassung += 1
                karte.grund = ""
                weiter.append((eid, karte))
        return weiter

    def _bilder_runde(self, karten: list[tuple[str, KartenEintrag]], runde: int) -> None:
        assert self.manifest is not None
        aufgaben: list[tuple[str, KartenEintrag, str, Path, Path]] = []
        for eid, karte in karten:
            ref, grund = self._referenz_bereit(karte.person)
            if ref is None:
                karte.bild_schluessel = None
                karte.grund = grund
                continue
            key = self._bild_schluessel(eid, karte, ref)
            datei = self.ordner / "bilder" / f"{key}.png"
            if datei.exists():
                karte.bild_schluessel = key
                karte.grund = ""
                continue
            frueher = self._frueher_gescheitert(key)
            if frueher:
                karte.grund = f"{frueher} – nur ausdrücklich neu erzeugen (--regenerate {eid})"
                continue
            aufgaben.append((eid, karte, key, datei, ref))

        gesamt = len(aufgaben)
        zaehler = iter(range(1, gesamt + 1))
        schritt = "Bilder" if runde == 0 else f"Bilder (anderer Prompt, Versuch {runde + 1})"

        def erzeuge(aufgabe: tuple[str, KartenEintrag, str, Path, Path]) -> None:
            eid, karte, key, datei, ref = aufgabe
            with self._lock:
                nr = next(zaehler)
            self._fortschritt(schritt, nr, gesamt, eid)
            person = self.run.personen[karte.person - 1]
            prompt = build_emotion_prompt(
                self.style, person, self.emotion_set.nach_id(eid), karte.prompt_fassung
            )
            ok = self._bild_anfragen(key, prompt, [ref.read_bytes()], datei)
            with self._lock:
                if ok:
                    karte.bild_schluessel = key
                    karte.grund = ""
                elif not karte.grund:
                    f = self.manifest.fehlschlaege.get(key) if self.manifest else None
                    karte.grund = f"{f.art}: {f.grund}" if f else "nicht versucht (Lauf gestoppt)"

        if aufgaben:
            with ThreadPoolExecutor(max_workers=self.parallel) as pool:
                list(pool.map(erzeuge, aufgaben))
        self._speichern()

    # -- Stufe 5: Karten und PDF

    def _stufe_karten(self) -> None:
        assert self.manifest is not None
        pdf = self.ordner / PDF_NAME
        vorne: list[bytes] = []
        hinten: list[bytes] = []
        karten = self._karten()
        for i, (eid, karte) in enumerate(karten, 1):
            bild = self.ordner / "bilder" / f"{karte.bild_schluessel}.png"
            texte = lies_text(self.ordner, karte)
            if not karte.bild_schluessel or not bild.exists():
                karte.status = "fehlt"
                karte.grund = karte.grund or "Bild fehlt"
                self.ergebnis.fehlend[eid] = karte.grund
                continue
            if texte is None:
                karte.status = "fehlt"
                karte.grund = "Text fehlt (Lauf gestoppt)"
                self.ergebnis.fehlend[eid] = karte.grund
                continue
            self._fortschritt("Karten", i, len(karten), eid)
            emotion = self.emotion_set.nach_id(eid)
            stufe = self._stufe_von(karte.person)
            render_key = schluessel(
                f"layout{LAYOUT_VERSION}",
                karte.bild_schluessel,
                texte.beschreibung,
                texte.beispiel,
                stufe.name,
                emotion.adjektiv,
                self.settings.model_dump_json(),
            )
            v = self.ordner / "karten" / f"{karte.nr:02d}_{eid}_vorne.png"
            h = self.ordner / "karten" / f"{karte.nr:02d}_{eid}_hinten.png"
            if karte.render_schluessel != render_key or not v.exists() or not h.exists():
                v.parent.mkdir(exist_ok=True)
                v.write_bytes(render_front(bild.read_bytes(), emotion, self.settings))
                h.write_bytes(render_back(emotion, texte, stufe, self.settings))
                karte.render_schluessel = render_key
            karte.vorne = v.relative_to(self.ordner).as_posix()
            karte.hinten = h.relative_to(self.ordner).as_posix()
            karte.status = "fertig"
            karte.grund = ""
            if karte.text_quelle == "fallback" and not karte.text_manuell:
                self.ergebnis.standardtexte.append(eid)
            vorne.append(v.read_bytes())
            hinten.append(h.read_bytes())

        if self._auswahl is not None:
            pass  # Probekarten: kein PDF, ein vorhandenes bleibt unberührt
        elif self.ergebnis.fehlend:
            # Nie ein unvollständiges PDF stehen lassen, das wie fertig aussieht.
            pdf.unlink(missing_ok=True)
            self.manifest.pdf = None
        else:
            self._fortschritt("PDF", 1, 1, PDF_NAME)
            baue_bogen_pdf(vorne, hinten, self.settings, pdf)
            self.manifest.pdf = PDF_NAME
            self.ergebnis.pdf = pdf
        self._speichern()
