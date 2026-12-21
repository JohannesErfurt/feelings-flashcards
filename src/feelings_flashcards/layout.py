"""A4-Bögen als PDF: 2 × 2 Karten je Seite, gespiegelte Rückseiten, Schnittmarken."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from .models import Duplex, PrintSettings
from .render import beschneiden, karte_masse

A4_B_MM = 210
A4_H_MM = 297
KARTEN_PRO_BOGEN = 4
KARTEN_GESAMT = 32
SCHNITTMARKE_LAENGE_MM = 5
SCHNITTMARKE_ABSTAND_MM = 1.5


def _grid(settings: PrintSettings) -> tuple[float, float, float, float]:
    """Linke und obere Kante des 2 × 2-Rasters sowie Kartenbreite und -höhe (mm)."""
    w = settings.karte_breite_mm
    h = settings.karte_hoehe_mm
    links = (A4_B_MM - 2 * w) / 2
    oben = (A4_H_MM - 2 * h) / 2
    return links, oben, w, h


def slot_position(
    index: int,
    seite: str,
    settings: PrintSettings,
) -> tuple[float, float]:
    """Position (links, oben in mm, Ursprung oben links) der Karte `index` (0–3) auf dem Bogen.

    seite: "vorne" oder "hinten". Auf der Rückseite sitzt die Karte, die vorne in Spalte s,
    Zeile z liegt, bei langer Kante in Spalte 1−s, Zeile z; bei kurzer Kante in Spalte s,
    Zeile 1−z. Ein Versatz (mm) gilt nur für die Rückseite.
    """
    if not 0 <= index < KARTEN_PRO_BOGEN:
        raise ValueError(f"Kartenindex außerhalb 0–3: {index}")
    s, z = index % 2, index // 2
    if seite == "hinten":
        if settings.duplex == Duplex.LANGE_KANTE:
            s = 1 - s
        else:
            z = 1 - z
    links, oben, w, h = _grid(settings)
    x = links + s * w
    y = oben + z * h
    if seite == "hinten":
        x += settings.versatz_x_mm
        y += settings.versatz_y_mm
    return x, y


def _schnittmarken(c: canvas.Canvas, settings: PrintSettings) -> None:
    """Marken nur in den Rändern außerhalb des Kartenrasters."""
    links, oben, w, h = _grid(settings)
    rechts = links + 2 * w
    unten = oben + 2 * h
    c.setLineWidth(0.3)
    x_linien = [links, links + w, rechts]
    y_linien = [oben, oben + h, unten]
    for x in x_linien:
        for y0, y1 in (
            (
                oben - SCHNITTMARKE_ABSTAND_MM - SCHNITTMARKE_LAENGE_MM,
                oben - SCHNITTMARKE_ABSTAND_MM,
            ),
            (
                unten + SCHNITTMARKE_ABSTAND_MM,
                unten + SCHNITTMARKE_ABSTAND_MM + SCHNITTMARKE_LAENGE_MM,
            ),
        ):
            c.line(
                x * 72 / 25.4, (A4_H_MM - y0) * 72 / 25.4, x * 72 / 25.4, (A4_H_MM - y1) * 72 / 25.4
            )
    for y in y_linien:
        for x0, x1 in (
            (
                links - SCHNITTMARKE_ABSTAND_MM - SCHNITTMARKE_LAENGE_MM,
                links - SCHNITTMARKE_ABSTAND_MM,
            ),
            (
                rechts + SCHNITTMARKE_ABSTAND_MM,
                rechts + SCHNITTMARKE_ABSTAND_MM + SCHNITTMARKE_LAENGE_MM,
            ),
        ):
            c.line(x0 * 72 / 25.4, (A4_H_MM - y) * 72 / 25.4,
                   x1 * 72 / 25.4, (A4_H_MM - y) * 72 / 25.4)  # fmt: skip


def _zeichne_seite(
    c: canvas.Canvas,
    karten_png: list[bytes],
    seite: str,
    settings: PrintSettings,
) -> None:
    for i, png in enumerate(karten_png):
        x, y = slot_position(i, seite, settings)
        trim = beschneiden(png, settings)
        buf = io.BytesIO()
        trim.save(buf, "PNG")
        buf.seek(0)
        c.drawImage(
            ImageReader(buf),
            x * 72 / 25.4,
            (A4_H_MM - y - settings.karte_hoehe_mm) * 72 / 25.4,
            width=settings.karte_breite_mm * 72 / 25.4,
            height=settings.karte_hoehe_mm * 72 / 25.4,
        )
    if settings.schnittmarken:
        _schnittmarken(c, settings)


def baue_bogen_pdf(
    vorderseiten: list[bytes],
    rueckseiten: list[bytes],
    settings: PrintSettings,
    ziel: Path | None = None,
) -> bytes:
    """Erzeugt das PDF mit 8 Bögen = 16 Seiten: Vorder-, Rückseite, Vorder-, …

    vorderseiten und rueckseiten: je 32 PNG-Bilder (mit Beschnitt), in Kartenreihenfolge.
    """
    if len(vorderseiten) != KARTEN_GESAMT or len(rueckseiten) != KARTEN_GESAMT:
        raise ValueError(
            f"Ein Kartensatz braucht genau {KARTEN_GESAMT} Vorder- und Rückseiten "
            f"(erhalten: {len(vorderseiten)} / {len(rueckseiten)})."
        )
    puffer = io.BytesIO()
    c = canvas.Canvas(puffer, pagesize=(A4_B_MM * 72 / 25.4, A4_H_MM * 72 / 25.4))
    for bogen in range(KARTEN_GESAMT // KARTEN_PRO_BOGEN):
        start = bogen * KARTEN_PRO_BOGEN
        _zeichne_seite(c, vorderseiten[start : start + KARTEN_PRO_BOGEN], "vorne", settings)
        c.showPage()
        _zeichne_seite(c, rueckseiten[start : start + KARTEN_PRO_BOGEN], "hinten", settings)
        c.showPage()
    c.save()
    daten = puffer.getvalue()
    if ziel:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(daten)
    return daten


def platzhalter_karte(settings: PrintSettings, farbe: str) -> bytes:
    """Einfarbige Testkarte mit Beschnitt, für Testdruck und Tests."""
    gw, gh, _, _ = karte_masse(settings)
    buf = io.BytesIO()
    Image.new("RGB", (gw, gh), farbe).save(buf, "PNG")
    return buf.getvalue()


def testkarte(settings: PrintSettings, nr: int, seite: str) -> bytes:
    """Nummerierte Testkarte mit Beschnitt für den Testdruck.

    Zeigt die Kartennummer und „vorne“ bzw. „hinten“, so dass man nach dem Druck prüft, ob
    jede Rückseite hinter ihrer Vorderseite liegt. Ein Rahmen 3 mm innerhalb der Schnittkante
    macht Versatz und schiefen Schnitt sichtbar.
    """
    from PIL import ImageDraw, ImageFont

    from .render import FONT_BOLD, mm_zu_px

    gw, gh, tw, th = karte_masse(settings)
    b = (gw - tw) // 2
    farben = ["#fde2e2", "#e2f0fd", "#e6f7e2", "#fdf3dc"] if seite == "vorne" else ["#eeeeee"]
    karte = Image.new("RGB", (gw, gh), farben[(nr - 1) % len(farben)])
    zeichnen = ImageDraw.Draw(karte)
    rand = mm_zu_px(3, settings.dpi)
    zeichnen.rectangle(
        (b + rand, b + rand, b + tw - rand, b + th - rand), outline="#333333", width=4
    )
    gross = ImageFont.truetype(str(FONT_BOLD), mm_zu_px(40, settings.dpi))
    klein = ImageFont.truetype(str(FONT_BOLD), mm_zu_px(8, settings.dpi))
    mitte = gw / 2
    zeichnen.text((mitte, gh * 0.42), str(nr), font=gross, fill="#222222", anchor="mm")
    zeichnen.text((mitte, gh * 0.66), seite, font=klein, fill="#222222", anchor="mm")
    # Pfeil nach oben als Form (die Schrift hat kein Dreieckszeichen), darunter „oben“
    spitze = b + rand + mm_zu_px(4, settings.dpi)
    breite = mm_zu_px(4, settings.dpi)
    zeichnen.polygon(
        [
            (mitte, spitze),
            (mitte - breite / 2, spitze + breite),
            (mitte + breite / 2, spitze + breite),
        ],
        fill="#666666",
    )
    zeichnen.text((mitte, spitze + breite + mm_zu_px(4, settings.dpi)), "oben", font=klein,
                  fill="#666666", anchor="mm")  # fmt: skip
    buf = io.BytesIO()
    karte.save(buf, "PNG", dpi=(settings.dpi, settings.dpi))
    return buf.getvalue()


def _kreuzpunkte(settings: PrintSettings) -> list[tuple[float, float]]:
    links, oben, w, h = _grid(settings)
    return [
        (x, y) for y in (oben, oben + h, oben + 2 * h) for x in (links, links + w, links + 2 * w)
    ]


MESSPUNKTE = (0, 2, 4, 6, 8)  # Ecken und Mitte des Rasters (Index in _kreuzpunkte)
SKALA_MM = 5


def _mm(x: float) -> float:
    return x * 72 / 25.4


LINEAL_ABSTAND_MM = 4  # Lineale liegen neben dem Kreuz, nicht darauf


def _messskala(c: canvas.Canvas, x: float, y: float) -> None:
    """Zwei Lineale ±5 mm um das Kreuz (x, y), Striche alle 0,5 mm, Zahlen alle 2 mm.

    Waagerechtes Lineal 4 mm unter dem Kreuz → versatz_x (nach rechts +).
    Senkrechtes Lineal 4 mm links vom Kreuz → versatz_y (nach unten +).
    Abgelesen wird, wo die lange Linie des Vorderseiten-Kreuzes das Lineal schneidet.
    """
    lx = y + LINEAL_ABSTAND_MM  # Höhe des waagerechten Lineals
    ly = x - LINEAL_ABSTAND_MM  # x-Lage des senkrechten Lineals
    c.setLineWidth(0.3)
    c.line(_mm(x - SKALA_MM), _mm(A4_H_MM - lx), _mm(x + SKALA_MM), _mm(A4_H_MM - lx))
    c.line(_mm(ly), _mm(A4_H_MM - (y - SKALA_MM)), _mm(ly), _mm(A4_H_MM - (y + SKALA_MM)))
    c.setLineWidth(0.2)
    c.setFont("Helvetica", 4.5)
    for halbe in range(-SKALA_MM * 2, SKALA_MM * 2 + 1):
        d = halbe / 2
        if halbe % 4 == 0:
            lang = 2.0
        elif halbe % 2 == 0:
            lang = 1.3
        else:
            lang = 0.7
        c.line(_mm(x + d), _mm(A4_H_MM - lx), _mm(x + d), _mm(A4_H_MM - lx - lang))
        c.line(_mm(ly), _mm(A4_H_MM - (y + d)), _mm(ly - lang), _mm(A4_H_MM - (y + d)))
        if halbe % 4 == 0:
            text = "0" if d == 0 else f"{d:+.0f}"
            c.drawCentredString(_mm(x + d), _mm(A4_H_MM - lx - 3.8), text)
            c.drawRightString(_mm(ly - 2.4), _mm(A4_H_MM - (y + d)) - 1.5, text)
    c.setFont("Helvetica", 4)
    c.drawString(_mm(x + SKALA_MM + 0.8), _mm(A4_H_MM - lx) - 1.3, "x")
    c.drawCentredString(_mm(ly), _mm(A4_H_MM - (y - SKALA_MM - 1.2)), "y")


def kalibrier_pdf(
    settings: PrintSettings, ziel: Path | None = None, mit_korrektur: bool = False
) -> bytes:
    """Kalibrierseite zum Messen des Drucker-Versatzes (2 Seiten: vorne, hinten).

    Vorne: Fadenkreuze an allen Kartenecken. Hinten: dieselben Kreuze mit Messskalen (±5 mm,
    Striche alle 0,5 mm). Gegen das Licht gehalten liest man auf der Rückseite ab, wo das Kreuz
    der Vorderseite durchscheint: der Wert auf der waagerechten Skala ist `versatz_x_mm`, der
    auf der senkrechten Skala `versatz_y_mm` (nach unten positiv).

    mit_korrektur: Rückseite mit dem Versatz aus den Einstellungen zeichnen, um eine
    eingetragene Korrektur zu prüfen (dann sollte überall etwa 0 abzulesen sein).
    """
    puffer = io.BytesIO()
    c = canvas.Canvas(puffer, pagesize=(_mm(A4_B_MM), _mm(A4_H_MM)))
    punkte = _kreuzpunkte(settings)
    for seite in ("vorne", "hinten"):
        dx = dy = 0.0
        if seite == "hinten" and mit_korrektur:
            dx, dy = settings.versatz_x_mm, settings.versatz_y_mm
        c.setLineWidth(0.4)
        arm = 10 if seite == "vorne" else 2
        for x, y in punkte:
            x, y = x + dx, y + dy
            c.line(_mm(x - arm), _mm(A4_H_MM - y), _mm(x + arm), _mm(A4_H_MM - y))
            c.line(_mm(x), _mm(A4_H_MM - y - arm), _mm(x), _mm(A4_H_MM - y + arm))
        if seite == "hinten":
            for i in MESSPUNKTE:
                x, y = punkte[i]
                _messskala(c, x + dx, y + dy)
        # mm-Lineal am oberen Rand (zum Nachmessen der 100-%-Skalierung)
        c.setLineWidth(0.3)
        for mm in range(10, A4_B_MM - 9):
            laenge = 3 if mm % 10 == 0 else (2 if mm % 5 == 0 else 1)
            c.line(_mm(mm), _mm(A4_H_MM - 8), _mm(mm), _mm(A4_H_MM - 8 - laenge))
        c.setFont("Helvetica", 6)
        for mm in range(10, A4_B_MM - 9, 10):
            c.drawCentredString(_mm(mm), _mm(A4_H_MM - 14), str(mm))
        c.setFont("Helvetica-Bold", 9)
        titel = "VORNE" if seite == "vorne" else "HINTEN"
        if seite == "hinten" and mit_korrektur:
            titel += f" (mit Korrektur x={dx:+.2f} mm, y={dy:+.2f} mm)"
        c.drawString(_mm(10), _mm(A4_H_MM - 20), f"{titel} – Kalibrierung")
        c.setFont("Helvetica", 7)
        if seite == "vorne":
            hinweise = [
                "Beidseitig drucken, Spiegelung an der langen Kante, Skalierung 100 % "
                "(„Tatsächliche Größe“).",
                "Prüfen: Das Lineal oben misst von 10 bis 200 genau 190 mm.",
            ]
        else:
            hinweise = [
                "Blatt mit dieser Seite zu dir gegen ein Fenster halten. An jeder Skala ablesen, "
                "wo das durchscheinende Kreuz der Vorderseite liegt:",
                "waagerechte Skala → versatz_x_mm, senkrechte Skala → versatz_y_mm "
                "(mit Vorzeichen, Mittelwert der 5 Skalen).",
                "Werte in config/print.yaml eintragen; Kontrolle: flashcards calibrate "
                "--mit-korrektur (dann überall etwa 0).",
            ]
        for i, zeile in enumerate(hinweise):
            c.drawString(_mm(10), _mm(14 - 3.5 * i), zeile)
        c.showPage()
    c.save()
    daten = puffer.getvalue()
    if ziel:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(daten)
    return daten
