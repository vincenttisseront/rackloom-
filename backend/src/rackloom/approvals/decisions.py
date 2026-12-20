"""T08 : la décision d'approbation, lisible sans ouvrir la chronologie.

Lecture seule. Pour chaque décision déjà enregistrée : qui a décidé, quand, avec quel commentaire, sur quel
contenu (plan, empreinte du dossier d'exécution) et si elle vaut encore. Une décision humaine par plan : ce
module n'ajoute ni second approbateur ni relecteur, et n'ouvre aucune action.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..db import Conn
from ..identity.authz import Principal, load_bindings

DECISION_LABELS = {"approved": "Approuvé", "rejected": "Refusé"}
SUBJECT_LABELS = {"plan": "Plan", "retry": "Reprise de la configuration"}

# Le contenu approuvé est figé : la décision ne vaut que pour lui, et une seule fois (invariant 9).
VALIDITY = {
    "valid": ("Valide", "info"),
    "used": ("Utilisée", "ok"),
    "revoked": ("Révoquée", "warn"),
    "stale": ("Caduque", "warn"),
    "at_risk": ("À confirmer au démarrage", "warn"),
    "void": ("Sans effet", "neutral"),
    "unused": ("Non utilisée", "warn"),
    "rejected": ("Refus enregistré", "bad"),
}

REVOKED_REASONS = {
    "new_version": "Le besoin a été modifié après cette décision : elle ne vaut plus, et le nouveau plan "
    "demande une nouvelle approbation.",
}
REVOKED_FALLBACK = "Cette décision a été révoquée : elle n'autorise plus aucune exécution."

# États d'une demande dont l'exécution a commencé : la décision qui l'a autorisée a servi.
STARTED = ("executing", "verifying", "succeeded", "partially_succeeded", "failed", "uncertain", "reconciling")

EMPTY_WAITING = "Aucune décision pour l'instant : le plan attend la décision d'un approbateur."
EMPTY_EARLY = "Aucune décision pour l'instant : la demande n'a pas encore de plan à approuver."
EMPTY = "Aucune décision d'approbation n'est enregistrée sur cette demande."
BEFORE_PLAN = ("draft", "needs_info", "resolution_blocked", "validated", "planning", "plan_failed", "plan_expired")


def _iso(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat(timespec="seconds") if value else None


def _still_approver(conn: Conn, user_id: Any, change: dict[str, Any]) -> bool:
    user = conn.execute("SELECT * FROM users WHERE id = %s", (user_id,)).fetchone()
    if user is None or user["status"] != "active":
        return False
    principal = Principal(
        user_id=user["id"], email=user["email"], display_name=user["display_name"], session_id=user["id"],
        auth_method="read", auth_time=datetime.now(UTC), bindings=load_bindings(conn, user["id"]),
    )
    return principal.has_role("approver", change["project_id"], change["environment_id"])


def _validity(code: str, detail: str) -> dict[str, str]:
    label, tone = VALIDITY[code]
    return {"code": code, "label": label, "tone": tone, "detail": detail}


def _plan_validity(conn: Conn, change: dict[str, Any], row: dict[str, Any]) -> dict[str, str]:
    superseded = row["plan_revision_no"] is not None and (
        row["plan_revision_no"] != change["current_revision_no"] or row["plan_status"] in ("superseded", "expired")
    )
    if row["decision"] == "rejected":
        detail = "Ce plan ne sera pas exécuté."
        detail += (" Le besoin a changé depuis : cette décision concerne une version précédente."
                   if superseded or change["state"] != "rejected"
                   else " Corriger le besoin produira un nouveau plan, qui demandera une nouvelle décision.")
        return _validity("rejected", detail)
    if row["revoked_at"] is not None:
        return _validity("revoked", REVOKED_REASONS.get(row["revoked_reason"] or "", REVOKED_FALLBACK))
    started = row["exec_started"] is not None or row["exec_state"] not in (None, "pending")
    if started or (row["latest_execution"] and change["state"] in STARTED):
        return _validity("used", "Elle a servi à l'exécution de ce plan et ne peut pas resservir.")
    if change["state"] == "cancelled":
        return _validity("void", "La demande a été annulée avant l'exécution : cette décision n'a rien autorisé.")
    if change["state"] == "blocked" and row["latest_execution"]:
        return _validity("unused", "L'exécution a été bloquée avant de démarrer : cette décision n'a rien "
                                   "exécuté. La cause figure en tête de page.")
    if superseded:
        return _validity("stale", "La demande a changé depuis cette décision : elle ne couvre plus le plan "
                                  "courant, qui demande une nouvelle approbation.")
    if not _still_approver(conn, row["decided_by"], change):
        return _validity("at_risk", f"{row['by_name']} n'a plus le rôle d'approbateur sur ce projet : "
                                    "l'exécution sera refusée à son démarrage.")
    return _validity("valid", "Elle couvre exactement ce plan et cette empreinte, ne sert qu'une fois et reste "
                              "vérifiée au démarrage de chaque étape.")


def _retry_validity(conn: Conn, change: dict[str, Any], row: dict[str, Any]) -> dict[str, str]:
    if row["decision"] == "rejected":
        return _validity("rejected", "Cette reprise ne sera pas exécutée.")
    if row["revoked_at"] is not None:
        return _validity("revoked", REVOKED_REASONS.get(row["revoked_reason"] or "", REVOKED_FALLBACK))
    job = conn.execute(
        "SELECT dispatched_at, state FROM jobs WHERE change_id = %s AND payload->>'retry_approval_id' = %s "
        "ORDER BY created_at DESC LIMIT 1",
        (change["id"], str(row["id"])),
    ).fetchone()
    if job is not None and (job["dispatched_at"] is not None or job["state"] not in ("queued", "leased")):
        return _validity("used", "Elle a servi à cette reprise et ne peut pas resservir.")
    if change["state"] == "cancelled":
        return _validity("void", "La demande a été annulée avant la reprise : cette décision n'a rien autorisé.")
    return _validity("valid", "Elle couvre uniquement cette reprise, sur les machines indiquées, et ne sert "
                              "qu'une fois.")


def _about(row: dict[str, Any]) -> str:
    if row["kind"] == "retry":
        count = len(row["retry_host_ids"] or [])
        return f"Reprise de la configuration sur {count} machine{'s' if count > 1 else ''}"
    which = "plan courant" if row["current_plan"] else "plan précédent"
    if row["plan_version_no"] is None:
        return f"Plan de la demande ({which})"
    return f"Plan de la version {row['plan_version_no']} du besoin ({which})"


def _empty(state: str) -> str:
    if state == "plan_ready":
        return EMPTY_WAITING
    return EMPTY_EARLY if state in BEFORE_PLAN else EMPTY


def for_change(conn: Conn, change: dict[str, Any]) -> dict[str, Any]:
    """Décisions de la demande, la plus récente d'abord. Jamais de secret ni de contexte de session."""
    rows = conn.execute(
        """
        SELECT a.id, a.kind, a.decision, a.bundle_digest, a.decided_by, a.decided_at, a.comment, a.revoked_at,
               a.revoked_reason, u.display_name AS by_name,
               p.version_no AS plan_version_no, p.revision_no AS plan_revision_no, p.status AS plan_status,
               e.state AS exec_state, e.started_at AS exec_started, r.host_ids AS retry_host_ids,
               e.id IS NOT NULL AND e.id = (SELECT x.id FROM executions x WHERE x.change_id = a.change_id
                                            ORDER BY x.created_at DESC, x.id DESC LIMIT 1) AS latest_execution,
               a.plan_id IS NOT NULL AND a.plan_id = (SELECT q.id FROM plans q WHERE q.change_id = a.change_id
                                                      ORDER BY q.created_at DESC LIMIT 1) AS current_plan
        FROM approvals a
        JOIN users u ON u.id = a.decided_by
        LEFT JOIN plans p ON p.id = a.plan_id
        LEFT JOIN executions e ON e.approval_id = a.id
        LEFT JOIN retry_requests r ON r.id = a.retry_request_id
        WHERE a.change_id = %s
        ORDER BY a.decided_at DESC, a.id DESC
        """,
        (change["id"],),
    ).fetchall()
    items = []
    for row in rows:
        validity = (_retry_validity if row["kind"] == "retry" else _plan_validity)(conn, change, row)
        items.append({
            "id": str(row["id"]),
            "subject": row["kind"],
            "subject_label": SUBJECT_LABELS[row["kind"]],
            "decision": row["decision"],
            "decision_label": DECISION_LABELS[row["decision"]],
            "by": row["by_name"],
            "at": _iso(row["decided_at"]),
            "comment": row["comment"] or None,
            "about": _about(row),
            "digest": row["bundle_digest"],
            "validity": validity,
        })
    return {
        "items": items,
        "empty": None if items else _empty(change["state"]),
    }
