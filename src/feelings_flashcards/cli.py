"""Kommandozeile: `flashcards`."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated

import typer

from . import __version__
from .config import (
    ConfigError,
    lade_alle_styles,
    lade_altersstufen,
    lade_emotion_set,
    lade_print_settings,
)
from .settings import SettingsError, load_settings
from .vertex_check import VertexCheckError, teste_bild, teste_text

for _strom in (sys.stdout, sys.stderr):  # Umlaute auch in der Windows-Konsole
    if hasattr(_strom, "reconfigure"):
        _strom.reconfigure(encoding="utf-8", errors="replace")

app = typer.Typer(help="Gefühlskarten aus Fotos erzeugen (Vertex AI).", no_args_is_help=True)


def _fehler(meldung: str) -> None:
    typer.secho(meldung, fg=typer.colors.RED, err=True)
    raise typer.Exit(1)


@app.command()
def version() -> None:
    """Zeigt die Version."""
    typer.echo(__version__)


@app.command("check-config")
def check_config() -> None:
    """Prüft alle Konfigurationsdateien (Gefühle, Stile, Altersstufen, Druck)."""
    try:
        gefuehle = lade_emotion_set()
        stile = lade_alle_styles()
        stufen = lade_altersstufen()
        lade_print_settings()
    except ConfigError as exc:
        _fehler(str(exc))
    typer.echo(
        f"OK: {len(gefuehle.gefuehle)} Gefühle, {len(stile)} Stile, {len(stufen)} Altersstufen."
    )


@app.command("check-vertex")
def check_vertex(
    ausgabe: Annotated[Path, typer.Option(help="Ordner für das Testbild.")] = Path("output/check"),
) -> None:
    """Prüft den Vertex-AI-Zugang: Testbild (ohne Personenbezug) und Testantwort des Textmodells."""
    try:
        settings = load_settings()
    except SettingsError as exc:
        _fehler(str(exc))
    typer.echo(
        f"Projekt {settings.project_id}, Region {settings.location}\n"
        f"Bildmodell: {settings.image_model}\nTextmodell: {settings.text_model}"
    )
    ergebnisse: list[str] = []
    try:
        ziel = teste_bild(settings, ausgabe)
        typer.secho(f"Bild OK: {ziel}", fg=typer.colors.GREEN)
    except VertexCheckError as exc:
        ergebnisse.append(str(exc))
    try:
        antwort = teste_text(settings)
        typer.secho(f"Text OK: {antwort}", fg=typer.colors.GREEN)
    except VertexCheckError as exc:
        ergebnisse.append(str(exc))
    if ergebnisse:
        _fehler("\n\n".join(ergebnisse))


if __name__ == "__main__":
    app()
