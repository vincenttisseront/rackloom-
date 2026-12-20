"""Suite attendue d'une demande (T07) : où elle en est, qui doit agir, quelle est l'action suivante.

Lecture seule, à partir de ce que le serveur calcule déjà : l'état de la demande, les actions ouvertes
(`workflow.evaluate`), les rôles du projet, le calendrier et la file d'exécution. Aucun nouveau circuit :
la ligne décrit, elle n'autorise rien ; chaque action reste vérifiée par sa route."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .. import clock, wording, workflow
from ..changes.transitions import STATES
from ..db import Conn
from ..identity.authz import Principal
from ..projects import calendars, freezes
from . import ROLE_LABELS, _who_can_act

WHERE = {
    "draft": "Brouillon, pas encore soumise",
    "needs_info": "Précisions requises avant de continuer",
    "resolution_blocked": "Résolution impossible avec le besoin actuel",
    "validated": "Validée, plan à calculer",
    "planning": "Plan en cours de calcul",
    "plan_failed": "Le calcul du plan a échoué",
    "plan_ready": "En attente d'approbation",
    "plan_expired": "Plan expiré : il ne peut plus être approuvé",
    "rejected": "Refusée par l'approbateur",
    "blocked": "Bloquée au démarrage",
    "executing": "Exécution en cours",
    "verifying": "Vérification du résultat en cours",
    "partially_succeeded": "Succès partiel : une partie de la configuration n'est pas passée",
    "failed": "Échec de l'exécution",
    "uncertain": "Résultat incertain : l'état réel doit être vérifié",
    "reconciling": "Réconciliation en cours",
    "cancelled": "Annulée",
}
TONE = {
    "needs_info": "warn", "resolution_blocked": "bad", "plan_failed": "bad", "plan_expired": "warn",
    "rejected": "bad", "blocked": "bad", "partially_succeeded": "warn", "failed": "bad", "uncertain": "warn",
    "succeeded": "ok", "cancelled": "neutral", "draft": "neutral",
}
# Action suivante : la première action ouverte par l'état, dans cet ordre.
NEXT_PRIORITY = ("approve", "approve_retry", "submit", "edit", "request_retry", "replan")
NEXT_LABELS = {
    "approve": "Examiner le plan, puis l'approuver ou le refuser",
    "approve_retry": "Décider de la reprise demandée : l'approuver ou la refuser",
    "submit": "Vérifier le besoin, puis soumettre la demande",
    "edit": "Compléter ou corriger le besoin",
    "request_retry": "Demander une reprise de la configuration",
    "replan": "Demander une nouvelle planification",
}
AUTOMATIC = ("validated", "planning", "approved", "executing", "verifying", "reconciling")
FINISHED = ("succeeded", "cancelled")
# États dont le motif (cause lisible) doit accompagner la ligne.
WITH_CAUSE = ("needs_info", "resolution_blocked", "plan_failed", "plan_expired", "rejected", "blocked",
              "partially_succeeded", "failed", "uncertain")
WAIT_SHORT = {
    "freeze": "Approuvée, attend la levée du gel",
    "calendar_freeze": "Approuvée, attend la fin du gel planifié",
    "requested_time": "Approuvée, attend l'heure demandée",
    "window": "Approuvée, attend la prochaine fenêtre",
    "queue": "Approuvée, en file d'exécution",
    "preparing": "Approuvée, démarrage en préparation",
}


def _when(conn: Conn, environment_id: Any, at: datetime) -> str:
    tz = ZoneInfo(calendars.timezone_of(conn, environment_id))
    local = at.astimezone(tz)
    return f"le {local:%d/%m} à {local:%H:%M} ({tz.key})"


def approved_wait(conn: Conn, change: dict[str, Any]) -> dict[str, Any] | None:
    """Ce qu'attend une demande approuvée : levée d'un gel, heure demandée, fenêtre ou file d'exécution."""
    if change["state"] != "approved":
        return None
    env_id = change.get("environment_id")
    now = clock.now()
    job = conn.execute(
        "SELECT kind, state, run_after, wait_reason FROM jobs WHERE change_id = %s AND state IN "
        "('queued', 'leased', 'running') ORDER BY (run_after IS NULL), run_after DESC, created_at LIMIT 1",
        (change["id"],),
    ).fetchone()
    if env_id is not None and freezes.active(conn, env_id) is not None:
        return {"code": "freeze", "label": WAIT_SHORT["freeze"], "until": None,
                "detail": "L'environnement est gelé : le démarrage attend la levée du gel.",
                "who": "Un approbateur ou un administrateur de la plateforme",
                "next": "Lever le gel de l'environnement quand la situation le permet"}
    if job is not None and job["run_after"] is not None and job["run_after"] > now:
        asked = conn.execute(
            "SELECT not_before FROM change_schedules WHERE change_id = %s ORDER BY created_at DESC, id DESC LIMIT 1",
            (change["id"],),
        ).fetchone()
        when = _when(conn, env_id, job["run_after"]) if env_id is not None else ""
        until = job["run_after"].isoformat()
        if asked and asked["not_before"] and asked["not_before"] >= job["run_after"] - timedelta(seconds=1):
            return {"code": "requested_time", "label": WAIT_SHORT["requested_time"], "until": until,
                    "detail": f"Démarrage à l'heure demandée, {when}.", "who": None, "next": None}
        if env_id is not None and calendars.active_calendar_freezes(conn, env_id, now):
            return {"code": "calendar_freeze", "label": WAIT_SHORT["calendar_freeze"], "until": until,
                    "detail": f"Un gel planifié est en cours : démarrage à sa fin, {when}.", "who": None,
                    "next": None}
        return {"code": "window", "label": WAIT_SHORT["window"], "until": until,
                "detail": f"Hors fenêtre de maintenance : démarrage à l'ouverture suivante, {when}.", "who": None,
                "next": None}
    if job is not None:
        reason = wording.BLOCK_REASON_LABELS.get(job["wait_reason"] or "")
        return {"code": "queue", "label": WAIT_SHORT["queue"], "until": None,
                "detail": f"En file d'exécution : {reason[0].lower() + reason[1:]}." if reason
                else "En file d'exécution : le démarrage est imminent.", "who": None, "next": None}
    return {"code": "preparing", "label": WAIT_SHORT["preparing"], "until": None,
            "detail": "Le démarrage est en préparation.", "who": None, "next": None}


def state_label(conn: Conn, change: dict[str, Any], default: str) -> str:
    """Libellé d'état des listes : « Approuvée » précise ce qui est attendu."""
    wait = approved_wait(conn, change)
    return wait["label"] if wait else default


def _blocked_cause(conn: Conn, change: dict[str, Any]) -> str | None:
    job = conn.execute(
        "SELECT j.id, j.blocked_reason FROM jobs j WHERE j.change_id = %s AND j.blocked_reason IS NOT NULL "
        "ORDER BY j.finished_at DESC NULLS LAST, j.created_at DESC LIMIT 1",
        (change["id"],),
    ).fetchone()
    if job is None:
        return None
    step = conn.execute(
        "SELECT summary FROM job_steps WHERE job_id = %s AND state = 'failed' ORDER BY seq DESC LIMIT 1",
        (job["id"],),
    ).fetchone()
    message = (step["summary"] or {}).get("reason") if step and isinstance(step["summary"], dict) else None
    return wording.block_reason_label(job["blocked_reason"], message)


def _roles_text(roles: tuple[str, ...]) -> str:
    names = [ROLE_LABELS.get(r, "Membre du projet").lower() for r in roles]
    return ("Un " + " ou un ".join(names) + " du projet") if names else "Personne"


def build(conn: Conn, principal: Principal, change: dict[str, Any], *, label: str,
          reason: str | None) -> dict[str, Any]:
    """Ligne de suite : `where`, `detail`, `cause`, `who`, `who_names`, `you`, `next`, `tone`."""
    state = change["state"]
    verdicts = workflow.evaluate(conn, principal, "change", change)
    # Actions que l'état ouvre, quelle que soit la personne : un refus lié à la personne ne ferme pas l'action.
    open_actions = [a for a in NEXT_PRIORITY
                    if a in verdicts and (verdicts[a]["reason"] is None
                                          or isinstance(verdicts[a]["reason"], workflow.Forbidden))]
    mine = {a for a in open_actions if verdicts[a]["role"] and verdicts[a]["reason"] is None}
    where = label if state in ("succeeded", "approved") else WHERE.get(state, STATES.get(state, label))
    cause = None
    if state in WITH_CAUSE:
        cause = (_blocked_cause(conn, change) if state == "blocked" else None) or reason
    out: dict[str, Any] = {"where": where, "detail": None, "cause": cause, "who": None, "who_names": [],
                           "you": False, "next": None, "next_action": None, "tone": TONE.get(state, "info"),
                           "wait": None}
    wait = approved_wait(conn, change)
    if wait is not None:
        out.update(where=wait["label"], detail=wait["detail"],
                   wait={"code": wait["code"], "until": wait["until"]},
                   who=wait["who"] or "Personne : le démarrage est automatique",
                   next=wait["next"] or "Aucune action : la demande démarrera d'elle-même")
        if wait["code"] == "freeze":
            out["tone"] = "warn"
        return out
    if state in FINISHED:
        # Terminée : rien n'est attendu, même si une action facultative (replanifier, dupliquer) reste offerte.
        out.update(who="Personne", next="Aucune action : la demande est terminée")
        return out
    approve = verdicts.get("approve")
    if state == "plan_ready" and approve and approve["reason"] is not None and not isinstance(
            approve["reason"], workflow.Forbidden):
        # L'approbation est suspendue (gel, plan à recalculer...) : la cause est dite, pas masquée.
        text = str(approve["reason"])
        out.update(detail=f"Approbation suspendue : {text}.", who=_roles_text(workflow.ROLES["approve"]),
                   who_names=_who_can_act(conn, change["project_id"], change.get("environment_id"),
                                          workflow.ROLES["approve"]),
                   next="Approuver ou refuser dès que la cause est levée", tone="warn")
        return out
    if open_actions:
        action = open_actions[0]
        roles = workflow.ROLES[action]
        out.update(who=_roles_text(roles), next=NEXT_LABELS[action], next_action=action, you=action in mine,
                   who_names=_who_can_act(conn, change["project_id"], change.get("environment_id"), roles))
        return out
    if state in AUTOMATIC:
        out.update(who="Personne : l'étape est automatique", next="Aucune action : Rackloom poursuit le traitement")
    else:
        out.update(who="Un opérateur du projet",
                   next="Consulter la cause, puis préparer une nouvelle livraison depuis la page de l'application"
                   if change["kind"] == "app_deploy"
                   else "Consulter la cause, puis ouvrir une nouvelle demande si le besoin demeure")
    return out
