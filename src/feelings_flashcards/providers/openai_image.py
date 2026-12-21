"""Bildgenerierung mit einem OpenAI-Bildmodell (z. B. gpt-image-…) über die OpenAI-API.

Mit Referenzbildern wird der Endpunkt `images.edit` genutzt (Referenzfigur bzw. Foto als
Eingabe), ohne Referenz `images.generate`. Das Modell liefert das Bild als Base64.
"""

from __future__ import annotations

import base64
import io
from collections.abc import Callable
from typing import Any

from .image_base import MAX_WIEDERHOLUNGEN, ImageBlockedError, ImageProvider, mit_wiederholung

# Modellnamen mit diesen Anfängen gehen an OpenAI statt an Vertex AI.
OPENAI_PRAEFIXE = ("gpt-image", "dall-e", "openai/")

# OpenAI erlaubt nur feste Größen; das Seitenverhältnis wird auf die nächste abgebildet.
HOCHFORMAT = "1024x1536"
QUERFORMAT = "1536x1024"
QUADRAT = "1024x1024"

# Fehlercodes der OpenAI-API, die eine Ablehnung durch den Sicherheitsfilter bedeuten.
BLOCKIER_CODES = {"moderation_blocked", "content_policy_violation", "image_generation_user_error"}


def ist_openai_bildmodell(modell: str) -> bool:
    return modell.strip().lower().startswith(OPENAI_PRAEFIXE)


def groesse_fuer(aspect_ratio: str) -> str:
    """'3:4' → Hochformat, '4:3' → Querformat, '1:1' → Quadrat."""
    try:
        breite, hoehe = (float(t) for t in aspect_ratio.split(":"))
    except ValueError:
        return QUADRAT
    if abs(breite - hoehe) < 1e-9:
        return QUADRAT
    return HOCHFORMAT if hoehe > breite else QUERFORMAT


def _datei(daten: bytes, nr: int) -> tuple[str, io.BytesIO, str]:
    if daten[:3] == b"\xff\xd8\xff":
        return (f"referenz_{nr}.jpg", io.BytesIO(daten), "image/jpeg")
    if daten[:4] == b"RIFF" and daten[8:12] == b"WEBP":
        return (f"referenz_{nr}.webp", io.BytesIO(daten), "image/webp")
    return (f"referenz_{nr}.png", io.BytesIO(daten), "image/png")


class OpenAIImageProvider(ImageProvider):
    def __init__(
        self,
        modell: str,
        api_key: str | None = None,
        client: Any = None,
        sleep: Callable[[float], Any] | None = None,
        max_wiederholungen: int = MAX_WIEDERHOLUNGEN,
        qualitaet: str | None = None,
    ):
        self.modell = modell.removeprefix("openai/")
        self._max_wiederholungen = max_wiederholungen
        self._sleep = sleep
        self._qualitaet = qualitaet
        if client is None:
            try:
                from openai import OpenAI
            except ImportError as exc:  # pragma: no cover - hängt von der Installation ab
                raise ImportError(
                    "Für OpenAI-Bildmodelle fehlt das Paket 'openai': pip install -e .[openai]"
                ) from exc
            client = OpenAI(api_key=api_key)
        self._client = client

    def generate(
        self,
        prompt: str,
        reference_images: list[bytes],
        aspect_ratio: str,
        seed: int | None = None,  # OpenAI kennt keinen Seed; wird ignoriert
    ) -> bytes:
        kwargs: dict[str, Any] = {
            "model": self.modell,
            "prompt": prompt,
            "size": groesse_fuer(aspect_ratio),
            "n": 1,
        }
        if self._qualitaet:
            kwargs["quality"] = self._qualitaet

        def aufruf() -> bytes:
            try:
                if reference_images:
                    bilder = [_datei(b, i) for i, b in enumerate(reference_images, start=1)]
                    antwort = self._client.images.edit(image=bilder, **kwargs)
                else:
                    antwort = self._client.images.generate(**kwargs)
            except Exception as exc:
                blockiert = _blockier_grund(exc)
                if blockiert:
                    raise ImageBlockedError(blockiert) from exc
                raise _mit_code(exc) from exc
            return self._bild_aus(antwort)

        opt: dict[str, Any] = {"max_wiederholungen": self._max_wiederholungen}
        if self._sleep:
            opt["sleep"] = self._sleep
        return mit_wiederholung(aufruf, self.modell, **opt)

    @staticmethod
    def _bild_aus(antwort: Any) -> bytes:
        daten = getattr(antwort, "data", None) or []
        for eintrag in daten:
            b64 = getattr(eintrag, "b64_json", None)
            if b64:
                return base64.b64decode(b64)
        raise ImageBlockedError("Das Modell hat kein Bild geliefert")


def _fehlercode(exc: Exception) -> str | None:
    code = getattr(exc, "code", None)
    if isinstance(code, str):
        return code
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        fehler = body.get("error", body)
        if isinstance(fehler, dict) and isinstance(fehler.get("code"), str):
            return fehler["code"]
    return None


def _blockier_grund(exc: Exception) -> str | None:
    code = _fehlercode(exc)
    if code in BLOCKIER_CODES:
        return f"{code}: {getattr(exc, 'message', None) or exc}"
    return None


class _OpenAIFehler(Exception):
    """Fehler mit HTTP-Status in `code`, damit Quota (429) erkannt wird."""

    def __init__(self, nachricht: str, code: int | None):
        super().__init__(nachricht)
        self.code = code


def _mit_code(exc: Exception) -> Exception:
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return _OpenAIFehler(f"{type(exc).__name__}: {exc}", status)
    return exc
