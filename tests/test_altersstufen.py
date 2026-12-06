import pytest

from feelings_flashcards.altersstufen import AlterNichtUnterstuetztError, altersstufe_fuer
from feelings_flashcards.config import lade_altersstufen


@pytest.mark.parametrize(
    ("alter", "stufe"),
    [
        (2, "kita"),
        (5, "kita"),
        (6, "grundschule"),
        (10, "grundschule"),
        (11, "jugendliche"),
        (15, "jugendliche"),
        (16, "erwachsene"),
        (80, "erwachsene"),
    ],
)
def test_grenzen(alter, stufe):
    assert altersstufe_fuer(alter).name == stufe


@pytest.mark.parametrize("alter", [1, 0, -3])
def test_unter_zwei_wird_abgelehnt(alter):
    with pytest.raises(AlterNichtUnterstuetztError, match="ab 2 Jahren"):
        altersstufe_fuer(alter)


def test_vier_stufen_mit_allen_feldern():
    stufen = lade_altersstufen()
    assert [s.name for s in stufen] == ["kita", "grundschule", "jugendliche", "erwachsene"]
    for s in stufen:
        assert s.max_saetze and s.max_woerter_pro_satz and s.schriftgroesse_pt
        assert s.perspektive and s.stilhinweise
