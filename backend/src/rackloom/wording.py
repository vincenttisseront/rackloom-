"""Libellés fonctionnels montrés aux personnes à la place des codes internes (T06).

Une seule table par notion, côté serveur : nature d'une demande, état d'un job, cause d'un blocage, événement
de la chronologie. Quand un code n'a pas de libellé, le repli est une phrase générique, jamais le code.
Aucune dépendance interne : tous les modules peuvent s'en servir."""

from __future__ import annotations

import re

# Les huit natures de demande.
KIND_LABELS = {
    "create": "Création",
    "modify": "Modification",
    "app_deploy": "Livraison d'application",
    "access_apply": "Accès Linux",
    "restore": "Restauration",
    "restart": "Redémarrage",
    "retire": "Retrait",
    "patch": "Correctif",
}
KIND_FALLBACK = "Demande"

JOB_STATE_LABELS = {
    "queued": "En file",
    "leased": "Pris en charge",
    "running": "En cours",
    "succeeded": "Terminé",
    "failed": "Échec",
    "blocked": "Bloqué",
    "uncertain": "Incertain",
    "cancelled": "Annulé",
}
JOB_FALLBACK = "Étape d'exécution"
JOB_STATE_FALLBACK = "État à vérifier"

BLOCK_REASON_LABELS = {
    "env_frozen": "Environnement gelé : le job ne démarre pas pendant le gel",
    "calendar_frozen": "Période de gel du calendrier : le job ne démarre pas",
    "outside_change_window": "Hors fenêtre de maintenance : le job ne démarre pas",
    "plan_expired": "Plan expiré",
    "plan_missing": "Plan introuvable : une nouvelle planification est nécessaire",
    "plan_not_ready": "Plan pas encore prêt",
    "cancel_requested": "Annulation demandée avant le démarrage",
    "requester_revoked": "Le demandeur n'a plus le rôle opérateur",
    "approver_revoked": "L'approbateur n'a plus le rôle approbateur",
    "approval_missing": "Approbation absente",
    "approval_revoked": "Approbation révoquée",
    "approval_consumed": "Approbation déjà consommée",
    "approval_mismatch": "L'approbation ne porte pas sur ce plan : nouvelle approbation requise",
    "self_approval": "L'approbateur doit être distinct de l'auteur de la demande",
    "bundle_mismatch": "Dossier d'exécution modifié depuis l'approbation",
    "policy_changed": "Politique modifiée depuis la résolution : nouvelle approbation requise",
    "resolution_no_longer_admissible": "Résolution plus admissible : nouvelle révision requise",
    "simulated_in_prod": "Connecteur simulé refusé en production",
    "stack_locked": "Un autre job travaille déjà sur ce déploiement",
    "destructive": "Plan avec suppression ou remplacement",
    "temporary_right_expired": "Droit temporaire expiré ou révoqué : le job ne démarre pas",
    "org_policy_refused": "Contrainte d'organisation non satisfaite (aucune exception valide)",
    "reauth_required": "Réauthentification forte requise",
    "reauth_stale": "Preuve d'authentification trop ancienne",
    "emergency_closed": "Connexion d'urgence fermée",
    "project_quota_saturated": "Quota de concurrence du projet saturé",
    "environment_quota_saturated": "Quota de concurrence de l'environnement saturé",
    "compatibility_incompatible": "Combinaison de versions incompatible",
    "compatibility_unverified": "Combinaison de versions non vérifiée",
    "backup_missing": "Sauvegarde introuvable",
    "backup_stale": "Sauvegarde périmée",
    "backup_unverified": "Sauvegarde non vérifiable",
    "backup_snapshot_not_proof": "Snapshot vSphere refusé comme preuve de sauvegarde",
    "license_unavailable": "Licence indisponible",
    "license_unverified": "Licence non vérifiée",
    "capacity_unknown": "Capacité disponible inconnue : inventaire à rafraîchir",
    "ipam_missing": "Aucune adresse attribuée à la machine",
    "ipam_not_reserved": "Adresse non réservée pour cette demande",
    "ownership_conflict": "La ressource appartient déjà à un autre déploiement",
    "target_not_approved": "Cible non autorisée pour ce projet",
    "adoption_missing": "Dossier d'adoption introuvable",
    "adoption_payload_missing": "Dossier d'adoption incomplet",
    "release_missing": "Livraison introuvable",
    "identity_disabled": "Compte du demandeur désactivé",
    "dispatch_paused": "Envois vers le parc suspendus (restauration ou maintenance)",
    "connector_circuit_open": "Connecteur suspendu après des échecs répétés : aucun envoi tant qu'il n'est pas rétabli",
}
BLOCK_FALLBACK = "Blocage à examiner : le détail figure dans la chronologie"

# Événements de la chronologie sans phrase propre côté écran.
EVENT_LABELS = {
    "app.release_created": "Livraison d'application préparée",
    "access.apply_created": "Pose des accès Linux préparée",
    "access.request.created": "Demande d'accès créée",
    "access.request.granted": "Accès accordé",
    "access.request.sync_failed": "Synchronisation de l'accès en échec",
    "patch.campaign_created": "Campagne de correctifs créée",
    "itsm.synced": "Ticket synchronisé avec l'outil de suivi",
    "inventory.refreshed": "Inventaire rafraîchi",
    "drift.scanned": "Lecture de l'état des machines terminée",
    "compliance.scanned": "Contrôle de conformité terminé",
    "compliance.remediation_proposed": "Remise en conformité proposée",
    "deployment.probe": "Contrôle de santé du service",
    "diagnostic.pack_created": "Dossier de diagnostic créé",
    "chat.suggestion_rejected": "Suggestion de l'assistant refusée par le contrôle du serveur",
    "lease.opened": "Bail ouvert",
    "lease.renewed": "Bail renouvelé",
    "lease.reminded": "Rappel d'échéance du bail",
    "lease.expired": "Bail expiré",
    "lease.closed": "Bail clos",
    "lease.retirement_proposed": "Retrait proposé à l'échéance du bail",
    "adoption.enrolled": "Machine inscrite pour adoption",
    "adoption.import_proposed": "Import d'adoption proposé",
    "adoption.imported": "Machine adoptée",
    "connector.circuit_opened": "Connecteur suspendu après des échecs répétés",
    "connector.circuit_closed": "Connecteur rétabli",
    "runner.stale": "Exécution sans nouvelles : vérification en cours",
    "report.weekly": "Rapport hebdomadaire composé",
    "secret.rotation_due": "Secret à renouveler",
}
EVENT_FALLBACK = "Événement enregistré"

CHECK_LABELS = {
    "package_installed": "Paquet installé",
    "service_active": "Service actif",
    "port_listening": "Port à l'écoute",
    "http_probe": "Réponse HTTP",
    "https_probe": "Réponse HTTPS",
}
CHECK_FALLBACK = "Contrôle de santé"

TICKET_STATUS_LABELS = {"open": "Ouvert", "in_progress": "En cours", "resolved": "Résolu", "closed": "Clos"}
TICKET_STATUS_FALLBACK = "État inconnu"


def kind_label(kind: str | None) -> str:
    return KIND_LABELS.get(kind or "", KIND_FALLBACK)


def job_state_label(state: str | None) -> str:
    return JOB_STATE_LABELS.get(state or "", JOB_STATE_FALLBACK)


def block_reason_label(code: str | None, message: str | None = None) -> str | None:
    """Cause lisible d'un blocage : le libellé du code, précisé par le message de la règle qui a refusé.

    Le libellé reste en tête pour que la même cause se lise partout de la même façon ; le message ajoute le
    détail (qui, pourquoi). Sans libellé connu, le message seul ; sans message, une phrase générique."""
    if not code:
        return None
    label = BLOCK_REASON_LABELS.get(code)
    text = message.strip() if message and message.strip() and message.strip() != code else None
    if text is None:
        return label or BLOCK_FALLBACK
    text = text[0].upper() + text[1:]
    # Le message qui commence déjà comme le libellé le remplace : pas de redite.
    if label is None or text.casefold().startswith(label.split(" : ")[0].casefold()):
        return text
    return f"{label.rstrip('.')}. {text}"


def event_label(event_type: str | None) -> str:
    return EVENT_LABELS.get(event_type or "", EVENT_FALLBACK)


def check_label(check_type: str | None) -> str:
    return CHECK_LABELS.get(check_type or "", CHECK_FALLBACK)


def ticket_status_label(status: str | None) -> str:
    return TICKET_STATUS_LABELS.get(status or "", TICKET_STATUS_FALLBACK)


_RULESET = re.compile(r"\(règles [a-z]+@(\d+)\)")


def step_name(name: str | None) -> str:
    """Nom d'étape montré à la personne : l'identifiant interne du jeu de règles devient « version N ».

    Appliqué à la lecture, donc aussi aux étapes enregistrées avant T06."""
    return _RULESET.sub(r"(règles en vigueur, version \1)", name or "")
