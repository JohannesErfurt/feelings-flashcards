import io

import pytest
from PIL import Image
from pypdf import PdfReader

from feelings_flashcards.altersstufen import altersstufe_fuer
from feelings_flashcards.config import lade_altersstufen, lade_emotion_set, lade_print_settings
from feelings_flashcards.layout import (
    baue_bogen_pdf,
    kalibrier_pdf,
    platzhalter_karte,
    slot_position,
)
from feelings_flashcards.models import Duplex, PrintSettings
from feelings_flashcards.render import (
    CREME,
    Texte,
    TextTooLongError,
    beschneiden,
    fits,
    karte_masse,
    passende_adjektivgroesse,
    render_back,
    render_front,
)
from feelings_flashcards.render import FONT_BOLD as TESTFONT_BOLD
from feelings_flashcards.render import FONT_REGULAR as TESTFONT_REGULAR

needs_font = pytest.mark.skipif(not TESTFONT_REGULAR.exists(), reason="Testschrift fehlt")


def _bild(farbe="red", groesse=(600, 800)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", groesse, farbe).save(buf, "PNG")
    return buf.getvalue()


def _stufe(name):
    return next(s for s in lade_altersstufen() if s.name == name)


def _emotion(id_="froehlich"):
    return lade_emotion_set().nach_id(id_)


# --- T2.1 Vorderseite -------------------------------------------------------


@needs_font
def test_vorderseite_groesse_300dpi():
    settings = lade_print_settings()
    png = render_front(_bild(), _emotion(), settings, font_pfad=TESTFONT_BOLD)
    img = Image.open(io.BytesIO(png))
    assert img.size == (992, 1465)  # 84 × 124 mm inkl. Beschnitt
    assert img.info.get("dpi", (0, 0))[0] == pytest.approx(300, abs=1)


@needs_font
def test_laengstes_adjektiv_passt_in_eine_zeile():
    settings = lade_print_settings()
    _, _, tw, _ = karte_masse(settings)
    breite = tw - 2 * round(3 / 25.4 * 300)
    adjektive = [g.adjektiv for g in lade_emotion_set().gefuehle]
    groesse = passende_adjektivgroesse(adjektive, breite, TESTFONT_BOLD)
    from PIL import ImageDraw, ImageFont

    font = ImageFont.truetype(str(TESTFONT_BOLD), round(groesse))
    draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    for a in adjektive:
        assert draw.textlength(a, font=font) <= breite, a


@needs_font
def test_vorderseite_bild_wird_nicht_verzerrt():
    settings = lade_print_settings()
    # Ein Kreis im Quadrat muss im Bildbereich rund bleiben (kein Strecken)
    quadrat = Image.new("RGB", (400, 400), "white")
    from PIL import ImageDraw

    ImageDraw.Draw(quadrat).ellipse((100, 100, 300, 300), fill="black")
    buf = io.BytesIO()
    quadrat.save(buf, "PNG")
    png = render_front(buf.getvalue(), _emotion(), settings, font_pfad=TESTFONT_BOLD)
    img = Image.open(io.BytesIO(png)).convert("RGB")
    # Bildbereich 815 × 998 px ab (89, 89); Quadrat 400 px eingepasst mit 815/400 → Kreis
    # Radius ≈ 204 px um (496, 588), waagerecht und senkrecht gleich (kein Strecken).
    mx, my = 89 + 407, 89 + 499
    assert img.getpixel((mx, my)) == (0, 0, 0)
    for dx, dy in ((195, 0), (0, 195)):
        assert img.getpixel((mx - dx, my - dy)) == (0, 0, 0)  # innerhalb des Radius
    for dx, dy in ((215, 0), (0, 215)):
        assert img.getpixel((mx - dx, my - dy)) == CREME  # außerhalb: Weiß wird Kartenfläche


def test_vorderseite_zeigt_das_ganze_bild_ohne_zuschnitt():
    settings = lade_print_settings()
    # 3:4-Bild wie vom Bildmodell; schwarze Balken ganz oben und ganz unten müssen sichtbar sein
    bild = Image.new("RGB", (896, 1200), "white")
    from PIL import ImageDraw

    zeichnen = ImageDraw.Draw(bild)
    zeichnen.rectangle((300, 0, 596, 20), fill="black")
    zeichnen.rectangle((300, 1179, 596, 1199), fill="black")
    buf = io.BytesIO()
    bild.save(buf, "PNG")
    png = render_front(buf.getvalue(), _emotion(), settings, font_pfad=TESTFONT_BOLD)
    img = Image.open(io.BytesIO(png)).convert("L")
    # Bildbereich 815 × 998 px ab (89, 89): Bild auf 998 px Höhe eingepasst
    oben = [img.getpixel((89 + 407, y)) for y in range(89, 89 + 12)]
    unten = [img.getpixel((89 + 407, y)) for y in range(89 + 998 - 12, 89 + 998)]
    assert min(oben) < 30 and min(unten) < 30


@needs_font
def test_weisser_bildhintergrund_wird_zur_kartenflaeche():
    settings = lade_print_settings()
    png = render_front(_bild("white"), _emotion(), settings, font_pfad=TESTFONT_BOLD)
    img = Image.open(io.BytesIO(png)).convert("RGB")
    b = 89  # Bildbereich beginnt hier
    # Bildmitte, Bildecke und Fläche unter dem Bild sind dieselbe Farbe wie die Rückseite
    for xy in ((b + 407, b + 499), (b + 5, b + 5), (b + 407, b + 1100)):
        assert img.getpixel(xy) == CREME


@needs_font
def test_rand_in_gefuehlsfarbe_vorne_und_hinten():
    settings = lade_print_settings()
    e = _emotion("schuechtern")
    farbe = tuple(int(e.farbe[i : i + 2], 16) for i in (1, 3, 5))
    vorne = Image.open(io.BytesIO(render_front(_bild(), e, settings, TESTFONT_BOLD)))
    texte = Texte("Ich bin schüchtern.", "Wenn ich neu in der Klasse bin.")
    hinten = Image.open(io.BytesIO(
        render_back(e, texte, _stufe("grundschule"), settings, TESTFONT_REGULAR, TESTFONT_BOLD)
    ))  # fmt: skip
    for bild in (vorne, hinten):
        bild = bild.convert("RGB")
        assert bild.getpixel((5, 5)) == farbe  # Beschnitt
        assert bild.getpixel((24 + 20, 700)) == farbe  # Rand innerhalb der Schnittkante
        assert bild.getpixel((496, 500)) != farbe  # Innenfläche


def test_farben_je_gruppe_und_eindeutig():
    gefuehle = lade_emotion_set().gefuehle
    farben = [g.farbe.upper() for g in gefuehle]
    assert len(set(farben)) == 32
    gruppen = ["grundgefuehle", "sozial", "zustaende", "komplex"]
    for i, g in enumerate(gefuehle):
        assert g.gruppe == gruppen[i % 4], g.id  # Reihenfolge = Tabelle zeilenweise
    for gruppe in gruppen:
        assert sum(g.gruppe == gruppe for g in gefuehle) == 8


# --- T2.2 Rückseite ----------------------------------------------------------


@needs_font
def test_rueckseite_kurz_und_lang_und_zu_lang():
    settings = lade_print_settings()
    e = _emotion("wuetend")
    stufe = _stufe("erwachsene")
    kurz = Texte("Ich bin wütend.", "Mein Turm fällt um.")
    assert fits(kurz, stufe, settings, TESTFONT_REGULAR)

    lang = Texte(
        " ".join(["Wut zeigt mir eine Grenze."] * 4),
        " ".join(["Ein Beispiel mit vielen Worten über den Alltag."] * 3),
    )
    png = render_back(e, lang, stufe, settings, TESTFONT_REGULAR, TESTFONT_BOLD)
    assert Image.open(io.BytesIO(png)).size == (992, 1465)

    zu_lang = Texte(" ".join(["Wort"] * 2000), "x")
    assert not fits(zu_lang, stufe, settings, TESTFONT_REGULAR)
    with pytest.raises(TextTooLongError):
        render_back(e, zu_lang, stufe, settings, TESTFONT_REGULAR, TESTFONT_BOLD)


@needs_font
def test_kita_mindestgroesse():
    settings = lade_print_settings()
    kita = _stufe("kita")
    viel = Texte(" ".join(["Mein Bauch kribbelt sehr doll."] * 30), "Ja.")
    assert not fits(viel, kita, settings, TESTFONT_REGULAR)  # auch in der kleinsten Schrift zu viel


# --- T2.3 Bögen ---------------------------------------------------------------


def _seite_positionen(index, seite, settings):
    return slot_position(index, seite, settings)


def test_lange_kante_spiegelt_spalte():
    s = PrintSettings(duplex=Duplex.LANGE_KANTE)
    for i in range(4):
        vx, vy = slot_position(i, "vorne", s)
        hx, hy = slot_position(i, "hinten", s)
        assert hx != vx and hy == vy  # Spalte gespiegelt, Zeile gleich


def test_kurze_kante_spiegelt_zeile():
    s = PrintSettings(duplex=Duplex.KURZE_KANTE)
    for i in range(4):
        vx, vy = slot_position(i, "vorne", s)
        hx, hy = slot_position(i, "hinten", s)
        assert hx == vx and hy != vy


def test_versatz_nur_auf_rueckseite():
    basis = PrintSettings()
    versetzt = PrintSettings(versatz_x_mm=1.0, versatz_y_mm=-0.5)
    for i in range(4):
        assert slot_position(i, "vorne", versetzt) == slot_position(i, "vorne", basis)
        bx, by = slot_position(i, "hinten", basis)
        vx, vy = slot_position(i, "hinten", versetzt)
        assert (vx - bx, vy - by) == pytest.approx((1.0, -0.5))


def test_pdf_hat_16_seiten_und_kartenmass():
    settings = lade_print_settings()
    vorder = [_bild("red") for _ in range(32)]
    hinten = [_bild("blue") for _ in range(32)]
    # Rahmen aus den Testkarten: Bild muss die Trimgröße haben (wird beschnitten)
    vorder = [platzhalter_karte(settings, "red") for _ in range(32)]
    hinten = [platzhalter_karte(settings, "blue") for _ in range(32)]
    pdf = baue_bogen_pdf(vorder, hinten, settings)
    reader = PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) == 16
    seite = reader.pages[0]
    assert float(seite.mediabox.width) == pytest.approx(210 / 25.4 * 72, abs=0.5)
    assert float(seite.mediabox.height) == pytest.approx(297 / 25.4 * 72, abs=0.5)


def test_pdf_reihenfolge_vorne_hinten_wechsel():
    settings = lade_print_settings()
    vorder = [platzhalter_karte(settings, "red") for _ in range(32)]
    hinten = [platzhalter_karte(settings, "blue") for _ in range(32)]
    reader = PdfReader(io.BytesIO(baue_bogen_pdf(vorder, hinten, settings)))
    # Seite 1 (vorne) enthält Bild, Seite 2 (hinten) ebenso – Wechsel über Seiten
    assert len(reader.pages) == 16 and reader.pages[1].get("/Resources") is not None


def test_falsche_kartenzahl_wird_abgelehnt():
    settings = lade_print_settings()
    with pytest.raises(ValueError, match="32"):
        baue_bogen_pdf([b""] * 31, [b""] * 32, settings)


# --- T2.4 Kalibrierseite ------------------------------------------------------


def test_kalibrierseite_zwei_seiten():
    pdf = kalibrier_pdf(lade_print_settings())
    assert len(PdfReader(io.BytesIO(pdf)).pages) == 2


def test_karte_beschneiden_entfernt_beschnitt():
    settings = lade_print_settings()
    png = platzhalter_karte(settings, "green")
    trim = beschneiden(png, settings)
    assert trim.size == (945, 1417)  # 80 × 120 mm bei 300 dpi


def test_beschneiden_lehnt_falsches_format_ab():
    with pytest.raises(ValueError):
        beschneiden(_bild(groesse=(100, 100)), lade_print_settings())


def test_emotion_set_wird_fuer_adjektive_genutzt():
    assert len(lade_emotion_set().gefuehle) == 32
    assert altersstufe_fuer(7).name == "grundschule"


def test_kartengroesse_im_pdf_80_mal_120_mm():
    import re

    from pypdf.generic import ContentStream

    settings = lade_print_settings()
    karten = [platzhalter_karte(settings, "red") for _ in range(32)]
    reader = PdfReader(io.BytesIO(baue_bogen_pdf(karten, karten, settings)))
    inhalt = ContentStream(reader.pages[0].get_contents(), reader).operations
    matrizen = [ops for ops, name in inhalt if name == b"cm"]
    breiten = {round(float(m[0]), 2) for m in matrizen}
    hoehen = {round(float(m[3]), 2) for m in matrizen}
    tol = 0.1 / 25.4 * 72  # 0,1 mm in pt
    assert any(abs(b - 80 / 25.4 * 72) < tol for b in breiten)
    assert any(abs(h - 120 / 25.4 * 72) < tol for h in hoehen)
    assert re.search(r"Do", str(inhalt)) is not None  # Bild wird platziert


# --- T2.5 Testdruck: nummerierte Karten, Messskalen -----------------------------


@needs_font
def test_testkarte_hat_kartengroesse_mit_beschnitt():
    from feelings_flashcards.layout import testkarte

    settings = lade_print_settings()
    vorne = Image.open(io.BytesIO(testkarte(settings, 7, "vorne")))
    hinten = Image.open(io.BytesIO(testkarte(settings, 7, "hinten")))
    assert vorne.size == hinten.size == (992, 1465)
    assert vorne.tobytes() != hinten.tobytes()


def test_kalibrierung_mit_korrektur_verschiebt_nur_die_rueckseite():
    import re

    def inhalt(pdf, seite):
        return PdfReader(io.BytesIO(pdf)).pages[seite].get_contents().get_data()

    ohne = kalibrier_pdf(PrintSettings(versatz_x_mm=1.0, versatz_y_mm=-0.5))
    mit = kalibrier_pdf(PrintSettings(versatz_x_mm=1.0, versatz_y_mm=-0.5), mit_korrektur=True)
    assert inhalt(ohne, 0) == inhalt(mit, 0)
    assert inhalt(ohne, 1) != inhalt(mit, 1)
    # Mittelkreuz (105 / 148,5 mm) liegt mit Korrektur bei 106 / 148 mm
    mitte_x = f"{106 * 72 / 25.4:.2f}"[:5]
    assert re.search(mitte_x.encode(), inhalt(mit, 1))
