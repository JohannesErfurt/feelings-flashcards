import io
from pathlib import Path

import pytest
from PIL import Image

from feelings_flashcards.config import lade_alle_styles, lade_emotion_set, lade_style
from feelings_flashcards.models import Person
from feelings_flashcards.prompts import (
    MAX_PROMPT_FASSUNG,
    build_emotion_prompt,
    build_reference_prompt,
    person_beschreibung,
)
from feelings_flashcards.providers.image_base import (
    ImageBlockedError,
    ImageGenerationError,
    ImageProvider,
)
from feelings_flashcards.spike import (
    SPIKE_GEFUEHLE,
    SpikeAbbruch,
    SpikeErgebnis,
    SpikeFoto,
    run_spike,
)

SNAP = Path(__file__).parent / "snapshots"
KITA = Person(foto=Path("x.jpg"), alter=5, geschlecht="weiblich")


def test_snapshot_referenz():
    erwartet = (SNAP / "referenz_aquarell_kita_weiblich.txt").read_text(encoding="utf-8")
    assert build_reference_prompt(lade_style("aquarell"), KITA) + "\n" == erwartet


def test_snapshot_gefuehl():
    erwartet = (SNAP / "emotion_aquarell_kita_weiblich_wuetend.txt").read_text(encoding="utf-8")
    e = lade_emotion_set().nach_id("wuetend")
    assert build_emotion_prompt(lade_style("aquarell"), KITA, e) + "\n" == erwartet


def test_emotion_prompt_verlangt_konsistenz_und_kein_text():
    for stil in lade_alle_styles().values():
        for e in lade_emotion_set().gefuehle:
            p = build_emotion_prompt(stil, KITA, e)
            assert "exact same character" in p and "same clothes" in p and "same illustration" in p
            assert "No text" in p
            assert e.pose in p
            assert e.adjektiv not in p  # kein deutsches Wort, das ins Bild geschrieben wird


def test_referenz_prompt_ganzkoerper_neutral_hintergrund():
    p = build_reference_prompt(lade_style("comic"), KITA)
    assert "Full body" in p and "neutral" in p and "Plain, solid" in p and "5-year-old girl" in p


def test_person_beschreibung():
    def b(alter, g):
        return person_beschreibung(Person(foto=Path("x"), alter=alter, geschlecht=g))

    assert b(8, "maennlich") == "8-year-old boy"
    assert b(38, "weiblich") == "38-year-old woman"
    assert b(13, "divers") == "13-year-old child"
    assert b(30, "divers") == "30-year-old person"


class FakeProvider(ImageProvider):
    modell = "fake/modell"

    def __init__(self, blockiere_wuetend=False):
        self.blockiere = blockiere_wuetend
        self.n = 0

    def generate(self, prompt, reference_images, aspect_ratio, seed=None):
        self.n += 1
        if self.blockiere and "clenched teeth" in prompt:
            raise ImageBlockedError("SAFETY")
        buf = io.BytesIO()
        Image.new("RGB", (30, 40), "red").save(buf, "PNG")
        return buf.getvalue()


def _fotos(tmp_path):
    fotos = []
    for i in range(2):
        pfad = tmp_path / f"f{i}.png"
        Image.new("RGB", (20, 20)).save(pfad)
        fotos.append(SpikeFoto(datei=pfad, alter=5 + i, geschlecht="weiblich"))
    return fotos


def test_spike_laeuft_durch(tmp_path):
    set_ = lade_emotion_set()
    gefuehle = [set_.nach_id(i) for i in SPIKE_GEFUEHLE]
    stile = [lade_style("aquarell"), lade_style("vektor")]
    erg = run_spike(
        FakeProvider(), _fotos(tmp_path), stile, gefuehle, tmp_path / "out",
        zwei_personen_stil=stile[0], ergebnis=SpikeErgebnis(sleep=lambda s: None),
    )  # fmt: skip
    assert len(erg.zeilen) == 16 + 4  # 2 Fotos × 2 Stile × 4 + Zwei-Personen-Lauf
    assert all(z.ergebnis == "ok" for z in erg.zeilen)
    erg.schreibe_csv(tmp_path / "out" / "ergebnisse.csv")
    assert "dauer_s" in (tmp_path / "out" / "ergebnisse.csv").read_text(encoding="utf-8-sig")
    assert (tmp_path / "out" / "fake_modell" / "f0" / "aquarell" / "uebersicht.png").exists()
    assert (tmp_path / "out" / "fake_modell" / "zweipersonen_uebersicht.png").exists()


def test_spike_bricht_beim_ersten_fehler_ab_und_wiederholt_nicht(tmp_path):
    set_ = lade_emotion_set()
    gefuehle = [set_.nach_id(i) for i in SPIKE_GEFUEHLE]
    provider = FakeProvider(blockiere_wuetend=True)
    erg = SpikeErgebnis(sleep=lambda s: None)
    with pytest.raises(SpikeAbbruch) as info:
        run_spike(provider, _fotos(tmp_path), [lade_style("aquarell")], gefuehle,
                  tmp_path / "out", ergebnis=erg)  # fmt: skip
    assert info.value.zeile.bild == "wuetend" and info.value.zeile.begruendung == "SAFETY"
    assert provider.n == 4  # Referenz, fröhlich, traurig, wütend; danach nichts mehr
    assert erg.zeilen[-1].ergebnis == "blockiert"


class SkriptProvider(ImageProvider):
    """Liefert der Reihe nach Bilder oder wirft die angegebenen Fehler."""

    modell = "skript"

    def __init__(self, *ablauf):
        self.ablauf = list(ablauf)
        self.n = 0

    def generate(self, prompt, reference_images, aspect_ratio, seed=None):
        self.n += 1
        a = self.ablauf.pop(0) if self.ablauf else "ok"
        if isinstance(a, Exception):
            raise a
        buf = io.BytesIO()
        Image.new("RGB", (30, 40), "blue").save(buf, "PNG")
        return buf.getvalue()


def _lauf(tmp_path, provider, erg=None):
    set_ = lade_emotion_set()
    gefuehle = [set_.nach_id(i) for i in SPIKE_GEFUEHLE]
    erg = erg or SpikeErgebnis(pause_s=20.0, sleep=lambda s: pausen.append(s))
    return run_spike(provider, _fotos(tmp_path)[:1], [lade_style("aquarell")], gefuehle,
                     tmp_path / "out", ergebnis=erg)  # fmt: skip


pausen: list[float] = []


def test_feste_pause_zwischen_den_bildern(tmp_path):
    pausen.clear()
    p = SkriptProvider()
    erg = _lauf(tmp_path, p)
    assert p.n == 4 and all(z.ergebnis == "ok" for z in erg.zeilen)
    assert len(pausen) == 3 and all(abs(x - 20.0) < 0.5 for x in pausen)  # vor Bild 2, 3, 4


def test_quota_fehler_geht_weiter_ohne_dasselbe_bild_zu_wiederholen(tmp_path):
    pausen.clear()
    p = SkriptProvider("ok", ImageGenerationError("429", 429))
    erg = _lauf(tmp_path, p)
    assert p.n == 4  # kein zusätzlicher Aufruf für das fehlgeschlagene Bild
    assert [z.ergebnis for z in erg.zeilen] == ["ok", "quota", "ok", "ok"]


def test_drei_quota_fehler_in_folge_stoppen(tmp_path):
    pausen.clear()
    p = SkriptProvider("ok", *[ImageGenerationError("429", 429)] * 3)
    with pytest.raises(SpikeAbbruch):
        _lauf(tmp_path, p)
    assert p.n == 4


def test_anderer_fehler_stoppt_sofort(tmp_path):
    pausen.clear()
    p = SkriptProvider("ok", ImageGenerationError("500 Serverfehler", 500))
    with pytest.raises(SpikeAbbruch) as info:
        _lauf(tmp_path, p)
    assert p.n == 2 and info.value.zeile.ergebnis == "fehler"


def test_vorhandene_bilder_werden_nicht_neu_erzeugt(tmp_path):
    pausen.clear()
    erg1 = _lauf(tmp_path, SkriptProvider())
    p2 = SkriptProvider()
    erg2 = _lauf(tmp_path, p2, SpikeErgebnis(sleep=lambda s: pausen.append(s)))
    assert p2.n == 0 and all(z.ergebnis == "vorhanden" for z in erg2.zeilen)
    assert len(erg1.zeilen) == len(erg2.zeilen)


def test_prompt_fassungen_unterscheiden_sich_und_behalten_stil():
    stil = lade_style("3d")
    person = Person(foto=Path("x.jpg"), alter=4, geschlecht="maennlich")
    e = lade_emotion_set().nach_id("schuechtern")
    fassungen = [build_emotion_prompt(stil, person, e, f) for f in range(MAX_PROMPT_FASSUNG + 1)]
    assert len(set(fassungen)) == len(fassungen)
    assert fassungen[0] == build_emotion_prompt(stil, person, e)
    for prompt in fassungen:
        assert stil.prompt in prompt and stil.hintergrund in prompt
        assert "4-year-old boy" in prompt
    assert "original" in fassungen[1] and "original" in fassungen[2]
    assert e.pose not in fassungen[2]  # Fassung 2 beschreibt die Pose knapper
    with pytest.raises(ValueError):
        build_emotion_prompt(stil, person, e, MAX_PROMPT_FASSUNG + 1)
