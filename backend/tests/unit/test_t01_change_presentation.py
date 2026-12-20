"""T01 : lecture fonctionnelle d'une demande (nature, étape atteinte, fin d'exécution, ton du motif)."""

from __future__ import annotations

import pytest

from rackloom.changes import presentation
from rackloom.changes.transitions import STATES


def test_chaque_nature_a_son_libelle() -> None:
    labels = [presentation.kind_label(k) for k in presentation.KIND_LABELS]
    assert len(set(labels)) == 8
    assert presentation.kind_label("app_deploy") == "Livraison d'application"
    assert presentation.kind_label("access_apply") == "Accès Linux"
    assert presentation.kind_label("inconnue") == "Demande"


def test_le_service_rattache_n_est_l_objet_que_des_natures_de_service() -> None:
    assert not presentation.service_is_subject("app_deploy")
    assert not presentation.service_is_subject("access_apply")
    for kind in ("create", "modify", "restore", "restart", "retire", "patch"):
        assert presentation.service_is_subject(kind)


def test_un_resultat_n_existe_qu_une_fois_l_execution_terminee() -> None:
    finished = {s for s in STATES if presentation.execution_finished(s)}
    assert finished == {"succeeded", "partially_succeeded", "failed"}


@pytest.mark.parametrize("state", [s for s in STATES if s != "cancelled"])
def test_chaque_etat_a_une_etape(state: str) -> None:
    stage = presentation.stage(state, has_version=True)
    assert stage["step"] in (1, 2, 3) and stage["label"] and stage["stopped"] is False


def test_etape_reellement_atteinte() -> None:
    assert presentation.stage("draft", has_version=False)["step"] == 1
    assert presentation.stage("draft", has_version=True) == {
        "step": 2, "phase": "submit", "label": "Vérifier et soumettre", "stopped": False}
    assert presentation.stage("plan_ready", has_version=True)["phase"] == "plan"
    assert presentation.stage("blocked", has_version=True)["phase"] == "start"
    assert presentation.stage("succeeded", has_version=True)["phase"] == "result"


def test_une_demande_annulee_reste_a_l_etape_ou_elle_s_est_arretee() -> None:
    assert presentation.stage("cancelled", has_version=False, previous_state="draft") == {
        "step": 1, "phase": "need", "label": "Décrire le besoin", "stopped": True}
    stopped = presentation.stage("cancelled", has_version=True, previous_state="plan_ready")
    assert (stopped["step"], stopped["phase"], stopped["stopped"]) == (3, "plan", True)


def test_une_erreur_ou_un_blocage_ne_s_affiche_jamais_en_neutre() -> None:
    for state in ("plan_failed", "rejected", "blocked", "failed"):
        assert presentation.reason_tone(state) == "bad"
    for state in ("needs_info", "resolution_blocked", "plan_expired", "uncertain", "cancelled"):
        assert presentation.reason_tone(state) == "warn"
    assert presentation.reason_tone("draft") == "info"
