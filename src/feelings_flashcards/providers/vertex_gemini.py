"""Bildgenerierung mit einem Gemini-Bildmodell auf Vertex AI."""

from __future__ import annotations

import io
from collections.abc import Callable
from typing import Any

from .image_base import MAX_WIEDERHOLUNGEN, ImageBlockedError, ImageProvider, mit_wiederholung


def _mime(daten: bytes) -> str:
    if daten[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if daten[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if daten[:4] == b"RIFF" and daten[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


class VertexGeminiProvider(ImageProvider):
    def __init__(
        self,
        modell: str,
        project: str | None = None,
        location: str = "global",
        client: Any = None,
        sleep: Callable[[float], Any] | None = None,
        person_generation: str | None = None,
        max_wiederholungen: int = MAX_WIEDERHOLUNGEN,
    ):
        self.modell = modell
        self._max_wiederholungen = max_wiederholungen
        self.person_generation = person_generation
        self._sleep = sleep
        if client is None:
            from google import genai

            client = genai.Client(vertexai=True, project=project, location=location)
        self._client = client

    def generate(
        self,
        prompt: str,
        reference_images: list[bytes],
        aspect_ratio: str,
        seed: int | None = None,
    ) -> bytes:
        from google.genai import types

        teile = [types.Part.from_bytes(data=b, mime_type=_mime(b)) for b in reference_images]
        teile.append(types.Part.from_text(text=prompt))
        bild_cfg = {"aspect_ratio": aspect_ratio}
        if self.person_generation:
            bild_cfg["person_generation"] = self.person_generation
        config = types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(**bild_cfg),
            seed=seed,
        )

        def aufruf() -> bytes:
            antwort = self._client.models.generate_content(
                model=self.modell, contents=teile, config=config
            )
            return self._bild_aus(antwort)

        kwargs = {"max_wiederholungen": self._max_wiederholungen}
        if self._sleep:
            kwargs["sleep"] = self._sleep
        return mit_wiederholung(aufruf, self.modell, **kwargs)

    @staticmethod
    def _bild_aus(antwort: Any) -> bytes:
        feedback = getattr(antwort, "prompt_feedback", None)
        if feedback is not None and getattr(feedback, "block_reason", None):
            grund = getattr(feedback, "block_reason_message", None) or str(feedback.block_reason)
            raise ImageBlockedError(f"Prompt abgelehnt ({grund})")
        kandidaten = getattr(antwort, "candidates", None) or []
        texte = []
        for kandidat in kandidaten:
            teile = getattr(getattr(kandidat, "content", None), "parts", None) or []
            for teil in teile:
                inline = getattr(teil, "inline_data", None)
                if inline is not None and getattr(inline, "data", None):
                    return inline.data
                if getattr(teil, "text", None):
                    texte.append(teil.text)
        grund = None
        if kandidaten:
            fr = getattr(kandidaten[0], "finish_reason", None)
            grund = getattr(fr, "name", None) or (str(fr) if fr else None)
            msg = getattr(kandidaten[0], "finish_message", None)
            if msg:
                grund = f"{grund}: {msg}"
        if texte:
            grund = f"{grund or 'kein Bild'}; Modell antwortete mit Text: {' '.join(texte)[:300]}"
        raise ImageBlockedError(grund or "Das Modell hat kein Bild geliefert")


def png_groesse(daten: bytes) -> tuple[int, int]:
    from PIL import Image

    with Image.open(io.BytesIO(daten)) as bild:
        return bild.size
