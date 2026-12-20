"""Heure d'exécution demandée pour une demande, et rappels (ADR-0023, évolution 10).

Le demandeur peut indiquer « pas avant tel moment » tant que la demande n'est pas approuvée : l'approbateur
voit cette heure avec le plan, et l'approbation programme le premier job d'écriture à
max(heure demandée, prochaine ouverture du calendrier). Une fois approuvée, l'heure ne bouge plus : la
changer demande une nouvelle approbation (nouvelle version de la demande). Rien n'est exécuté à l'heure
dite si l'admission refuse au démarrage réel (invariant 10).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from .. import audit, clock, notifications, outcome
from ..changes import service
from ..changes.transitions import STATES
from ..db import Conn
from ..errors import ApiError
from ..identity.authz import Principal, require_role
from ..ids import uuid7
from ..projects import calendars
from ..redact import redact

SCHEDULABLE = ("draft", "needs_info", "resolution_blocked", "validated", "planning", "plan_ready", "plan_expired",
               "plan_failed")
REMIND_CHOICES = (0, 15, 60, 240, 1440)
MIN_AHEAD = timedelta(minutes=5)
MAX_AHEAD = timedelta(days=90)


def _state_label(conn: Conn, change: dict[str, Any]) -> str:
    """Libellé d'état cité dans un message : jamais « Succès » si une étape a été simulée (T02)."""
    return outcome.change_label(conn, change, STATES.get(change["state"], change["state"]))


def current(conn: Conn, change_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT s.*, u.display_name AS set_by_name FROM change_schedules s JOIN users u ON u.id = s.set_by "
        "WHERE s.change_id = %s ORDER BY s.created_at DESC, s.id DESC LIMIT 1",
        (change_id,),
    ).fetchone()


def requested_start(conn: Conn, change_id: UUID) -> datetime | None:
    """Instant demandé, ramené à maintenant s'il est passé ; None si la demande n'en porte pas."""
    row = current(conn, change_id)
    if row is None or row["not_before"] is None:
        return None
    return max(row["not_before"], clock.now())


def _effective(conn: Conn, change: dict[str, Any], not_before: datetime | None) -> datetime | None:
    if change.get("environment_id") is None:
        return None
    at = max(not_before, clock.now()) if not_before else None
    return calendars.schedule_run_after(conn, change["environment_id"], at)


def view(conn: Conn, principal: Principal, change: dict[str, Any]) -> dict[str, Any]:
    row = current(conn, change["id"])
    not_before = row["not_before"] if row else None
    effective = _effective(conn, change, not_before)
    editable = change["state"] in SCHEDULABLE and principal.has_role(
        "operator", change["project_id"], change.get("environment_id")
    )
    note = None
    if effective is not None and not_before is not None and effective > not_before + timedelta(seconds=1):
        note = "L'heure demandée tombe hors fenêtre ou pendant un gel : le démarrage attendra l'ouverture suivante."
    elif effective is not None and not_before is None and effective > clock.now() + timedelta(seconds=1):
        note = "Hors fenêtre maintenant : le démarrage attendra l'ouverture suivante."
    history = conn.execute(
        "SELECT s.not_before, s.remind_minutes, s.reason, s.created_at, u.display_name FROM change_schedules s "
        "JOIN users u ON u.id = s.set_by WHERE s.change_id = %s ORDER BY s.created_at DESC, s.id DESC LIMIT 10",
        (change["id"],),
    ).fetchall()
    return {
        "not_before": not_before.isoformat() if not_before else None,
        "remind_minutes": row["remind_minutes"] if row else 60,
        "reason": row["reason"] if row else None,
        "set_by": row["set_by_name"] if row else None,
        "set_at": row["created_at"].isoformat() if row else None,
        "effective_start": effective.isoformat() if effective else None,
        "timezone": calendars.timezone_of(conn, change["environment_id"]) if change.get("environment_id") else None,
        "note": note,
        "editable": editable,
        "locked_reason": None
        if change["state"] in SCHEDULABLE
        else f"demande « {_state_label(conn, change)} » : l'heure fait partie de ce qui a été approuvé",
        "remind_choices": list(REMIND_CHOICES),
        "history": [
            {
                "not_before": h["not_before"].isoformat() if h["not_before"] else None,
                "remind_minutes": h["remind_minutes"],
                "reason": h["reason"],
                "at": h["created_at"].isoformat(),
                "by": h["display_name"],
            }
            for h in history
        ],
    }


def get(conn: Conn, principal: Principal, change_id: UUID) -> dict[str, Any]:
    change = service.get_change(conn, principal, change_id)
    return view(conn, principal, change)


def _parse(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ApiError(422, "invalid_datetime", "horodatage ISO 8601 attendu", field="/not_before") from exc
    if dt.tzinfo is None:
        raise ApiError(422, "invalid_datetime", "indiquez le fuseau de l'heure demandée", field="/not_before")
    return dt


def set_schedule(
    conn: Conn, principal: Principal, change_id: UUID, body: Any, request_id: str | None = None
) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise ApiError(422, "field_not_allowed", "objet attendu", field="/")
    for key in body:
        if key not in ("not_before", "remind_minutes", "reason"):
            raise ApiError(422, "field_not_allowed", f"champ « {key} » refusé", field=f"/{key}")
    change = service.get_change(conn, principal, change_id, for_update=True)
    require_role(principal, "operator", change["project_id"], change.get("environment_id"))
    if change["state"] not in SCHEDULABLE:
        raise ApiError(
            409,
            "schedule_locked",
            f"demande « {_state_label(conn, change)} » : l'heure fait partie de ce qui a été "
            "approuvé ; enregistrez une nouvelle version pour en demander une autre",
        )
    not_before = _parse(body.get("not_before"))
    now = clock.now()
    if not_before is not None:
        if not_before < now + MIN_AHEAD:
            raise ApiError(422, "too_soon", "heure demandée : au moins 5 minutes dans le futur", field="/not_before")
        if not_before > now + MAX_AHEAD:
            raise ApiError(422, "too_far", "heure demandée : 90 jours au plus", field="/not_before")
    remind = body.get("remind_minutes", 60)
    if not isinstance(remind, int) or isinstance(remind, bool) or remind not in REMIND_CHOICES:
        raise ApiError(
            422, "invalid_reminder", f"rappel attendu : {', '.join(map(str, REMIND_CHOICES))}", field="/remind_minutes"
        )
    reason = redact(str(body.get("reason") or "").strip())
    if not 3 <= len(reason) <= 300:
        raise ApiError(422, "reason_required", "motif obligatoire (3 à 300 caractères)", field="/reason")
    previous = current(conn, change_id)
    conn.execute(
        "INSERT INTO change_schedules (id, change_id, project_id, not_before, remind_minutes, reason, set_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (uuid7(), change_id, change["project_id"], not_before, remind, reason, principal.user_id),
    )
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="change.schedule",
        outcome="ok",
        project_id=change["project_id"],
        correlation_id=change_id,
        targets={"change": service.change_ref(change)},
        versions={
            "not_before": not_before.isoformat() if not_before else None,
            "previous": previous["not_before"].isoformat() if previous and previous["not_before"] else None,
        },
        policy_decision={"reason": reason, "remind_minutes": remind},
        request_id=request_id,
    )
    return view(conn, principal, change)


def _approver_ids(conn: Conn, change_id: UUID) -> list[UUID]:
    rows = conn.execute(
        "SELECT DISTINCT decided_by FROM approvals WHERE change_id = %s AND decision = 'approved' "
        "AND revoked_at IS NULL",
        (change_id,),
    ).fetchall()
    return [r["decided_by"] for r in rows]


def remind(conn: Conn) -> dict[str, int]:
    """Rappels avant le démarrage prévu, et heure demandée passée sans approbation. Dédoublonnés."""
    now = clock.now()
    from . import WAIT_KINDS

    sent = missed = 0
    rows = conn.execute(
        """
        SELECT c.id, c.seq, c.title, c.project_id, c.created_by, j.run_after, s.remind_minutes
        FROM jobs j JOIN changes c ON c.id = j.change_id
        JOIN LATERAL (SELECT * FROM change_schedules s WHERE s.change_id = c.id
                      ORDER BY s.created_at DESC, s.id DESC LIMIT 1) s ON true
        WHERE j.state = 'queued' AND j.kind = ANY(%s) AND s.not_before IS NOT NULL AND s.remind_minutes > 0
          AND j.run_after > %s AND j.run_after <= %s + make_interval(mins => s.remind_minutes)
        """,
        (list(WAIT_KINDS), now, now),
    ).fetchall()
    for r in rows:
        ref = service.change_ref(r)
        minutes = max(1, int((r["run_after"] - now).total_seconds() // 60))
        for user_id in {r["created_by"], *_approver_ids(conn, r["id"])}:
            notifications.notify_user(
                conn,
                user_id=user_id,
                title=f"{ref} démarre dans {minutes} min",
                body=f"{r['title']} : exécution prévue, l'admission sera revérifiée au démarrage.",
                href=f"/demandes/{r['id']}",
                dedupe_key=f"schedule.reminder:{r['id']}:{r['run_after'].isoformat()}",
                project_id=r["project_id"],
                change_id=r["id"],
            )
        sent += 1
    late = conn.execute(
        """
        SELECT c.id, c.seq, c.title, c.project_id, c.created_by, s.not_before
        FROM changes c JOIN LATERAL (SELECT * FROM change_schedules s WHERE s.change_id = c.id
                                     ORDER BY s.created_at DESC, s.id DESC LIMIT 1) s ON true
        WHERE c.state = ANY(%s) AND s.not_before IS NOT NULL AND s.not_before <= %s
          AND s.not_before > %s - interval '7 days'
        """,
        (list(SCHEDULABLE), now, now),
    ).fetchall()
    for r in late:
        ref = service.change_ref(r)
        notifications.notify_user(
            conn,
            user_id=r["created_by"],
            title=f"{ref} : l'heure demandée est passée",
            body=f"{r['title']} n'était pas approuvée à l'heure demandée ; elle démarrera après approbation.",
            href=f"/demandes/{r['id']}",
            dedupe_key=f"schedule.missed:{r['id']}:{r['not_before'].isoformat()}",
            project_id=r["project_id"],
            change_id=r["id"],
        )
        missed += 1
    return {"reminders": sent, "missed": missed}
