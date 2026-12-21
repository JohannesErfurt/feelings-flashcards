"""`flashcards create` und `purge` über die CLI, Dienste gemockt (T4.5, T4.6, T4.7)."""

import pytest
import yaml
from PIL import Image
from pypdf import PdfReader
from test_pipeline import POSE, BildMock, TextMock, ein_gesicht
from typer.testing import CliRunner

from feelings_flashcards import cli
from feelings_flashcards import pipeline as pl
from feelings_flashcards.fotos import pruefe_und_zuschneiden
from feelings_flashcards.models import PrintSettings
from feelings_flashcards.providers.image_base import ImageBlockedError
from feelings_flashcards.settings import Settings

runner = CliRunner()


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    fotos = tmp_path / "fotos"
    fotos.mkdir()
    for i in (1, 2):
        Image.new("RGB", (1200, 1600), (90 + i * 40, 120, 140)).save(fotos / f"p{i}.jpg")
    lauf = tmp_path / "familie.yaml"
    lauf.write_text(
        yaml.safe_dump(
            {
                "personen": [
                    {"foto": "fotos/p1.jpg", "alter": 6, "geschlecht": "weiblich"},
                    {"foto": "fotos/p2.jpg", "alter": 35, "geschlecht": "divers"},
                ],
                "stil": "vektor",
                "zuweisungen": {"wuetend": 2},
            }
        ),
        encoding="utf-8",
    )
    zustand = {"bild": BildMock(), "text": TextMock()}
    monkeypatch.setattr(
        cli, "load_settings", lambda: Settings("projekt", "global", "mock-bild", "mock-text")
    )
    monkeypatch.setattr(cli, "erstelle_bild_provider", lambda *a, **k: zustand["bild"])
    monkeypatch.setattr(
        "feelings_flashcards.providers.text.erstelle_text_provider",
        lambda *a, **k: zustand["text"],
    )
    monkeypatch.setattr(cli, "lade_print_settings", lambda: PrintSettings(dpi=100))
    monkeypatch.setattr(
        pl, "pruefe_und_zuschneiden", lambda p, nr, e: pruefe_und_zuschneiden(p, nr, ein_gesicht)
    )
    zustand["lauf"] = lauf
    zustand["ausgabe"] = tmp_path / "output"
    return zustand


def _create(u, *extra):
    args = ["create", str(u["lauf"]), "--ausgabe", str(u["ausgabe"]), "--pause", "0", *extra]
    return runner.invoke(cli.app, args)


def test_create_erzeugt_pdf_und_einzelbilder(umgebung):
    erg = _create(umgebung, "--yes")
    assert erg.exit_code == 0, erg.output
    ordner = umgebung["ausgabe"] / "familie"
    assert len(PdfReader(ordner / "gefuehlskarten.pdf").pages) == 16
    assert len(list((ordner / "karten").glob("*.png"))) == 64
    assert "Bilder 32/32" in erg.output and "Datenschutz" in erg.output
    assert str(ordner / "gefuehlskarten.pdf") in erg.output
    assert pl.lade_manifest(ordner).karten["wuetend"].person == 2


def test_create_fragt_nach_freigabe(umgebung):
    erg = runner.invoke(
        cli.app,
        ["create", str(umgebung["lauf"]), "--ausgabe", str(umgebung["ausgabe"]),
         "--pause", "0"],
        input="n\nf\nf\n",
    )  # fmt: skip
    assert erg.exit_code == 0, erg.output
    assert umgebung["bild"].anzahl("reference photo") == 3


def test_create_abbrechen(umgebung):
    erg = runner.invoke(
        cli.app,
        ["create", str(umgebung["lauf"]), "--ausgabe", str(umgebung["ausgabe"]), "--pause", "0"],
        input="a\n",
    )
    assert erg.exit_code == 1 and "Abgebrochen" in erg.output


def test_create_regenerate(umgebung):
    assert _create(umgebung, "--yes").exit_code == 0
    umgebung["bild"] = BildMock()
    umgebung["text"] = TextMock()
    erg = _create(umgebung, "--yes", "--regenerate", "froehlich")
    assert erg.exit_code == 0, erg.output
    assert umgebung["bild"].anzahl() == 1 and len(umgebung["text"].aufrufe) == 1


def test_create_meldet_fehlende_karten_ohne_pdf(umgebung):
    from feelings_flashcards.prompts import _kurze_pose

    # blockiert mit allen drei Prompt-Fassungen
    umgebung["bild"] = BildMock([(_kurze_pose(POSE["traurig"]), ImageBlockedError("SAFETY"))])
    erg = _create(umgebung, "--yes")
    assert erg.exit_code == 1
    assert "Kein PDF" in erg.output and "traurig" in erg.output
    assert not (umgebung["ausgabe"] / "familie" / "gefuehlskarten.pdf").exists()


def test_create_fotos_loeschen(umgebung):
    assert _create(umgebung, "--yes", "--fotos-loeschen").exit_code == 0
    ordner = umgebung["ausgabe"] / "familie"
    assert not (ordner / "fotos").exists() and (ordner / "referenzen").exists()
    assert (umgebung["lauf"].parent / "fotos" / "p1.jpg").exists()


def test_purge(umgebung):
    assert _create(umgebung, "--yes").exit_code == 0
    ordner = umgebung["ausgabe"] / "familie"
    erg = runner.invoke(cli.app, ["purge", "familie", "--ausgabe", str(umgebung["ausgabe"])],
                        input="n\n")  # fmt: skip
    assert erg.exit_code != 0 and ordner.exists()
    erg = runner.invoke(cli.app, ["purge", "familie", "--ausgabe", str(umgebung["ausgabe"]),
                                  "--yes"])  # fmt: skip
    assert erg.exit_code == 0 and not ordner.exists()


def test_purge_lehnt_pfade_ab(umgebung):
    erg = runner.invoke(cli.app, ["purge", "../x", "--ausgabe", str(umgebung["ausgabe"]), "-y"])
    assert erg.exit_code == 1
