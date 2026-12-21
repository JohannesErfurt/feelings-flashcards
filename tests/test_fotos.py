import io
from pathlib import Path

import pytest
from PIL import Image

from feelings_flashcards.fotos import (
    MAX_KANTE,
    FotoFehler,
    haar_erkenner,
    pruefe_und_zuschneiden,
    zuschnitt_rahmen,
)

SPIKE = Path(__file__).resolve().parents[1] / "spike_fotos"


def _speichere(pfad: Path, groesse=(1200, 1600), fmt="JPEG", exif=None) -> Path:
    bild = Image.new("RGB", groesse, (200, 180, 160))
    kw = {"exif": exif} if exif is not None else {}
    bild.save(pfad, fmt, **kw)
    return pfad


def _gesichter(*treffer):
    """Gemockter Erkenner; merkt sich die Größe des übergebenen (gedrehten) Bildes."""

    def erkenner(bild):
        erkenner.groesse = bild.size
        return list(treffer)

    return erkenner


EIN_GESICHT = (500, 400, 200, 200)


def test_ein_gesicht_ergibt_zuschnitt(tmp_path):
    foto = _speichere(tmp_path / "a.jpg")
    jpeg = pruefe_und_zuschneiden(foto, 1, _gesichter(EIN_GESICHT))
    bild = Image.open(io.BytesIO(jpeg))
    assert bild.format == "JPEG"
    # 3,4 × Gesichtsbreite; 0,7 h darüber, das Gesicht, 2 h darunter = 3,7 h
    assert bild.size == (680, 740)


def test_ohne_gesicht_wird_das_ganze_foto_verwendet(tmp_path):
    foto = _speichere(tmp_path / "a.jpg")
    jpeg = pruefe_und_zuschneiden(foto, 2, _gesichter())
    assert Image.open(io.BytesIO(jpeg)).size == (1200, 1600)


def test_bei_mehreren_gesichtern_zaehlt_das_groesste(tmp_path):
    foto = _speichere(tmp_path / "a.jpg")
    jpeg = pruefe_und_zuschneiden(foto, 3, _gesichter((900, 400, 100, 100), EIN_GESICHT))
    assert Image.open(io.BytesIO(jpeg)).size == (680, 740)


def test_kleines_foto_wird_angenommen(tmp_path):
    foto = _speichere(tmp_path / "a.jpg", groesse=(300, 400))
    assert pruefe_und_zuschneiden(foto, 1, _gesichter())


def test_fehler_der_erkennung_fuehrt_zum_ganzen_foto(tmp_path):
    def kaputt(bild):
        raise RuntimeError("Erkennung nicht verfügbar")

    foto = _speichere(tmp_path / "a.jpg")
    assert Image.open(io.BytesIO(pruefe_und_zuschneiden(foto, 1, kaputt))).size == (1200, 1600)


def test_gedrehtes_foto_wird_nach_exif_aufgerichtet(tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6  # um 90° gedreht aufgenommen
    foto = _speichere(tmp_path / "a.jpg", groesse=(1600, 1200), exif=exif.tobytes())
    erkenner = _gesichter(EIN_GESICHT)
    pruefe_und_zuschneiden(foto, 1, erkenner)
    assert erkenner.groesse == (1200, 1600)  # Hochformat nach dem Aufrichten


def test_png_wird_akzeptiert_und_gif_abgelehnt(tmp_path):
    png = _speichere(tmp_path / "a.png", fmt="PNG")
    assert pruefe_und_zuschneiden(png, 1, _gesichter(EIN_GESICHT))
    gif = _speichere(tmp_path / "a.gif", fmt="GIF")
    with pytest.raises(FotoFehler, match="nicht unterstützt"):
        pruefe_und_zuschneiden(gif, 1, _gesichter(EIN_GESICHT))


def test_mpo_jpg_wird_akzeptiert(tmp_path):
    # JPG mit eingebettetem Zusatzbild, wie es viele Smartphones speichern; Pillow meldet "MPO".
    foto = tmp_path / "handy.jpg"
    hauptbild = Image.new("RGB", (1200, 1600), (200, 180, 160))
    zusatz = Image.new("RGB", (300, 400), (0, 0, 255))
    hauptbild.save(foto, "MPO", save_all=True, append_images=[zusatz])
    with Image.open(foto) as pruefung:
        assert pruefung.format == "MPO"
    erkenner = _gesichter()
    ergebnis = pruefe_und_zuschneiden(foto, 1, erkenner)
    assert ergebnis
    assert erkenner.groesse == (1200, 1600)  # das Hauptbild, nicht das Zusatzbild


def test_heic_wird_akzeptiert(tmp_path):
    pillow_heif = pytest.importorskip("pillow_heif")
    foto = tmp_path / "a.heic"
    pillow_heif.from_pillow(Image.new("RGB", (1200, 1600), "gray")).save(foto)
    assert pruefe_und_zuschneiden(foto, 1, _gesichter(EIN_GESICHT))


def test_fehlendes_foto(tmp_path):
    with pytest.raises(FotoFehler, match="nicht gefunden"):
        pruefe_und_zuschneiden(tmp_path / "fehlt.jpg", 4, _gesichter(EIN_GESICHT))


def test_zuschnitt_hoechstens_2048_px(tmp_path):
    foto = _speichere(tmp_path / "a.jpg", groesse=(4000, 6000))
    jpeg = pruefe_und_zuschneiden(foto, 1, _gesichter((1000, 1200, 1500, 1500)))
    assert max(Image.open(io.BytesIO(jpeg)).size) <= MAX_KANTE


def test_zuschnitt_bleibt_im_bild():
    assert zuschnitt_rahmen((0, 0, 400, 400), (600, 800)) == (0, 0, 600, 800)


def test_haar_erkenner_findet_kein_gesicht_auf_einfarbiger_flaeche():
    assert haar_erkenner(Image.new("RGB", (800, 1000), "white")) == []


@pytest.mark.skipif(not SPIKE.exists(), reason="spike_fotos/ nur lokal vorhanden")
def test_echte_fotos_werden_angenommen():
    fotos = [p for p in SPIKE.iterdir() if p.suffix.lower() in (".jpg", ".png")]
    for foto in fotos:
        assert pruefe_und_zuschneiden(foto, 1), foto.name
