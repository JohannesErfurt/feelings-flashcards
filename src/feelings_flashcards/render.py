"""Einzelkarten rendern: Vorder- und Rückseite als PNG (Pillow), 300 dpi inkl. Beschnitt.

Design siehe docs/kartendesign.md: farbiger Rand je Gefühl, cremefarbene Innenfläche,
Rückseite mit Logo, Erklärung und Box „ZUM BEISPIEL“.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

from .models import Altersstufe, Emotion, PrintSettings

ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
FONT_REGULAR = ASSETS_DIR / "AtkinsonHyperlegible-Regular.ttf"  # SIL OFL, siehe OFL.txt
FONT_BOLD = ASSETS_DIR / "AtkinsonHyperlegible-Bold.ttf"
LOGO_PFAD = ASSETS_DIR.parent / "logo.png"

TEXT_RAND_MM = 4  # Abstand Text zum farbigen Rand
ADJEKTIV_RAND_MM = 3
ZEILEN_FAKTOR = 1.3
MIN_PT_STANDARD = 9
MIN_PT_KLEIN = 12  # Kita und Grundschule
KLEINE_STUFEN = ("kita", "grundschule")
SCHRITT_PT = 0.5

# Kartendesign
TEXTFARBE = (60, 50, 42)
BRAUN = (123, 92, 64)
CREME = (251, 247, 240)
# Bei jeder sichtbaren Änderung am Kartenbild erhöhen: fertige Karten bestehender Läufe
# werden dann neu gezeichnet (ohne Anfrage an Google).
LAYOUT_VERSION = 2  # 2: Vorderseite zeigt das ganze Bild statt zuzuschneiden
RAHMEN_MM = 3.5  # farbiger Rand innerhalb der Schnittkante (läuft in den Beschnitt)
INNEN_RADIUS_MM = 3
BILD_ABSTAND_MM = 2  # Bild zum farbigen Rand
BILD_UNTEN_MM = 90  # Unterkante des Bilds, ab der oberen Schnittkante
ADJEKTIV_MAX_PT = 26
LOGO_BREITE_MM = 12
LOGO_OBEN_MM = 6
UEBERSCHRIFT_PT = 18
BOX_RAND_MM = 8  # Beispielbox zur Schnittkante (seitlich)
BOX_UNTEN_MM = 6
BOX_INNEN_MM = 5  # Text in der Box zum Boxrand (seitlich)
BOX_KOPF_OBEN_MM = 2.5  # Boxrand oben bis „ZUM BEISPIEL“
BOX_KOPF_ABSTAND_MM = 3.0  # „ZUM BEISPIEL“ bis Beispieltext
KOPF_FAKTOR = 0.72  # Schriftgröße „ZUM BEISPIEL“ relativ zum Text
KOPF_MIN_PT = 8.0
BOX_FUSS_MM = 2
LUECKE_MM = 3  # mindestens zwischen Erklärung und Box


class TextTooLongError(Exception):
    """Der Text passt auch in der kleinsten Schrift nicht auf die Karte."""


class FontMissingError(Exception):
    """Die eingebettete Schrift fehlt in assets/fonts/."""


@dataclass(frozen=True)
class Texte:
    beschreibung: str
    beispiel: str


def mm_zu_px(mm: float, dpi: int = 300) -> int:
    return round(mm * dpi / 25.4)


def pt_zu_px(pt: float, dpi: int = 300) -> float:
    return pt * dpi / 72


def karte_masse(settings: PrintSettings) -> tuple[int, int, int, int]:
    """Gesamtgröße inkl. Beschnitt, Beschnitt in px, Trimmgröße in px."""
    b = settings.beschnitt_mm
    gesamt_w = mm_zu_px(settings.karte_breite_mm + 2 * b, settings.dpi)
    gesamt_h = mm_zu_px(settings.karte_hoehe_mm + 2 * b, settings.dpi)
    trim_w = mm_zu_px(settings.karte_breite_mm, settings.dpi)
    trim_h = mm_zu_px(settings.karte_hoehe_mm, settings.dpi)
    return gesamt_w, gesamt_h, trim_w, trim_h


def _font(pfad: Path, groesse_px: float) -> ImageFont.FreeTypeFont:
    if not pfad.exists():
        raise FontMissingError(
            f"Schrift fehlt: {pfad}. Lege eine frei lizenzierte Schrift (z. B. Nunito) "
            f"in {ASSETS_DIR} ab."
        )
    return ImageFont.truetype(str(pfad), max(1, round(groesse_px)))


def _rgb(hexwert: str) -> tuple[int, int, int]:
    h = hexwert.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _aufhellen(farbe: tuple[int, int, int], anteil: float = 0.75) -> tuple[int, int, int]:
    r, g, b = (round(c + (255 - c) * anteil) for c in farbe)
    return r, g, b


def _einpassen(bild: Image.Image, breite: int, hoehe: int) -> Image.Image:
    """Zeigt das ganze Bild ohne Verzerrung und ohne Zuschnitt, mittig auf weißer Fläche.

    Die freien Streifen (beim 3:4-Bild links und rechts je etwa 3 mm) sind weiß und werden
    beim Rendern wie der Bildhintergrund zur Kartenfläche, sind also nicht zu sehen.
    """
    skala = min(breite / bild.width, hoehe / bild.height)
    neu = bild.resize(
        (min(breite, round(bild.width * skala)), min(hoehe, round(bild.height * skala))),
        Image.LANCZOS,
    )
    flaeche = Image.new("RGB", (breite, hoehe), "white")
    flaeche.paste(neu, ((breite - neu.width) // 2, (hoehe - neu.height) // 2))
    return flaeche


def passende_adjektivgroesse(
    adjektive: list[str], breite_px: int, pfad: Path = FONT_BOLD, start_px: int = 400
) -> float:
    """Größte Schrift (px), bei der das längste Adjektiv in die Breite passt."""
    probe = Image.new("RGB", (1, 1))
    draw = ImageDraw.Draw(probe)
    groesse = float(start_px)
    while groesse > 10:
        font = _font(pfad, groesse)
        if all(draw.textlength(a, font=font) <= breite_px for a in adjektive):
            return groesse
        groesse -= 1
    raise ValueError("Kein Adjektiv passt in die Breite.")


@lru_cache(maxsize=4)
def _adjektiv_groesse_standard(breite_px: int, pfad: Path) -> float:
    from .config import lade_emotion_set

    adjektive = [g.adjektiv for g in lade_emotion_set().gefuehle]
    return passende_adjektivgroesse(adjektive, breite_px, pfad)


def _grundkarte(emotion: Emotion, settings: PrintSettings) -> tuple[Image.Image, int]:
    """Karte mit Beschnitt in der Gefühlsfarbe und cremefarbener Innenfläche.

    Die Farbe läuft in den Beschnitt; die runden Außenecken entstehen nach dem
    Zuschneiden mit einem Eckenrunder. Gibt (Bild, Beschnitt in px) zurück.
    """
    gw, gh, tw, th = karte_masse(settings)
    b = mm_zu_px(settings.beschnitt_mm, settings.dpi)
    r = mm_zu_px(RAHMEN_MM, settings.dpi)
    karte = Image.new("RGB", (gw, gh), _rgb(emotion.farbe))
    ImageDraw.Draw(karte).rounded_rectangle(
        [b + r, b + r, b + tw - r, b + th - r],
        radius=mm_zu_px(INNEN_RADIUS_MM, settings.dpi),
        fill=CREME,
    )
    return karte, b


def _speichern(karte: Image.Image, settings: PrintSettings) -> bytes:
    buf = io.BytesIO()
    karte.save(buf, "PNG", dpi=(settings.dpi, settings.dpi))
    return buf.getvalue()


def render_front(
    bild_png: bytes,
    emotion: Emotion,
    settings: PrintSettings,
    font_pfad: Path = FONT_BOLD,
) -> bytes:
    """Vorderseite: farbiger Rand, Bild oben (ganz, unverzerrt, runde Ecken), Adjektiv darunter."""
    _, _, tw, th = karte_masse(settings)
    dpi = settings.dpi
    karte, b = _grundkarte(emotion, settings)
    innen = mm_zu_px(RAHMEN_MM + BILD_ABSTAND_MM, dpi)
    bild_w = tw - 2 * innen
    bild_h = mm_zu_px(BILD_UNTEN_MM, dpi) - innen
    with Image.open(io.BytesIO(bild_png)) as src:
        zuschnitt = _einpassen(src.convert("RGB"), bild_w, bild_h)
    # Weißer Bildhintergrund wird zur Kartenfläche: Multiplizieren mit Creme macht Weiß exakt
    # zu CREME, die Figur ändert sich kaum. So steht sie direkt auf der Karte.
    zuschnitt = ImageChops.multiply(zuschnitt, Image.new("RGB", zuschnitt.size, CREME))
    maske = Image.new("L", (bild_w, bild_h), 0)
    ImageDraw.Draw(maske).rounded_rectangle(
        [0, 0, bild_w - 1, bild_h - 1], radius=mm_zu_px(INNEN_RADIUS_MM - 0.5, dpi), fill=255
    )
    karte.paste(zuschnitt, (b + innen, b + innen), maske)

    # Adjektiv in der Restfläche unter dem Bild
    band_top = b + mm_zu_px(BILD_UNTEN_MM, dpi)
    band_h = th - mm_zu_px(BILD_UNTEN_MM + RAHMEN_MM, dpi)
    breite_text = tw - 2 * mm_zu_px(RAHMEN_MM + ADJEKTIV_RAND_MM, dpi)
    groesse = min(
        _adjektiv_groesse_standard(breite_text, font_pfad), pt_zu_px(ADJEKTIV_MAX_PT, dpi)
    )
    font = _font(font_pfad, groesse)
    ImageDraw.Draw(karte).text(
        (b + tw / 2, band_top + band_h / 2), emotion.adjektiv, font=font, fill=BRAUN, anchor="mm"
    )
    return _speichern(karte, settings)


def _umbrechen(text: str, font, breite_px: float, draw: ImageDraw.ImageDraw) -> list[str]:
    zeilen: list[str] = []
    for absatz in text.split("\n"):
        woerter = absatz.split()
        if not woerter:
            zeilen.append("")
            continue
        aktuell = woerter[0]
        for wort in woerter[1:]:
            probe = f"{aktuell} {wort}"
            if draw.textlength(probe, font=font) <= breite_px:
                aktuell = probe
            else:
                zeilen.append(aktuell)
                aktuell = wort
        zeilen.append(aktuell)
    return zeilen


@lru_cache(maxsize=1)
def _logo() -> Image.Image:
    with Image.open(LOGO_PFAD) as bild:
        logo = bild.convert("RGBA")
    return logo.crop(logo.getbbox())


def _logo_hoehe_px(dpi: int) -> int:
    logo = _logo()
    return round(mm_zu_px(LOGO_BREITE_MM, dpi) * logo.height / logo.width)


def _kopf_hoehe_px(dpi: int) -> int:
    """Logo, Überschrift und Strich, gemessen ab der oberen Schnittkante."""
    return (
        mm_zu_px(LOGO_OBEN_MM + 3, dpi)
        + _logo_hoehe_px(dpi)
        + round(pt_zu_px(UEBERSCHRIFT_PT, dpi))
        + mm_zu_px(1.5 + 3.5, dpi)
    )


@dataclass(frozen=True)
class RueckseitenLayout:
    pt: float
    erklaerung: list[str]
    beispiel: list[str]


def _kopf_pt(pt: float) -> float:
    """Schriftgröße der Überschrift „ZUM BEISPIEL“ zur Textgröße."""
    return max(KOPF_MIN_PT, pt * KOPF_FAKTOR)


def _box_kopf_px(pt: float, dpi: int) -> int:
    """Höhe vom oberen Boxrand bis zur ersten Beispielzeile; wächst mit der Schrift."""
    return mm_zu_px(BOX_KOPF_OBEN_MM + BOX_KOPF_ABSTAND_MM, dpi) + round(
        pt_zu_px(_kopf_pt(pt), dpi)
    )


def _layout_rueckseite(
    texte: Texte,
    altersstufe: Altersstufe,
    settings: PrintSettings,
    font_pfad: Path,
) -> RueckseitenLayout:
    """Größte passende Schriftgröße (pt) mit den Zeilen für Erklärung und Beispielbox.

    Wirft TextTooLongError, wenn der Text auch in der kleinsten Schrift nicht passt.
    """
    _, _, tw, th = karte_masse(settings)
    dpi = settings.dpi
    breite = tw - 2 * mm_zu_px(RAHMEN_MM + TEXT_RAND_MM, dpi)
    breite_box = tw - 2 * mm_zu_px(BOX_RAND_MM + BOX_INNEN_MM, dpi)
    verfuegbar = th - _kopf_hoehe_px(dpi) - mm_zu_px(BOX_UNTEN_MM + BOX_FUSS_MM + LUECKE_MM, dpi)
    minimum = MIN_PT_KLEIN if altersstufe.name in KLEINE_STUFEN else MIN_PT_STANDARD
    pt = float(altersstufe.schriftgroesse_pt)
    draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    while pt >= minimum - 1e-9:
        font = _font(font_pfad, pt_zu_px(pt, dpi))
        erklaerung = _umbrechen(texte.beschreibung, font, breite, draw)
        beispiel = _umbrechen(texte.beispiel, font, breite_box, draw)
        zeilenhoehe = pt_zu_px(pt, dpi) * ZEILEN_FAKTOR
        platz = verfuegbar - _box_kopf_px(pt, dpi)
        if (len(erklaerung) + len(beispiel)) * zeilenhoehe <= platz:
            return RueckseitenLayout(pt, erklaerung, beispiel)
        pt -= SCHRITT_PT
    raise TextTooLongError(
        f"Der Text passt auch mit {minimum} pt nicht auf die Karte. Bitte kürzen."
    )


def fits(
    texte: Texte,
    altersstufe: Altersstufe,
    settings: PrintSettings,
    font_pfad: Path = FONT_REGULAR,
) -> bool:
    try:
        _layout_rueckseite(texte, altersstufe, settings, font_pfad)
    except TextTooLongError:
        return False
    return True


def render_back(
    emotion: Emotion,
    texte: Texte,
    altersstufe: Altersstufe,
    settings: PrintSettings,
    font_regular: Path = FONT_REGULAR,
    font_bold: Path = FONT_BOLD,
) -> bytes:
    """Rückseite: Logo, Adjektiv, Strich, Erklärung und unten die Box „ZUM BEISPIEL“."""
    _, _, tw, th = karte_masse(settings)
    dpi = settings.dpi
    farbe = _rgb(emotion.farbe)
    karte, b = _grundkarte(emotion, settings)
    draw = ImageDraw.Draw(karte)
    mitte = b + tw / 2
    layout = _layout_rueckseite(texte, altersstufe, settings, font_regular)

    # Logo
    lw = mm_zu_px(LOGO_BREITE_MM, dpi)
    logo = _logo().resize((lw, _logo_hoehe_px(dpi)), Image.LANCZOS)
    y = b + mm_zu_px(LOGO_OBEN_MM, dpi)
    karte.paste(logo, (round(mitte - lw / 2), y), logo)
    y += logo.height + mm_zu_px(3, dpi)

    # Überschrift und Strich
    ueber_px = pt_zu_px(UEBERSCHRIFT_PT, dpi)
    ueber_font = _font(font_bold, ueber_px)
    breite_ueber = tw - 2 * mm_zu_px(RAHMEN_MM + TEXT_RAND_MM, dpi)
    while draw.textlength(emotion.adjektiv, font=ueber_font) > breite_ueber and ueber_px > 20:
        ueber_px -= 2
        ueber_font = _font(font_bold, ueber_px)
    draw.text((mitte, y), emotion.adjektiv, font=ueber_font, fill=BRAUN, anchor="mt")
    y += round(pt_zu_px(UEBERSCHRIFT_PT, dpi)) + mm_zu_px(1.5, dpi)
    strich = mm_zu_px(8, dpi)
    draw.line([mitte - strich, y, mitte + strich, y], fill=farbe, width=mm_zu_px(0.6, dpi))
    y += mm_zu_px(3.5, dpi)

    # Erklärung
    font = _font(font_regular, pt_zu_px(layout.pt, dpi))
    zeilenhoehe = pt_zu_px(layout.pt, dpi) * ZEILEN_FAKTOR
    for zeile in layout.erklaerung:
        draw.text((mitte, y), zeile, font=font, fill=TEXTFARBE, anchor="mt")
        y += zeilenhoehe

    # Beispielbox unten
    box_kopf = _box_kopf_px(layout.pt, dpi)
    box_h = round(box_kopf + mm_zu_px(BOX_FUSS_MM, dpi) + len(layout.beispiel) * zeilenhoehe)
    box_unten = b + th - mm_zu_px(BOX_UNTEN_MM, dpi)
    box_oben = box_unten - box_h
    rand = mm_zu_px(BOX_RAND_MM, dpi)
    draw.rounded_rectangle(
        [b + rand, box_oben, b + tw - rand, box_unten],
        radius=mm_zu_px(INNEN_RADIUS_MM, dpi),
        fill=_aufhellen(farbe),
    )
    kopf_font = _font(font_bold, pt_zu_px(_kopf_pt(layout.pt), dpi))
    kopf_y = box_oben + mm_zu_px(BOX_KOPF_OBEN_MM, dpi)
    draw.text((mitte, kopf_y), "ZUM BEISPIEL", font=kopf_font, fill=BRAUN, anchor="mt")
    yb = box_oben + box_kopf
    for zeile in layout.beispiel:
        draw.text((mitte, yb), zeile, font=font, fill=TEXTFARBE, anchor="mt")
        yb += zeilenhoehe
    return _speichern(karte, settings)


def beschneiden(bild_png: bytes, settings: PrintSettings) -> Image.Image:
    """Entfernt den Beschnitt; das Ergebnis hat die Kartengröße 80 × 120 mm."""
    gw, gh, tw, th = karte_masse(settings)
    with Image.open(io.BytesIO(bild_png)) as bild:
        bild = bild.convert("RGB")
        if bild.size != (gw, gh):
            raise ValueError(f"Erwartet {gw} × {gh} px, erhalten {bild.width} × {bild.height} px.")
        links = (gw - tw) // 2
        oben = (gh - th) // 2
        return bild.crop((links, oben, links + tw, oben + th))
