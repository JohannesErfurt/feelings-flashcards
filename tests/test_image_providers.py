from types import SimpleNamespace as NS

import pytest

from feelings_flashcards.providers.image_base import (
    ImageBlockedError,
    ImageGenerationError,
    ImageProvider,
)
from feelings_flashcards.providers.vertex_gemini import VertexGeminiProvider
from feelings_flashcards.providers.vertex_imagen import VertexImagenProvider

PNG = b"\x89PNG\r\n\x1a\nDATEN"


class FehlerMitCode(Exception):
    def __init__(self, code):
        super().__init__(f"HTTP {code}")
        self.code = code


def gemini_antwort(daten=PNG):
    teil = NS(inline_data=NS(data=daten), text=None)
    return NS(prompt_feedback=None, candidates=[NS(content=NS(parts=[teil]), finish_reason=None)])


class FakeModels:
    def __init__(self, *ergebnisse):
        self.ergebnisse = list(ergebnisse)
        self.aufrufe = []

    def _naechstes(self, **kw):
        self.aufrufe.append(kw)
        e = self.ergebnisse.pop(0)
        if isinstance(e, Exception):
            raise e
        return e

    def generate_content(self, **kw):
        return self._naechstes(**kw)

    def edit_image(self, **kw):
        return self._naechstes(**kw)


def gemini(*ergebnisse, **kw):
    models = FakeModels(*ergebnisse)
    pause = []
    p = VertexGeminiProvider(
        "m", client=NS(models=models), sleep=pause.append, max_wiederholungen=kw.pop("wdh", 3), **kw
    )
    return p, models, pause


def test_ist_imageprovider():
    assert issubclass(VertexGeminiProvider, ImageProvider)
    assert issubclass(VertexImagenProvider, ImageProvider)


def test_gemini_erfolg_mit_referenzbild():
    p, models, _ = gemini(gemini_antwort())
    assert p.generate("prompt", [b"\xff\xd8\xffJPG"], "3:4", seed=7) == PNG
    kw = models.aufrufe[0]
    assert kw["model"] == "m"
    assert len(kw["contents"]) == 2  # Referenzbild + Prompt
    assert kw["config"].seed == 7
    assert kw["config"].image_config.aspect_ratio == "3:4"


def test_gemini_wiederholt_bei_429_und_5xx_mit_wachsender_wartezeit():
    p, models, pause = gemini(FehlerMitCode(429), FehlerMitCode(503), gemini_antwort())
    assert p.generate("x", [], "1:1") == PNG
    assert len(models.aufrufe) == 3
    assert pause == [2.0, 4.0]


def test_gemini_gibt_nach_drei_wiederholungen_auf():
    p, models, pause = gemini(*[FehlerMitCode(500)] * 4)
    with pytest.raises(ImageGenerationError):
        p.generate("x", [], "1:1")
    assert len(models.aufrufe) == 4
    assert pause == [2.0, 4.0, 8.0]


def test_gemini_wiederholt_nicht_bei_400():
    p, models, _ = gemini(FehlerMitCode(400))
    with pytest.raises(ImageGenerationError):
        p.generate("x", [], "1:1")
    assert len(models.aufrufe) == 1


def test_gemini_blockade_durch_prompt_feedback():
    antwort = NS(prompt_feedback=NS(block_reason="PROHIBITED_CONTENT", block_reason_message=None),
                 candidates=[])  # fmt: skip
    p, models, _ = gemini(antwort)
    with pytest.raises(ImageBlockedError, match="PROHIBITED_CONTENT"):
        p.generate("x", [], "1:1")
    assert len(models.aufrufe) == 1  # keine Wiederholung


def test_gemini_text_statt_bild_ist_blockade_mit_begruendung():
    teil = NS(inline_data=None, text="Ich kann keine Bilder von Kindern erzeugen.")
    antwort = NS(prompt_feedback=None, candidates=[NS(content=NS(parts=[teil]),
                 finish_reason=NS(name="IMAGE_SAFETY"))])  # fmt: skip
    p, _, _ = gemini(antwort)
    with pytest.raises(ImageBlockedError, match="IMAGE_SAFETY.*Kindern"):
        p.generate("x", [], "1:1")


def test_imagen_erfolg_und_person_generation_wird_gesetzt(caplog):
    antwort = NS(generated_images=[NS(image=NS(image_bytes=PNG), rai_filtered_reason=None)])
    models = FakeModels(antwort)
    p = VertexImagenProvider("img", client=NS(models=models), person_generation="ALLOW_ADULT")
    with caplog.at_level("INFO", logger="feelings_flashcards.image"):
        assert p.generate("a [1]", [b"x"], "3:4") == PNG
    assert models.aufrufe[0]["config"].person_generation == "ALLOW_ADULT"
    assert "person_generation=ALLOW_ADULT" in caplog.text


def test_imagen_blockade_nennt_rai_grund():
    antwort = NS(generated_images=[NS(image=None, rai_filtered_reason="Gesichter von Kindern")])
    p = VertexImagenProvider("img", client=NS(models=FakeModels(antwort)))
    with pytest.raises(ImageBlockedError, match="Kindern"):
        p.generate("a [1]", [b"x"], "3:4")


def test_imagen_wiederholt_bei_503():
    antwort = NS(generated_images=[NS(image=NS(image_bytes=PNG), rai_filtered_reason=None)])
    models = FakeModels(FehlerMitCode(503), antwort)
    pause = []
    p = VertexImagenProvider(
        "img", client=NS(models=models), sleep=pause.append, max_wiederholungen=3
    )
    assert p.generate("a [1]", [b"x"], "3:4") == PNG
    assert pause == [2.0]


def test_protokoll_enthaelt_modell_dauer_ergebnis(caplog):
    p, _, _ = gemini(gemini_antwort())
    with caplog.at_level("INFO", logger="feelings_flashcards.image"):
        p.generate("x", [], "1:1")
    assert "modell=m" in caplog.text
    assert "ergebnis=ok" in caplog.text
    assert "dauer=" in caplog.text


def test_standard_ist_keine_automatische_wiederholung():
    models = FakeModels(FehlerMitCode(429), gemini_antwort())
    p = VertexGeminiProvider("m", client=NS(models=models), sleep=lambda s: None)
    with pytest.raises(ImageGenerationError):
        p.generate("x", [], "1:1")
    assert len(models.aufrufe) == 1  # genau ein Aufruf, derselbe Prompt wird nicht erneut gesendet
