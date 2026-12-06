import pytest
from typer.testing import CliRunner

from feelings_flashcards.cli import app
from feelings_flashcards.settings import VARIABLEN, Settings, SettingsError, load_settings
from feelings_flashcards.vertex_check import ANMELDUNG_HINWEIS, uebersetze_fehler

SETTINGS = Settings("proj", "global", "bild-modell", "text-modell")


@pytest.fixture
def leere_umgebung(monkeypatch, tmp_path):
    for name in VARIABLEN:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)  # keine fremde .env finden


def test_fehlende_variablen_werden_genannt(leere_umgebung, monkeypatch):
    monkeypatch.setenv("VERTEX_AI_PROJECT_ID", "proj")
    with pytest.raises(SettingsError) as info:
        load_settings(dotenv_pfad=None)
    meldung = str(info.value)
    assert "VERTEX_AI_IMAGE_MODEL" in meldung
    assert "VERTEX_AI_TEXT_MODEL" in meldung
    assert "VERTEX_AI_PROJECT_ID" not in meldung
    assert ".env" in meldung


def test_settings_aus_dotenv(leere_umgebung, tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        "VERTEX_AI_PROJECT_ID=p1\nVERTEX_AI_LOCATION=global\n"
        "VERTEX_AI_IMAGE_MODEL=bild\nVERTEX_AI_TEXT_MODEL=text\n",
        encoding="utf-8",
    )
    assert load_settings(dotenv_pfad=env) == Settings("p1", "global", "bild", "text")


def test_anmeldung_fehlt_nennt_gcloud():
    class DefaultCredentialsError(Exception):
        pass

    fehler = uebersetze_fehler(DefaultCredentialsError("x"), "Bild", SETTINGS)
    assert "gcloud auth application-default login" in str(fehler)
    assert ANMELDUNG_HINWEIS in str(fehler)


def test_claude_nicht_aktiviert_nennt_model_garden():
    class NotFoundError(Exception):
        pass

    claude = Settings("proj", "global", "bild-modell", "claude-sonnet-x")
    fehler = uebersetze_fehler(NotFoundError("404 model not found"), "Text", claude)
    assert "Model Garden" in str(fehler)
    assert "nicht aktiviert" in str(fehler)


def test_gemini_textmodell_nicht_gefunden_nennt_variable():
    class NotFound(Exception):
        pass

    fehler = uebersetze_fehler(NotFound("404 not found"), "Text", SETTINGS)
    assert "VERTEX_AI_TEXT_MODEL" in str(fehler)
    assert "Model Garden" not in str(fehler)


def test_check_vertex_ohne_einstellungen(leere_umgebung):
    ergebnis = CliRunner().invoke(app, ["check-vertex"])
    assert ergebnis.exit_code == 1
    assert "VERTEX_AI_PROJECT_ID" in ergebnis.output


def test_cli_hilfe_und_check_config():
    runner = CliRunner()
    assert runner.invoke(app, ["--help"]).exit_code == 0
    ergebnis = runner.invoke(app, ["check-config"])
    assert ergebnis.exit_code == 0, ergebnis.output
    assert "32 Gefühle" in ergebnis.output
