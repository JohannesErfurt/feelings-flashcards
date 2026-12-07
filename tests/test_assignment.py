import pytest

from feelings_flashcards.assignment import ZuweisungsFehler, assign, karten_je_person
from feelings_flashcards.config import lade_emotion_set

IDS = [g.id for g in lade_emotion_set().gefuehle]


@pytest.mark.parametrize("n", range(1, 9))
def test_jede_person_bekommt_gleich_viele_plus_minus_eins(n):
    zaehler = karten_je_person(assign(IDS, n), n)
    assert set(zaehler.values()) <= {32 // n, 32 // n + 1}
    assert sum(zaehler.values()) == 32


def test_beispiele_aus_dem_plan():
    assert list(karten_je_person(assign(IDS, 4), 4).values()) == [8, 8, 8, 8]
    assert list(karten_je_person(assign(IDS, 3), 3).values()) == [11, 11, 10]


def test_reihum_in_set_reihenfolge_und_deterministisch():
    z = assign(IDS, 3)
    assert [z[i] for i in IDS[:4]] == [1, 2, 3, 1]
    assert z == assign(IDS, 3)


def test_manuelle_zuweisung_wird_uebernommen():
    z = assign(IDS, 2, {"froehlich": 2})
    assert z["froehlich"] == 2 and z["schuechtern"] == 2 and z["muede"] == 1


@pytest.mark.parametrize("manuell", [{"gibtsnicht": 1}, {"froehlich": 3}, {"froehlich": 0}])
def test_ungueltige_manuelle_zuweisung(manuell):
    with pytest.raises(ZuweisungsFehler):
        assign(IDS, 2, manuell)
