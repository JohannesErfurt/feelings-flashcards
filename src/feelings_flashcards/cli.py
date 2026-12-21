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
from .layout import baue_bogen_pdf, kalibrier_pdf, testkarte
from .providers.bild import erstelle_bild_provider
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


DATENSCHUTZ = (
    "Datenschutz: Die Fotos werden zur Bilderzeugung an Google Vertex AI gesendet (Region aus "
    "VERTEX_AI_LOCATION, Standard 'global', d. h. Verarbeitung auch außerhalb der EU möglich). "
    "Verwende nur Fotos von Personen, die eingewilligt haben – bei Kindern die "
    "Erziehungsberechtigten."
)


def _lade_lauf(pfad: Path):
    """Liest lauf.yaml; relative Fotopfade gelten relativ zum Ordner der YAML-Datei."""
    from .config import lade_run

    run = lade_run(pfad)
    for person in run.personen:
        if not person.foto.is_absolute():
            person.foto = (pfad.parent / person.foto).resolve()
    return run


def _frage_freigabe(nr: int, bild: Path) -> str:
    typer.echo(f"\nReferenzfigur von Person {nr}: {bild}")
    while True:
        antwort = typer.prompt("[f]reigeben, [n]eu erzeugen, [a]bbrechen", default="f").lower()
        wahl = {"f": "freigeben", "n": "neu", "a": "abbrechen"}.get(antwort[:1])
        if wahl:
            return wahl


@app.command(help=f"Erzeugt einen Kartensatz aus lauf.yaml (kostet API-Aufrufe).\n\n{DATENSCHUTZ}")
def create(
    lauf: Annotated[Path, typer.Argument(help="YAML mit Personen und Stil (examples/lauf.yaml).")],
    lauf_id: Annotated[
        str | None, typer.Option(help="Name des Laufordners (Standard: Dateiname der YAML).")
    ] = None,
    ausgabe: Annotated[Path, typer.Option(help="Basisordner für Läufe.")] = Path("output"),
    yes: Annotated[
        bool, typer.Option("--yes", "-y", help="Referenzfiguren ohne Rückfrage freigeben.")
    ] = False,
    regenerate: Annotated[
        list[str] | None,
        typer.Option("--regenerate", help="Nur diese Karte (Gefühls-ID) neu erzeugen; mehrfach."),
    ] = None,
    parallel: Annotated[int, typer.Option(help="Gleichzeitige Bildanfragen.", min=1)] = 1,
    pause: Annotated[float, typer.Option(help="Feste Pause (s) zwischen Bildanfragen.")] = 60.0,
    weiter_bei_fehler: Annotated[
        bool,
        typer.Option(
            help="Bei einem Fehler die übrigen Karten weiter erzeugen statt stoppen "
            "(Blockaden stoppen nie; blockierte Bilder bekommen automatisch 2 andere Prompts)."
        ),
    ] = False,
    fotos_loeschen: Annotated[
        bool, typer.Option(help="Zuschnitte der Fotos nach dem Lauf löschen.")
    ] = False,
) -> None:
    from . import pipeline as pl
    from .fotos import FotoFehler
    from .providers.text import TextGenerator, erstelle_text_provider

    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    try:
        run = _lade_lauf(lauf)
        ordner = pl.lauf_ordner(ausgabe, lauf_id or lauf.stem)
        settings = load_settings()
        style = lade_style(run.stil)
        gefuehle = lade_emotion_set(run.gefuehle_set)
        druck = lade_print_settings()
    except (ConfigError, SettingsError, pl.LaufFehler) as exc:
        _fehler(str(exc))
    typer.echo(DATENSCHUTZ)
    typer.echo(f"Lauf: {ordner} · Stil: {style.name} · {len(run.personen)} Person(en)")

    letzte_stufe = ""

    def fortschritt(stufe: str, aktuell: int, gesamt: int, text: str) -> None:
        nonlocal letzte_stufe
        if stufe != letzte_stufe:
            typer.secho(f"\n== {stufe} ==", bold=True)
            letzte_stufe = stufe
        typer.echo(f"  {stufe} {aktuell}/{gesamt}: {text}")

    pipeline = pl.Pipeline(
        run,
        ordner,
        erstelle_bild_provider(settings),
        TextGenerator(
            erstelle_text_provider(settings.text_model, settings.project_id, settings.location),
            settings=druck,
        ),
        style,
        gefuehle,
        druck,
        pause_s=pause,
        parallel=parallel,
        weiter_bei_fehler=weiter_bei_fehler,
        freigabe=None if yes else _frage_freigabe,
        fortschritt=fortschritt,
    )
    try:
        erg = pipeline.ausfuehren(regenerate or ())
    except (FotoFehler, pl.LaufFehler) as exc:
        _fehler(str(exc))
    except pl.LaufAbgebrochen as exc:
        _fehler(f"{exc} Der Zwischenstand bleibt in {ordner}.")
    finally:
        if fotos_loeschen and pl.loesche_fotos(ordner):
            typer.echo(f"Zuschnitte gelöscht ({ordner / 'fotos'}). Deine Originalfotos bleiben.")

    typer.echo(f"\nAnfragen: {erg.bild_aufrufe} Bilder, {erg.text_aufrufe} Texte.")
    if erg.standardtexte:
        typer.echo(f"Standardtext verwendet für: {', '.join(erg.standardtexte)}")
    if erg.gestoppt:
        typer.secho(f"Gestoppt, keine weiteren Anfragen: {erg.gestoppt}", fg=typer.colors.YELLOW)
    if not erg.fertig:
        zeilen = "\n".join(f"  {eid}: {grund}" for eid, grund in erg.fehlend.items())
        _fehler(f"Kein PDF: {len(erg.fehlend)} Karte(n) fehlen:\n{zeilen}")
    typer.secho(f"Fertig: {erg.pdf}", fg=typer.colors.GREEN)
    typer.echo("Beidseitig, Spiegelung an der langen Kante, 100 % drucken.")


@app.command()
def purge(
    lauf_id: Annotated[str, typer.Argument(help="Lauf-ID (Ordnername unter output/).")],
    ausgabe: Annotated[Path, typer.Option(help="Basisordner für Läufe.")] = Path("output"),
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Ohne Rückfrage löschen.")] = False,
) -> None:
    """Löscht einen kompletten Lauf: Zuschnitte, Referenzen, Bilder, Texte, Karten, PDF."""
    from . import pipeline as pl

    try:
        ordner = pl.lauf_ordner(ausgabe, lauf_id)
    except pl.LaufFehler as exc:
        _fehler(str(exc))
    if not ordner.exists():
        _fehler(f"Lauf nicht gefunden: {ordner}")
    if not yes:
        typer.confirm(f"{ordner} komplett und endgültig löschen?", abort=True)
    try:
        pl.purge(ordner)
    except pl.LaufFehler as exc:
        _fehler(str(exc))
    typer.echo(f"Gelöscht: {ordner}")


WEB_ADRESSE = "127.0.0.1"  # nur dieser Rechner; nicht im Netzwerk erreichbar


def web_befehl(port: int) -> list[str]:
    from . import webapp_pfad

    return [
        sys.executable, "-m", "streamlit", "run", str(webapp_pfad()),
        "--server.address", WEB_ADRESSE,
        "--server.port", str(port),
        "--server.headless", "false",
        "--browser.serverAddress", "localhost",
        "--browser.gatherUsageStats", "false",
        "--client.toolbarMode", "minimal",
    ]  # fmt: skip


@app.command(help=f"Startet die Web-Oberfläche auf http://localhost (nur dieser Rechner).\n\n"
                  f"{DATENSCHUTZ}")  # fmt: skip
def web(
    port: Annotated[int, typer.Option(help="Port.")] = 8501,
    probe: Annotated[
        bool, typer.Option(help="Probemodus: Platzhalterbilder, keine Anfragen an Vertex AI.")
    ] = False,
) -> None:
    import subprocess

    umgebung = dict(os.environ)
    if probe:
        umgebung["FLASHCARDS_PROBEMODUS"] = "1"
        typer.echo("Probemodus: Es wird nichts an Vertex AI gesendet.")
    typer.echo(f"Oberfläche: http://localhost:{port}  (Beenden mit Strg+C)")
    try:
        raise typer.Exit(subprocess.call(web_befehl(port), env=umgebung))
    except KeyboardInterrupt:
        raise typer.Exit(0) from None


@app.command()
def calibrate(
    ausgabe: Annotated[Path, typer.Option(help="PDF-Datei.")] = Path("output/kalibrierung.pdf"),
    mit_korrektur: Annotated[
        bool,
        typer.Option(help="Rückseite mit dem Versatz aus print.yaml zeichnen (zur Kontrolle)."),
    ] = False,
) -> None:
    """Kalibrierseite (vorne und hinten) zum Messen des Drucker-Versatzes."""
    try:
        settings = lade_print_settings()
    except ConfigError as exc:
        _fehler(str(exc))
    kalibrier_pdf(settings, ausgabe, mit_korrektur=mit_korrektur)
    zusatz = (
        f" Rückseite mit Korrektur x={settings.versatz_x_mm:+.2f} mm, "
        f"y={settings.versatz_y_mm:+.2f} mm."
        if mit_korrektur
        else ""
    )
    typer.echo(f"Kalibrierseite: {ausgabe}. Beidseitig, lange Kante, 100 % drucken.{zusatz}")


@app.command()
def testbogen(
    ausgabe: Annotated[Path, typer.Option(help="PDF-Datei.")] = Path("output/testbogen.pdf"),
) -> None:
    """Testbogen mit 32 nummerierten Platzhalterkarten (16 Seiten) für den Testdruck."""
    try:
        settings = lade_print_settings()
    except ConfigError as exc:
        _fehler(str(exc))
    vorne = [testkarte(settings, nr, "vorne") for nr in range(1, 33)]
    hinten = [testkarte(settings, nr, "hinten") for nr in range(1, 33)]
    baue_bogen_pdf(vorne, hinten, settings, ausgabe)
    typer.echo(f"Testbogen: {ausgabe}. Beidseitig, lange Kante, 100 % drucken.")


if __name__ == "__main__":
    app()
