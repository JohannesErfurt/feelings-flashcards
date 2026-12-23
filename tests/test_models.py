from pathlib import Path

import pytest
import yaml

from feelings_flashcards.config import ConfigError, lade_emotion_set, lade_modell, lade_run
from feelings_flashcards.models import EmotionSet, Run


def _schreibe(pfad: Path, daten) -> Path:
    pfad.write_text(yaml.safe_dump(daten, allow_unicode=True), encoding="utf-8")
    return pfad


def _person(**kw):
    return {"foto": "fotos/a.jpg", "alter": 7, "geschlecht": "weiblich", **kw}


def _run(**kw):
    return {"personen": [_person()], "stil": "aquarell", **kw}


def test_gueltiger_lauf(tmp_path):
    pfad = _schreibe(tmp_path / "lauf.yaml", _run(hobbys=["Fußball"], umfeld="schule"))
    lauf = lade_run(pfad)
    assert len(lauf.personen) == 1
    assert lauf.personen[0].alter == 7
    assert lauf.gefuehle_set == "standard_32"


def test_hobbys_und_umfeld_je_person(tmp_path):
    personen = [_person(hobbys=["Lego"], umfeld="kita"), _person(alter=38)]
    lauf = lade_run(_schreibe(tmp_path / "lauf.yaml", _run(personen=personen)))
    assert lauf.personen[0].hobbys == ["Lego"] and lauf.personen[0].umfeld == "kita"
    assert lauf.personen[1].hobbys == [] and lauf.personen[1].umfeld is None


def test_gueltiges_gefuehls_set():
    gefuehle = lade_emotion_set()
    assert len(gefuehle.gefuehle) == 32


@pytest.mark.parametrize(
    ("daten", "erwartet"),
    [
        (_run(personen=[_person(alter=1)]), "personen.0.alter"),
        (_run(personen=[_person(geschlecht="unbekannt")]), "personen.0.geschlecht"),
        (_run(personen=[_person(umfeld="mond")]), "personen.0.umfeld"),
        (_run(personen=[_person(name="Anna")]), "personen.0.name"),
        (_run(personen=[_person() for _ in range(9)]), "personen"),
        (_run(personen=[]), "personen"),
    ],
)
def test_ungueltiger_lauf(tmp_path, daten, erwartet):
    pfad = _schreibe(tmp_path / "lauf.yaml", daten)
    with pytest.raises(ConfigError) as info:
        lade_run(pfad)
    meldung = str(info.value)
    assert "lauf.yaml" in meldung
    assert f"Feld '{erwartet}'" in meldung
    assert "Traceback" not in meldung


def test_alter_eins_meldung_verstaendlich(tmp_path):
    pfad = _schreibe(tmp_path / "lauf.yaml", _run(personen=[_person(alter=1)]))
    with pytest.raises(ConfigError, match="mindestens 2 Jahre"):
        lade_run(pfad)


def test_acht_personen_sind_erlaubt():
    Run.model_validate(_run(personen=[_person() for _ in range(8)]))


def _gefuehle_daten(anzahl: int) -> dict:
    vorlage = yaml.safe_load(
        (Path(__file__).parents[1] / "config" / "emotions" / "standard_32.yaml").read_text(
            encoding="utf-8"
        )
    )
    vorlage["gefuehle"] = vorlage["gefuehle"][:anzahl]
    return vorlage


def test_set_mit_31_gefuehlen_ist_ungueltig(tmp_path):
    pfad = _schreibe(tmp_path / "set.yaml", _gefuehle_daten(31))
    with pytest.raises(ConfigError, match="genau 32"):
        lade_modell(pfad, EmotionSet)


def test_doppelte_gefuehls_id_ist_ungueltig(tmp_path):
    daten = _gefuehle_daten(32)
    daten["gefuehle"][1]["id"] = daten["gefuehle"][0]["id"]
    pfad = _schreibe(tmp_path / "set.yaml", daten)
    with pytest.raises(ConfigError, match="eindeutig"):
        lade_modell(pfad, EmotionSet)


def test_fehlende_datei_und_kaputtes_yaml(tmp_path):
    with pytest.raises(ConfigError, match="nicht gefunden"):
        lade_run(tmp_path / "gibt-es-nicht.yaml")
    kaputt = tmp_path / "kaputt.yaml"
    kaputt.write_text("personen: [unvollständig\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="kaputt.yaml: Ungültiges YAML"):
        lade_run(kaputt)
