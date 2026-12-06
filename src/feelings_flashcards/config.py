"""Laden und Validieren der YAML-Konfiguration mit verständlichen Fehlermeldungen."""

from __future__ import annotations

import os
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

from .models import Altersstufe, EmotionSet, PrintSettings, Run, Style


class ConfigError(Exception):
    """Fehler in einer Konfigurationsdatei. Die Meldung ist für Menschen gedacht."""


def config_dir() -> Path:
    """Ordner `config/`; per Umgebungsvariable FLASHCARDS_CONFIG_DIR überschreibbar."""
    override = os.environ.get("FLASHCARDS_CONFIG_DIR")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[2] / "config"


def _format_fehler(pfad: Path, fehler: ValidationError) -> str:
    zeilen = []
    for e in fehler.errors():
        feld = ".".join(str(teil) for teil in e["loc"]) or "(ganze Datei)"
        meldung = e["msg"].removeprefix("Value error, ")
        zeilen.append(f"{pfad.name}: Feld '{feld}': {meldung}")
    return "\n".join(zeilen)


def lade_yaml(pfad: Path) -> object:
    pfad = Path(pfad)
    try:
        text = pfad.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfigError(f"{pfad.name}: Datei nicht gefunden ({pfad}).") from None
    except OSError as exc:
        raise ConfigError(f"{pfad.name}: Datei nicht lesbar ({exc}).") from None
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        ort = f" (Zeile {mark.line + 1}, Spalte {mark.column + 1})" if mark else ""
        problem = getattr(exc, "problem", None) or str(exc)
        raise ConfigError(f"{pfad.name}: Ungültiges YAML{ort}: {problem}") from None


def lade_modell[T: BaseModel](pfad: Path, modell: type[T]) -> T:
    pfad = Path(pfad)
    daten = lade_yaml(pfad)
    if daten is None:
        raise ConfigError(f"{pfad.name}: Die Datei ist leer.")
    try:
        return modell.model_validate(daten)
    except ValidationError as exc:
        raise ConfigError(_format_fehler(pfad, exc)) from None


def lade_emotion_set(name: str = "standard_32", verzeichnis: Path | None = None) -> EmotionSet:
    basis = verzeichnis or config_dir()
    return lade_modell(basis / "emotions" / f"{name}.yaml", EmotionSet)


def lade_style(style_id: str, verzeichnis: Path | None = None) -> Style:
    basis = verzeichnis or config_dir()
    return lade_modell(basis / "styles" / f"{style_id}.yaml", Style)


def lade_alle_styles(verzeichnis: Path | None = None) -> dict[str, Style]:
    basis = verzeichnis or config_dir()
    stile: dict[str, Style] = {}
    for pfad in sorted((basis / "styles").glob("*.yaml")):
        stil = lade_modell(pfad, Style)
        if stil.id != pfad.stem:
            raise ConfigError(
                f"{pfad.name}: Feld 'id': Die ID '{stil.id}' muss dem Dateinamen "
                f"'{pfad.stem}' entsprechen."
            )
        stile[stil.id] = stil
    return stile


class _AltersstufenDatei(BaseModel):
    stufen: list[Altersstufe]


def lade_altersstufen(pfad: Path | None = None) -> list[Altersstufe]:
    pfad = pfad or config_dir() / "altersstufen.yaml"
    datei = lade_modell(pfad, _AltersstufenDatei)
    _pruefe_lueckenlos(pfad, datei.stufen)
    return datei.stufen


def _pruefe_lueckenlos(pfad: Path, stufen: Iterable[Altersstufe]) -> None:
    """Die Stufen müssen ohne Lücke und Überlappung aneinander anschließen."""
    sortiert = sorted(stufen, key=lambda s: s.alter_von)
    for vorher, nachher in zip(sortiert, sortiert[1:], strict=False):
        if vorher.alter_bis is None or vorher.alter_bis + 1 != nachher.alter_von:
            raise ConfigError(
                f"{pfad.name}: Feld 'stufen': '{vorher.name}' und '{nachher.name}' "
                "schließen nicht lückenlos aneinander an."
            )
    if sortiert and sortiert[-1].alter_bis is not None:
        raise ConfigError(
            f"{pfad.name}: Feld 'stufen': Die oberste Stufe muss nach oben offen sein "
            "(alter_bis weglassen)."
        )


def lade_print_settings(pfad: Path | None = None) -> PrintSettings:
    return lade_modell(pfad or config_dir() / "print.yaml", PrintSettings)


def lade_run(pfad: Path) -> Run:
    return lade_modell(pfad, Run)


@lru_cache(maxsize=1)
def standard_altersstufen() -> tuple[Altersstufe, ...]:
    return tuple(lade_altersstufen())
