"""Wählt den Bildanbieter anhand des Modellnamens in VERTEX_AI_IMAGE_MODEL."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .image_base import ImageProvider
from .openai_image import OpenAIImageProvider, ist_openai_bildmodell

if TYPE_CHECKING:
    from ..settings import Settings


def erstelle_bild_provider(settings: Settings) -> ImageProvider:
    """gpt-image-…/dall-e-… → OpenAI, sonst Gemini auf Vertex AI."""
    if ist_openai_bildmodell(settings.image_model):
        return OpenAIImageProvider(settings.image_model, api_key=settings.openai_api_key)
    from .vertex_gemini import VertexGeminiProvider

    return VertexGeminiProvider(settings.image_model, settings.project_id, settings.location)
