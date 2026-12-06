"""Spike für Meilenstein M1: Referenzfigur und Gefühle je Foto, Stil und Modell erzeugen,
Ergebnisse als Bilder, Übersicht und CSV festhalten. Blockierte Anfragen brechen nichts ab."""

from __future__ import annotations

import csv
import io
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image
from pydantic import BaseModel

from .models import Emotion, Person, Style
from .prompts import build_emotion_prompt, build_reference_prompt
from .providers.image_base import ImageBlockedError, ImageGenerationError, ImageProvider

SPIKE_GEFUEHLE = ("froehlich", "traurig", "wuetend")
SEITENVERHAELTNIS = "3:4"
CSV_SPALTEN = [
    "modell", "foto", "stil", "bild", "ergebnis", "dauer_s", "bytes", "begruendung",
]  # fmt: skip


class SpikeFoto(BaseModel):
    datei: Path
    alter: int
    geschlecht: str

    def person(self) -> Person:
        return Person(foto=self.datei, alter=self.alter, geschlecht=self.geschlecht)

    @property
    def name(self) -> str:
        return self.datei.stem


@dataclass
class Zeile:
    modell: str
    foto: str
    stil: str
    bild: str
    ergebnis: str  # ok | blockiert | fehler
    dauer_s: float
    bytes: int = 0
    begruendung: str = ""


@dataclass
class SpikeErgebnis:
    zeilen: list[Zeile] = field(default_factory=list)

    def schreibe_csv(self, pfad: Path) -> None:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        with pfad.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(CSV_SPALTEN)
            for z in self.zeilen:
                w.writerow([z.modell, z.foto, z.stil, z.bild, z.ergebnis, f"{z.dauer_s:.1f}",
                            z.bytes, z.begruendung])  # fmt: skip


def sicherer_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text)


def _erzeuge(
    ergebnis: SpikeErgebnis,
    provider: ImageProvider,
    modell: str,
    foto: str,
    stil: str,
    bild: str,
    prompt: str,
    referenzen: list[bytes],
    ziel: Path,
) -> bytes | None:
    start = time.monotonic()
    zeile = Zeile(modell, foto, stil, bild, "ok", 0.0)
    daten = None
    try:
        daten = provider.generate(prompt, referenzen, SEITENVERHAELTNIS)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(daten)
        zeile.bytes = len(daten)
    except ImageBlockedError as exc:
        zeile.ergebnis, zeile.begruendung = "blockiert", exc.begruendung
    except ImageGenerationError as exc:
        zeile.ergebnis, zeile.begruendung = "fehler", str(exc)
    zeile.dauer_s = time.monotonic() - start
    ergebnis.zeilen.append(zeile)
    return daten


def uebersicht(bilder: list[tuple[str, bytes | None]], ziel: Path, hoehe: int = 512) -> None:
    """Alle Bilder nebeneinander; fehlende (blockierte) Bilder als graue Fläche."""
    kacheln = []
    for _, daten in bilder:
        if daten:
            with Image.open(io.BytesIO(daten)) as b:
                b = b.convert("RGB")
                kacheln.append(b.resize((round(b.width * hoehe / b.height), hoehe)))
        else:
            kacheln.append(Image.new("RGB", (hoehe * 3 // 4, hoehe), (200, 200, 200)))
    breite = sum(k.width for k in kacheln)
    blatt = Image.new("RGB", (breite, hoehe), "white")
    x = 0
    for k in kacheln:
        blatt.paste(k, (x, 0))
        x += k.width
    ziel.parent.mkdir(parents=True, exist_ok=True)
    blatt.save(ziel)


def _referenz_und_gefuehle(
    ergebnis: SpikeErgebnis,
    provider: ImageProvider,
    modell: str,
    foto: SpikeFoto,
    stil: Style,
    gefuehle: list[Emotion],
    basis: Path,
    foto_bytes: bytes,
) -> list[tuple[str, bytes | None]]:
    person = foto.person()
    ordner = basis / sicherer_name(modell) / foto.name / stil.id
    bilder: list[tuple[str, bytes | None]] = []
    ref = _erzeuge(ergebnis, provider, modell, foto.name, stil.id, "referenz",
                   build_reference_prompt(stil, person), [foto_bytes],
                   ordner / "referenz.png")  # fmt: skip
    bilder.append(("referenz", ref))
    for g in gefuehle:
        if ref is None:  # ohne Referenz keine Gefühle, aber als blockiert vermerkt
            ergebnis.zeilen.append(
                Zeile(modell, foto.name, stil.id, g.id, "fehler", 0.0, 0, "Referenz fehlt")
            )
            bilder.append((g.id, None))
            continue
        bilder.append((g.id, _erzeuge(
            ergebnis, provider, modell, foto.name, stil.id, g.id,
            build_emotion_prompt(stil, person, g), [ref], ordner / f"{g.id}.png",
        )))  # fmt: skip
    uebersicht(bilder, ordner / "uebersicht.png")
    return bilder


def run_spike(
    provider: ImageProvider,
    fotos: list[SpikeFoto],
    stile: list[Style],
    gefuehle: list[Emotion],
    ausgabe: Path,
    zwei_personen_stil: Style | None = None,
    ergebnis: SpikeErgebnis | None = None,
) -> SpikeErgebnis:
    """Je Foto × Stil: Referenz + Gefühle. Dazu optional ein Lauf mit den ersten zwei Fotos
    im selben Stil (Referenzen nebeneinander)."""
    ergebnis = ergebnis or SpikeErgebnis()
    modell = provider.modell
    for foto in fotos:
        foto_bytes = foto.datei.read_bytes()
        for stil in stile:
            _referenz_und_gefuehle(
                ergebnis, provider, modell, foto, stil, gefuehle, ausgabe, foto_bytes
            )
    if zwei_personen_stil and len(fotos) >= 2:
        paar = []
        for foto in fotos[:2]:
            bilder = _referenz_und_gefuehle(
                ergebnis, provider, modell, foto, zwei_personen_stil, gefuehle[:1],
                ausgabe / "zweipersonen", foto.datei.read_bytes(),
            )  # fmt: skip
            paar.extend((f"{foto.name}_{n}", d) for n, d in bilder)
        uebersicht(paar, ausgabe / sicherer_name(modell) / "zweipersonen_uebersicht.png")
    return ergebnis
