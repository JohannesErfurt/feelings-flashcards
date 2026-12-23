"""Pydantic-Modelle für Konfiguration und Läufe."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ANZAHL_GEFUEHLE = 32
MIN_PERSONEN = 1
MAX_PERSONEN = 8
MIN_ALTER = 2

AltersstufeName = Literal["kita", "grundschule", "jugendliche", "erwachsene"]
ALTERSSTUFEN_NAMEN: tuple[AltersstufeName, ...] = (
    "kita",
    "grundschule",
    "jugendliche",
    "erwachsene",
)


class _Strikt(BaseModel):
    """Basis: unbekannte Felder (z. B. ein „name“ bei Person) sind ein Fehler."""

    model_config = ConfigDict(extra="forbid")


class Geschlecht(StrEnum):
    MAENNLICH = "maennlich"
    WEIBLICH = "weiblich"
    DIVERS = "divers"


class Umfeld(StrEnum):
    KITA = "kita"
    SCHULE = "schule"
    FAMILIE = "familie"
    ARBEIT = "arbeit"


class Person(_Strikt):
    """Eine abgebildete Person. Es gibt bewusst kein Namensfeld; identifiziert wird
    sie über ihre Position im Lauf (Person 1 … 8)."""

    foto: Path
    alter: int
    geschlecht: Geschlecht
    # Optional, für passendere Beispielsätze auf den Karten dieser Person
    hobbys: list[str] = Field(default_factory=list)
    umfeld: Umfeld | None = None

    @field_validator("alter")
    @classmethod
    def _alter_pruefen(cls, wert: int) -> int:
        if wert < MIN_ALTER:
            raise ValueError(
                f"Das Alter muss mindestens {MIN_ALTER} Jahre betragen (angegeben: {wert})."
            )
        if wert > 120:
            raise ValueError(f"Das Alter {wert} ist nicht plausibel.")
        return wert


class Altersstufe(_Strikt):
    name: AltersstufeName
    alter_von: int = Field(ge=MIN_ALTER)
    alter_bis: int | None = None  # None = nach oben offen
    max_saetze: int = Field(ge=1)
    max_woerter_pro_satz: int = Field(ge=1)
    beispiel_max_woerter: int = Field(ge=1)
    perspektive: str
    schriftgroesse_pt: float = Field(gt=0)
    stilhinweise: str

    @model_validator(mode="after")
    def _bereich_pruefen(self) -> Altersstufe:
        if self.alter_bis is not None and self.alter_bis < self.alter_von:
            raise ValueError("alter_bis darf nicht kleiner sein als alter_von.")
        return self


class BeschreibungStandard(_Strikt):
    """Standardtext je Altersstufe (Fallback und Ausgangspunkt)."""

    kita: str
    grundschule: str
    jugendliche: str
    erwachsene: str

    @field_validator("*")
    @classmethod
    def _bereinigen(cls, wert: str) -> str:
        wert = " ".join(wert.split())
        if not wert:
            raise ValueError("Der Text darf nicht leer sein.")
        return wert

    def fuer(self, stufe: AltersstufeName) -> str:
        return getattr(self, stufe)


class Emotion(_Strikt):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    adjektiv: str = Field(min_length=1)
    gruppe: Literal["grundgefuehle", "sozial", "zustaende", "komplex"]
    farbe: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")  # Randfarbe der Karte
    pose: str = Field(min_length=1)  # englisch, für den Bild-Prompt
    beschreibung_standard: BeschreibungStandard
    beispiel_hinweis: str = Field(min_length=1)

    @field_validator("pose", "beispiel_hinweis")
    @classmethod
    def _glatt(cls, wert: str) -> str:
        return " ".join(wert.split())


class EmotionSet(_Strikt):
    name: str
    gefuehle: list[Emotion]

    @model_validator(mode="after")
    def _pruefen(self) -> EmotionSet:
        if len(self.gefuehle) != ANZAHL_GEFUEHLE:
            raise ValueError(
                f"Ein Gefühls-Set muss genau {ANZAHL_GEFUEHLE} Gefühle enthalten, "
                f"gefunden: {len(self.gefuehle)}."
            )
        ids = [g.id for g in self.gefuehle]
        doppelt = sorted({i for i in ids if ids.count(i) > 1})
        if doppelt:
            raise ValueError(f"Gefühls-IDs müssen eindeutig sein, doppelt: {', '.join(doppelt)}.")
        return self

    def nach_id(self, emotion_id: str) -> Emotion:
        for gefuehl in self.gefuehle:
            if gefuehl.id == emotion_id:
                return gefuehl
        raise KeyError(emotion_id)


class Style(_Strikt):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=1)
    prompt: str = Field(min_length=1)  # Prompt-Baustein (englisch)
    negativ: str = Field(min_length=1)  # Negativ-Hinweise
    hintergrund: str = Field(min_length=1)  # einfarbig hell

    @field_validator("prompt", "negativ", "hintergrund")
    @classmethod
    def _glatt(cls, wert: str) -> str:
        return " ".join(wert.split())


class Run(_Strikt):
    """Ein Lauf: 1 bis 8 Personen, ein Stil, ein Gefühls-Set, optionale Angaben."""

    personen: list[Person] = Field(min_length=MIN_PERSONEN, max_length=MAX_PERSONEN)
    stil: str = "3d"  # Standard: 3D animated, wenn nichts gewählt ist
    gefuehle_set: str = "standard_32"
    # Vorgabe für Personen ohne eigene Angabe (Hobbys und Umfeld je für sich)
    hobbys: list[str] = Field(default_factory=list)
    umfeld: Umfeld | None = None
    # Manuelle Umzuweisung einzelner Karten: {gefühl_id: person_nr (1 … n)}
    zuweisungen: dict[str, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _zuweisungen_pruefen(self) -> Run:
        for eid, nr in self.zuweisungen.items():
            if not 1 <= nr <= len(self.personen):
                raise ValueError(
                    f"Zuweisung '{eid}': Person {nr} gibt es nicht (1 bis {len(self.personen)})."
                )
        return self


class Duplex(StrEnum):
    LANGE_KANTE = "lange_kante"
    KURZE_KANTE = "kurze_kante"


class PrintSettings(_Strikt):
    karte_breite_mm: float = Field(default=80, gt=0)
    karte_hoehe_mm: float = Field(default=120, gt=0)
    bild_hoehe_mm: float = Field(default=95, gt=0)
    beschnitt_mm: float = Field(default=2, ge=0)
    dpi: int = Field(default=300, ge=72)
    schnittmarken: bool = True
    duplex: Duplex = Duplex.LANGE_KANTE
    # Versatzkorrektur nur für Rückseiten, in mm
    versatz_x_mm: float = 0
    versatz_y_mm: float = 0

    @model_validator(mode="after")
    def _pruefen(self) -> PrintSettings:
        if self.bild_hoehe_mm >= self.karte_hoehe_mm:
            raise ValueError("bild_hoehe_mm muss kleiner sein als karte_hoehe_mm.")
        return self
