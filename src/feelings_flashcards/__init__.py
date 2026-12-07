"""Feelings Flashcards: Gefühlskarten aus Fotos erzeugen."""

from pathlib import Path

__version__ = "0.1.0"


def webapp_pfad() -> Path:
    """Pfad zum Streamlit-Skript der Web-Oberfläche."""
    return Path(__file__).with_name("webapp.py")
