"""Verteilung der Gefühle auf die Personen eines Laufs (T4.2)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence


class ZuweisungsFehler(ValueError):
    """Eine manuelle Zuweisung nennt ein unbekanntes Gefühl oder eine unbekannte Person."""


def assign(
    emotion_ids: Sequence[str],
    anzahl_personen: int,
    manuell: Mapping[str, int] | None = None,
) -> dict[str, int]:
    """Verteilt die Gefühle reihum in Set-Reihenfolge auf Person 1 … n.

    Jede Person bekommt `len // n` oder `len // n + 1` Karten; gleiche Eingabe ergibt immer
    dieselbe Zuteilung. `manuell` ({gefühl_id: person_nr}) überschreibt einzelne Karten.
    """
    if anzahl_personen < 1:
        raise ZuweisungsFehler("Es braucht mindestens eine Person.")
    zuteilung = {eid: i % anzahl_personen + 1 for i, eid in enumerate(emotion_ids)}
    for eid, nr in (manuell or {}).items():
        if eid not in zuteilung:
            raise ZuweisungsFehler(f"Zuweisung: Unbekanntes Gefühl '{eid}'.")
        if not 1 <= nr <= anzahl_personen:
            raise ZuweisungsFehler(
                f"Zuweisung '{eid}': Person {nr} gibt es nicht (1 bis {anzahl_personen})."
            )
        zuteilung[eid] = nr
    return zuteilung


def karten_je_person(zuteilung: Mapping[str, int], anzahl_personen: int) -> dict[int, int]:
    zaehler = dict.fromkeys(range(1, anzahl_personen + 1), 0)
    for nr in zuteilung.values():
        zaehler[nr] += 1
    return zaehler
