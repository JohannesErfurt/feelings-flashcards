"""Logik der Web-Oberfläche ohne Streamlit: Eingaben speichern, Aufträge im Hintergrund,
Startprüfung, Export. Die Oberfläche selbst steht in `webapp.py`."""

from __future__ import annotations

import io
import os
import tempfile
import threading
import traceback
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .assignment import assign, karten_je_person
from .config import lade_emotion_set, lade_print_settings, lade_style
from .fotos import FotoFehler, GesichtsErkenner, haar_erkenner, pruefe_und_zuschneiden
from .models import Run
from .pipeline import (
    EINGABE_ORDNER,
    MANIFEST_NAME,
    LaufErgebnis,
    Pipeline,
    lade_manifest,
)
from .providers.image_base import ImageProvider
from .providers.text import TextGenerator

EINGABE_DATEI = "eingabe.json"
STANDARD_AUSGABE = Path("output")


def ausgabe_ordner() -> Path:
    """Basisordner der Läufe; per FLASHCARDS_AUSGABE änderbar (z. B. für Tests)."""
    return Path(os.environ.get("FLASHCARDS_AUSGABE") or STANDARD_AUSGABE)


DRUCKANLEITUNG = (
    "Druck: A4, beidseitig, Spiegelung an der langen Kante, Skalierung 100 % "
    "(„Tatsächliche Größe“, nicht „An Seite anpassen“). Danach an den Schnittmarken "
    "schneiden."
)
DATENSCHUTZ = (
    "Die Fotos werden zur Bilderzeugung an Google Vertex AI gesendet, Alter und Geschlecht "
    "für die Rückseitentexte ebenfalls. Region: {region} (bei 'global' ist eine Verarbeitung "
    "außerhalb der EU möglich)."
)
EINWILLIGUNG = (
    "Die abgebildeten Personen bzw. ihre Erziehungsberechtigten sind einverstanden, dass die "
    "Fotos dafür an Google gesendet werden."
)


def probemodus() -> bool:
    return bool(os.environ.get("FLASHCARDS_PROBEMODUS"))


# --- Startprüfung (T5.5) ----------------------------------------------------------


def startpruefung() -> list[str]:
    """Hinweise, warum noch nichts an Vertex gesendet werden kann. Leer = alles bereit."""
    from .settings import SettingsError, load_settings

    hinweise: list[str] = []
    if probemodus():
        return hinweise
    try:
        load_settings()
    except SettingsError as exc:
        hinweise.append(str(exc))
    try:
        import google.auth
        from google.auth.exceptions import DefaultCredentialsError

        try:
            google.auth.default()
        except DefaultCredentialsError:
            hinweise.append(
                "Keine Google-Anmeldung gefunden. Einmal im Terminal ausführen: "
                "gcloud auth application-default login"
            )
    except ImportError:  # pragma: no cover
        hinweise.append("Paket google-auth fehlt. Bitte `pip install -e .` ausführen.")
    return hinweise


# --- Dienste ------------------------------------------------------------------------


@dataclass
class Dienste:
    bild: ImageProvider
    text: TextGenerator
    region: str = "global"


def echte_dienste() -> Dienste:
    from .providers.text import erstelle_text_provider
    from .providers.vertex_gemini import VertexGeminiProvider
    from .settings import load_settings

    if probemodus():
        return probe_dienste()
    s = load_settings()
    druck = lade_print_settings()
    return Dienste(
        VertexGeminiProvider(s.image_model, s.project_id, s.location),
        TextGenerator(
            erstelle_text_provider(s.text_model, s.project_id, s.location), settings=druck
        ),  # fmt: skip
        s.location,
    )


def probe_dienste() -> Dienste:
    """Probemodus (FLASHCARDS_PROBEMODUS=1): einfarbige Bilder, Standardtexte, kein Vertex."""
    import hashlib
    import json

    from PIL import Image, ImageDraw

    from .providers.text import TextProvider

    class ProbeBild(ImageProvider):
        modell = "probe-bild"

        def generate(self, prompt, reference_images, aspect_ratio, seed=None):
            farbe = tuple(hashlib.sha256(prompt.encode()).digest()[:3])
            bild = Image.new("RGB", (600, 800), farbe)
            ImageDraw.Draw(bild).ellipse((180, 150, 420, 390), fill="white")
            buf = io.BytesIO()
            bild.save(buf, "PNG")
            return buf.getvalue()

    class ProbeText(TextProvider):
        modell = "probe-text"

        def aufruf(self, prompt):
            return json.dumps(
                {"beispiel": "Wenn ich etwas ausprobiere (Probetext)."}, ensure_ascii=False
            )

    return Dienste(ProbeBild(), TextGenerator(ProbeText(), settings=lade_print_settings()))


# --- Eingaben -------------------------------------------------------------------------


BLOCKIERT_HINWEIS = (
    "Google hat dieses Bild blockiert. Derselbe Prompt wird nicht noch einmal gesendet "
    "(Risiko einer Kontosperre). Ein neuer Versuch ist erst mit geändertem Stil oder Gefühl "
    "möglich."
)


def bild_blockiert(grund: str | None) -> bool:
    """True, wenn das Bild der Karte mit dem aktuellen Prompt blockiert wurde."""
    return bool(grund) and grund.startswith(("blockiert:", "früher blockiert:"))


def neue_lauf_id(jetzt: datetime | None = None) -> str:
    return (jetzt or datetime.now()).strftime("web-%Y%m%d-%H%M%S")


def pruefe_foto_bytes(
    daten: bytes, dateiname: str, nr: int, erkenner: GesichtsErkenner = haar_erkenner
) -> str | None:
    """Prüft ein hochgeladenes Foto lokal. Liefert die Fehlermeldung oder None."""
    endung = Path(dateiname).suffix.lower() or ".jpg"
    with tempfile.TemporaryDirectory() as tmp:
        pfad = Path(tmp) / f"foto{endung}"
        pfad.write_bytes(daten)
        try:
            pruefe_und_zuschneiden(pfad, nr, erkenner)
        except FotoFehler as exc:
            return str(exc)
    return None


@dataclass
class PersonEingabe:
    daten: bytes
    dateiname: str
    alter: int
    geschlecht: str


def speichere_eingabe(
    ordner: Path,
    personen: list[PersonEingabe],
    stil: str,
    hobbys: list[str] | None = None,
    umfeld: str | None = None,
) -> Run:
    """Legt den Laufordner an, speichert Kopien der Fotos und die Angaben (eingabe.json)."""
    eingabe = ordner / EINGABE_ORDNER
    eingabe.mkdir(parents=True, exist_ok=True)
    eintraege = []
    for nr, p in enumerate(personen, 1):
        endung = Path(p.dateiname).suffix.lower() or ".jpg"
        ziel = eingabe / f"person_{nr}{endung}"
        ziel.write_bytes(p.daten)
        eintraege.append({"foto": ziel, "alter": p.alter, "geschlecht": p.geschlecht})
    run = Run(personen=eintraege, stil=stil, hobbys=hobbys or [], umfeld=umfeld or None)
    speichere_run(ordner, run)
    return run


def speichere_run(ordner: Path, run: Run) -> None:
    (ordner / EINGABE_DATEI).write_text(run.model_dump_json(indent=2), encoding="utf-8")


def lade_run(ordner: Path) -> Run:
    return Run.model_validate_json((ordner / EINGABE_DATEI).read_text(encoding="utf-8"))


def weise_zu(ordner: Path, emotion_id: str, person_nr: int) -> Run:
    """Gibt eine Karte einer anderen Person (wird im Manifest vermerkt)."""
    run = lade_run(ordner)
    standard = assign([g.id for g in lade_emotion_set(run.gefuehle_set).gefuehle],
                      len(run.personen))  # fmt: skip
    zuweisungen = dict(run.zuweisungen)
    if standard[emotion_id] == person_nr:
        zuweisungen.pop(emotion_id, None)
    else:
        zuweisungen[emotion_id] = person_nr
    run = run.model_copy(update={"zuweisungen": zuweisungen})
    Run.model_validate(run.model_dump())  # prüft die Personennummer
    speichere_run(ordner, run)
    return run


def verteilung(anzahl_personen: int, gefuehle_set: str = "standard_32") -> dict[int, int]:
    ids = [g.id for g in lade_emotion_set(gefuehle_set).gefuehle]
    return karten_je_person(assign(ids, anzahl_personen), anzahl_personen)


def web_laeufe(ausgabe: Path | None = None) -> list[str]:
    """Läufe, die die Web-Oberfläche öffnen kann (neueste zuerst)."""
    ausgabe = ausgabe or ausgabe_ordner()
    if not ausgabe.exists():
        return []
    laeufe = [
        d for d in ausgabe.iterdir()
        if (d / EINGABE_DATEI).exists() and (d / MANIFEST_NAME).exists()
    ]  # fmt: skip
    return [d.name for d in sorted(laeufe, key=lambda d: d.stat().st_mtime, reverse=True)]


# --- Export (T5.4) ------------------------------------------------------------------------


def export_bereit(ordner: Path) -> tuple[bool, list[str]]:
    """Download nur, wenn alle Karten fertig sind und das PDF existiert."""
    m = lade_manifest(ordner)
    if m is None:
        return False, []
    fehlend = [eid for eid, k in m.karten.items() if k.status != "fertig"]
    bereit = not fehlend and m.pdf is not None and (ordner / m.pdf).exists()
    return bereit, fehlend


def karten_zip(ordner: Path) -> bytes:
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as z:
        for png in sorted((ordner / "karten").glob("*.png")):
            z.write(png, f"karten/{png.name}")
    return puffer.getvalue()


# --- Aufträge im Hintergrund ------------------------------------------------------------


@dataclass
class Auftrag:
    """Ein Pipeline-Lauf in einem Hintergrund-Thread; die Oberfläche fragt den Stand ab."""

    lauf_id: str
    art: str  # "referenzen" | "probe" | "karten"
    stufe: str = "Start"
    aktuell: int = 0
    gesamt: int = 0
    text: str = ""
    laeuft: bool = True
    ergebnis: LaufErgebnis | None = None
    fehler: str = ""
    pipeline: Pipeline | None = field(default=None, repr=False)

    def fortschritt(self, stufe: str, aktuell: int, gesamt: int, text: str) -> None:
        self.stufe, self.aktuell, self.gesamt, self.text = stufe, aktuell, gesamt, text

    def stoppen(self) -> None:
        if self.pipeline and self.laeuft:
            self.pipeline.stoppen()


@dataclass
class Optionen:
    pause_s: float = 60.0
    parallel: int = 1
    weiter_bei_fehler: bool = False


class Auftraege:
    """Höchstens ein laufender Auftrag je Lauf."""

    def __init__(
        self,
        dienste: Callable[[], Dienste] = echte_dienste,
        erkenner: GesichtsErkenner = haar_erkenner,
        ausgabe: Path | None = None,
    ):
        self._dienste = dienste
        self._erkenner = erkenner
        self.ausgabe = ausgabe or ausgabe_ordner()
        self._lock = threading.Lock()
        self._auftraege: dict[str, Auftrag] = {}

    def aktuell(self, lauf_id: str) -> Auftrag | None:
        return self._auftraege.get(lauf_id)

    def laeuft(self, lauf_id: str) -> bool:
        a = self._auftraege.get(lauf_id)
        return bool(a and a.laeuft)

    def starte(
        self,
        lauf_id: str,
        art: str,
        optionen: Optionen | None = None,
        bilder_neu: tuple[str, ...] = (),
        texte_neu: tuple[str, ...] = (),
        nur_karten: tuple[str, ...] | None = None,
        warten: bool = False,
    ) -> Auftrag:
        """Startet Referenzen (`art="referenzen"`), Probekarten (`"probe"`, nur `nur_karten`)
        oder alle Karten (`"karten"`) im Hintergrund.

        Referenzen werden nie automatisch freigegeben; die Freigabe kommt aus der Oberfläche.
        """
        optionen = optionen or Optionen()
        with self._lock:
            if self.laeuft(lauf_id):
                raise RuntimeError("Für diesen Lauf läuft bereits ein Auftrag.")
            auftrag = Auftrag(lauf_id, art)
            self._auftraege[lauf_id] = auftrag
        thread = threading.Thread(
            target=self._ausfuehren,
            args=(auftrag, optionen, bilder_neu, texte_neu, nur_karten),
            daemon=True,
            name=f"lauf-{lauf_id}",
        )
        thread.start()
        if warten:
            thread.join()
        return auftrag

    def _ausfuehren(
        self,
        auftrag: Auftrag,
        optionen: Optionen,
        bilder_neu: tuple[str, ...],
        texte_neu: tuple[str, ...],
        nur_karten: tuple[str, ...] | None = None,
    ) -> None:
        try:
            ordner = self.ausgabe / auftrag.lauf_id
            run = lade_run(ordner)
            dienste = self._dienste()
            auftrag.pipeline = Pipeline(
                run,
                ordner,
                dienste.bild,
                dienste.text,
                lade_style(run.stil),
                lade_emotion_set(run.gefuehle_set),
                lade_print_settings(),
                erkenner=self._erkenner,
                pause_s=optionen.pause_s,
                parallel=optionen.parallel,
                weiter_bei_fehler=optionen.weiter_bei_fehler,
                freigabe=lambda nr, pfad: "offen",
                fortschritt=auftrag.fortschritt,
            )
            auftrag.ergebnis = auftrag.pipeline.ausfuehren(
                bilder_neu=bilder_neu,
                texte_neu=texte_neu,
                nur_referenzen=auftrag.art == "referenzen",
                nur_karten=nur_karten,
            )
        except Exception as exc:  # noqa: BLE001 - Fehler wird in der Oberfläche angezeigt
            auftrag.fehler = str(exc) or type(exc).__name__
            traceback.print_exc()
        finally:
            auftrag.laeuft = False
