"""Pipeline mit gemockten Diensten: Caching, Fehlerregeln, Freigabe, PDF (T4.3, T4.4, T4.7)."""

import hashlib
import io
import json

import pytest
from PIL import Image
from pypdf import PdfReader

from feelings_flashcards.config import lade_emotion_set, lade_print_settings, lade_style
from feelings_flashcards.fotos import FotoFehler
from feelings_flashcards.models import PrintSettings, Run
from feelings_flashcards.pipeline import (
    LaufAbgebrochen,
    LaufFehler,
    Pipeline,
    andere_prompt_fassung_moeglich,
    lade_manifest,
    lauf_ordner,
    loesche_fotos,
    naechste_prompt_fassung,
    purge,
)
from feelings_flashcards.providers.image_base import (
    ImageBlockedError,
    ImageGenerationError,
    ImageProvider,
)
from feelings_flashcards.providers.text import TextGenerator, TextProvider

GEFUEHLE = lade_emotion_set()
POSE = {g.id: g.pose for g in GEFUEHLE.gefuehle}
SCHNELL = PrintSettings(dpi=100)  # gleiche Geometrie, schnelleres Rendern


class BildMock(ImageProvider):
    modell = "mock-bild"

    def __init__(self, fehler=None):
        self.fehler = list(fehler or [])  # [(teil_des_prompts, ausnahme), ...]
        self.aufrufe = []

    def generate(self, prompt, reference_images, aspect_ratio, seed=None):
        self.aufrufe.append(prompt)
        for teil, exc in self.fehler:
            if teil in prompt:
                raise exc
        farbe = hashlib.sha256(prompt.encode()).digest()[:3]
        buf = io.BytesIO()
        Image.new("RGB", (300, 400), tuple(farbe)).save(buf, "PNG")
        return buf.getvalue()

    def anzahl(self, teil=""):
        return sum(teil in p for p in self.aufrufe)


class TextMock(TextProvider):
    modell = "mock-text"

    def __init__(self):
        self.aufrufe = []

    def aufruf(self, prompt):
        self.aufrufe.append(prompt)
        return json.dumps({"beispiel": "Wenn ich heute spiele."})


def ein_gesicht(bild):
    return [(400, 400, 300, 300)]


def foto(tmp_path, name, farbe=(180, 160, 140)):
    pfad = tmp_path / "eingabe" / name
    pfad.parent.mkdir(exist_ok=True)
    Image.new("RGB", (1200, 1600), farbe).save(pfad, "JPEG")
    return pfad


def personen(tmp_path, alter=(7,)):
    return [
        {"foto": foto(tmp_path, f"p{i}.jpg", (100 + i * 20, 120, 140)), "alter": a,
         "geschlecht": "weiblich"}
        for i, a in enumerate(alter, 1)
    ]  # fmt: skip


class Umgebung:
    """Hält Mocks und Lauf; `lauf()` führt die Pipeline mit frischen Zählern aus."""

    def __init__(self, tmp_path, alter=(7,), settings=SCHNELL, stil="aquarell", **run_kw):
        self.tmp = tmp_path
        self.ordner = tmp_path / "output" / "test"
        self.run = Run(personen=personen(tmp_path, alter), stil=stil, **run_kw)
        self.settings = settings
        self.stil = lade_style(stil)

    def lauf(self, bild=None, regenerieren=(), sleep=lambda s: None, **kw):
        auftrag = {
            k: kw.pop(k)
            for k in ("bilder_neu", "texte_neu", "nur_referenzen", "nur_karten")
            if k in kw
        }
        self.bild = bild or BildMock()
        self.text = TextMock()
        p = Pipeline(
            self.run,
            self.ordner,
            self.bild,
            TextGenerator(self.text, settings=self.settings),
            self.stil,
            GEFUEHLE,
            self.settings,
            erkenner=kw.pop("erkenner", ein_gesicht),
            pause_s=kw.pop("pause_s", 0),
            sleep=sleep,
            **kw,
        )
        return p.ausfuehren(regenerieren, **auftrag)


# --- T4.7 End-to-End mit Mocks --------------------------------------------------


@pytest.mark.parametrize("alter", [(8,), (4, 9, 13, 40)])
def test_e2e_pdf_mit_16_seiten(tmp_path, alter):
    u = Umgebung(tmp_path, alter=alter, settings=lade_print_settings())
    erg = u.lauf()
    assert erg.fertig and erg.pdf.exists()
    assert len(PdfReader(erg.pdf).pages) == 16
    assert u.bild.anzahl() == len(alter) + 32 and len(u.text.aufrufe) == 32
    karten = sorted(p.name for p in (u.ordner / "karten").iterdir())
    assert len(karten) == 64 and karten[0] == "01_froehlich_hinten.png"
    m = lade_manifest(u.ordner)
    assert all(k.status == "fertig" for k in m.karten.values())
    assert {p.altersstufe for p in m.personen} == {
        {8: "grundschule", 4: "kita", 9: "grundschule", 13: "jugendliche", 40: "erwachsene"}[a]
        for a in alter
    }


# --- T4.3 Manifest und Caching ----------------------------------------------------


def test_manifest_enthaelt_personen_zuteilung_hashes_modelle(tmp_path):
    u = Umgebung(tmp_path, alter=(5, 30))
    u.lauf()
    m = lade_manifest(u.ordner)
    assert m.bildmodell == "mock-bild" and m.textmodell == "mock-text"
    assert [p.nr for p in m.personen] == [1, 2] and all(p.foto_hash for p in m.personen)
    assert list(m.zuweisung.values())[:3] == [1, 2, 1]
    assert "name" not in m.model_dump_json()


def test_zweiter_lauf_ohne_api_aufrufe(tmp_path):
    u = Umgebung(tmp_path, alter=(5, 30))
    u.lauf()
    erg = u.lauf()
    assert u.bild.aufrufe == [] and u.text.aufrufe == []
    assert erg.fertig and erg.bild_aufrufe == 0 and erg.text_aufrufe == 0


def test_stilwechsel_erzeugt_alle_bilder_neu(tmp_path):
    u = Umgebung(tmp_path, alter=(5, 30))
    u.lauf()
    u.stil = lade_style("vektor")
    u.lauf()
    assert u.bild.anzahl() == 2 + 32 and u.text.aufrufe == []


def test_neues_foto_erzeugt_nur_karten_dieser_person(tmp_path):
    u = Umgebung(tmp_path, alter=(5, 30))
    u.lauf()
    Image.new("RGB", (1200, 1600), (10, 200, 10)).save(u.run.personen[1].foto, "JPEG")
    u.lauf()
    assert u.bild.anzahl() == 1 + 16 and u.text.aufrufe == []


def test_geaendertes_alter_erzeugt_nur_texte_dieser_person(tmp_path):
    u = Umgebung(tmp_path, alter=(5, 30))
    u.lauf()
    u.run.personen[1].alter = 31
    u.lauf()
    assert u.bild.aufrufe == [] and len(u.text.aufrufe) == 16


def test_umzuweisung_erzeugt_nur_diese_karte(tmp_path):
    u = Umgebung(tmp_path, alter=(5, 30))
    u.lauf()
    u.run.zuweisungen = {"froehlich": 2}
    u.lauf()
    assert u.bild.anzahl() == 1 and u.bild.anzahl(POSE["froehlich"]) == 1
    assert len(u.text.aufrufe) == 1
    m = lade_manifest(u.ordner)
    assert m.manuelle_zuweisungen == {"froehlich": 2} and m.karten["froehlich"].person == 2


def test_regenerate_erzeugt_nur_diese_karte_und_neues_pdf(tmp_path):
    u = Umgebung(tmp_path)
    u.lauf()
    vorher = (u.ordner / "gefuehlskarten.pdf").stat().st_mtime_ns
    erg = u.lauf(regenerieren=["wuetend"])
    assert u.bild.anzahl() == 1 and u.bild.anzahl(POSE["wuetend"]) == 1
    assert len(u.text.aufrufe) == 1
    assert erg.fertig and erg.pdf.stat().st_mtime_ns != vorher


def test_regenerate_unbekannte_id(tmp_path):
    with pytest.raises(LaufFehler, match="gibtsnicht"):
        Umgebung(tmp_path).lauf(regenerieren=["gibtsnicht"])


# --- Hobbys und Umfeld je Person ---------------------------------------------------


def _mit_angaben(u, *angaben):
    """Setzt Hobbys und Umfeld je Person (Dicts in Personenreihenfolge)."""
    daten = u.run.model_dump()
    for person, werte in zip(daten["personen"], angaben, strict=True):
        person.update(werte)
    u.run = Run.model_validate(daten)


def test_hobbys_und_umfeld_gelten_nur_fuer_die_eigene_person(tmp_path):
    u = Umgebung(tmp_path, alter=(4, 38))
    _mit_angaben(
        u, {"hobbys": ["Bauklötze"], "umfeld": "kita"}, {"hobbys": ["Kochen"], "umfeld": "arbeit"}
    )
    assert u.lauf().fertig
    kind = [p for p in u.text.aufrufe if "4-year-old" in p]
    erwachsen = [p for p in u.text.aufrufe if "38-year-old" in p]
    assert len(kind) == len(erwachsen) == 16
    assert all("Bauklötze" in p and "Umfeld: Kita" in p and "Kochen" not in p for p in kind)
    assert all("Kochen" in p and "Umfeld: Arbeit" in p and "Bauklötze" not in p for p in erwachsen)
    p1, p2 = lade_manifest(u.ordner).personen
    assert (p1.hobbys, p1.umfeld) == (["Bauklötze"], "kita")
    assert (p2.hobbys, p2.umfeld) == (["Kochen"], "arbeit")


def test_geaenderte_hobbys_erzeugen_nur_texte_dieser_person_neu(tmp_path):
    u = Umgebung(tmp_path, alter=(4, 38))
    assert u.lauf().fertig
    _mit_angaben(u, {}, {"hobbys": ["Kochen"]})
    assert u.lauf().fertig
    assert u.bild.aufrufe == [] and len(u.text.aufrufe) == 16
    assert all("38-year-old" in p for p in u.text.aufrufe)


def test_vorgabe_des_laufs_gilt_fuer_personen_ohne_eigene_angabe(tmp_path):
    u = Umgebung(tmp_path, alter=(4, 38), hobbys=["Lego"], umfeld="familie")
    _mit_angaben(u, {}, {"hobbys": ["Kochen"], "umfeld": "arbeit"})
    assert u.lauf().fertig
    p1, p2 = lade_manifest(u.ordner).personen
    assert (p1.hobbys, p1.umfeld) == (["Lego"], "familie")
    assert (p2.hobbys, p2.umfeld) == (["Kochen"], "arbeit")


# --- T4.3 Fehlerregeln -------------------------------------------------------------


# Teil, der nur im Prompt der Fassung 0 vorkommt (Fassung 1 formuliert die Pose anders)
def _nur_fassung0(eid):
    return f"expression and body language: {POSE[eid]}"


def _alle_fassungen(eid):
    from feelings_flashcards.prompts import _kurze_pose

    return _kurze_pose(POSE[eid])


def test_blockade_laesst_uebrige_karten_laufen_und_versucht_zwei_fassungen(tmp_path):
    u = Umgebung(tmp_path)
    blockiert = BildMock([(_alle_fassungen("muede"), ImageBlockedError("IMAGE_PROHIBITED"))])
    erg = u.lauf(bild=blockiert)
    # Referenz + alle 32 Karten, danach muede mit Fassung 1 und mit Fassung 2
    assert blockiert.anzahl() == 1 + 32 + 2
    muede = [p for p in blockiert.aufrufe if _alle_fassungen("muede") in p]
    assert len(set(muede)) == 3  # nie derselbe Prompt
    assert blockiert.aufrufe[-2:] == muede[1:]  # Fassungen erst nach dem ersten Durchgang
    assert list(erg.fehlend) == ["muede"] and not erg.gestoppt
    assert "IMAGE_PROHIBITED" in erg.fehlend["muede"]
    assert erg.pdf is None and not (u.ordner / "gefuehlskarten.pdf").exists()
    m = lade_manifest(u.ordner)
    assert m.karten["muede"].prompt_fassung == 2
    assert not andere_prompt_fassung_moeglich(m, "muede")
    with pytest.raises(LaufFehler, match="ausgeschöpft"):
        naechste_prompt_fassung(u.ordner, "muede")


def test_blockiertes_bild_klappt_mit_fassung_1(tmp_path):
    u = Umgebung(tmp_path)
    blockiert = BildMock([(_nur_fassung0("muede"), ImageBlockedError("SAFETY"))])
    erg = u.lauf(bild=blockiert)
    assert blockiert.anzahl() == 1 + 32 + 1
    assert erg.fertig and erg.pdf
    assert lade_manifest(u.ordner).karten["muede"].prompt_fassung == 1
    assert u.lauf().fertig and u.bild.aufrufe == []  # Fassung bleibt, Bild aus dem Cache


def test_mehrere_blockaden_werden_gemeinsam_nachgeholt(tmp_path):
    u = Umgebung(tmp_path)
    blockiert = BildMock([
        (_nur_fassung0("muede"), ImageBlockedError("SAFETY")),
        (_alle_fassungen("traurig"), ImageBlockedError("SAFETY")),
    ])  # fmt: skip
    erg = u.lauf(bild=blockiert)
    # 1 + 32, Runde 2: muede (ok) und traurig, Runde 3: nur traurig
    assert blockiert.anzahl() == 1 + 32 + 2 + 1
    assert list(erg.fehlend) == ["traurig"]


def test_fehler_stoppt_ohne_weitere_anfragen(tmp_path):
    u = Umgebung(tmp_path)
    kaputt = BildMock([(POSE["muede"], ImageGenerationError("Serverfehler", code=500))])
    erg = u.lauf(bild=kaputt)
    # Referenz, froehlich, schuechtern, muede → danach keine Anfrage mehr
    assert kaputt.anzahl() == 4
    assert erg.pdf is None and not erg.fertig and "fehler" in erg.gestoppt
    assert "Serverfehler" in erg.fehlend["muede"]
    assert erg.fehlend["traurig"] == "nicht versucht (Lauf gestoppt)"


def test_weiter_bei_fehler_laesst_uebrige_karten_laufen(tmp_path):
    u = Umgebung(tmp_path)
    kaputt = BildMock([(POSE["muede"], ImageGenerationError("Serverfehler", code=500))])
    erg = u.lauf(bild=kaputt, weiter_bei_fehler=True)
    assert kaputt.anzahl() == 1 + 32
    assert list(erg.fehlend) == ["muede"] and erg.pdf is None
    assert not (u.ordner / "gefuehlskarten.pdf").exists()


def test_frueher_fehlgeschlagenes_bild_wird_nicht_von_selbst_wiederholt(tmp_path):
    u = Umgebung(tmp_path)
    u.lauf(bild=BildMock([(POSE["muede"], ImageGenerationError("Serverfehler", code=500))]),
           weiter_bei_fehler=True)  # fmt: skip
    erg = u.lauf()
    assert u.bild.aufrufe == []
    assert "--regenerate muede" in erg.fehlend["muede"]
    erg = u.lauf(regenerieren=["muede"])
    assert u.bild.anzahl() == 1 and erg.fertig


def test_angehaltener_lauf_holt_blockierte_bilder_von_hand_nach(tmp_path):
    # Blockade bei muede, danach ein Fehler bei traurig: der Lauf stoppt vor den Fassungen
    u = Umgebung(tmp_path)
    u.lauf(bild=BildMock([
        (_nur_fassung0("muede"), ImageBlockedError("SAFETY")),
        (POSE["traurig"], ImageGenerationError("Serverfehler", code=500)),
    ]))  # fmt: skip
    blockierter_prompt = next(p for p in u.bild.aufrufe if POSE["muede"] in p)
    m = lade_manifest(u.ordner)
    assert m.karten["muede"].prompt_fassung == 0
    assert andere_prompt_fassung_moeglich(m, "muede")
    assert not andere_prompt_fassung_moeglich(m, "froehlich")
    assert naechste_prompt_fassung(u.ordner, "muede") == 1
    u.lauf(nur_karten=("muede",))
    assert len(u.bild.aufrufe) == 1 and u.bild.aufrufe[0] != blockierter_prompt
    assert "original" in u.bild.aufrufe[0]
    assert lade_manifest(u.ordner).karten["muede"].prompt_fassung == 1


def test_andere_prompt_fassung_nur_fuer_blockierte_bilder(tmp_path):
    u = Umgebung(tmp_path)
    assert u.lauf().fertig
    with pytest.raises(LaufFehler, match="nur für blockierte"):
        naechste_prompt_fassung(u.ordner, "muede")


def test_neue_layout_version_zeichnet_karten_neu_ohne_anfragen(tmp_path, monkeypatch):
    import feelings_flashcards.pipeline as pipeline_modul

    u = Umgebung(tmp_path)
    assert u.lauf().fertig
    vorne = u.ordner / "karten" / "01_froehlich_vorne.png"
    vorher = vorne.stat().st_mtime_ns
    assert u.lauf().fertig and vorne.stat().st_mtime_ns == vorher  # gleiche Version: Cache
    monkeypatch.setattr(pipeline_modul, "LAYOUT_VERSION", pipeline_modul.LAYOUT_VERSION + 1)
    assert u.lauf().fertig
    assert vorne.stat().st_mtime_ns != vorher
    assert u.bild.aufrufe == [] and u.text.aufrufe == []


def test_manifest_speichern_wartet_bei_zugriff_verweigert(tmp_path, monkeypatch):
    import pathlib

    import feelings_flashcards.pipeline as pipeline_modul

    u = Umgebung(tmp_path)
    assert u.lauf().fertig
    m = lade_manifest(u.ordner)
    m.pdf = "geaendert.pdf"
    echtes_replace = pathlib.Path.replace
    versuche = []

    def gesperrt(self, ziel):
        versuche.append(1)
        if len(versuche) < 3:  # wie unter Windows, wenn die Oberfläche die Datei gerade liest
            raise PermissionError(5, "Zugriff verweigert")
        return echtes_replace(self, ziel)

    monkeypatch.setattr(pathlib.Path, "replace", gesperrt)
    monkeypatch.setattr(pipeline_modul.time, "sleep", lambda s: None)
    pipeline_modul.speichere_manifest(u.ordner, m)
    assert len(versuche) == 3
    assert lade_manifest(u.ordner).pdf == "geaendert.pdf"
    assert not list(u.ordner.glob("*.tmp"))


def test_manifest_speichern_gibt_nach_vielen_versuchen_auf(tmp_path, monkeypatch):
    import pathlib

    import feelings_flashcards.pipeline as pipeline_modul

    u = Umgebung(tmp_path)
    assert u.lauf().fertig

    def immer_gesperrt(self, ziel):
        raise PermissionError(5, "Zugriff verweigert")

    monkeypatch.setattr(pathlib.Path, "replace", immer_gesperrt)
    monkeypatch.setattr(pipeline_modul.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        pipeline_modul.speichere_manifest(u.ordner, lade_manifest(u.ordner))
    assert not list(u.ordner.glob("*.tmp"))


def test_unvollstaendiges_pdf_wird_entfernt(tmp_path):
    u = Umgebung(tmp_path)
    assert u.lauf().fertig
    erg = u.lauf(bild=BildMock([(_alle_fassungen("muede"), ImageBlockedError("SAFETY"))]),
                 regenerieren=["muede"])  # fmt: skip
    assert erg.pdf is None and not (u.ordner / "gefuehlskarten.pdf").exists()
    assert lade_manifest(u.ordner).pdf is None


def test_quota_weiter_mit_naechstem_bild(tmp_path):
    u = Umgebung(tmp_path)
    quota = BildMock([(POSE["muede"], ImageGenerationError("429", code=429))])
    erg = u.lauf(bild=quota)
    assert quota.anzahl() == 1 + 32 and list(erg.fehlend) == ["muede"]
    erg = u.lauf()  # Quota-Fehler dürfen im nächsten Lauf erneut angefragt werden
    assert u.bild.anzahl() == 1 and erg.fertig


def test_drei_quota_fehler_in_folge_stoppen(tmp_path):
    u = Umgebung(tmp_path)
    fehler = ImageGenerationError("429", code=429)
    quota = BildMock([(POSE[e], fehler) for e in ("schuechtern", "muede", "enttaeuscht")])
    erg = u.lauf(bild=quota)
    # Referenz, froehlich, dann drei Quota-Fehler → Stopp
    assert quota.anzahl() == 5 and "Quota" in erg.gestoppt


def test_fotofehler_vor_jeder_anfrage(tmp_path):
    u = Umgebung(tmp_path, alter=(5, 30))
    u.run.personen[0].foto.write_bytes(b"kein Bild")  # nur unlesbare Dateien sind Fehler
    with pytest.raises(FotoFehler, match="Person 1"):
        u.lauf()
    assert u.bild.aufrufe == []


def test_feste_pause_zwischen_bildanfragen(tmp_path):
    pausen = []
    u = Umgebung(tmp_path)
    u.lauf(sleep=pausen.append, pause_s=60, parallel=3)
    assert len(pausen) == 32  # vor jedem Bild außer dem ersten
    assert all(55 < p <= 60 for p in pausen)


def test_parallel_ergibt_dasselbe_ergebnis(tmp_path):
    u = Umgebung(tmp_path, alter=(5, 30, 50))
    erg = u.lauf(parallel=4)
    assert erg.fertig and u.bild.anzahl() == 3 + 32


# --- T4.4 Freigabe ----------------------------------------------------------------


def test_freigabe_neu_und_freigeben(tmp_path):
    antworten = iter(["neu", "freigeben"])
    gefragt = []

    def freigabe(nr, pfad):
        gefragt.append((nr, pfad.exists()))
        return next(antworten)

    u = Umgebung(tmp_path)
    erg = u.lauf(freigabe=freigabe)
    assert gefragt == [(1, True), (1, True)]
    assert u.bild.anzahl("reference photo") == 2 and erg.fertig
    m = lade_manifest(u.ordner)
    assert m.personen[0].referenz_freigegeben == m.personen[0].referenz_schluessel

    # Spätere Läufe fragen nicht erneut und nutzen die freigegebene Referenz
    erg = u.lauf(freigabe=lambda nr, p: pytest.fail("darf nicht fragen"))
    assert u.bild.aufrufe == [] and erg.fertig


def test_abbrechen_bei_freigabe_erzeugt_keine_karten(tmp_path):
    u = Umgebung(tmp_path, alter=(5, 30))
    with pytest.raises(LaufAbgebrochen, match="Person 1"):
        u.lauf(freigabe=lambda nr, p: "abbrechen")
    assert u.bild.anzahl() == 1 and u.text.aufrufe == []


# --- T4.6 Datenschutz ---------------------------------------------------------------


def test_fotos_loeschen_behaelt_referenzen(tmp_path):
    u = Umgebung(tmp_path)
    u.lauf()
    assert loesche_fotos(u.ordner)
    assert not (u.ordner / "fotos").exists() and any((u.ordner / "referenzen").iterdir())
    assert u.run.personen[0].foto.exists()  # das eigene Original bleibt unberührt


def test_purge_loescht_nur_laufordner(tmp_path):
    u = Umgebung(tmp_path)
    u.lauf()
    purge(u.ordner)
    assert not u.ordner.exists()
    fremd = tmp_path / "fremd"
    fremd.mkdir()
    with pytest.raises(LaufFehler):
        purge(fremd)


@pytest.mark.parametrize("lauf_id", ["../x", "a/b", "", "..", "x y"])
def test_lauf_id_ohne_pfadbestandteile(tmp_path, lauf_id):
    with pytest.raises(LaufFehler):
        lauf_ordner(tmp_path, lauf_id)


# --- Erweiterungen für die Web-Oberfläche (M5) ----------------------------------------


def test_nur_bild_oder_nur_text_neu(tmp_path):
    u = Umgebung(tmp_path)
    u.lauf()
    u.lauf(bilder_neu=["muede"])
    assert u.bild.anzahl() == 1 and u.text.aufrufe == []
    u.lauf(texte_neu=["muede"])
    assert u.bild.aufrufe == [] and len(u.text.aufrufe) == 1


def test_handbearbeiteter_text_steht_auf_der_karte(tmp_path):
    from feelings_flashcards.pipeline import lies_text, setze_text
    from feelings_flashcards.render import Texte

    u = Umgebung(tmp_path)
    u.lauf()
    hinten = u.ordner / "karten" / "03_muede_hinten.png"
    vorher = hinten.read_bytes()
    setze_text(u.ordner, "muede", Texte("Ich gähne.", "Abends."))
    erg = u.lauf()
    assert u.bild.aufrufe == [] and u.text.aufrufe == [] and erg.fertig
    assert hinten.read_bytes() != vorher
    karte = lade_manifest(u.ordner).karten["muede"]
    assert lies_text(u.ordner, karte).beschreibung == "Ich gähne."
    u.lauf(texte_neu=["muede"])  # neu erzeugen ersetzt den Handtext
    assert lade_manifest(u.ordner).karten["muede"].text_manuell is None


def test_freigabe_offen_und_spaeter_freigeben(tmp_path):
    from feelings_flashcards.pipeline import referenz_freigeben, referenz_neu_anfordern

    u = Umgebung(tmp_path, alter=(5, 30))
    u.lauf(freigabe=lambda nr, p: "offen", nur_referenzen=True)
    assert u.bild.anzahl() == 2 and u.text.aufrufe == []
    erg = u.lauf(freigabe=lambda nr, p: "offen")
    assert u.bild.aufrufe == [] and not erg.fertig
    assert "nicht freigegeben" in erg.fehlend["froehlich"]

    referenz_neu_anfordern(u.ordner, 2)
    u.lauf(freigabe=lambda nr, p: "offen", nur_referenzen=True)
    assert u.bild.anzahl() == 1  # nur die neue Referenz von Person 2
    referenz_freigeben(u.ordner, 1)
    referenz_freigeben(u.ordner, 2)
    erg = u.lauf(freigabe=lambda nr, p: "offen")
    assert erg.fertig and u.bild.anzahl() == 32


def test_stoppen_sendet_keine_weiteren_anfragen(tmp_path):
    u = Umgebung(tmp_path)
    pipeline = None

    class StoppNachDrei(BildMock):
        def generate(self, *a, **k):
            if len(self.aufrufe) == 3:
                pipeline.stoppen()
            return super().generate(*a, **k)

    bild = StoppNachDrei()
    pipeline = Pipeline(u.run, u.ordner, bild, TextGenerator(TextMock(), settings=SCHNELL),
                        u.stil, GEFUEHLE, SCHNELL, erkenner=ein_gesicht, pause_s=0)  # fmt: skip
    erg = pipeline.ausfuehren()
    assert len(bild.aufrufe) == 4 and erg.gestoppt == "vom Nutzer gestoppt" and not erg.fertig


def test_nach_fotoloeschen_lassen_sich_karten_neu_erzeugen(tmp_path):
    u = Umgebung(tmp_path)
    u.lauf()
    loesche_fotos(u.ordner)
    u.run.personen[0].foto.unlink()
    erg = u.lauf(bilder_neu=["muede"])
    assert erg.fertig and u.bild.anzahl() == 1


def test_unveraendertes_foto_wird_nicht_erneut_geprueft(tmp_path):
    u = Umgebung(tmp_path)
    u.lauf()
    erg = u.lauf(erkenner=lambda b: pytest.fail("darf nicht erneut prüfen"))
    assert erg.fertig
    Image.new("RGB", (1200, 1600), (1, 2, 3)).save(u.run.personen[0].foto, "JPEG")
    geprueft = []
    u.lauf(erkenner=lambda b: geprueft.append(b.size) or [])  # neues Foto wird geprüft
    assert geprueft == [(1200, 1600)]
