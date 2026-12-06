"""Schnittstelle für Bildmodelle, gemeinsame Fehler und Wiederholungslogik."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

log = logging.getLogger("feelings_flashcards.image")

MAX_WIEDERHOLUNGEN = 3
BASIS_WARTEZEIT_S = 2.0


class ImageBlockedError(Exception):
    """Der Sicherheitsfilter des Dienstes hat die Anfrage oder das Ergebnis blockiert."""

    def __init__(self, begruendung: str):
        super().__init__(f"Bild blockiert: {begruendung}")
        self.begruendung = begruendung


class ImageGenerationError(Exception):
    """Die Bilderzeugung ist nach allen Wiederholungen fehlgeschlagen."""


class ImageProvider(ABC):
    """Erzeugt ein Bild aus Prompt und Referenzbildern."""

    modell: str

    @abstractmethod
    def generate(
        self,
        prompt: str,
        reference_images: list[bytes],
        aspect_ratio: str,
        seed: int | None = None,
    ) -> bytes:
        """Liefert die Bytes des erzeugten Bildes.

        Raises:
            ImageBlockedError: der Sicherheitsfilter hat blockiert.
            ImageGenerationError: dauerhafter Fehler.
        """


def ist_wiederholbar(exc: Exception) -> bool:
    """429 und 5xx sind vorübergehend, alles andere nicht."""
    code = getattr(exc, "code", None)
    return isinstance(code, int) and (code == 429 or 500 <= code < 600)


def mit_wiederholung[T](
    aufruf: Callable[[], T],
    modell: str,
    sleep: Callable[[float], Any] = time.sleep,
    max_wiederholungen: int = MAX_WIEDERHOLUNGEN,
) -> T:
    """Führt `aufruf` aus, protokolliert Dauer und Ergebnis, wiederholt bei 429/5xx.

    Wartezeit wächst exponentiell (2 s, 4 s, 8 s). ImageBlockedError wird nicht wiederholt.
    """
    versuch = 0
    while True:
        start = time.monotonic()
        try:
            ergebnis = aufruf()
        except ImageBlockedError as exc:
            log.warning(
                "modell=%s dauer=%.1fs ergebnis=blockiert (%s)",
                modell,
                time.monotonic() - start,
                exc.begruendung,
            )
            raise
        except Exception as exc:
            dauer = time.monotonic() - start
            if ist_wiederholbar(exc) and versuch < max_wiederholungen:
                wartezeit = BASIS_WARTEZEIT_S * 2**versuch
                versuch += 1
                log.warning(
                    "modell=%s dauer=%.1fs ergebnis=fehler (%s), Wiederholung %d/%d in %.0fs",
                    modell,
                    dauer,
                    exc,
                    versuch,
                    max_wiederholungen,
                    wartezeit,
                )
                sleep(wartezeit)
                continue
            log.error("modell=%s dauer=%.1fs ergebnis=fehler (%s)", modell, dauer, exc)
            raise ImageGenerationError(f"{type(exc).__name__}: {exc}") from exc
        log.info("modell=%s dauer=%.1fs ergebnis=ok", modell, time.monotonic() - start)
        return ergebnis
