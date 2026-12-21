import base64
from types import SimpleNamespace as NS

import pytest

from feelings_flashcards.providers.bild import erstelle_bild_provider
from feelings_flashcards.providers.image_base import ImageBlockedError, ImageGenerationError
from feelings_flashcards.providers.openai_image import (
    HOCHFORMAT,
    QUADRAT,
    QUERFORMAT,
    OpenAIImageProvider,
    groesse_fuer,
    ist_openai_bildmodell,
)
from feelings_flashcards.providers.vertex_gemini import VertexGeminiProvider
from feelings_flashcards.settings import Settings, SettingsError, load_settings

PNG = b"\x89PNG\r\n\x1a\nDATEN"
JPG = b"\xff\xd8\xffJPEG"


def antwort(daten=PNG):
    return NS(data=[NS(b64_json=base64.b64encode(daten).decode())])


class FakeImages:
    def __init__(self, *ergebnisse):
        self.ergebnisse = list(ergebnisse)
        self.edit_aufrufe, self.generate_aufrufe = [], []

    def _naechstes(self):
        e = self.ergebnisse.pop(0)
        if isinstance(e, Exception):
            raise e
        return e

    def edit(self, **kw):
        self.edit_aufrufe.append(kw)
        return self._naechstes()

    def generate(self, **kw):
        self.generate_aufrufe.append(kw)
        return self._naechstes()


def provider(*ergebnisse, **kw):
    images = FakeImages(*ergebnisse)
    return OpenAIImageProvider("gpt-image-2.6-flare", client=NS(images=images), **kw), images


class ApiFehler(Exception):
    def __init__(self, status_code=None, code=None):
        super().__init__(f"HTTP {status_code} {code}")
        self.status_code = status_code
        self.code = code


@pytest.mark.parametrize(
    ("modell", "erwartet"),
    [
        ("gpt-image-2.6-flare", True),
        ("GPT-Image-1", True),
        ("dall-e-3", True),
        ("openai/gpt-image-2.6-flare", True),
        ("gemini-nano-banana-2.1", False),
        ("imagen-4", False),
    ],
)
def test_erkennt_openai_modelle(modell, erwartet):
    assert ist_openai_bildmodell(modell) is erwartet


def test_seitenverhaeltnis_wird_auf_feste_groessen_abgebildet():
    assert groesse_fuer("3:4") == HOCHFORMAT
    assert groesse_fuer("2:3") == HOCHFORMAT
    assert groesse_fuer("4:3") == QUERFORMAT
    assert groesse_fuer("1:1") == QUADRAT
    assert groesse_fuer("unsinn") == QUADRAT


def test_mit_referenz_nutzt_edit_und_liefert_bild():
    p, images = provider(antwort())
    assert p.generate("Prompt", [JPG, PNG], "3:4", seed=7) == PNG
    kw = images.edit_aufrufe[0]
    assert kw["model"] == "gpt-image-2.6-flare" and kw["size"] == HOCHFORMAT
    assert kw["prompt"] == "Prompt" and kw["n"] == 1
    assert [d[0] for d in kw["image"]] == ["referenz_1.jpg", "referenz_2.png"]
    assert "seed" not in kw
    assert not images.generate_aufrufe


def test_ohne_referenz_nutzt_generate():
    p, images = provider(antwort())
    assert p.generate("Prompt", [], "1:1") == PNG
    assert images.generate_aufrufe and not images.edit_aufrufe


def test_praefix_openai_wird_entfernt():
    p = OpenAIImageProvider("openai/gpt-image-2.6-flare", client=NS(images=FakeImages()))
    assert p.modell == "gpt-image-2.6-flare"


def test_moderation_wird_als_blockade_gemeldet():
    p, _ = provider(ApiFehler(400, "moderation_blocked"))
    with pytest.raises(ImageBlockedError, match="moderation_blocked"):
        p.generate("Prompt", [PNG], "3:4")


def test_quota_fehler_wird_erkannt_und_nicht_wiederholt():
    p, images = provider(ApiFehler(429, "rate_limit_exceeded"), antwort())
    with pytest.raises(ImageGenerationError) as info:
        p.generate("Prompt", [PNG], "3:4")
    assert info.value.ist_quota
    assert len(images.edit_aufrufe) == 1  # keine automatische Wiederholung


def test_leere_antwort_gilt_als_kein_bild():
    p, _ = provider(NS(data=[]))
    with pytest.raises(ImageBlockedError, match="kein Bild"):
        p.generate("Prompt", [PNG], "3:4")


def _settings(modell, key=""):
    return Settings("projekt", "global", modell, "gemini-text", key)


def test_fabrik_waehlt_anbieter_nach_modellname(monkeypatch):
    import feelings_flashcards.providers.openai_image as oi

    monkeypatch.setattr(
        oi.OpenAIImageProvider,
        "__init__",
        lambda self, modell, api_key=None, **_: setattr(self, "modell", modell),
    )
    assert isinstance(erstelle_bild_provider(_settings("gpt-image-2.6-flare", "k")),
                      OpenAIImageProvider)  # fmt: skip
    gemini = erstelle_bild_provider(_settings("gemini-nano-banana-2.1"))
    assert isinstance(gemini, VertexGeminiProvider)


def test_openai_modell_verlangt_api_schluessel(monkeypatch, tmp_path):
    leer = tmp_path / ".env"
    leer.write_text("")
    for name, wert in {
        "VERTEX_AI_PROJECT_ID": "p",
        "VERTEX_AI_LOCATION": "global",
        "VERTEX_AI_IMAGE_MODEL": "gpt-image-2.6-flare",
        "VERTEX_AI_TEXT_MODEL": "gemini-text",
    }.items():
        monkeypatch.setenv(name, wert)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(SettingsError, match="OPENAI_API_KEY"):
        load_settings(dotenv_pfad=leer)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert load_settings(dotenv_pfad=leer).openai_api_key == "sk-test"
