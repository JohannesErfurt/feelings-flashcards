"""Prompt-Bausteine für Referenzfigur und Gefühlsbilder (Bild-Prompts sind englisch)."""

from __future__ import annotations

from dataclasses import dataclass

from .models import Altersstufe, Emotion, Geschlecht, Person, Style


def person_beschreibung(person: Person) -> str:
    """z. B. "5-year-old girl", "34-year-old man", "11-year-old child"."""
    kind = person.alter < 18
    if person.geschlecht is Geschlecht.MAENNLICH:
        wort = "boy" if kind else "man"
    elif person.geschlecht is Geschlecht.WEIBLICH:
        wort = "girl" if kind else "woman"
    else:
        wort = "child" if kind else "person"
    return f"{person.alter}-year-old {wort}"


def build_reference_prompt(style: Style, person: Person) -> str:
    """Prompt für die Referenzfigur: Ganzkörper, neutraler Ausdruck. Das Foto kommt als
    Referenzbild mit."""
    beschreibung = person_beschreibung(person)
    return (
        f"Create one illustrated character based on the person in the reference photo, as a "
        f"{beschreibung}. Keep the face, hairstyle, hair color, skin tone and age of the "
        f"person recognizable, but draw them as an illustrated character. "
        f"Style: {style.prompt}. "
        f"Full body, standing straight, facing the viewer, relaxed arms, neutral calm facial "
        f"expression, simple everyday clothes in friendly colors. "
        f"Background: {style.hintergrund} "
        f"No text, no letters, no watermark. Avoid: {style.negativ}."
    )


# Andere Fassungen des Gefühlsbild-Prompts für ein Bild, das Google blockiert hat. Ein
# blockierter Prompt wird nie noch einmal gesendet; stattdessen kommt die nächste Fassung.
MAX_PROMPT_FASSUNG = 2


def _kurze_pose(pose: str, teile: int = 2) -> str:
    """Die ersten Merkmale der Pose, z. B. "shy expression, eyes looking down"."""
    return ", ".join(t.strip() for t in pose.split(",")[:teile] if t.strip())


def build_emotion_prompt(style: Style, person: Person, emotion: Emotion, fassung: int = 0) -> str:
    """Prompt für ein Gefühlsbild; die Referenzfigur der Person kommt als Referenzbild mit.

    fassung 0 ist der normale Prompt; 1 und 2 sind anders aufgebaute Fassungen für den Fall,
    dass Google ein Bild blockiert (betonen eine eigene Figur, 2 beschreibt die Pose knapper).
    """
    beschreibung = person_beschreibung(person)
    if not 0 <= fassung <= MAX_PROMPT_FASSUNG:
        raise ValueError(f"Unbekannte Prompt-Fassung {fassung}.")
    if fassung == 1:
        return (
            f"Illustration of an original character: the {beschreibung} from the reference "
            f"image, with the same face, hair, clothes and colors. The character is an original "
            f"design and does not resemble any existing film, game or franchise character. "
            f"Feeling shown through face and posture: {emotion.pose}. "
            f"Rendering: {style.prompt}. "
            f"Framing: head to knees, centered. "
            f"Background: {style.hintergrund} "
            f"No text, no watermark. Avoid: {style.negativ}."
        )
    if fassung == 2:
        return (
            f"An original illustrated character, the {beschreibung} from the reference image "
            f"(same face, hair and clothes), clearly showing one feeling: "
            f"{_kurze_pose(emotion.pose)}. "
            f"Rendering: {style.prompt}. "
            f"Head to knees, centered. "
            f"Background: {style.hintergrund} "
            f"Avoid: {style.negativ}, text, watermark."
        )
    return (
        f"Draw the exact same character as in the reference image, a {beschreibung}: same "
        f"face, same hairstyle, same clothes, same colors, same illustration style. "
        f"The character clearly shows one strong, easily readable emotion through facial "
        f"expression and body language: {emotion.pose}. "
        f"Style: {style.prompt}. "
        f"Show the character from head to knees, centered, large in the frame. "
        f"Background: {style.hintergrund} "
        f"No text, no letters, no speech bubbles, no watermark. Avoid: {style.negativ}."
    )


UMFELD_TEXT = {"kita": "Kita", "schule": "Schule", "familie": "Familie", "arbeit": "Arbeit"}
GESCHLECHT_TEXT = {
    "maennlich": "männlich",
    "weiblich": "weiblich",
    "divers": "divers (neutral formulieren)",
}


@dataclass(frozen=True)
class Kontext:
    """Optionale Angaben zur Person: Hobbys und Umfeld für passendere Beispiele."""

    hobbys: tuple[str, ...] = ()
    umfeld: str | None = None


def build_text_prompt(
    person: Person,
    stufe: Altersstufe,
    emotion: Emotion,
    kontext: Kontext | None = None,
    kuerzen: bool = False,
) -> str:
    """Prompt für den persönlichen Beispielsatz der Rückseite: JSON mit `beispiel`.

    Die allgemeine Erklärung des Gefühls ist fest (`beschreibung_standard`) und steht auf der
    Karte davor; das Modell schreibt nur das Beispiel am Ende.
    """
    kontext = kontext or Kontext()
    erklaerung = emotion.beschreibung_standard.fuer(stufe.name)
    teile = [
        "Du schreibst den Beispielsatz für die Rückseite einer Gefühlskarte auf Deutsch.",
        f"Gefühl: {emotion.adjektiv}.",
        "Auf der Karte steht davor schon diese allgemeine Erklärung (nicht wiederholen): "
        f'"{erklaerung}"',
        f"Die Karte gehört zu einer Person: {person_beschreibung(person)}. "
        f"Geschlecht: {GESCHLECHT_TEXT[person.geschlecht.value]}. Das Geschlecht nur "
        "verwenden, wenn die Grammatik es verlangt.",
        f"Altersstufe: {stufe.name}. Erzählperspektive: {stufe.perspektive}.",
        f"Schreibe genau einen Satz, höchstens {stufe.beispiel_max_woerter} Wörter, der mit "
        '"Wenn ich" beginnt und eine konkrete, alltägliche Situation beschreibt, in der ich '
        f'{emotion.adjektiv} bin. Er steht in einer Box mit der Überschrift "ZUM BEISPIEL"; '
        'schreibe "zum Beispiel" deshalb nicht selbst.',
        f'Das Gefühlswort "{emotion.adjektiv}" steht schon als Überschrift auf der Karte: '
        "nenne es nicht noch einmal, auch nicht umschrieben (kein Hauptsatz wie "
        f'"…, bin ich {emotion.adjektiv}"). Der Satz besteht nur aus dem "Wenn"-Teil, '
        'mit genau einem "wenn", natürlich und grammatisch richtig.',
        f"Auslöser-Hinweis: {emotion.beispiel_hinweis}.",
        f"Stilhinweise: {stufe.stilhinweise.strip()}",
    ]
    if kontext.hobbys:
        teile.append(
            f"Hobbys oder Lieblingsdinge: {', '.join(kontext.hobbys)}. Ein Hobby nur "
            "aufgreifen, wenn es ganz natürlich passt; nie mehr als eines; lieber gar keins "
            "als ein erzwungenes."
        )
    if kontext.umfeld:
        umfeld = UMFELD_TEXT.get(kontext.umfeld, kontext.umfeld)
        teile.append(
            f"Umfeld: {umfeld}. Die Situation darf aus diesem Umfeld stammen; nenne es aber "
            f'nicht ausdrücklich (also nicht "in der {umfeld}" oder Ähnliches).'
        )
    teile.append("Bewerte das Gefühl nicht als falsch oder schlecht. Verwende keine Namen.")
    if kuerzen:
        teile.append(
            "Der vorherige Satz war zu lang für die Karte. Formuliere deutlich kürzer, "
            "halte alle Regeln ein."
        )
    teile.append(
        'Antworte ausschließlich mit JSON im Format {"beispiel": "..."}, ohne weiteren Text.'
    )
    return "\n".join(teile)
