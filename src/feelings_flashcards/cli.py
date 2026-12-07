"""Kommandozeile: `flashcards`."""

from __future__ import annotations

import logging
import os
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
    lade_style,
    lade_yaml,
)
from .layout import baue_bogen_pdf, kalibrier_pdf, platzhalter_karte
from .providers.vertex_gemini import VertexGeminiProvider
from .providers.vertex_imagen import VertexImagenProvider
from .settings import SettingsError, load_settings
from .spike import SPIKE_GEFUEHLE, SpikeAbbruch, SpikeFoto, run_spike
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


@app.command()
def spike(
    konfig: Annotated[Path, typer.Argument(help="YAML mit den Spike-Fotos (examples/spike.yaml).")],
    stile: Annotated[str, typer.Option(help="Stil-IDs, kommagetrennt.")] = "aquarell,vektor",
    modelle: Annotated[str, typer.Option(help="gemini, imagen oder beide.")] = "gemini,imagen",
    ausgabe: Annotated[Path, typer.Option(help="Ausgabeordner.")] = Path("output/spike"),
    pause: Annotated[float, typer.Option(help="Feste Pause in Sekunden vor jedem Bild.")] = 60.0,
    zwei_personen: Annotated[
        bool, typer.Option(help="Zusätzlich den Zwei-Personen-Lauf im ersten Stil.")
    ] = True,
) -> None:
    """M1-Spike: Referenzfigur + 3 Gefühle je Foto, Stil und Modell (kostet API-Aufrufe)."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        settings = load_settings()
        daten = lade_yaml(konfig)
        fotos = [SpikeFoto.model_validate(f) for f in (daten or {}).get("fotos", [])]
        stil_liste = [lade_style(s.strip()) for s in stile.split(",") if s.strip()]
        gefuehle = [lade_emotion_set().nach_id(i) for i in SPIKE_GEFUEHLE]
    except (ConfigError, SettingsError) as exc:
        _fehler(str(exc))
    except ValueError as exc:
        _fehler(f"{konfig.name}: {exc}")
    if not fotos:
        _fehler(f"{konfig.name}: Keine Fotos unter 'fotos' angegeben.")
    for foto in fotos:
        if not foto.datei.exists():
            _fehler(f"{konfig.name}: Foto nicht gefunden: {foto.datei}")

    provider_liste = []
    gewaehlt = {m.strip() for m in modelle.split(",")}
    if "gemini" in gewaehlt:
        provider_liste.append(
            VertexGeminiProvider(settings.image_model, settings.project_id, settings.location)
        )
    if "imagen" in gewaehlt:
        imagen = os.environ.get("VERTEX_AI_IMAGEN_MODEL", "").strip()
        if not imagen:
            _fehler(
                "Für den Imagen-Lauf fehlt VERTEX_AI_IMAGEN_MODEL in der .env "
                "(optional VERTEX_AI_IMAGEN_LOCATION, Standard us-central1). "
                "Oder nur Gemini testen: --modelle gemini"
            )
        provider_liste.append(
            VertexImagenProvider(
                imagen,
                settings.project_id,
                os.environ.get("VERTEX_AI_IMAGEN_LOCATION", "us-central1"),
                person_generation=os.environ.get("VERTEX_AI_PERSON_GENERATION", "ALLOW_ALL"),
            )
        )
    bilder = len(provider_liste) * len(fotos) * len(stil_liste) * (1 + len(gefuehle))
    typer.echo(f"{bilder} Bilder (+ Zwei-Personen-Lauf) werden erzeugt ...")
    from .spike import SpikeErgebnis

    csv_datei = ausgabe / f"ergebnisse_{'_'.join(s.id for s in stil_liste)}.csv"
    ergebnis = SpikeErgebnis(pause_s=pause, csv_pfad=csv_datei)
    try:
        for provider in provider_liste:
            run_spike(provider, fotos, stil_liste, gefuehle, ausgabe,
                      zwei_personen_stil=stil_liste[0] if zwei_personen else None,
                      ergebnis=ergebnis)  # fmt: skip
    except SpikeAbbruch as exc:
        ergebnis.schreibe_csv(csv_datei)
        _fehler(
            f"Abgebrochen beim ersten Fehler, nichts wurde wiederholt:\n  {exc}\n"
            f"Bisher erzeugt: {sum(z.ergebnis == 'ok' for z in ergebnis.zeilen)} Bilder. "
            f"Tabelle: {csv_datei}"
        )
    ergebnis.schreibe_csv(csv_datei)
    ok = sum(z.ergebnis in ("ok", "vorhanden") for z in ergebnis.zeilen)
    typer.echo(f"Fertig: {ok}/{len(ergebnis.zeilen)} ok. Tabelle: {csv_datei}")
    offen = [z for z in ergebnis.zeilen if z.ergebnis not in ("ok", "vorhanden")]
    if offen:
        typer.echo("Nicht erzeugt (nichts wurde wiederholt, erst Rücksprache):")
        for z in offen:
            typer.echo(f"  {z.foto}/{z.stil}/{z.bild}: {z.ergebnis}")


@app.command()
def calibrate(
    ausgabe: Annotated[Path, typer.Option(help="PDF-Datei.")] = Path("output/kalibrierung.pdf"),
) -> None:
    """Kalibrierseite (vorne und hinten) zum Messen des Drucker-Versatzes."""
    try:
        settings = lade_print_settings()
    except ConfigError as exc:
        _fehler(str(exc))
    kalibrier_pdf(settings, ausgabe)
    typer.echo(f"Kalibrierseite: {ausgabe}. Beidseitig, lange Kante, 100 % drucken.")


@app.command()
def testbogen(
    ausgabe: Annotated[Path, typer.Option(help="PDF-Datei.")] = Path("output/testbogen.pdf"),
) -> None:
    """Testbogen mit 32 farbigen Platzhalterkarten (16 Seiten) für den Testdruck."""
    try:
        settings = lade_print_settings()
    except ConfigError as exc:
        _fehler(str(exc))
    vorne = [platzhalter_karte(settings, "#d9534f") for _ in range(32)]
    hinten = [platzhalter_karte(settings, "#5b8fd9") for _ in range(32)]
    baue_bogen_pdf(vorne, hinten, settings, ausgabe)
    typer.echo(f"Testbogen: {ausgabe}. Beidseitig, lange Kante, 100 % drucken.")


if __name__ == "__main__":
    app()
