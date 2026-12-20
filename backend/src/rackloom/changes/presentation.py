"""Lecture fonctionnelle d'une demande : nature, étape atteinte, fin d'exécution, ton du motif.

Calculée côté serveur : la page de détail ne décide ni de ce qui est un résultat ni de l'étape atteinte."""


from __future__ import annotations

from typing import Any

KIND_LABELS = {
    "create": "Création",
    "modify": "Modification de déploiement",
    "restore": "Restauration",
    "restart": "Redémarrage",
    "retire": "Retrait",
    "patch": "Correctifs",
    "app_deploy": "Livraison d'application",
    "access_apply": "Accès Linux",
}


# Natures dont le service déployé rattaché est l'objet de la demande. Pour les autres (livraison
# d'application, accès Linux), le service rattaché n'est que l'hôte : jamais le résultat.
SERVICE_SUBJECT_KINDS = frozenset({"create", "modify", "restore", "restart", "retire", "patch"})


# Seuls états où une exécution s'est terminée : avant, aucun résultat n'est présenté.
EXECUTION_FINISHED = frozenset({"succeeded", "partially_succeeded", "failed"})


PHASE_LABELS = {
    "need": "Décrire le besoin",
    "submit": "Vérifier et soumettre",
    "plan": "Plan et approbation",
    "start": "Démarrage de l'exécution",
    "execution": "Exécution",
    "result": "Résultat",
}


# État → (phase, étape de l'indicateur en trois temps : décrire, vérifier et soumettre, suivre).
_PHASES: dict[str, tuple[str, int]] = {
    "needs_info": ("need", 1),
    "resolution_blocked": ("need", 1),
    "draft": ("submit", 2),
    "validated": ("plan", 3),
    "planning": ("plan", 3),
    "plan_failed": ("plan", 3),
    "plan_ready": ("plan", 3),
    "plan_expired": ("plan", 3),
    "rejected": ("plan", 3),
    "approved": ("start", 3),
    "blocked": ("start", 3),
    "executing": ("execution", 3),
    "verifying": ("execution", 3),
    "uncertain": ("execution", 3),
    "reconciling": ("execution", 3),
    "succeeded": ("result", 3),
    "partially_succeeded": ("result", 3),
    "failed": ("result", 3),
}


_REASON_TONES = {
    "plan_failed": "bad",
    "rejected": "bad",
    "blocked": "bad",
    "failed": "bad",
    "needs_info": "warn",
    "resolution_blocked": "warn",
    "plan_expired": "warn",
    "partially_succeeded": "warn",
    "uncertain": "warn",
    "reconciling": "warn",
    "cancelled": "warn",
}


def kind_label(kind: str) -> str:
    return KIND_LABELS.get(kind, "Demande")


def service_is_subject(kind: str) -> bool:
    return kind in SERVICE_SUBJECT_KINDS


def execution_finished(state: str) -> bool:
    return state in EXECUTION_FINISHED


def stage(state: str, *, has_version: bool, previous_state: str | None = None) -> dict[str, Any]:
    """Étape réellement atteinte. Une demande annulée reste à l'étape où elle a été arrêtée."""
    stopped = state == "cancelled"
    reference = (previous_state or "draft") if stopped else state
    phase, step = _PHASES.get(reference, ("need", 1))
    if reference == "draft" and not has_version:
        phase, step = "need", 1
    return {"step": step, "phase": phase, "label": PHASE_LABELS[phase], "stopped": stopped}


def reason_tone(state: str) -> str:
    """Ton du motif de la dernière transition : une erreur ou un blocage ne s'affiche jamais en neutre."""
    return _REASON_TONES.get(state, "info")
