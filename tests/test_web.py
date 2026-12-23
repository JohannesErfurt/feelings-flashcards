"""Web-Oberfläche: Logik (web.py) und Seiten (webapp.py) im Probemodus, ohne Vertex (M5)."""

import io
import zipfile

import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

from feelings_flashcards import pipeline as pl
from feelings_flashcards import web, webapp_pfad
from feelings_flashcards.cli import WEB_ADRESSE, web_befehl


def ein_gesicht(bild):
    return [(400, 400, 300, 300)]


def _jpeg(farbe=(150, 120, 100)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (1200, 1600), farbe).save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def ausgabe(tmp_path, monkeypatch):
    monkeypatch.setenv("FLASHCARDS_AUSGABE", str(tmp_path / "output"))
    monkeypatch.setenv("FLASHCARDS_PROBEMODUS", "1")
    return tmp_path / "output"


def _lauf(ausgabe, anzahl=2, lauf_id="web-test"):
    web.speichere_eingabe(
        ausgabe / lauf_id,
        [web.PersonEingabe(_jpeg((100 + 30 * i, 120, 100)), f"p{i}.jpg", 5 + 20 * i, "weiblich",
                           [["Bauklötze"], ["Kochen", "Laufen"]][i % 2], ["kita", None][i % 2])
         for i in range(anzahl)],
        "aquarell",
    )  # fmt: skip
    opt = web.Optionen(pause_s=0)
    auftraege = web.Auftraege(dienste=web.probe_dienste, erkenner=ein_gesicht, ausgabe=ausgabe)
    return lauf_id, auftraege, opt


def _fertiger_lauf(ausgabe, anzahl=2):
    lauf_id, auftraege, opt = _lauf(ausgabe, anzahl)
    auftraege.starte(lauf_id, "referenzen", opt, warten=True)
    for nr in range(1, anzahl + 1):
        pl.referenz_freigeben(ausgabe / lauf_id, nr)
    a = auftraege.starte(lauf_id, "karten", opt, warten=True)
    assert a.ergebnis.fertig, (a.fehler, a.ergebnis)
    return lauf_id, auftraege, opt


# --- Logik ---------------------------------------------------------------------------


def test_eingabe_wird_mit_fotokopien_gespeichert(ausgabe):
    lauf_id, _, _ = _lauf(ausgabe)
    run = web.lade_run(ausgabe / lauf_id)
    assert [p.alter for p in run.personen] == [5, 25]
    assert [p.hobbys for p in run.personen] == [["Bauklötze"], ["Kochen", "Laufen"]]
    assert [p.umfeld for p in run.personen] == ["kita", None]
    assert run.hobbys == [] and run.umfeld is None  # keine gemeinsame Vorgabe
    assert all(p.foto.parent == ausgabe / lauf_id / "eingabe" for p in run.personen)
    assert all(p.foto.exists() for p in run.personen)


def test_referenzen_warten_auf_freigabe(ausgabe):
    lauf_id, auftraege, opt = _lauf(ausgabe)
    a = auftraege.starte(lauf_id, "referenzen", opt, warten=True)
    assert not a.laeuft and not a.fehler
    m = pl.lade_manifest(ausgabe / lauf_id)
    assert all(p.referenz_schluessel and not p.referenz_freigegeben for p in m.personen)
    assert not (ausgabe / lauf_id / "bilder").exists()  # noch keine Karten
    a = auftraege.starte(lauf_id, "karten", opt, warten=True)
    assert "nicht freigegeben" in a.ergebnis.fehlend["froehlich"]


def test_ganzer_ablauf_bis_export(ausgabe):
    lauf_id, _, _ = _fertiger_lauf(ausgabe)
    ordner = ausgabe / lauf_id
    assert web.export_bereit(ordner) == (True, [])
    namen = zipfile.ZipFile(io.BytesIO(web.karten_zip(ordner))).namelist()
    assert len(namen) == 64 and namen[0] == "karten/01_froehlich_hinten.png"
    assert web.web_laeufe(ausgabe) == [lauf_id]


def test_export_gesperrt_solange_karten_fehlen(ausgabe):
    lauf_id, auftraege, opt = _lauf(ausgabe)
    auftraege.starte(lauf_id, "referenzen", opt, warten=True)
    bereit, fehlend = web.export_bereit(ausgabe / lauf_id)
    assert not bereit


def test_umzuweisen_und_zurueck(ausgabe):
    lauf_id, _, _ = _lauf(ausgabe)
    ordner = ausgabe / lauf_id
    assert web.weise_zu(ordner, "froehlich", 2).zuweisungen == {"froehlich": 2}
    assert web.weise_zu(ordner, "froehlich", 1).zuweisungen == {}
    with pytest.raises(ValueError):
        web.weise_zu(ordner, "froehlich", 5)


def test_nur_ein_auftrag_je_lauf(ausgabe):
    lauf_id, auftraege, opt = _lauf(ausgabe)
    auftraege._auftraege[lauf_id] = web.Auftrag(lauf_id, "karten")  # läuft noch
    with pytest.raises(RuntimeError):
        auftraege.starte(lauf_id, "karten", opt)


def test_fotos_loeschen_entfernt_hochgeladene_fotos(ausgabe):
    lauf_id, _, _ = _fertiger_lauf(ausgabe, anzahl=1)
    ordner = ausgabe / lauf_id
    pl.loesche_fotos(ordner)
    assert not (ordner / "eingabe").exists() and not (ordner / "fotos").exists()
    assert any((ordner / "referenzen").iterdir())


def test_verteilung_vor_dem_start():
    assert web.verteilung(3) == {1: 11, 2: 11, 3: 10}


def test_fotopruefung_meldet_fehler():
    assert web.pruefe_foto_bytes(b"kein Bild", "a.jpg", 2).startswith("Person 2:")
    assert web.pruefe_foto_bytes(_jpeg(), "a.jpg", 1, lambda b: []) is None  # ohne Gesicht ok
    assert web.pruefe_foto_bytes(_jpeg(), "a.jpg", 1, ein_gesicht) is None


def test_startpruefung_ohne_einstellungen_und_anmeldung(tmp_path, monkeypatch):
    import google.auth
    from google.auth.exceptions import DefaultCredentialsError

    monkeypatch.chdir(tmp_path)  # keine .env in der Nähe
    monkeypatch.delenv("FLASHCARDS_PROBEMODUS", raising=False)
    for name in ("VERTEX_AI_PROJECT_ID", "VERTEX_AI_IMAGE_MODEL", "VERTEX_AI_TEXT_MODEL"):
        monkeypatch.delenv(name, raising=False)

    def keine_anmeldung(*a, **k):
        raise DefaultCredentialsError("keine")

    monkeypatch.setattr(google.auth, "default", keine_anmeldung)
    hinweise = web.startpruefung()
    assert any("VERTEX_AI_PROJECT_ID" in h for h in hinweise)
    assert any("gcloud auth application-default login" in h for h in hinweise)


def test_web_lauscht_nur_lokal():
    befehl = web_befehl(8501)
    assert WEB_ADRESSE == "127.0.0.1"
    assert befehl[befehl.index("--server.address") + 1] == "127.0.0.1"


# --- Seiten (Streamlit AppTest) ----------------------------------------------------------


def _app():
    return AppTest.from_file(str(webapp_pfad()), default_timeout=60)


def test_startseite_sperrt_start_ohne_foto_und_einwilligung(ausgabe):
    at = _app().run()
    assert not at.exception
    assert at.title[0].value == "Gefühlskarten erstellen"
    start = next(b for b in at.button if b.label == "Referenzfiguren erzeugen")
    assert start.disabled
    assert any("Person 1: 16 Karten" in m.value or "Person 1: 32 Karten" in m.value
               for m in at.markdown)  # fmt: skip
    assert any("einverstanden" in c.label for c in at.checkbox)


def test_person_hinzufuegen_zeigt_verteilung(ausgabe):
    at = _app().run()
    next(b for b in at.button if b.label == "+ Person hinzufügen").click().run()
    assert any("Person 2: 16 Karten" in m.value for m in at.markdown)
    assert [n.label for n in at.number_input][:2] == ["Alter", "Alter"]


def test_hobbys_und_umfeld_je_person(ausgabe):
    at = _app().run()
    next(b for b in at.button if b.label == "+ Person hinzufügen").click().run()
    hobbys = [t for t in at.text_input if t.label.startswith("Hobbys")]
    umfeld = [s for s in at.selectbox if s.label.startswith("Umfeld")]
    assert len(hobbys) == 2 and len(umfeld) == 2
    hobbys[0].set_value("Bauklötze").run()
    hobbys = [t.value for t in at.text_input if t.label.startswith("Hobbys")]
    assert not at.exception and hobbys == ["Bauklötze", ""]


def test_altersstufe_wird_neben_dem_alter_angezeigt(ausgabe):
    at = _app().run()
    at.number_input[0].set_value(13).run()
    assert any("Jugendliche (11–15)" in c.value for c in at.caption)


def test_hinweis_ohne_einstellungen(tmp_path, monkeypatch, ausgabe):
    monkeypatch.delenv("FLASHCARDS_PROBEMODUS")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("VERTEX_AI_PROJECT_ID", raising=False)
    at = _app().run()
    assert not at.exception
    assert any("VERTEX_AI_PROJECT_ID" in w.value for w in at.warning)


def test_referenzseite_zeigt_freigabe(ausgabe):
    lauf_id, auftraege, opt = _lauf(ausgabe)
    auftraege.starte(lauf_id, "referenzen", opt, warten=True)
    at = _app()
    at.session_state["lauf_id"] = lauf_id
    at.run()
    assert not at.exception
    assert at.title[0].value == "Referenzfiguren freigeben"
    assert [b.label for b in at.button].count("Freigeben") == 2


def test_kartenseite_mit_download(ausgabe):
    lauf_id, _, _ = _fertiger_lauf(ausgabe)
    at = _app()
    at.session_state["lauf_id"] = lauf_id
    at.run()
    assert not at.exception
    assert at.title[0].value == "Deine Gefühlskarten"
    assert any("32 von 32 Karten fertig" in m.value for m in at.markdown)
    assert any("langen Kante" in c.value for c in at.caption)


# --- Probekarten -------------------------------------------------------------------------


def _probe_lauf(ausgabe, anzahl=2):
    lauf_id, auftraege, opt = _lauf(ausgabe, anzahl)
    auftraege.starte(lauf_id, "referenzen", opt, warten=True)
    for nr in range(1, anzahl + 1):
        pl.referenz_freigeben(ausgabe / lauf_id, nr)
    m = pl.lade_manifest(ausgabe / lauf_id)
    probe = tuple(pl.probe_auswahl(m))
    a = auftraege.starte(lauf_id, "probe", opt, nur_karten=probe, warten=True)
    assert not a.fehler, a.fehler
    return lauf_id, auftraege, opt, probe, a


def test_probe_auswahl_je_person_oder_erste_beiden(ausgabe):
    lauf_id, _, _, probe, _ = _probe_lauf(ausgabe, anzahl=2)
    m = pl.lade_manifest(ausgabe / lauf_id)
    assert [m.karten[eid].person for eid in probe] == [1, 2]
    lauf1, auftraege, opt = _lauf(ausgabe, anzahl=1, lauf_id="eine-person")
    auftraege.starte(lauf1, "referenzen", opt, warten=True)
    assert pl.probe_auswahl(pl.lade_manifest(ausgabe / lauf1)) == ["froehlich", "schuechtern"]


def test_probekarten_erzeugen_nur_zwei_karten_ohne_pdf(ausgabe):
    lauf_id, _, _, probe, a = _probe_lauf(ausgabe)
    m = pl.lade_manifest(ausgabe / lauf_id)
    fertig = sorted(eid for eid, k in m.karten.items() if k.status == "fertig")
    assert fertig == sorted(probe)
    assert all(m.karten[eid].vorne and m.karten[eid].hinten for eid in probe)
    assert a.ergebnis.bild_aufrufe == 2 and a.ergebnis.text_aufrufe == 2
    assert not (ausgabe / lauf_id / pl.PDF_NAME).exists() and m.pdf is None
    assert not m.probe_freigegeben


def test_nach_probefreigabe_entstehen_die_uebrigen_karten(ausgabe):
    lauf_id, auftraege, opt, probe, _ = _probe_lauf(ausgabe)
    pl.probe_freigeben(ausgabe / lauf_id)
    a = auftraege.starte(lauf_id, "karten", opt, warten=True)
    assert a.ergebnis.fertig
    assert a.ergebnis.bild_aufrufe == 30  # die Probekarten werden wiederverwendet
    assert pl.lade_manifest(ausgabe / lauf_id).probe_freigegeben  # bleibt erhalten


def test_probeseite_zeigt_zwei_karten_und_freigabe(ausgabe):
    lauf_id, _, _, probe, _ = _probe_lauf(ausgabe)
    at = _app()
    at.session_state["lauf_id"] = lauf_id
    at.run()
    assert not at.exception
    assert at.title[0].value == "Probekarten prüfen"
    assert len(at.subheader) == 2
    weiter = next(b for b in at.button if b.label.startswith("Passt"))
    assert "übrigen 30 Karten" in weiter.label and not weiter.disabled
    assert [b.label for b in at.button].count("Bild neu") == 2


def test_blockierte_probekarte_bietet_anderen_prompt(ausgabe):
    lauf_id, _, _, probe, _ = _probe_lauf(ausgabe)
    ordner = ausgabe / lauf_id
    m = pl.lade_manifest(ordner)
    karte = m.karten[probe[0]]
    karte.status = "fehlt"
    karte.vorne = karte.hinten = None
    karte.grund = "blockiert: IMAGE_PROHIBITED_CONTENT"
    pl.speichere_manifest(ordner, m)
    at = _app()
    at.session_state["lauf_id"] = lauf_id
    at.run()
    assert not at.exception
    bild_neu = [b for b in at.button if b.label == "Bild neu"]
    assert [b.disabled for b in bild_neu] == [True, False]
    assert any("nicht noch einmal gesendet" in c.value for c in at.caption)
    anders = [b for b in at.button if b.label == "Mit anderem Prompt neu"]
    assert len(anders) == 1
    anders[0].click().run()
    assert pl.lade_manifest(ordner).karten[probe[0]].prompt_fassung == 1


def test_ausgeschoepfte_fassungen_zeigen_keinen_knopf(ausgabe):
    from feelings_flashcards.prompts import MAX_PROMPT_FASSUNG

    lauf_id, _, _, probe, _ = _probe_lauf(ausgabe)
    ordner = ausgabe / lauf_id
    m = pl.lade_manifest(ordner)
    karte = m.karten[probe[0]]
    karte.status = "fehlt"
    karte.grund = "blockiert: IMAGE_PROHIBITED_CONTENT"
    karte.prompt_fassung = MAX_PROMPT_FASSUNG
    pl.speichere_manifest(ordner, m)
    at = _app()
    at.session_state["lauf_id"] = lauf_id
    at.run()
    assert not at.exception
    assert not [b for b in at.button if b.label == "Mit anderem Prompt neu"]
    assert any("Support-Code" in c.value for c in at.caption)


def test_probemodus_liefert_gueltige_texte(ausgabe):
    lauf_id, _, _, probe, _ = _probe_lauf(ausgabe)
    m = pl.lade_manifest(ausgabe / lauf_id)
    assert all(m.karten[eid].text_quelle == "modell" for eid in probe)
