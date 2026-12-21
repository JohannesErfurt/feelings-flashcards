import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from feelings_flashcards.config import lade_altersstufen, lade_emotion_set, lade_print_settings
from feelings_flashcards.models import Person
from feelings_flashcards.prompts import Kontext, build_text_prompt
from feelings_flashcards.providers.text import (
    ClaudeTextProvider,
    GeminiTextProvider,
    TextAntwortUngueltig,
    TextGenerator,
    TextProvider,
    erstelle_text_provider,
    fallback_beispiel,
    parse_antwort,
)
from feelings_flashcards.render import FONT_REGULAR, fits

STUFEN = {s.name: s for s in lade_altersstufen()}
KITA = STUFEN["kita"]
PERSON = Person(foto=Path("x.jpg"), alter=5, geschlecht="weiblich")
EMOTION = lade_emotion_set().nach_id("wuetend")
SETTINGS = lade_print_settings()


class Skript(TextProvider):
    """Liefert der Reihe nach Antworten oder wirft Ausnahmen."""

    modell = "skript"

    def __init__(self, *ablauf):
        self.ablauf = list(ablauf)
        self.aufrufe = []

    def aufruf(self, prompt):
        self.aufrufe.append(prompt)
        a = self.ablauf.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


def gut(beispiel="Zum Beispiel, wenn ich den Turm baue und er umfällt."):
    return json.dumps({"beispiel": beispiel}, ensure_ascii=False)


def gen(provider, **kw):
    return TextGenerator(provider, FONT_REGULAR, SETTINGS, **kw)


# --- T3.2 Prompts ------------------------------------------------------------


@pytest.mark.parametrize(
    ("stufe", "regel"),
    [
        ("kita", "genau einen Satz, höchstens 12 Wörter"),
        ("grundschule", "genau einen Satz, höchstens 15 Wörter"),
        ("jugendliche", "genau einen Satz, höchstens 20 Wörter"),
        ("erwachsene", "genau einen Satz, höchstens 25 Wörter"),
    ],
)
def test_prompt_nutzt_regeln_der_altersstufe(stufe, regel):
    p = build_text_prompt(PERSON, STUFEN[stufe], EMOTION)
    assert regel in p and "Ich-Form" in p and stufe in p


def test_prompt_nennt_feste_erklaerung_und_verlangt_nur_beispiel():
    p = build_text_prompt(PERSON, KITA, EMOTION)
    assert EMOTION.beschreibung_standard.fuer("kita") in p
    assert "nicht wiederholen" in p and "Zum Beispiel, wenn ich" in p


def test_prompt_haelt_hobbys_und_umfeld_zurueck():
    p = build_text_prompt(PERSON, KITA, EMOTION, Kontext(hobbys=("Fußball",), umfeld="schule"))
    assert "nie mehr als eines" in p and 'nicht "in der Schule"' in p


def test_prompt_enthaelt_hobbys_und_umfeld():
    p = build_text_prompt(PERSON, KITA, EMOTION, Kontext(hobbys=("Fußball",), umfeld="schule"))
    assert "Fußball" in p and "Schule" in p


def test_prompt_verlangt_json_und_keine_wertung():
    p = build_text_prompt(PERSON, KITA, EMOTION)
    assert '{"beispiel": "..."}' in p and '"beschreibung"' not in p and "nicht als falsch" in p


def test_kuerzungsauftrag_steht_im_prompt():
    assert "deutlich kürzer" in build_text_prompt(PERSON, KITA, EMOTION, kuerzen=True)


# --- T3.1 Anbindung und Schema -------------------------------------------------


def test_parse_antwort_akzeptiert_markdown_zaun():
    beispiel = parse_antwort("```json\n" + gut() + "\n```")
    assert beispiel == "Zum Beispiel, wenn ich den Turm baue und er umfällt."


@pytest.mark.parametrize(
    "roh",
    [
        "kein json",
        json.dumps({"text": "a"}),  # fehlt beispiel
        json.dumps({"beschreibung": "a", "beispiel": "b"}),  # extra Feld
        json.dumps({"beispiel": "  "}),  # leer
    ],
)
def test_ungueltige_antwort_wird_erkannt(roh):
    with pytest.raises(TextAntwortUngueltig):
        parse_antwort(roh)


def test_gueltige_antwort_wird_verwendet():
    ergebnis = gen(Skript(gut())).erzeuge(PERSON, KITA, EMOTION)
    assert ergebnis.quelle == "modell"
    assert ergebnis.texte.beschreibung == EMOTION.beschreibung_standard.fuer("kita")
    assert ergebnis.texte.beispiel == "Zum Beispiel, wenn ich den Turm baue und er umfällt."


def test_gemini_provider_nutzt_json_modus():
    class Models:
        def __init__(self):
            self.kw = None

        def generate_content(self, **kw):
            self.kw = kw
            return NS(text=gut())

    models = Models()
    p = GeminiTextProvider("gemini-4-hydrogen", "proj", client=NS(models=models))
    assert p.aufruf("prompt") == gut()
    assert models.kw["config"].response_mime_type == "application/json"


def test_claude_provider_ruft_messages_auf():
    class Messages:
        def __init__(self):
            self.kw = None

        def create(self, **kw):
            self.kw = kw
            return NS(content=[NS(type="text", text=gut())])

    client = NS(messages=Messages())
    p = ClaudeTextProvider("claude-sonnet-x", "proj", client=client)
    assert p.aufruf("prompt") == gut()
    assert client.messages.kw["model"] == "claude-sonnet-x"


def test_provider_wahl_nach_modellname():
    assert isinstance(erstelle_text_provider("gemini-4-hydrogen", "p", "global"),
                      GeminiTextProvider)  # fmt: skip


# --- T3.1 Fallback -------------------------------------------------------------


def test_ungueltiges_json_fuehrt_zu_fallback_ohne_wiederholung():
    p = Skript("kein json")
    ergebnis = gen(p).erzeuge(PERSON, KITA, EMOTION)
    assert ergebnis.quelle == "fallback"
    assert len(p.aufrufe) == 1  # keine automatische Wiederholung
    assert "kein gültiges JSON" in ergebnis.grund


def test_fehler_des_dienstes_fuehrt_zu_fallback():
    p = Skript(RuntimeError("503 Dienst nicht erreichbar"))
    ergebnis = gen(p).erzeuge(PERSON, KITA, EMOTION)
    assert ergebnis.quelle == "fallback"
    assert "503" in ergebnis.grund
    assert len(p.aufrufe) == 1


def test_fallback_nutzt_standardtext_und_beispielhinweis():
    p = Skript(RuntimeError("x"))
    ergebnis = gen(p).erzeuge(PERSON, KITA, EMOTION)
    assert ergebnis.texte.beschreibung == EMOTION.beschreibung_standard.fuer("kita")
    assert EMOTION.beispiel_hinweis in ergebnis.texte.beispiel


def test_fallback_beispiel_ohne_doppeltes_zum_beispiel():
    assert fallback_beispiel("nach einem langen Tag") == "Zum Beispiel: nach einem langen Tag."
    assert (
        fallback_beispiel("Vorfreude, zum Beispiel auf Geburtstag")
        == "Vorfreude, zum Beispiel auf Geburtstag."
    )
    assert fallback_beispiel("etwas Schönes, zum Beispiel ein Spiel") == (
        "Etwas Schönes, zum Beispiel ein Spiel."
    )
    for emotion in lade_emotion_set().gefuehle:
        assert fallback_beispiel(emotion.beispiel_hinweis).lower().count("zum beispiel") <= 1


def test_wiederholung_nur_wenn_ausdruecklich_gesetzt():
    p = Skript("kein json", gut())
    ergebnis = gen(p, max_wiederholungen=1).erzeuge(PERSON, KITA, EMOTION)
    assert ergebnis.quelle == "modell" and len(p.aufrufe) == 2


# --- T3.2 Länge ----------------------------------------------------------------


def test_zu_langer_text_wird_ohne_kuerzung_durch_fallback_ersetzt():
    lang = " ".join(["Wort"] * 500)
    p = Skript(gut(beispiel=lang))
    ergebnis = gen(p).erzeuge(PERSON, KITA, EMOTION)
    assert ergebnis.quelle == "fallback"
    assert len(p.aufrufe) == 1


def test_kuerzung_einmal_mit_kuerzungsauftrag():
    lang = " ".join(["Wort"] * 500)
    p = Skript(gut(beispiel=lang), gut())
    ergebnis = gen(p, kuerzen=1).erzeuge(PERSON, KITA, EMOTION)
    assert ergebnis.quelle == "kuerzung"
    assert "deutlich kürzer" in p.aufrufe[1]


def test_fallback_passt_fuer_alle_gefuehle_und_stufen():
    g = gen(Skript())
    for emotion in lade_emotion_set().gefuehle:
        for stufe in STUFEN.values():
            texte = g.fallback(emotion, stufe)
            assert fits(texte, stufe, SETTINGS, FONT_REGULAR), (emotion.id, stufe.name)
