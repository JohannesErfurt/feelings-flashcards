import io
from pathlib import Path

from PIL import Image

from feelings_flashcards.config import lade_alle_styles, lade_emotion_set, lade_style
from feelings_flashcards.models import Person
from feelings_flashcards.prompts import (
    build_emotion_prompt,
    build_reference_prompt,
    person_beschreibung,
)
from feelings_flashcards.providers.image_base import ImageBlockedError, ImageProvider
from feelings_flashcards.spike import SPIKE_GEFUEHLE, SpikeFoto, run_spike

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


def test_spike_laeuft_durch_und_blockade_bricht_nicht_ab(tmp_path):
    fotos = []
    for i in range(2):
        pfad = tmp_path / f"f{i}.png"
        Image.new("RGB", (20, 20)).save(pfad)
        fotos.append(SpikeFoto(datei=pfad, alter=5 + i, geschlecht="weiblich"))
    set_ = lade_emotion_set()
    gefuehle = [set_.nach_id(i) for i in SPIKE_GEFUEHLE]
    stile = [lade_style("aquarell"), lade_style("vektor")]
    provider = FakeProvider(blockiere_wuetend=True)
    erg = run_spike(provider, fotos, stile, gefuehle, tmp_path / "out", zwei_personen_stil=stile[0])
    # 2 Fotos × 2 Stile × 4 Bilder + Zwei-Personen-Lauf (2 × 2 Bilder)
    assert len(erg.zeilen) == 16 + 4
    blockiert = [z for z in erg.zeilen if z.ergebnis == "blockiert"]
    assert blockiert and all(z.begruendung == "SAFETY" and z.bild == "wuetend" for z in blockiert)
    erg.schreibe_csv(tmp_path / "out" / "ergebnisse.csv")
    csv_text = (tmp_path / "out" / "ergebnisse.csv").read_text(encoding="utf-8-sig")
    assert "blockiert" in csv_text and "dauer_s" in csv_text
    assert (tmp_path / "out" / "fake_modell" / "f0" / "aquarell" / "uebersicht.png").exists()
    assert (tmp_path / "out" / "fake_modell" / "zweipersonen_uebersicht.png").exists()
