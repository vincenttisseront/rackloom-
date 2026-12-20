"""T06 : les huit natures de demande ont un libellé fonctionnel, et aucun code interne n'est montré quand un
libellé peut être fourni (jobs, causes de blocage, événements de la chronologie, contrôles de santé)."""

from __future__ import annotations

import re
from pathlib import Path

from rackloom import wording
from rackloom.changes import presentation
from rackloom.executions.queue import JOB_LABELS

SRC = Path(__file__).resolve().parents[2] / "src" / "rackloom"
CODE = re.compile(r"^[a-z0-9]+([_.][a-z0-9]+)+$")


def _sources() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in SRC.rglob("*.py"))


def test_les_huit_natures_sont_nommees():
    assert wording.KIND_LABELS == {
        "create": "Création",
        "modify": "Modification",
        "app_deploy": "Livraison d'application",
        "access_apply": "Accès Linux",
        "restore": "Restauration",
        "restart": "Redémarrage",
        "retire": "Retrait",
        "patch": "Correctif",
    }
    assert presentation.KIND_LABELS is wording.KIND_LABELS
    assert presentation.kind_label("app_deploy") == "Livraison d'application"
    # Nature inconnue : un mot générique, jamais le code.
    assert wording.kind_label("nature_inconnue") == "Demande" and wording.kind_label(None) == "Demande"


def test_aucun_libelle_n_est_un_code():
    tables = (wording.KIND_LABELS, wording.JOB_STATE_LABELS, wording.BLOCK_REASON_LABELS, wording.EVENT_LABELS,
              wording.CHECK_LABELS, wording.TICKET_STATUS_LABELS, JOB_LABELS)
    for table in tables:
        for code, label in table.items():
            assert label and label != code and not CODE.match(label), (code, label)
    for fallback in (wording.KIND_FALLBACK, wording.JOB_FALLBACK, wording.JOB_STATE_FALLBACK, wording.BLOCK_FALLBACK,
                     wording.EVENT_FALLBACK, wording.CHECK_FALLBACK, wording.TICKET_STATUS_FALLBACK):
        assert fallback and not CODE.match(fallback)


def test_cause_de_blocage_lisible():
    assert wording.block_reason_label(None) is None
    # Le message de la règle qui a refusé prime ; à défaut le libellé du code ; à défaut une phrase générique.
    assert wording.block_reason_label("env_frozen", "environnement gelé jusqu'au dégel") == (
        "Environnement gelé jusqu'au dégel")
    assert wording.block_reason_label("self_approval") == "L'approbateur doit être distinct de l'auteur de la demande"
    # Le libellé reste en tête quand le message ne le reprend pas : la même cause se lit partout pareil.
    assert wording.block_reason_label("env_frozen", "Environnement « dev » gelé par Bruno : incident") == (
        "Environnement gelé : le job ne démarre pas pendant le gel. Environnement « dev » gelé par Bruno : incident")
    assert wording.block_reason_label("code_jamais_vu") == wording.BLOCK_FALLBACK
    assert wording.block_reason_label("code_jamais_vu", "code_jamais_vu") == wording.BLOCK_FALLBACK


def test_chaque_refus_d_admission_a_un_libelle():
    """Garde-fou : un nouveau code de refus sans libellé ferait apparaître la phrase générique."""
    codes = set(re.findall(r'Verdict\(False, [^\n]*?"([a-z_]+)"\)', _sources()))
    assert codes, "codes de refus introuvables : l'expression du test est à revoir"
    missing = sorted(c for c in codes if c not in wording.BLOCK_REASON_LABELS)
    assert not missing, f"codes de refus sans libellé : {missing}"


def test_chaque_job_mis_en_file_a_un_libelle():
    kinds = set(re.findall(r'enqueue\(\s*conn,\s*kind="([a-z_]+)"', _sources()))
    assert kinds, "natures de job introuvables : l'expression du test est à revoir"
    missing = sorted(k for k in kinds if k not in JOB_LABELS)
    assert not missing, f"jobs sans libellé : {missing}"


def test_evenements_et_controles():
    assert wording.event_label("app.release_created") == "Livraison d'application préparée"
    assert wording.event_label("type.inconnu") == "Événement enregistré"
    assert wording.check_label("service_active") == "Service actif"
    assert wording.check_label("autre") == "Contrôle de santé"
    assert wording.job_state_label("leased") == "Pris en charge"
    assert wording.ticket_status_label("in_progress") == "En cours"


def test_nom_d_etape_sans_identifiant_interne():
    assert wording.step_name("Admission (règles builtin@11)") == "Admission (règles en vigueur, version 11)"
    assert wording.step_name("Vérification du service") == "Vérification du service"
    assert wording.step_name(None) == ""
