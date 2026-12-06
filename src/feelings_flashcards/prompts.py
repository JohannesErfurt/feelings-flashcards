"""Prompt-Bausteine für Referenzfigur und Gefühlsbilder (Bild-Prompts sind englisch)."""

from __future__ import annotations

from .models import Emotion, Geschlecht, Person, Style


def person_beschreibung(person: Person) -> str:
    """z. B. "5-year-old girl", "34-year-old man", "11-year-old child"."""
    kind = person.alter < 18
    if person.geschlecht is Geschlecht.MAENNLICH:
        wort = "boy" if kind else "man"
    elif person.geschlecht is Geschlecht.WEIBLICH:
        wort = "girl" if kind else "woman"
    else:
        wort = "child" if kind else "person"
    return f"{person.alter}-year-old {wort}"


def build_reference_prompt(style: Style, person: Person) -> str:
    """Prompt für die Referenzfigur: Ganzkörper, neutraler Ausdruck. Das Foto kommt als
    Referenzbild mit."""
    beschreibung = person_beschreibung(person)
    return (
        f"Create one illustrated character based on the person in the reference photo, as a "
        f"{beschreibung}. Keep the face, hairstyle, hair color, skin tone and age of the "
        f"person recognizable, but draw them as an illustrated character. "
        f"Style: {style.prompt}. "
        f"Full body, standing straight, facing the viewer, relaxed arms, neutral calm facial "
        f"expression, simple everyday clothes in friendly colors. "
        f"Background: {style.hintergrund} "
        f"No text, no letters, no watermark. Avoid: {style.negativ}."
    )


def build_emotion_prompt(style: Style, person: Person, emotion: Emotion) -> str:
    """Prompt für ein Gefühlsbild; die Referenzfigur der Person kommt als Referenzbild mit."""
    beschreibung = person_beschreibung(person)
    return (
        f"Draw the exact same character as in the reference image, a {beschreibung}: same "
        f"face, same hairstyle, same clothes, same colors, same illustration style. "
        f"The character clearly shows one strong, easily readable emotion through facial "
        f"expression and body language: {emotion.pose}. "
        f"Style: {style.prompt}. "
        f"Show the character from head to knees, centered, large in the frame. "
        f"Background: {style.hintergrund} "
        f"No text, no letters, no speech bubbles, no watermark. Avoid: {style.negativ}."
    )
