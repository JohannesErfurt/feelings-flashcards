"""Web-Oberfläche (Streamlit). Start: `flashcards web` (lauscht nur auf 127.0.0.1).

Ablauf: 1. Personen und Einstellungen → 2. Referenzfiguren freigeben → 3. zwei Probekarten
prüfen → 4. alle Karten ansehen, nachbessern, herunterladen. Lange Schritte laufen im
Hintergrund (siehe web.Auftraege).
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

import streamlit as st
from PIL import Image

from feelings_flashcards import pipeline as pl
from feelings_flashcards import web
from feelings_flashcards.altersstufen import AlterNichtUnterstuetztError, altersstufe_fuer
from feelings_flashcards.config import (
    lade_alle_styles,
    lade_emotion_set,
    lade_print_settings,
)
from feelings_flashcards.models import MAX_PERSONEN, Umfeld
from feelings_flashcards.prompts import MAX_PROMPT_FASSUNG
from feelings_flashcards.render import Texte, fits

STILBILDER = Path(__file__).resolve().parents[2] / "assets" / "stile"
GESCHLECHTER = {"weiblich": "weiblich", "maennlich": "männlich", "divers": "divers"}
UMFELDER = {"": "keine Angabe"} | {u.value: u.value.capitalize() for u in Umfeld}
STUFEN_TEXT = {
    "kita": "Kita (2–5)",
    "grundschule": "Grundschule (6–10)",
    "jugendliche": "Jugendliche (11–15)",
    "erwachsene": "Erwachsene (ab 16)",
}

st.set_page_config(page_title="Gefühlskarten", page_icon="🃏", layout="wide")


@st.cache_resource
def _auftraege(ausgabe: str) -> web.Auftraege:
    return web.Auftraege(ausgabe=Path(ausgabe))


def auftraege() -> web.Auftraege:
    """Eine Auftragsverwaltung je Ausgabeordner, über alle Browser-Sitzungen hinweg."""
    return _auftraege(str(web.ausgabe_ordner()))


def ordner_von(lauf_id: str) -> Path:
    return pl.lauf_ordner(auftraege().ausgabe, lauf_id)


def zustand() -> None:
    ss = st.session_state
    ss.setdefault("lauf_id", None)
    ss.setdefault("personen", [0])  # Schlüssel der Personenzeilen
    ss.setdefault("naechste", 1)
    ss.setdefault("fotopruefung", {})  # sha256 → Fehlermeldung oder ""
    # Im Probemodus geht nichts an Vertex, die Pause ist dann überflüssig.
    ss.setdefault("optionen", web.Optionen(pause_s=0.0 if web.probemodus() else 60.0))


# --- Seitenleiste ------------------------------------------------------------------------


def seitenleiste() -> None:
    with st.sidebar:
        st.header("Kartensätze")
        if st.button("Neuer Kartensatz", use_container_width=True):
            st.session_state.lauf_id = None
            st.rerun()
        laeufe = web.web_laeufe(auftraege().ausgabe)
        if laeufe:
            aktuell = st.session_state.lauf_id
            wahl = st.selectbox(
                "Vorhandenen Kartensatz öffnen",
                [""] + laeufe,
                index=(laeufe.index(aktuell) + 1) if aktuell in laeufe else 0,
                format_func=lambda x: x or "–",
            )
            if wahl and wahl != aktuell:
                st.session_state.lauf_id = wahl
                st.rerun()
        with st.expander("Erweitert"):
            o: web.Optionen = st.session_state.optionen
            o.pause_s = st.number_input(
                "Pause zwischen Bildanfragen (s)", 0.0, 600.0, o.pause_s, step=10.0
            )
            o.parallel = st.number_input("Gleichzeitige Bildanfragen", 1, 4, o.parallel)
            o.weiter_bei_fehler = st.checkbox(
                "Bei Fehler weitermachen",
                o.weiter_bei_fehler,
                help="Standard: Nach einem Fehler (nicht Blockade, nicht Quota) werden keine "
                "weiteren Anfragen gesendet. Blockierte Bilder halten den Lauf nie an: Erst "
                "werden alle Karten versucht, danach die blockierten automatisch mit zwei "
                "anderen Prompt-Fassungen.",
            )


# --- Fortschritt (läuft im Hintergrund) --------------------------------------------------


@st.fragment(run_every=2)
def fortschritt(lauf_id: str) -> None:
    a = auftraege().aktuell(lauf_id)
    if a is None or not a.laeuft:
        st.rerun(scope="app")
        return
    titel = {
        "referenzen": "Referenzfiguren werden erzeugt",
        "probe": "Probekarten werden erzeugt",
    }.get(a.art, "Karten werden erzeugt")
    st.info(f"{titel} … Zwischen zwei Bildern liegt eine Pause, das dauert etwas.")
    anteil = a.aktuell / a.gesamt if a.gesamt else 0.0
    st.progress(anteil, text=f"{a.stufe}: {a.aktuell}/{a.gesamt} {a.text}")
    if st.button("Stoppen (keine weiteren Anfragen)"):
        a.stoppen()


def auftragsmeldung(lauf_id: str) -> None:
    a = auftraege().aktuell(lauf_id)
    if a is None or a.laeuft:
        return
    if a.fehler:
        st.error(f"Fehler: {a.fehler}")
    elif a.ergebnis and a.ergebnis.gestoppt:
        st.warning(f"Gestoppt, es wurden keine weiteren Anfragen gesendet: {a.ergebnis.gestoppt}")


def starte(lauf_id: str, art: str, **kw) -> None:
    try:
        auftraege().starte(lauf_id, art, st.session_state.optionen, **kw)
    except RuntimeError as exc:
        st.warning(str(exc))
    st.rerun()


# --- Schritt 1: Personen und Einstellungen (T5.1) ----------------------------------------


def _vorschau(daten: bytes) -> Image.Image | None:
    try:
        bild = Image.open(io.BytesIO(daten))
        bild.thumbnail((240, 240))
        return bild.convert("RGB")
    except Exception:  # noqa: BLE001
        return None


def _fotopruefung(daten: bytes, name: str, nr: int) -> str:
    """Prüft lokal, ob das Foto lesbar ist; Ergebnis je Foto gemerkt."""
    sha = hashlib.sha256(daten).hexdigest()
    cache = st.session_state.fotopruefung
    if sha not in cache:  # gemerkt mit Person 1, Nummer wird unten eingesetzt
        cache[sha] = web.pruefe_foto_bytes(daten, name, 1) or ""
    fehler = cache[sha]
    return fehler.replace("Person 1:", f"Person {nr}:", 1) if fehler else ""


def person_zeile(nr: int, key: int) -> web.PersonEingabe | None:
    """Eine Person: Foto, Alter, Geschlecht, optional Hobbys und Umfeld.

    Liefert die Eingabe, wenn sie vollständig ist."""
    with st.container(border=True):
        kopf, entfernen = st.columns([6, 1])
        kopf.subheader(f"Person {nr}")
        if len(st.session_state.personen) > 1 and entfernen.button("Entfernen", key=f"weg_{key}"):
            st.session_state.personen.remove(key)
            st.rerun()
        links, rechts = st.columns([1, 2])
        with rechts:
            datei = st.file_uploader(
                "Foto (JPG, PNG oder HEIC)",
                type=["jpg", "jpeg", "png", "heic", "heif"],
                key=f"foto_{key}",
            )
            alter = st.number_input("Alter", 2, 120, 6, key=f"alter_{key}")
            try:
                stufe = altersstufe_fuer(int(alter)).name
                st.caption(f"Altersstufe: {STUFEN_TEXT.get(stufe, stufe)}")
            except AlterNichtUnterstuetztError as exc:
                st.error(str(exc))
            geschlecht = st.segmented_control(
                "Geschlecht",
                list(GESCHLECHTER),
                format_func=GESCHLECHTER.get,
                default="weiblich",
                key=f"geschlecht_{key}",
            )
            hobbys = st.text_input(
                "Hobbys oder Lieblingsdinge (optional, mit Komma getrennt)",
                key=f"hobbys_{key}",
                help="Für passendere Beispielsätze auf den Karten dieser Person.",
            )
            umfeld = st.selectbox(
                "Umfeld (optional)",
                list(UMFELDER),
                format_func=UMFELDER.get,
                key=f"umfeld_{key}",
            )
        if datei is None:
            links.caption("Noch kein Foto")
            return None
        daten = datei.getvalue()
        bild = _vorschau(daten)
        if bild:
            links.image(bild)
        fehler = _fotopruefung(daten, datei.name, nr)
        if fehler:
            rechts.error(fehler)
            return None
        rechts.success("Foto übernommen.")
        if not geschlecht:
            return None
        return web.PersonEingabe(
            daten,
            datei.name,
            int(alter),
            geschlecht,
            [h.strip() for h in hobbys.split(",") if h.strip()],
            umfeld or None,
        )


def stilwahl() -> str:
    stile = lade_alle_styles()
    st.subheader("Illustrationsstil")
    spalten = st.columns(len(stile))
    for spalte, stil in zip(spalten, stile.values(), strict=True):
        with spalte:
            bild = STILBILDER / f"{stil.id}.jpg"
            if bild.exists():
                st.image(str(bild), caption=stil.name)
            else:
                st.markdown(f"**{stil.name}**  \n_(kein Beispielbild)_")
    ids = list(stile)
    return st.radio(
        "Stil wählen",
        ids,
        index=ids.index("3d") if "3d" in ids else 0,
        format_func=lambda i: stile[i].name,
        horizontal=True,
        label_visibility="collapsed",
    )


def seite_eingabe(hinweise: list[str]) -> None:
    st.title("Gefühlskarten erstellen")
    st.write(
        "Lade Fotos von 1 bis 8 Personen hoch. Daraus entstehen 32 Gefühlskarten zum Ausdrucken."
    )
    eingaben: list[web.PersonEingabe | None] = []
    for nr, key in enumerate(st.session_state.personen, 1):
        eingaben.append(person_zeile(nr, key))
    if len(st.session_state.personen) < MAX_PERSONEN and st.button("+ Person hinzufügen"):
        st.session_state.personen.append(st.session_state.naechste)
        st.session_state.naechste += 1
        st.rerun()

    stil = stilwahl()

    n = len(eingaben)
    st.subheader("Verteilung")
    st.write(
        " · ".join(f"Person {nr}: {anzahl} Karten" for nr, anzahl in web.verteilung(n).items())
    )

    st.subheader("Einwilligung")
    region = _region()
    st.caption(web.DATENSCHUTZ.format(region=region))
    einwilligung = st.checkbox(web.EINWILLIGUNG)

    vollstaendig = all(eingaben)
    if not vollstaendig:
        st.caption("Für jede Person braucht es ein geprüftes Foto, Alter und Geschlecht.")
    if st.button(
        "Referenzfiguren erzeugen",
        type="primary",
        disabled=not (vollstaendig and einwilligung) or bool(hinweise),
    ):
        lauf_id = web.neue_lauf_id()
        web.speichere_eingabe(ordner_von(lauf_id), [e for e in eingaben if e], stil)
        st.session_state.lauf_id = lauf_id
        starte(lauf_id, "referenzen")


def _region() -> str:
    import os

    return os.environ.get("VERTEX_AI_LOCATION", "global") or "global"


# --- Schritt 2: Referenzen freigeben (T5.2) ------------------------------------------------


def alle_freigegeben(m: pl.Manifest) -> bool:
    return all(p.referenz_schluessel and p.referenz_freigegeben == p.referenz_schluessel
               for p in m.personen)  # fmt: skip


def seite_referenzen(lauf_id: str, m: pl.Manifest, laeuft: bool) -> None:
    ordner = ordner_von(lauf_id)
    st.title("Referenzfiguren freigeben")
    st.write(
        "Jede Person bekommt eine gezeichnete Figur, die auf allen ihren Karten gleich aussieht. "
        "Gib jede Figur frei oder lass sie neu erzeugen. Danach entstehen die Karten."
    )
    spalten = st.columns(max(1, min(4, len(m.personen))))
    for i, p in enumerate(m.personen):
        with spalten[i % len(spalten)], st.container(border=True):
            st.subheader(f"Person {p.nr}")
            st.caption(f"{p.alter} Jahre · {STUFEN_TEXT.get(p.altersstufe, p.altersstufe)}")
            datei = ordner / "referenzen" / f"{p.referenz_schluessel}.png"
            if p.referenz_schluessel and datei.exists():
                st.image(str(datei))
                freigegeben = p.referenz_freigegeben == p.referenz_schluessel
                if freigegeben:
                    st.success("Freigegeben")
                elif st.button("Freigeben", key=f"frei_{p.nr}", type="primary",
                               disabled=laeuft):  # fmt: skip
                    pl.referenz_freigeben(ordner, p.nr)
                    m_neu = pl.lade_manifest(ordner)
                    if alle_freigegeben(m_neu):
                        weiter_nach_referenzen(lauf_id, m_neu)
                    st.rerun()
                if st.button("Neu erzeugen", key=f"neu_{p.nr}", disabled=laeuft):
                    pl.referenz_neu_anfordern(ordner, p.nr)
                    starte(lauf_id, "referenzen")
            elif laeuft:
                st.caption("Wird erzeugt …")
            else:
                st.warning("Die Referenzfigur konnte nicht erzeugt werden.")
                for f in m.fehlschlaege.values():
                    st.caption(f"{f.art}: {f.grund}")
                if st.button("Erneut versuchen", key=f"nochmal_{p.nr}"):
                    pl.referenz_neu_anfordern(ordner, p.nr)
                    starte(lauf_id, "referenzen")
    if alle_freigegeben(m) and not laeuft:
        if st.button("Karten erzeugen", type="primary"):
            weiter_nach_referenzen(lauf_id, m)


def weiter_nach_referenzen(lauf_id: str, m: pl.Manifest) -> None:
    """Nach der Freigabe: erst die Probekarten, nach deren Freigabe alle Karten."""
    if probe_noetig(m):
        starte(lauf_id, "probe", nur_karten=tuple(pl.probe_auswahl(m)))
    else:
        starte(lauf_id, "karten")


# --- Schritt 3: Probekarten -----------------------------------------------------------------


HINWEIS_ANDERER_PROMPT = (
    "Google hat dieses Bild blockiert. Derselbe Prompt wird nicht noch einmal gesendet "
    "(Risiko einer Kontosperre). Normalerweise versucht der Lauf die anderen Fassungen "
    "automatisch; wurde er vorher angehalten, fragt „Mit anderem Prompt neu“ das Bild mit "
    "der nächsten Fassung an (Fassung {naechste} von {maximal})."
)
HINWEIS_AUSGESCHOEPFT = (
    "Google hat dieses Bild mit allen drei Prompt-Fassungen blockiert. Es wird nicht "
    "weiter angefragt. Möglich: einen anderen Stil wählen oder die Blockade mit dem "
    "Support-Code bei Google melden."
)


def blockiert_bereich(lauf_id: str, eid: str, m: pl.Manifest, art: str, **kw) -> None:
    """Hinweis und Knopf „Mit anderem Prompt neu“ für ein blockiertes Bild."""
    if pl.andere_prompt_fassung_moeglich(m, eid):
        st.caption(
            HINWEIS_ANDERER_PROMPT.format(
                naechste=m.karten[eid].prompt_fassung + 1, maximal=MAX_PROMPT_FASSUNG
            )
        )
        if st.button("Mit anderem Prompt neu", key=f"anders_{art}_{eid}"):
            pl.naechste_prompt_fassung(ordner_von(lauf_id), eid)
            starte(lauf_id, art, **kw)
    else:
        st.caption(HINWEIS_AUSGESCHOEPFT)


def probe_noetig(m: pl.Manifest) -> bool:
    """Probekarten sind offen, solange sie nicht freigegeben sind. Ältere Kartensätze, die
    schon weitere Karten haben, überspringen den Schritt."""
    if m.probe_freigegeben:
        return False
    probe = set(pl.probe_auswahl(m))
    return not any(k.status == "fertig" for eid, k in m.karten.items() if eid not in probe)


def seite_probe(lauf_id: str, m: pl.Manifest, laeuft: bool) -> None:
    ordner = ordner_von(lauf_id)
    gefuehle = lade_emotion_set(m.gefuehle_set)
    probe = pl.probe_auswahl(m)
    st.title("Probekarten prüfen")
    st.write(
        f"Bevor alle {len(m.karten)} Karten entstehen, siehst du hier zwei Karten mit Vorder- "
        "und Rückseite. Passt Stil, Bild und Text, erzeugst du die übrigen Karten. Sonst "
        "lässt du Bild oder Text einer Probekarte neu erzeugen."
    )
    karten = [(eid, m.karten[eid]) for eid in probe]
    for eid, k in karten:
        with st.container(border=True):
            st.subheader(f"{gefuehle.nach_id(eid).adjektiv} · Person {k.person}")
            if k.status == "fertig" and k.vorne and k.hinten:
                vorne, hinten = st.columns(2)
                vorne.image(str(ordner / k.vorne), caption="Vorderseite")
                hinten.image(str(ordner / k.hinten), caption="Rückseite")
                if k.text_quelle == "fallback":
                    st.caption("Standardtext verwendet")
            elif laeuft:
                st.caption("Wird erzeugt …")
            else:
                st.warning(k.grund or "Noch nicht erzeugt")
            blockiert = pl.bild_blockiert(m, eid)
            if blockiert and not laeuft:
                blockiert_bereich(lauf_id, eid, m, "probe", nur_karten=tuple(probe))
            a, b, _ = st.columns([1, 1, 3])
            if a.button("Bild neu", key=f"pbn_{eid}", disabled=laeuft or blockiert):
                starte(lauf_id, "probe", bilder_neu=(eid,), nur_karten=tuple(probe))
            if b.button("Text neu", key=f"ptn_{eid}", disabled=laeuft):
                starte(lauf_id, "probe", texte_neu=(eid,), nur_karten=tuple(probe))

    fertig = all(k.status == "fertig" for _, k in karten)
    if not laeuft and not fertig:
        if st.button("Probekarten erzeugen", type="primary"):
            starte(lauf_id, "probe", nur_karten=tuple(probe))
    rest = len(m.karten) - len(probe)
    if st.button(
        f"Passt – die übrigen {rest} Karten erzeugen",
        type="primary",
        disabled=laeuft or not fertig,
    ):
        pl.probe_freigeben(ordner)
        starte(lauf_id, "karten")


# --- Schritt 4: Vorschau, Nachbesserung, Export (T5.3, T5.4) --------------------------------


def karte_bearbeiten(
    lauf_id: str, eid: str, karte: pl.KartenEintrag, m: pl.Manifest, laeuft: bool
) -> None:
    ordner = ordner_von(lauf_id)
    with st.popover("Ändern", use_container_width=True, disabled=laeuft):
        a, b = st.columns(2)
        blockiert = pl.bild_blockiert(m, eid)
        if a.button("Bild neu", key=f"bn_{eid}", disabled=blockiert):
            starte(lauf_id, "karten", bilder_neu=(eid,))
        if b.button("Text neu", key=f"tn_{eid}"):
            starte(lauf_id, "karten", texte_neu=(eid,))
        if blockiert:
            blockiert_bereich(lauf_id, eid, m, "karten")

        texte = pl.lies_text(ordner, karte)
        with st.form(f"text_{eid}"):
            beschreibung = st.text_area("Beschreibung", texte.beschreibung if texte else "")
            beispiel = st.text_area("Beispiel", texte.beispiel if texte else "")
            if st.form_submit_button("Text speichern"):
                neu = Texte(" ".join(beschreibung.split()), " ".join(beispiel.split()))
                stufe = altersstufe_fuer(m.personen[karte.person - 1].alter)
                if not neu.beschreibung or not neu.beispiel:
                    st.error("Beschreibung und Beispiel dürfen nicht leer sein.")
                elif not fits(neu, stufe, lade_print_settings()):
                    st.error("Der Text ist zu lang für die Karte. Bitte kürzen.")
                else:
                    pl.setze_text(ordner, eid, neu)
                    starte(lauf_id, "karten")

        if len(m.personen) > 1:
            personen = [p.nr for p in m.personen]
            neu_nr = st.selectbox(
                "Karte einer anderen Person geben",
                personen,
                index=personen.index(karte.person),
                format_func=lambda nr: f"Person {nr}",
                key=f"pers_{eid}",
            )
            if neu_nr != karte.person and st.button("Zuweisen", key=f"zu_{eid}"):
                web.weise_zu(ordner, eid, neu_nr)
                starte(lauf_id, "karten")


def seite_karten(lauf_id: str, m: pl.Manifest, laeuft: bool) -> None:
    ordner = ordner_von(lauf_id)
    gefuehle = lade_emotion_set(m.gefuehle_set)
    fertig = sum(k.status == "fertig" for k in m.karten.values())
    st.title("Deine Gefühlskarten")
    st.write(f"{fertig} von {len(m.karten)} Karten fertig.")

    export(lauf_id)

    fehlend = {eid: k for eid, k in m.karten.items() if k.status == "fehlt"}
    if fehlend and not laeuft:
        with st.expander(f"{len(fehlend)} Karte(n) fehlen", expanded=True):
            for eid, k in fehlend.items():
                st.write(f"**{gefuehle.nach_id(eid).adjektiv}** (Person {k.person}): {k.grund}")
            st.caption(
                "Derselbe Prompt wird nie automatisch erneut gesendet. Blockierte Bilder hat "
                "der Lauf bereits mit drei verschiedenen Prompt-Fassungen versucht. "
                "Fehlgeschlagene Bilder kannst du über „Ändern → Bild neu“ erneut anfragen."
            )
    if fertig < len(m.karten) and not laeuft:
        if st.button("Fehlende Karten erzeugen", type="primary"):
            starte(lauf_id, "karten")

    filter_ = st.selectbox(
        "Anzeigen",
        [0] + [p.nr for p in m.personen],
        format_func=lambda nr: "Alle Personen" if nr == 0 else f"Person {nr}",
    )
    karten = [(eid, k) for eid, k in m.karten.items() if filter_ in (0, k.person)]
    spalten = st.columns(4)
    for i, (eid, k) in enumerate(karten):
        with spalten[i % 4], st.container(border=True):
            adjektiv = gefuehle.nach_id(eid).adjektiv
            st.markdown(f"**{k.nr}. {adjektiv}** · Person {k.person}")
            if k.status == "fertig" and k.vorne and k.hinten:
                vorne, hinten = st.tabs(["Vorderseite", "Rückseite"])
                vorne.image(str(ordner / k.vorne))
                hinten.image(str(ordner / k.hinten))
                if k.text_manuell:
                    st.caption("Text von Hand bearbeitet")
                elif k.text_quelle == "fallback":
                    st.caption("Standardtext verwendet")
            else:
                st.warning(k.grund or "Noch nicht erzeugt")
            karte_bearbeiten(lauf_id, eid, k, m, laeuft)

    datenschutz(lauf_id, laeuft)


def export(lauf_id: str) -> None:
    ordner = ordner_von(lauf_id)
    bereit, fehlend = web.export_bereit(ordner)
    with st.container(border=True):
        st.subheader("Herunterladen")
        if bereit:
            a, b = st.columns(2)
            a.download_button(
                "PDF herunterladen",
                (ordner / pl.PDF_NAME).read_bytes(),
                file_name=f"gefuehlskarten_{lauf_id}.pdf",
                mime="application/pdf",
                type="primary",
                use_container_width=True,
            )
            b.download_button(
                "Einzelbilder als ZIP",
                web.karten_zip(ordner),
                file_name=f"gefuehlskarten_{lauf_id}.zip",
                mime="application/zip",
                use_container_width=True,
            )
        else:
            st.button("PDF herunterladen", disabled=True)
            st.caption(
                "Der Download ist möglich, sobald alle 32 Karten fertig sind"
                + (f" (es fehlen {len(fehlend)})." if fehlend else ".")
            )
        st.caption(web.DRUCKANLEITUNG)


def datenschutz(lauf_id: str, laeuft: bool) -> None:
    ordner = ordner_von(lauf_id)
    with st.expander("Datenschutz: Fotos oder Kartensatz löschen"):
        st.write(
            "Fotos löschen entfernt die hochgeladenen Fotos und Zuschnitte. Die gezeichneten "
            "Figuren bleiben, damit du Karten weiter nachbessern kannst."
        )
        if st.button("Fotos löschen", disabled=laeuft):
            pl.loesche_fotos(ordner)
            st.success("Fotos gelöscht.")
        sicher = st.checkbox("Ich will den ganzen Kartensatz endgültig löschen.")
        if st.button("Kartensatz löschen", disabled=laeuft or not sicher):
            pl.purge(ordner)
            st.session_state.lauf_id = None
            st.rerun()


# --- Hauptteil ------------------------------------------------------------------------------


def main() -> None:
    zustand()
    seitenleiste()
    hinweise = web.startpruefung()
    if web.probemodus():
        st.info("Probemodus: Platzhalterbilder und Probetexte, es wird nichts an Google gesendet.")
    for h in hinweise:
        st.warning(h)

    lauf_id = st.session_state.lauf_id
    if lauf_id is None:
        seite_eingabe(hinweise)
        return

    laeuft = auftraege().laeuft(lauf_id)
    if laeuft:
        fortschritt(lauf_id)
    auftragsmeldung(lauf_id)
    m = pl.lade_manifest(ordner_von(lauf_id))
    if m is None:
        if not laeuft:
            st.error("Dieser Kartensatz ist unvollständig angelegt.")
        return
    if not alle_freigegeben(m):
        seite_referenzen(lauf_id, m, laeuft)
    elif probe_noetig(m):
        seite_probe(lauf_id, m, laeuft)
    else:
        seite_karten(lauf_id, m, laeuft)


main()
