"""Altersstufen: Zuordnung Alter → Stufe."""

from __future__ import annotations

from collections.abc import Sequence

from .config import standard_altersstufen
from .models import MIN_ALTER, Altersstufe


class AlterNichtUnterstuetztError(ValueError):
    """Das Alter liegt außerhalb des unterstützten Bereichs."""


def altersstufe_fuer(alter: int, stufen: Sequence[Altersstufe] | None = None) -> Altersstufe:
    """Liefert die Altersstufe für ein Alter in Jahren (aus config/altersstufen.yaml)."""
    if alter < MIN_ALTER:
        raise AlterNichtUnterstuetztError(
            f"Ein Alter von {alter} Jahren wird nicht unterstützt: "
            f"Die Karten sind für Personen ab {MIN_ALTER} Jahren gedacht."
        )
    for stufe in stufen if stufen is not None else standard_altersstufen():
        if alter >= stufe.alter_von and (stufe.alter_bis is None or alter <= stufe.alter_bis):
            return stufe
    raise AlterNichtUnterstuetztError(f"Für das Alter {alter} gibt es keine Altersstufe.")
