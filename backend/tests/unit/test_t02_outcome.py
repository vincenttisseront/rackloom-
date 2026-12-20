"""T02 : règle de classement final d'une demande (« Succès » ou « Terminé (simulé) »)."""

from __future__ import annotations

from rackloom import outcome
from rackloom.changes.transitions import STATES


def test_succes_seulement_sans_etape_simulee() -> None:
    assert outcome.classify("succeeded", False) == "real"
    assert outcome.classify("succeeded", True) == "simulated"
    assert outcome.state_label("succeeded", STATES["succeeded"], False) == "Succès"
    assert outcome.state_label("succeeded", STATES["succeeded"], True) == "Terminé (simulé)"


def test_echec_et_succes_partiel_gardent_leur_libelle() -> None:
    assert outcome.classify("failed", True) == "failed"
    assert outcome.classify("partially_succeeded", True) == "partial"
    assert outcome.state_label("failed", STATES["failed"], True) == "Échec"


def test_aucun_resultat_avant_la_fin_de_l_execution() -> None:
    for state in STATES:
        if state not in ("succeeded", "partially_succeeded", "failed"):
            assert outcome.classify(state, True) is None
            assert outcome.state_label(state, STATES[state], True) == STATES[state]


def test_formulations() -> None:
    assert outcome.LABELS["simulated"] == outcome.SIMULATED_LABEL
    assert outcome.WORDS["simulated"] == "terminée en simulation"
    assert "c.id" in outcome.simulated_sql("c.id")


def test_t03_taux_de_reussite_hors_simulation():
    assert outcome.success_rate(1, 1) == 50
    assert outcome.success_rate(3, 0) == 100
    assert outcome.success_rate(0, 2) == 0
    # Rien de réel terminé (uniquement des simulations) : pas de taux.
    assert outcome.success_rate(0, 0) is None
