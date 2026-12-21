"""Prüfung des Vertex-AI-Zugangs (Bild und Text) mit verständlichen Fehlermeldungen."""

from __future__ import annotations

from pathlib import Path

from .settings import Settings

TESTBILD_PROMPT = "A single red balloon on a plain white background, simple flat illustration."
TESTTEXT_PROMPT = "Antworte mit genau einem kurzen deutschen Satz, der 'Hallo' enthält."

ANMELDUNG_HINWEIS = (
    "Keine Google-Anmeldung gefunden. Führe einmalig aus:\n"
    "  gcloud auth application-default login\n"
    "(oder setze GOOGLE_APPLICATION_CREDENTIALS auf eine Service-Account-Datei)."
)


class VertexCheckError(Exception):
    """Ein Vertex-Test ist fehlgeschlagen. Die Meldung sagt, was zu tun ist."""


def uebersetze_fehler(exc: Exception, bereich: str, settings: Settings) -> VertexCheckError:
    """Macht aus technischen Ausnahmen eine Meldung mit Handlungshinweis."""
    name = type(exc).__name__
    text = str(exc)
    klein = text.lower()

    if name in {"DefaultCredentialsError", "RefreshError"} or "default credentials" in klein:
        return VertexCheckError(f"{bereich}: {ANMELDUNG_HINWEIS}")

    if bereich == "Text" and ist_claude(settings.text_model):
        if name in {"NotFoundError", "PermissionDeniedError"} or "not found" in klein:
            return VertexCheckError(
                f"Text: Claude ist im Projekt '{settings.project_id}' nicht aktiviert oder das "
                f"Modell '{settings.text_model}' ist hier nicht verfügbar "
                f"(Region '{settings.location}').\n"
                "Aktiviere das Claude-Modell im Model Garden der Google Cloud Console "
                "(Vertex AI > Model Garden > Claude > Aktivieren) und prüfe "
                "VERTEX_AI_TEXT_MODEL. Bis dahin greifen die Standardtexte."
            )
    elif name in {"NotFound", "PermissionDenied", "ClientError"} and (
        "404" in text or "403" in text or "not found" in klein or "permission" in klein
    ):
        modell = settings.image_model if bereich == "Bild" else settings.text_model
        variable = "VERTEX_AI_IMAGE_MODEL" if bereich == "Bild" else "VERTEX_AI_TEXT_MODEL"
        return VertexCheckError(
            f"{bereich}: Das Modell '{modell}' wurde nicht gefunden oder der Zugriff ist "
            f"verweigert (Projekt '{settings.project_id}', Region '{settings.location}').\n"
            f"Prüfe {variable}, die Region und ob die Vertex-AI-API aktiviert ist."
        )

    return VertexCheckError(f"{bereich}: {name}: {text}")


def teste_bild(settings: Settings, ausgabe: Path) -> Path:
    """Erzeugt ein Testbild ohne Personenbezug und speichert es als PNG/Bilddatei."""
    from .providers.openai_image import OpenAIImageProvider, ist_openai_bildmodell

    if ist_openai_bildmodell(settings.image_model):
        try:
            provider = OpenAIImageProvider(settings.image_model, api_key=settings.openai_api_key)
            daten = provider.generate(TESTBILD_PROMPT, [], "1:1")
        except Exception as exc:  # noqa: BLE001 - wird verständlich weitergereicht
            raise VertexCheckError(
                f"Bild (OpenAI, {settings.image_model}): {exc}\n"
                "Prüfe OPENAI_API_KEY und ob das Modell für deine Organisation freigeschaltet ist."
            ) from exc
        ausgabe.mkdir(parents=True, exist_ok=True)
        ziel = ausgabe / "testbild.png"
        ziel.write_bytes(daten)
        return ziel
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            vertexai=True, project=settings.project_id, location=settings.location
        )
        if "imagen" in settings.image_model.lower():
            antwort = client.models.generate_images(
                model=settings.image_model,
                prompt=TESTBILD_PROMPT,
                config=types.GenerateImagesConfig(number_of_images=1),
            )
            daten = antwort.generated_images[0].image.image_bytes
        else:
            antwort = client.models.generate_content(
                model=settings.image_model,
                contents=TESTBILD_PROMPT,
                config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
            )
            daten = next(
                (
                    teil.inline_data.data
                    for kandidat in (antwort.candidates or [])
                    for teil in (kandidat.content.parts or [])
                    if teil.inline_data and teil.inline_data.data
                ),
                None,
            )
    except Exception as exc:  # noqa: BLE001 - wird übersetzt weitergereicht
        raise uebersetze_fehler(exc, "Bild", settings) from exc

    if not daten:
        raise VertexCheckError(
            "Bild: Das Modell hat kein Bild geliefert (evtl. vom Sicherheitsfilter blockiert "
            "oder kein Bildmodell). Prüfe VERTEX_AI_IMAGE_MODEL."
        )
    ausgabe.mkdir(parents=True, exist_ok=True)
    ziel = ausgabe / "testbild.png"
    ziel.write_bytes(daten)
    return ziel


def ist_claude(modell: str) -> bool:
    return "claude" in modell.lower()


def teste_text(settings: Settings) -> str:
    """Holt eine kurze Testantwort vom Textmodell (Claude über Anthropic, sonst Gemini)."""
    try:
        if ist_claude(settings.text_model):
            from anthropic import AnthropicVertex

            client = AnthropicVertex(project_id=settings.project_id, region=settings.location)
            antwort = client.messages.create(
                model=settings.text_model,
                max_tokens=64,
                messages=[{"role": "user", "content": TESTTEXT_PROMPT}],
            )
            text = "".join(b.text for b in antwort.content if getattr(b, "type", "") == "text")
        else:
            from google import genai

            client = genai.Client(
                vertexai=True, project=settings.project_id, location=settings.location
            )
            antwort = client.models.generate_content(
                model=settings.text_model, contents=TESTTEXT_PROMPT
            )
            text = antwort.text or ""
    except Exception as exc:  # noqa: BLE001 - wird übersetzt weitergereicht
        raise uebersetze_fehler(exc, "Text", settings) from exc
    if not text.strip():
        raise VertexCheckError("Text: Das Modell hat eine leere Antwort geliefert.")
    return text.strip()
