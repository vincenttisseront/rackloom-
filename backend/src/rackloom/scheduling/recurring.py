"""Récurrences : Rackloom ouvre seul, à date fixe, une demande que des humains approuvent (évolution 10).

Une récurrence porte sur un déploiement (ses machines enrôlées) et un rythme (chaque semaine ou un
lundi donné du mois, à une heure locale). À chaque échéance, la faucheuse ouvre la campagne de correctifs
au nom de la personne qui a créé la récurrence, si elle a toujours le droit ; la demande reste un
brouillon à relire, déposer et faire approuver (invariants 9 et 12). Une échéance impossible (demande
déjà en cours, droit retiré, machine non enrôlée) est consignée « ignorée » avec son motif, jamais forcée.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from .. import audit, clock, notifications
from ..changes import service
from ..db import Conn
from ..errors import ApiError, not_found
from ..identity.authz import Principal, load_bindings, require_project, require_role
from ..ids import uuid7
from ..projects import calendars
from ..redact import redact

KINDS = {"patch": "Campagne de correctifs"}
CADENCES = {"weekly": "Chaque semaine", "monthly": "Chaque mois"}
ORDINALS = {1: "1er", 2: "2e", 3: "3e", 4: "4e"}


def _rhythm_label(plan: dict[str, Any]) -> str:
    day = calendars.WEEKDAY_NAMES[plan["weekday"]]
    at = plan["time_local"].strftime("%H:%M")
    if plan["cadence"] == "weekly":
        return f"chaque {day} à {at}"
    return f"le {ORDINALS[plan['week_of_month']]} {day} du mois à {at}"


def next_due(plan: dict[str, Any], after: datetime) -> datetime:
    """Prochaine échéance strictement après `after`, en heure locale du fuseau de la récurrence."""
    tz = ZoneInfo(plan["timezone"])
    local = after.astimezone(tz)
    t: time = plan["time_local"]

    def at(day: date) -> datetime:
        return datetime(day.year, day.month, day.day, t.hour, t.minute, tzinfo=tz).astimezone(UTC)

    if plan["cadence"] == "weekly":
        for offset in range(0, 8):
            day = local.date() + timedelta(days=offset)
            if day.weekday() == plan["weekday"] and at(day) > after:
                return at(day)
    else:
        year, month = local.year, local.month
        for _ in range(0, 3):
            first = date(year, month, 1)
            delta = (plan["weekday"] - first.weekday()) % 7
            day = first + timedelta(days=delta + 7 * (plan["week_of_month"] - 1))
            if at(day) > after:
                return at(day)
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    raise ApiError(422, "invalid_rhythm", "rythme sans échéance calculable", field="/cadence")


def _hosts(conn: Conn, deployment_id: UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT * FROM hosts WHERE deployment_id = %s AND enrolled_at IS NOT NULL "
        "AND deployment_state NOT IN ('out_of_scope', 'created') ORDER BY name",
        (deployment_id,),
    ).fetchall()


def _deployment(conn: Conn, principal: Principal, project: dict[str, Any], raw: Any) -> dict[str, Any]:
    try:
        dep_id = UUID(str(raw))
    except ValueError as exc:
        raise ApiError(422, "invalid_value", "déploiement invalide", field="/deployment_id") from exc
    dep = conn.execute(
        "SELECT d.*, e.slug AS env_slug, e.name AS env_name, e.is_production FROM deployments d "
        "JOIN environments e ON e.id = d.environment_id WHERE d.id = %s AND d.project_id = %s",
        (dep_id, project["id"]),
    ).fetchone()
    if dep is None:
        raise not_found("déploiement")
    return dep


def _validate(conn: Conn, principal: Principal, project: dict[str, Any], body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise ApiError(422, "field_not_allowed", "objet attendu", field="/")
    allowed = {"deployment_id", "kind", "cadence", "weekday", "week_of_month", "time_local", "title", "reason"}
    for key in body:
        if key not in allowed:
            raise ApiError(422, "field_not_allowed", f"champ « {key} » refusé", field=f"/{key}")
    kind = body.get("kind", "patch")
    if kind not in KINDS:
        raise ApiError(422, "invalid_kind", "type attendu : patch", field="/kind")
    dep = _deployment(conn, principal, project, body.get("deployment_id"))
    require_role(principal, "operator", project["id"], dep["environment_id"])
    if dep["status"] != "active":
        raise ApiError(409, "deployment_not_active", "seul un déploiement actif reçoit une récurrence")
    cadence = body.get("cadence")
    if cadence not in CADENCES:
        raise ApiError(422, "invalid_cadence", "rythme attendu : weekly ou monthly", field="/cadence")
    weekday = body.get("weekday")
    if not isinstance(weekday, int) or isinstance(weekday, bool) or not 0 <= weekday <= 6:
        raise ApiError(422, "invalid_weekdays", "jour 0 (lundi) à 6 (dimanche)", field="/weekday")
    week = body.get("week_of_month")
    if cadence == "monthly":
        if not isinstance(week, int) or isinstance(week, bool) or not 1 <= week <= 4:
            raise ApiError(422, "invalid_week", "semaine du mois : 1 à 4", field="/week_of_month")
    else:
        week = None
    t = calendars._parse_time(body.get("time_local"), "time_local")
    title = redact(str(body.get("title") or "").strip())[:120] or f"{KINDS[kind]} {dep['env_name']}"
    reason = redact(str(body.get("reason") or "").strip())
    if not 3 <= len(reason) <= 500:
        raise ApiError(422, "reason_required", "motif obligatoire (3 à 500 caractères)", field="/reason")
    tz = calendars.timezone_of(conn, dep["environment_id"])
    return {
        "kind": kind,
        "deployment": dep,
        "cadence": cadence,
        "weekday": weekday,
        "week_of_month": week,
        "time_local": t,
        "timezone": tz,
        "title": title,
        "reason": reason,
    }


def preview(conn: Conn, principal: Principal, project: dict[str, Any], body: Any) -> dict[str, Any]:
    spec = _validate(conn, principal, project, body)
    dep = spec["deployment"]
    occurrences: list[datetime] = []
    cursor = clock.now()
    for _ in range(3):
        cursor = next_due(spec, cursor)
        occurrences.append(cursor)
    hosts = _hosts(conn, dep["id"])
    blocked = []
    if not hosts:
        blocked.append(
            {"code": "host_not_enrolled", "message": "aucune machine enrôlée dans ce déploiement : rien à corriger"}
        )
    tz = ZoneInfo(spec["timezone"])
    return {
        "title": spec["title"],
        "rhythm": _rhythm_label(spec),
        "timezone": spec["timezone"],
        "environment": dep["env_slug"],
        "is_production": bool(dep["is_production"]),
        "next": [o.astimezone(tz).strftime("%d/%m/%Y %H:%M") for o in occurrences],
        "next_iso": [o.isoformat() for o in occurrences],
        "hosts": [h["name"] for h in hosts],
        "blocked": blocked,
        "lines": [
            f"Rackloom ouvrira {KINDS[spec['kind']].lower()} {_rhythm_label(spec)} ({spec['timezone']}).",
            "Chaque demande ouverte reste un brouillon : relecture, dépôt et approbation habituels.",
            "Une échéance impossible (demande déjà en cours, droit retiré) est ignorée et consignée.",
        ],
    }


def create(
    conn: Conn, principal: Principal, project: dict[str, Any], body: Any, request_id: str | None = None
) -> dict[str, Any]:
    spec = _validate(conn, principal, project, body)
    dep = spec["deployment"]
    if not _hosts(conn, dep["id"]):
        raise ApiError(422, "host_not_enrolled", "aucune machine enrôlée dans ce déploiement : rien à corriger")
    due = next_due(spec, clock.now())
    row = conn.execute(
        "INSERT INTO recurring_plans (id, project_id, environment_id, deployment_id, kind, cadence, weekday, "
        "week_of_month, time_local, timezone, title, reason, owner_id, next_due_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            project["id"],
            dep["environment_id"],
            dep["id"],
            spec["kind"],
            spec["cadence"],
            spec["weekday"],
            spec["week_of_month"],
            spec["time_local"],
            spec["timezone"],
            spec["title"],
            spec["reason"],
            principal.user_id,
            due,
        ),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="recurrence.create",
        outcome="ok",
        project_id=project["id"],
        targets={"recurrence": str(row["id"]), "deployment": str(dep["id"])},
        policy_decision={"reason": spec["reason"], "rhythm": _rhythm_label(spec)},
        request_id=request_id,
    )
    return view(conn, principal, row)


def _get(conn: Conn, principal: Principal, plan_id: UUID, *, for_update: bool = False) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM recurring_plans WHERE id = %s" + (" FOR UPDATE" if for_update else ""), (plan_id,)
    ).fetchone()
    if row is None:
        raise not_found("récurrence")
    require_project(principal, row["project_id"], "récurrence")
    return row


def change_state(
    conn: Conn, principal: Principal, plan_id: UUID, action: str, body: Any, request_id: str | None = None
) -> dict[str, Any]:
    row = _get(conn, principal, plan_id, for_update=True)
    require_role(principal, "operator", row["project_id"], row["environment_id"])
    reason = redact(str((body or {}).get("reason") or "").strip()) if isinstance(body, dict) else ""
    if not 3 <= len(reason) <= 500:
        raise ApiError(422, "reason_required", "motif obligatoire (3 à 500 caractères)", field="/reason")
    if row["revoked_at"] is not None:
        raise ApiError(409, "recurrence_revoked", "récurrence arrêtée")
    updated: dict[str, Any] | None
    if action == "pause":
        if row["paused_at"] is not None:
            raise ApiError(409, "already_paused", "récurrence déjà suspendue")
        updated = conn.execute(
            "UPDATE recurring_plans SET paused_at = now(), paused_by = %s, state_reason = %s WHERE id = %s RETURNING *",
            (principal.user_id, reason, plan_id),
        ).fetchone()
    elif action == "resume":
        if row["paused_at"] is None:
            raise ApiError(409, "not_paused", "récurrence active")
        due = next_due(row, clock.now())
        # Reprendre au nom de qui reprend : c'est désormais son droit qui ouvre les demandes.
        updated = conn.execute(
            "UPDATE recurring_plans SET paused_at = NULL, paused_by = NULL, state_reason = %s, owner_id = %s, "
            "next_due_at = %s WHERE id = %s RETURNING *",
            (reason, principal.user_id, due, plan_id),
        ).fetchone()
    elif action == "revoke":
        updated = conn.execute(
            "UPDATE recurring_plans SET revoked_at = now(), revoked_by = %s, state_reason = %s WHERE id = %s "
            "RETURNING *",
            (principal.user_id, reason, plan_id),
        ).fetchone()
    else:
        raise ApiError(422, "invalid_action", "action attendue : pause, resume ou revoke")
    assert updated is not None
    row = updated
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action=f"recurrence.{action}",
        outcome="ok",
        project_id=row["project_id"],
        targets={"recurrence": str(plan_id)},
        policy_decision={"reason": reason},
        request_id=request_id,
    )
    return view(conn, principal, row)


def view(conn: Conn, principal: Principal | None, row: dict[str, Any]) -> dict[str, Any]:
    tz = ZoneInfo(row["timezone"])
    dep = conn.execute(
        "SELECT d.template_slug, d.instances, e.slug, e.name FROM deployments d JOIN environments e "
        "ON e.id = d.environment_id WHERE d.id = %s",
        (row["deployment_id"],),
    ).fetchone()
    owner = conn.execute("SELECT display_name FROM users WHERE id = %s", (row["owner_id"],)).fetchone()
    runs = conn.execute(
        "SELECT r.*, c.seq FROM recurring_runs r LEFT JOIN changes c ON c.id = r.change_id WHERE r.plan_id = %s "
        "ORDER BY r.due_at DESC, r.id DESC LIMIT 10",
        (row["id"],),
    ).fetchall()
    state = "revoked" if row["revoked_at"] else "paused" if row["paused_at"] else "active"
    return {
        "id": str(row["id"]),
        "kind": row["kind"],
        "kind_label": KINDS[row["kind"]],
        "title": row["title"],
        "rhythm": _rhythm_label(row),
        "timezone": row["timezone"],
        "environment": dep["slug"] if dep else None,
        "deployment": {
            "id": str(row["deployment_id"]),
            "label": f"{dep['template_slug']} · " + ", ".join(i.get("name", "") for i in (dep["instances"] or []))
            if dep
            else None,
        },
        "owner": owner["display_name"] if owner else None,
        "state": state,
        "state_label": {"active": "Active", "paused": "Suspendue", "revoked": "Arrêtée"}[state],
        "state_reason": row["state_reason"],
        "next_due": row["next_due_at"].astimezone(tz).strftime("%d/%m/%Y %H:%M") if state == "active" else None,
        "next_due_at": row["next_due_at"].isoformat() if state == "active" else None,
        "runs": [
            {
                "due_at": r["due_at"].isoformat(),
                "outcome": r["outcome"],
                "outcome_label": {"opened": "Demande ouverte", "skipped": "Ignorée", "failed": "Échec"}[r["outcome"]],
                "reason": r["reason"],
                "change_id": str(r["change_id"]) if r["change_id"] else None,
                "change_ref": f"CHG-{r['seq']:04d}" if r["seq"] else None,
            }
            for r in runs
        ],
        "can_manage": bool(
            principal and principal.has_role("operator", row["project_id"], row["environment_id"])
        ),
    }


def list_for_project(conn: Conn, principal: Principal, project: dict[str, Any]) -> list[dict[str, Any]]:
    require_project(principal, project["id"])
    rows = conn.execute(
        "SELECT * FROM recurring_plans WHERE project_id = %s ORDER BY revoked_at IS NOT NULL, created_at DESC",
        (project["id"],),
    ).fetchall()
    return [view(conn, principal, r) for r in rows]


def _delegate(conn: Conn, plan: dict[str, Any]) -> Principal | None:
    """Le droit de la personne qui a créé (ou repris) la récurrence, relu à chaque échéance."""
    user = conn.execute(
        "SELECT id, email, display_name, status FROM users WHERE id = %s", (plan["owner_id"],)
    ).fetchone()
    if user is None or user["status"] != "active":
        return None
    p = Principal(
        user_id=user["id"],
        email=user["email"],
        display_name=user["display_name"],
        session_id=plan["id"],
        auth_method="recurrence",
        auth_time=clock.now(),
        bindings=load_bindings(conn, user["id"]),
    )
    return p if p.has_role("operator", plan["project_id"], plan["environment_id"]) else None


def _record(conn: Conn, plan: dict[str, Any], due: datetime, outcome: str, reason: str,
            change_id: UUID | None = None) -> None:
    conn.execute(
        "INSERT INTO recurring_runs (id, plan_id, project_id, due_at, outcome, reason, change_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (uuid7(), plan["id"], plan["project_id"], due, outcome, reason[:500], change_id),
    )


def _occurrence(conn: Conn, plan: dict[str, Any]) -> None:
    from .. import patching

    due = plan["next_due_at"]
    tz = ZoneInfo(plan["timezone"])
    delegate = _delegate(conn, plan)
    if delegate is None:
        _record(conn, plan, due, "skipped", "la personne qui porte la récurrence n'a plus le droit d'opérateur")
        conn.execute(
            "UPDATE recurring_plans SET paused_at = now(), state_reason = %s WHERE id = %s",
            ("suspendue : droit d'opérateur retiré ; reprenez-la pour la porter vous-même", plan["id"]),
        )
        return
    project = conn.execute("SELECT slug FROM projects WHERE id = %s", (plan["project_id"],)).fetchone()
    assert project is not None
    hosts = _hosts(conn, plan["deployment_id"])
    try:
        with conn.transaction():
            if not hosts:
                raise ApiError(422, "host_not_enrolled", "aucune machine enrôlée")
            campaign = patching.create_campaign(
                conn,
                delegate,
                project["slug"],
                {
                    "host_ids": [str(h["id"]) for h in hosts],
                    "title": f"{plan['title']} ({due.astimezone(tz):%d/%m/%Y})",
                },
            )
    except ApiError as exc:
        _record(conn, plan, due, "skipped", exc.message)
    else:
        change_id = UUID(str(campaign["change_id"]))
        _record(conn, plan, due, "opened", "demande ouverte, à relire puis déposer", change_id)
        change = conn.execute("SELECT seq FROM changes WHERE id = %s", (change_id,)).fetchone()
        assert change is not None
        notifications.notify_user(
            conn,
            user_id=delegate.user_id,
            title=f"{plan['title']} : CHG-{change['seq']:04d} ouverte",
            body="Récurrence : campagne ouverte en brouillon ; relisez-la, déposez-la, puis faites-la approuver.",
            href=f"/demandes/{change_id}",
            dedupe_key=f"recurrence.opened:{plan['id']}:{due.isoformat()}",
            project_id=plan["project_id"],
            change_id=change_id,
        )
        audit.record(
            conn,
            actor_type="system",
            actor_id="recurrence",
            action="recurrence.open",
            outcome="ok",
            project_id=plan["project_id"],
            correlation_id=change_id,
            targets={"recurrence": str(plan["id"]), "change": service.change_ref({"seq": change["seq"]})},
            policy_decision={"on_behalf_of": str(delegate.user_id)},
        )
    conn.execute(
        "UPDATE recurring_plans SET next_due_at = %s, last_run_at = now() WHERE id = %s",
        (next_due(plan, max(due, clock.now())), plan["id"]),
    )


def run_due(conn: Conn) -> dict[str, int]:
    rows = conn.execute(
        "SELECT * FROM recurring_plans WHERE revoked_at IS NULL AND paused_at IS NULL AND next_due_at <= %s "
        "ORDER BY next_due_at LIMIT 20 FOR UPDATE SKIP LOCKED",
        (clock.now(),),
    ).fetchall()
    for plan in rows:
        _occurrence(conn, plan)
    return {"recurrences": len(rows)}
