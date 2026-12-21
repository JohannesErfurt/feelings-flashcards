"""Einstellungen für Vertex AI aus `.env` bzw. Umgebungsvariablen."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

VARIABLEN = (
    "VERTEX_AI_PROJECT_ID",
    "VERTEX_AI_LOCATION",
    "VERTEX_AI_IMAGE_MODEL",
    "VERTEX_AI_TEXT_MODEL",
)

_HINWEISE = {
    "VERTEX_AI_PROJECT_ID": "ID des Google-Cloud-Projekts mit Vertex AI",
    "VERTEX_AI_LOCATION": "Region, z. B. 'global'",
    "VERTEX_AI_IMAGE_MODEL": "Bildmodell auf Vertex AI (wird in Meilenstein M1 festgelegt)",
    "VERTEX_AI_TEXT_MODEL": "Textmodell auf Vertex AI (Gemini oder Claude)",
    "OPENAI_API_KEY": "API-Schlüssel von OpenAI (nötig, weil ein OpenAI-Bildmodell gewählt ist)",
}


class SettingsError(Exception):
    """Fehlende oder unvollständige Einstellungen. Die Meldung sagt, was zu tun ist."""


@dataclass(frozen=True)
class Settings:
    project_id: str
    location: str
    image_model: str
    text_model: str
    openai_api_key: str = ""  # nur für OpenAI-Bildmodelle (gpt-image-…)


def _lade_dotenv(pfad: Path | None) -> None:
    datei = str(pfad) if pfad else find_dotenv(usecwd=True)
    if datei:
        # Bereits gesetzte Umgebungsvariablen haben Vorrang vor der Datei.
        load_dotenv(datei, override=False)


def load_settings(
    benoetigt: tuple[str, ...] = VARIABLEN, dotenv_pfad: Path | None = None
) -> Settings:
    """Liest die Einstellungen. `benoetigt` nennt die Variablen, die gesetzt sein müssen."""
    _lade_dotenv(dotenv_pfad)
    werte = {name: os.environ.get(name, "").strip() for name in VARIABLEN}
    fehlend = [name for name in benoetigt if not werte[name]]
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    from .providers.openai_image import ist_openai_bildmodell

    if ist_openai_bildmodell(werte["VERTEX_AI_IMAGE_MODEL"]) and not openai_key:
        fehlend.append("OPENAI_API_KEY")
    if fehlend:
        zeilen = ["Es fehlen Einstellungen:"]
        zeilen += [f"  - {name}: {_HINWEISE[name]}" for name in fehlend]
        zeilen.append(
            "Trage sie in die Datei .env ein (Vorlage: .env.example) "
            "oder setze sie als Umgebungsvariablen."
        )
        raise SettingsError("\n".join(zeilen))
    return Settings(
        project_id=werte["VERTEX_AI_PROJECT_ID"],
        location=werte["VERTEX_AI_LOCATION"] or "global",
        image_model=werte["VERTEX_AI_IMAGE_MODEL"],
        text_model=werte["VERTEX_AI_TEXT_MODEL"],
        openai_api_key=openai_key,
    )
