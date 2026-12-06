import re

from feelings_flashcards.config import (
    lade_alle_styles,
    lade_altersstufen,
    lade_emotion_set,
    lade_print_settings,
)
from feelings_flashcards.models import ALTERSSTUFEN_NAMEN

REIHENFOLGE = [
    "froehlich", "schuechtern", "muede", "enttaeuscht",
    "traurig", "verlegen", "gelangweilt", "frustriert",
    "wuetend", "stolz", "aufgeregt", "eifersuechtig",
    "aengstlich", "einsam", "ruhig", "beschaemt",
    "ueberrascht", "verliebt", "nervoes", "schuldig",
    "angeekelt", "dankbar", "gestresst", "ueberfordert",
    "neugierig", "beleidigt", "verwirrt", "hoffnungsvoll",
    "mutig", "genervt", "zufrieden", "erleichtert",
]  # fmt: skip


def test_reihenfolge_entspricht_der_tabelle():
    assert [g.id for g in lade_emotion_set().gefuehle] == REIHENFOLGE


def test_jede_reihe_mischt_die_vier_gruppen():
    # Reihum-Verteilung auf 4 Personen: jede Person bekommt jedes 4. Gefühl,
    # also immer dieselbe Spalte. Auf 3 oder 5 Personen mischt sich das; hier genügt:
    # die Gruppen stehen zeilenweise nebeneinander.
    ids = [g.id for g in lade_emotion_set().gefuehle]
    assert ids[0:4] == ["froehlich", "schuechtern", "muede", "enttaeuscht"]


def test_alle_felder_gefuellt():
    for g in lade_emotion_set().gefuehle:
        assert g.pose.isascii(), f"{g.id}: pose muss englisch sein"
        assert len(g.pose.split()) >= 12, f"{g.id}: pose zu knapp"
        assert g.beispiel_hinweis
        for stufe in ALTERSSTUFEN_NAMEN:
            assert g.beschreibung_standard.fuer(stufe)


def test_verwechselbare_gruppen_unterscheiden_sich_in_der_koerpersprache():
    set_ = lade_emotion_set()
    gruppen = [
        ("wuetend", "frustriert", "genervt"),
        ("schuechtern", "verlegen"),
        ("traurig", "enttaeuscht"),
    ]
    schluesselwoerter = {
        "wuetend": "fists clenched",
        "frustriert": "pulling at the own hair",
        "genervt": "rolling eyes",
        "schuechtern": "holding the opposite arm",
        "verlegen": "back of the neck",
        "traurig": "arms wrapped around",
        "enttaeuscht": "empty open hand",
    }
    for gruppe in gruppen:
        for emotion_id in gruppe:
            assert schluesselwoerter[emotion_id] in set_.nach_id(emotion_id).pose
        posen = {set_.nach_id(i).pose for i in gruppe}
        assert len(posen) == len(gruppe)


def _saetze(text: str) -> list[str]:
    return [s for s in re.split(r"[.!?]+", text) if s.strip()]


def test_standardtexte_halten_laengenregeln_ein():
    stufen = {s.name: s for s in lade_altersstufen()}
    fehler = []
    for g in lade_emotion_set().gefuehle:
        for name, stufe in stufen.items():
            text = g.beschreibung_standard.fuer(name)
            saetze = _saetze(text)
            if len(saetze) > stufe.max_saetze:
                fehler.append(f"{g.id}/{name}: {len(saetze)} Sätze > {stufe.max_saetze}")
            for satz in saetze:
                woerter = len(satz.split())
                if woerter > stufe.max_woerter_pro_satz:
                    fehler.append(
                        f"{g.id}/{name}: {woerter} Wörter > {stufe.max_woerter_pro_satz}: {satz!r}"
                    )
    assert not fehler, "\n".join(fehler)


def test_vier_stile_laden():
    stile = lade_alle_styles()
    assert set(stile) == {"aquarell", "vektor", "comic", "3d"}
    for stil in stile.values():
        assert stil.name and stil.prompt and stil.negativ and stil.hintergrund


def test_print_settings_laden():
    p = lade_print_settings()
    assert (p.karte_breite_mm, p.karte_hoehe_mm, p.dpi) == (80, 120, 300)
