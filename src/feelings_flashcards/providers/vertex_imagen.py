"""Bildgenerierung mit Imagen (Subject Customization) auf Vertex AI."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .image_base import (
    MAX_WIEDERHOLUNGEN,
    ImageBlockedError,
    ImageProvider,
    log,
    mit_wiederholung,
)

# Imagen verlangt im Prompt die Referenz-ID in eckigen Klammern, z. B. "[1]".
STANDARD_PERSON_GENERATION = "ALLOW_ALL"


class VertexImagenProvider(ImageProvider):
    def __init__(
        self,
        modell: str,
        project: str | None = None,
        location: str = "us-central1",
        client: Any = None,
        sleep: Callable[[float], Any] | None = None,
        person_generation: str = STANDARD_PERSON_GENERATION,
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

        referenzen = [
            types.SubjectReferenceImage(
                reference_id=i,
                reference_image=types.Image(image_bytes=daten),
                config=types.SubjectReferenceConfig(
                    subject_type=types.SubjectReferenceType.SUBJECT_TYPE_PERSON,
                    subject_description="the person",
                ),
            )
            for i, daten in enumerate(reference_images, start=1)
        ]
        config = types.EditImageConfig(
            edit_mode=types.EditMode.EDIT_MODE_DEFAULT,
            number_of_images=1,
            aspect_ratio=aspect_ratio,
            person_generation=self.person_generation,
            include_rai_reason=True,
            seed=seed,
        )
        log.info("modell=%s person_generation=%s", self.modell, self.person_generation)

        def aufruf() -> bytes:
            antwort = self._client.models.edit_image(
                model=self.modell, prompt=prompt, reference_images=referenzen, config=config
            )
            bilder = getattr(antwort, "generated_images", None) or []
            for bild in bilder:
                daten = getattr(getattr(bild, "image", None), "image_bytes", None)
                if daten:
                    return daten
            grund = next(
                (g.rai_filtered_reason for g in bilder if getattr(g, "rai_filtered_reason", None)),
                None,
            )
            raise ImageBlockedError(grund or "Imagen hat kein Bild geliefert")

        kwargs = {"max_wiederholungen": self._max_wiederholungen}
        if self._sleep:
            kwargs["sleep"] = self._sleep
        return mit_wiederholung(aufruf, self.modell, **kwargs)
