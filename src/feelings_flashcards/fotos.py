"""Eingabefotos prüfen und auf Kopf und Oberkörper zuschneiden (T4.1).

Die Gesichtserkennung läuft lokal mit OpenCV (Haar-Kaskade); kein Foto verlässt dafür den
Rechner. Der Erkenner ist austauschbar, damit Tests ohne echte Gesichter auskommen.
"""

from __future__ import annotations

import io
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

try:  # HEIC/HEIF (iPhone-Fotos)
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:  # pragma: no cover - Abhängigkeit fehlt nur in Sonderfällen
    pillow_heif = None

MIN_KURZE_SEITE = 512
MAX_KANTE = 2048
ERKENNUNG_MAX_KANTE = 1024  # Erkennung auf verkleinertem Bild: schneller, gleich gut
NEBENGESICHT_ANTEIL = 0.35  # kleinere Treffer gelten als Fehlerkennung im Hintergrund
FORMATE = {"JPEG": "JPG", "PNG": "PNG", "HEIF": "HEIC"}

Gesicht = tuple[int, int, int, int]  # x, y, breite, höhe in Pixeln des Fotos
GesichtsErkenner = Callable[[Image.Image], list[Gesicht]]


class FotoFehler(ValueError):
    """Das Foto einer Person ist nicht verwendbar. Die Meldung nennt die Person."""

    def __init__(self, person_nr: int, meldung: str):
        super().__init__(f"Person {person_nr}: {meldung}")
        self.person_nr = person_nr


@lru_cache(maxsize=1)
def _kaskade():
    import cv2

    pfad = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    kaskade = cv2.CascadeClassifier(str(pfad))
    if kaskade.empty():
        raise RuntimeError(f"Gesichtserkennung nicht verfügbar: {pfad} fehlt.")
    return kaskade


def haar_erkenner(bild: Image.Image) -> list[Gesicht]:
    """Frontale Gesichter mit OpenCV; sehr kleine Nebentreffer werden verworfen."""
    import cv2
    import numpy as np

    skala = min(1.0, ERKENNUNG_MAX_KANTE / max(bild.size))
    klein = bild.convert("L")
    if skala < 1:
        klein = klein.resize((round(bild.width * skala), round(bild.height * skala)))
    grau = cv2.equalizeHist(np.asarray(klein))
    mindest = max(30, min(klein.size) // 10)
    treffer = _kaskade().detectMultiScale(
        grau, scaleFactor=1.1, minNeighbors=6, minSize=(mindest, mindest)
    )
    gesichter = [tuple(round(v / skala) for v in t) for t in treffer]
    if not gesichter:
        return []
    groesste = max(g[2] for g in gesichter)
    return [g for g in gesichter if g[2] >= NEBENGESICHT_ANTEIL * groesste]  # type: ignore[misc]


def oeffne_foto(pfad: Path, person_nr: int) -> Image.Image:
    """Öffnet JPG, PNG oder HEIC und dreht nach EXIF-Ausrichtung."""
    try:
        with Image.open(pfad) as roh:
            if roh.format not in FORMATE:
                raise FotoFehler(
                    person_nr,
                    f"Format {roh.format} wird nicht unterstützt ({pfad.name}). "
                    "Erlaubt sind JPG, PNG und HEIC.",
                )
            return ImageOps.exif_transpose(roh).convert("RGB")
    except FileNotFoundError:
        raise FotoFehler(person_nr, f"Foto nicht gefunden: {pfad}") from None
    except UnidentifiedImageError:
        raise FotoFehler(person_nr, f"{pfad.name} ist kein lesbares Bild.") from None


def zuschnitt_rahmen(gesicht: Gesicht, groesse: tuple[int, int]) -> tuple[int, int, int, int]:
    """Kopf und Oberkörper: etwas Luft über dem Kopf, bis etwa zur Brustmitte darunter."""
    x, y, w, h = gesicht
    breite, hoehe = groesse
    mitte_x = x + w / 2
    oben = y - 0.7 * h
    unten = y + h + 2.0 * h
    halbe = 1.7 * w
    links, rechts = mitte_x - halbe, mitte_x + halbe
    return (
        max(0, round(links)),
        max(0, round(oben)),
        min(breite, round(rechts)),
        min(hoehe, round(unten)),
    )


def pruefe_und_zuschneiden(
    pfad: Path,
    person_nr: int,
    erkenner: GesichtsErkenner = haar_erkenner,
) -> bytes:
    """Prüft das Foto und liefert den Zuschnitt als JPEG (höchstens 2048 px Kantenlänge).

    Raises:
        FotoFehler: Format, Größe oder Gesichterzahl passen nicht.
    """
    bild = oeffne_foto(pfad, person_nr)
    if min(bild.size) < MIN_KURZE_SEITE:
        raise FotoFehler(
            person_nr,
            f"Das Foto ist zu klein ({bild.width} × {bild.height} px). Die kurze Seite "
            f"braucht mindestens {MIN_KURZE_SEITE} px.",
        )
    gesichter = erkenner(bild)
    if not gesichter:
        raise FotoFehler(
            person_nr,
            "Auf dem Foto wurde kein Gesicht erkannt. Bitte ein Foto mit gut sichtbarem, "
            "nach vorne gerichtetem Gesicht wählen.",
        )
    if len(gesichter) > 1:
        raise FotoFehler(
            person_nr,
            f"Auf dem Foto wurden {len(gesichter)} Gesichter erkannt. Bitte ein Foto mit "
            "genau einer Person wählen oder zuschneiden.",
        )
    zuschnitt = bild.crop(zuschnitt_rahmen(gesichter[0], bild.size))
    zuschnitt.thumbnail((MAX_KANTE, MAX_KANTE))
    puffer = io.BytesIO()
    zuschnitt.save(puffer, "JPEG", quality=92)
    return puffer.getvalue()
