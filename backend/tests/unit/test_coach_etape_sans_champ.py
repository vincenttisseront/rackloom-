import json

from rackloom.coach import _validate_turn


def _raw(field: str) -> str:
    return json.dumps(
        {
            "tips": ["Le nom est celui que liront les équipes."],
            "questions": [],
            "suggestions": [{"field": field, "value": "EASM", "why": "d'après le nom"}],
        }
    )


def test_etape_sans_champ_garde_les_conseils_et_ecarte_les_suggestions():
    turn = _validate_turn(_raw("name"), "projet", "identite", {"environments": {}, "explicit_production": False})
    assert turn["tips"] and turn["suggestions"] == []


def test_etape_avec_champ_refuse_toujours_un_champ_inconnu():
    import pytest

    from rackloom.coach import TurnInvalid

    with pytest.raises(TurnInvalid):
        _validate_turn(_raw("name"), "cadrage", "projet", {"environments": {}, "explicit_production": False})
