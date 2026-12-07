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


def kalibrier_pdf(settings: PrintSettings, ziel: Path | None = None) -> bytes:
    """Kalibrierseite: Fadenkreuze an den Kartenecken und mm-Skala am oberen Rand.

    Vorne und hinten gleich. Die Rückseite wird OHNE Versatzkorrektur gezeichnet, damit
    der Drucker-Versatz sichtbar ist.
    """
    puffer = io.BytesIO()
    c = canvas.Canvas(puffer, pagesize=(A4_B_MM * 72 / 25.4, A4_H_MM * 72 / 25.4))
    for _seite in ("vorne", "hinten"):
        links, oben, w, h = _grid(settings)
        c.setLineWidth(0.4)
        for x in (links, links + w, links + 2 * w):
            for y in (oben, oben + h, oben + 2 * h):
                px = x * 72 / 25.4
                py = (A4_H_MM - y) * 72 / 25.4
                c.line(px - 4 * 72 / 25.4, py, px + 4 * 72 / 25.4, py)
                c.line(px, py - 4 * 72 / 25.4, px, py + 4 * 72 / 25.4)
        # mm-Skala am oberen Rand, jede 10 mm lang Strich
        for mm in range(0, A4_B_MM + 1):
            x = mm * 72 / 25.4
            laenge = 3 if mm % 10 else 6
            c.line(x, (A4_H_MM - 10) * 72 / 25.4, x, (A4_H_MM - 10 - laenge * 0.5) * 72 / 25.4)
        c.setFont("Helvetica", 7)
        c.drawString(4 * 72 / 25.4, (A4_H_MM - 16) * 72 / 25.4, f"{_seite.upper()} – Kalibrierung")
        c.showPage()
    c.save()
    daten = puffer.getvalue()
    if ziel:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(daten)
    return daten
