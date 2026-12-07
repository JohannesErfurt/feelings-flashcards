"""Einzelkarten rendern: Vorder- und Rückseite als PNG (Pillow), 300 dpi inkl. Beschnitt."""

from __future__ import annotations

import io
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .models import Altersstufe, Emotion, PrintSettings

ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
FONT_REGULAR = ASSETS_DIR / "AtkinsonHyperlegible-Regular.ttf"  # SIL OFL, siehe OFL.txt
FONT_BOLD = ASSETS_DIR / "AtkinsonHyperlegible-Bold.ttf"

TEXT_RAND_MM = 6  # Abstand Text zur Schnittkante (mind. 3 mm laut Plan)
ADJEKTIV_RAND_MM = 3
ZEILEN_FAKTOR = 1.3
MIN_PT_STANDARD = 10
MIN_PT_KLEIN = 14  # Kita und Grundschule
KLEINE_STUFEN = ("kita", "grundschule")
SCHRITT_PT = 0.5
TEXTFARBE = (40, 40, 40)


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


def _zeichne_mittig(bild: Image.Image, text: str, font, y_mitte: float, x_mitte: float) -> None:
    draw = ImageDraw.Draw(bild)
    draw.text((x_mitte, y_mitte), text, font=font, fill=TEXTFARBE, anchor="mm")


def _cover(bild: Image.Image, breite: int, hoehe: int) -> Image.Image:
    """Füllt die Fläche ohne Verzerrung und schneidet mittig zu."""
    skala = max(breite / bild.width, hoehe / bild.height)
    neu = bild.resize((round(bild.width * skala), round(bild.height * skala)), Image.LANCZOS)
    left = (neu.width - breite) // 2
    top = (neu.height - hoehe) // 2
    return neu.crop((left, top, left + breite, top + hoehe))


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


def render_front(
    bild_png: bytes,
    emotion: Emotion,
    settings: PrintSettings,
    font_pfad: Path = FONT_BOLD,
) -> bytes:
    """Vorderseite: Bild oben (80 × 95 mm, mittig, unverzerrt), Adjektiv darunter."""
    gw, gh, tw, th = karte_masse(settings)
    b = mm_zu_px(settings.beschnitt_mm, settings.dpi)
    karte = Image.new("RGB", (gw, gh), "white")

    bild_w = mm_zu_px(settings.karte_breite_mm, settings.dpi)
    bild_h = mm_zu_px(settings.bild_hoehe_mm, settings.dpi)
    with Image.open(io.BytesIO(bild_png)) as src:
        zuschnitt = _cover(src.convert("RGB"), bild_w, bild_h)
    karte.paste(zuschnitt, (b, b))

    # Adjektiv in der Restfläche unter dem Bild
    band_top = b + bild_h
    band_h = th - bild_h
    breite_text = tw - 2 * mm_zu_px(ADJEKTIV_RAND_MM, settings.dpi)
    groesse = _adjektiv_groesse_standard(breite_text, font_pfad)
    font = _font(font_pfad, groesse)
    _zeichne_mittig(karte, emotion.adjektiv, font, band_top + band_h / 2, b + tw / 2)
    buf = io.BytesIO()
    karte.save(buf, "PNG", dpi=(settings.dpi, settings.dpi))
    return buf.getvalue()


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


def _layout_rueckseite(
    texte: Texte,
    altersstufe: Altersstufe,
    settings: PrintSettings,
    font_pfad: Path,
) -> tuple[float, list[tuple[str, bool]]]:
    """Ermittelt die größte passende Schriftgröße (pt) und die Zeilen.

    Gibt (pt, [(zeile, ist_beispiel), ...]) zurück oder wirft TextTooLongError.
    """
    _, _, tw, th = karte_masse(settings)
    breite = tw - 2 * mm_zu_px(TEXT_RAND_MM, settings.dpi)
    hoehe_text = th - 2 * mm_zu_px(TEXT_RAND_MM, settings.dpi) - mm_zu_px(24, settings.dpi)
    minimum = MIN_PT_KLEIN if altersstufe.name in KLEINE_STUFEN else MIN_PT_STANDARD
    pt = float(altersstufe.schriftgroesse_pt)
    probe = Image.new("RGB", (1, 1))
    draw = ImageDraw.Draw(probe)
    while pt >= minimum - 1e-9:
        font = _font(font_pfad, pt_zu_px(pt, settings.dpi))
        zeilen: list[tuple[str, bool]] = []
        for text, ist_beispiel in ((texte.beschreibung, False), (texte.beispiel, True)):
            if zeilen:
                zeilen.append(("", False))  # Abstand zwischen den Absätzen
            for z in _umbrechen(text, font, breite, draw):
                zeilen.append((z, ist_beispiel))
        zeilenhoehe = pt_zu_px(pt, settings.dpi) * ZEILEN_FAKTOR
        if len(zeilen) * zeilenhoehe <= hoehe_text:
            return pt, zeilen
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
    """Rückseite: Adjektiv als Überschrift, Beschreibung, Beispiel. Gleiche Größe wie vorne."""
    gw, gh, tw, th = karte_masse(settings)
    b = mm_zu_px(settings.beschnitt_mm, settings.dpi)
    rand = mm_zu_px(TEXT_RAND_MM, settings.dpi)
    karte = Image.new("RGB", (gw, gh), "white")
    draw = ImageDraw.Draw(karte)

    # Überschrift
    ueber_px = pt_zu_px(altersstufe.schriftgroesse_pt * 1.6, settings.dpi)
    ueber_font = _font(font_bold, ueber_px)
    breite_ueber = tw - 2 * rand
    while draw.textlength(emotion.adjektiv, font=ueber_font) > breite_ueber and ueber_px > 20:
        ueber_px -= 2
        ueber_font = _font(font_bold, ueber_px)
    _zeichne_mittig(karte, emotion.adjektiv, ueber_font, b + rand + mm_zu_px(8, settings.dpi),
                    b + tw / 2)  # fmt: skip

    # Fließtext
    pt, zeilen = _layout_rueckseite(texte, altersstufe, settings, font_regular)
    font = _font(font_regular, pt_zu_px(pt, settings.dpi))
    zeilenhoehe = pt_zu_px(pt, settings.dpi) * ZEILEN_FAKTOR
    y = b + rand + mm_zu_px(24, settings.dpi)
    for zeile, _ in zeilen:
        if zeile:
            draw.text((b + rand, y), zeile, font=font, fill=TEXTFARBE, anchor="la")
        y += zeilenhoehe

    buf = io.BytesIO()
    karte.save(buf, "PNG", dpi=(settings.dpi, settings.dpi))
    return buf.getvalue()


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
