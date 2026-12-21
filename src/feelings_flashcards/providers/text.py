"""Rückseitentexte: Anbindung an Textmodelle auf Vertex AI, Validierung, Fallback.

Die allgemeine Erklärung eines Gefühls ist fest (`beschreibung_standard` je Altersstufe);
das Textmodell schreibt nur den persönlichen Beispielsatz. Gemini-Modelle laufen über
google-genai, Claude-Modelle über AnthropicVertex. Bei jedem Fehler wird das Standardbeispiel
verwendet; der Lauf bricht nicht ab.
"""

from __future__ import annotations

import json
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from ..models import Altersstufe, Emotion, Person
from ..prompts import Kontext, build_text_prompt
from ..render import FONT_REGULAR, Texte, TextTooLongError, fits

log = logging.getLogger("feelings_flashcards.text")

MAX_TOKENS = 600


class TextAntwort(BaseModel):
    """Schema der Modellantwort. Unbekannte Felder sind ein Fehler."""

    model_config = {"extra": "forbid"}

    beispiel: str = Field(min_length=1)

    @field_validator("beispiel")
    @classmethod
    def _glatt(cls, wert: str) -> str:
        wert = " ".join(wert.split())
        if not wert:
            raise ValueError("darf nicht leer sein")
        return wert


class TextAntwortUngueltig(Exception):
    """Die Modellantwort ist kein gültiges JSON nach dem Schema."""


def parse_antwort(roh: str) -> str:
    """Liest den Beispielsatz aus der JSON-Antwort (auch mit Markdown-Zaun) und prüft das
    Schema."""
    text = roh.strip()
    zaun = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if zaun:
        text = zaun.group(1)
    try:
        daten: Any = json.loads(text)
    except json.JSONDecodeError as exc:
        raise TextAntwortUngueltig(f"kein gültiges JSON: {exc.msg}") from None
    try:
        antwort = TextAntwort.model_validate(daten)
    except ValidationError as exc:
        raise TextAntwortUngueltig(f"Schema verletzt: {exc.errors()[0]['msg']}") from None
    return antwort.beispiel


def ist_claude(modell: str) -> bool:
    return "claude" in modell.lower()


class TextProvider(ABC):
    """Liefert die rohe Textantwort des Modells für einen Prompt."""

    modell: str

    @abstractmethod
    def aufruf(self, prompt: str) -> str: ...


class GeminiTextProvider(TextProvider):
    def __init__(self, modell: str, project: str, location: str = "global", client: Any = None):
        self.modell = modell
        if client is None:
            from google import genai

            client = genai.Client(vertexai=True, project=project, location=location)
        self._client = client

    def aufruf(self, prompt: str) -> str:
        from google.genai import types

        antwort = self._client.models.generate_content(
            model=self.modell,
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        return antwort.text or ""


class ClaudeTextProvider(TextProvider):
    def __init__(self, modell: str, project: str, region: str = "global", client: Any = None):
        self.modell = modell
        if client is None:
            from anthropic import AnthropicVertex

            client = AnthropicVertex(project_id=project, region=region)
        self._client = client

    def aufruf(self, prompt: str) -> str:
        antwort = self._client.messages.create(
            model=self.modell,
            max_tokens=MAX_TOKENS,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(b.text for b in antwort.content if getattr(b, "type", "") == "text")


def erstelle_text_provider(modell: str, project: str, location: str) -> TextProvider:
    if ist_claude(modell):
        return ClaudeTextProvider(modell, project, location)
    return GeminiTextProvider(modell, project, location)


@dataclass(frozen=True)
class TextErgebnis:
    texte: Texte
    quelle: str  # "modell" | "kuerzung" | "fallback"
    grund: str = ""


def fallback_beispiel(hinweis: str) -> str:
    """Beispielsatz für den Fallback aus `beispiel_hinweis`.

    Die Karte schreibt „ZUM BEISPIEL“ als Überschrift über die Box; der Satz selbst
    enthält es deshalb nicht noch einmal („, zum Beispiel“ im Hinweis wird zu „, etwa“).
    """
    hinweis = hinweis.strip().rstrip(".")
    hinweis = re.sub(r",?\s*zum Beispiel\b", ", etwa", hinweis, flags=re.IGNORECASE)
    return f"{hinweis[:1].upper()}{hinweis[1:]}."


class TextGenerator:
    """Erzeugt Rückseitentexte mit Fallback.

    max_wiederholungen: Anzahl neuer Versuche bei ungültiger Antwort. Standard 0: kein
        automatischer Neuversuch, wie vereinbart.
    kuerzen: Anzahl Versuche mit Kürzungsauftrag, wenn der Text zu lang ist. Standard 0.
    """

    def __init__(
        self,
        provider: TextProvider,
        font_pfad: Path = FONT_REGULAR,
        settings: Any = None,
        max_wiederholungen: int = 0,
        kuerzen: int = 0,
    ):
        from ..config import lade_print_settings

        self.provider = provider
        self.font_pfad = font_pfad
        self.settings = settings or lade_print_settings()
        self.max_wiederholungen = max_wiederholungen
        self.kuerzen = kuerzen

    def erzeuge(
        self,
        person: Person,
        stufe: Altersstufe,
        emotion: Emotion,
        kontext: Kontext | None = None,
    ) -> TextErgebnis:
        grund = ""
        # 1. Versuch mit Modell (ohne automatische Wiederholung, außer ausdrücklich gesetzt)
        erklaerung = emotion.beschreibung_standard.fuer(stufe.name)
        prompt = build_text_prompt(person, stufe, emotion, kontext)
        for _versuch in range(self.max_wiederholungen + 1):
            try:
                texte = Texte(erklaerung, parse_antwort(self.provider.aufruf(prompt)))
            except TextAntwortUngueltig as exc:
                grund = str(exc)
                log.warning("modell=%s ergebnis=ungueltig (%s)", self.provider.modell, grund)
                continue
            except Exception as exc:  # noqa: BLE001 - Lauf darf nicht abbrechen
                grund = f"{type(exc).__name__}: {exc}"
                log.warning("modell=%s ergebnis=fehler (%s)", self.provider.modell, grund)
                break
            if fits(texte, stufe, self.settings, self.font_pfad):
                log.info("modell=%s ergebnis=ok", self.provider.modell)
                return TextErgebnis(texte, "modell")
            grund = "Text zu lang für die Karte"
            log.warning("modell=%s ergebnis=zu_lang", self.provider.modell)
            break

        # 2. Kürzungsauftrag, nur wenn ausdrücklich erlaubt
        for _ in range(self.kuerzen):
            if grund != "Text zu lang für die Karte":
                break
            kurz_prompt = build_text_prompt(person, stufe, emotion, kontext, kuerzen=True)
            try:
                texte = Texte(erklaerung, parse_antwort(self.provider.aufruf(kurz_prompt)))
            except Exception as exc:  # noqa: BLE001
                grund = f"Kürzung fehlgeschlagen: {type(exc).__name__}: {exc}"
                break
            if fits(texte, stufe, self.settings, self.font_pfad):
                return TextErgebnis(texte, "kuerzung", "Text gekürzt")
            grund = "Kürzung immer noch zu lang"
            break

        # 3. Fallback: feste Erklärung und Standardbeispiel
        standard = self.fallback(emotion, stufe)
        log.warning("fallback fuer %s/%s: %s", emotion.id, stufe.name, grund)
        return TextErgebnis(standard, "fallback", grund)

    def fallback(self, emotion: Emotion, stufe: Altersstufe) -> Texte:
        texte = Texte(
            beschreibung=emotion.beschreibung_standard.fuer(stufe.name),
            beispiel=fallback_beispiel(emotion.beispiel_hinweis),
        )
        if not fits(texte, stufe, self.settings, self.font_pfad):
            raise TextTooLongError(
                f"Auch der Standardtext für {emotion.id}/{stufe.name} passt nicht auf die Karte."
            )
        return texte
