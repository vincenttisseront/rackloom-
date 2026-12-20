"""Rapport hebdomadaire par projet (ADR-0023, vague 5b, évolution 17).

Chaque lundi à partir de 7 h (heure locale du projet), la faucheuse du worker compose le rapport de la
semaine écoulée, l'enregistre (ajout seul) et prévient les abonnés dans Rackloom. L'envoi par e-mail arrive
avec les canaux de notification (vague 6) : d'ici là il est affiché « non disponible ». Le rapport ne
contient que des comptes, des titres de demandes du projet et des liens vers les pages authentifiées.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from .. import audit, channels, clock, events, notifications, outcome, projects
from ..db import Conn, Jsonb
from ..errors import ApiError, not_found
from ..identity.authz import Principal, load_bindings, require_project
from ..ids import uuid7
from ..insights import _updates, leadtime
from ..projects import calendars

SEND_HOUR = 7
CHANNELS = ("app", "email")


def project_tz(conn: Conn, project: dict[str, Any]) -> ZoneInfo:
    envs = projects.environments(conn, project["id"])
    name = calendars.timezone_of(conn, envs[0]["id"]) if envs else calendars.DEFAULT_TZ
    return ZoneInfo(name)


def bounds(week_start: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(week_start, time(0), tz)
    end = datetime.combine(week_start + timedelta(days=7), time(0), tz)
    return start.astimezone(UTC), end.astimezone(UTC)


def last_complete_week(now: datetime, tz: ZoneInfo) -> date:
    local = now.astimezone(tz).date()
    this_monday = local - timedelta(days=local.weekday())
    return this_monday - timedelta(days=7)


def _changes(conn: Conn, project_id: UUID, since: datetime, until: datetime) -> list[dict[str, Any]]:
    return conn.execute(
        """
        SELECT DISTINCT ON (c.id) c.id, c.seq, c.title, t.to_state, t.at, e.name AS env_name,
               COALESCE(e.is_production, false) AS is_production
        FROM state_transitions t JOIN changes c ON c.id = t.change_id LEFT JOIN environments e
        ON e.id = c.environment_id
        WHERE c.project_id = %s AND t.to_state IN ('succeeded', 'partially_succeeded', 'failed')
        AND t.at >= %s AND t.at < %s ORDER BY c.id, t.at DESC
        """,
        (project_id, since, until),
    ).fetchall()


def _outcomes(conn: Conn, done: list[dict[str, Any]]) -> dict[str, Any]:
    """Classement des demandes terminées de la semaine : réussites réelles, terminées en simulation, échecs.

    Une demande dont une étape a été simulée n'est jamais comptée comme une réussite réelle (T02, T03)."""
    with_simulated_step = outcome.simulated_ids(conn, [c["id"] for c in done])
    sim_ids = {c["id"] for c in done if c["to_state"] != "failed" and c["id"] in with_simulated_step}
    failed = sum(1 for c in done if c["to_state"] == "failed")
    real = len(done) - failed - len(sim_ids)
    return {
        "succeeded": real,
        "simulated": len(sim_ids),
        "failed": failed,
        "success_rate": outcome.success_rate(real, failed),
        "list": [{"change_id": str(c["id"]), "ref": f"CHG-{c['seq']:04d}", "title": c["title"],
                  "environment": c["env_name"], "is_production": c["is_production"],
                  "simulated": c["id"] in sim_ids,
                  "outcome": "Échec" if c["to_state"] == "failed" else (
                      "Terminée (simulé)" if c["id"] in sim_ids else "Réussie")}
                 for c in sorted(done, key=lambda x: x["at"])][:20],
    }


def reread(conn: Conn, row: dict[str, Any]) -> dict[str, Any]:
    """Corps d'un rapport enregistré, relu avec le classement en vigueur.

    Un rapport ancien a pu compter une demande terminée en simulation parmi les réussies : les compteurs, la
    liste et le délai sont recalculés à la lecture, sur la même semaine ; le reste du rapport est celui enregistré."""
    body: dict[str, Any] = dict(row["body"])
    week_start = date.fromisoformat(str(body["week_start"]))
    since, until = bounds(week_start, ZoneInfo(str(body.get("timezone") or calendars.DEFAULT_TZ)))
    outcomes = _outcomes(conn, _changes(conn, row["project_id"], since, until))
    stored = body.get("changes") or {}
    reclassified = any(stored.get(k, 0) != outcomes[k] for k in ("succeeded", "simulated", "failed"))
    lt = leadtime._summary(leadtime._items(conn, [row["project_id"]], since, until))
    body["changes"] = {**stored, **outcomes}
    body["lead_time"] = {**(body.get("lead_time") or {}), "count": lt["count"], "median_label": lt["median_label"],
                         "p90_label": lt["p90_label"], "bottleneck": lt["bottleneck"],
                         "simulated": {"count": lt["simulated"]["count"],
                                       "median_label": lt["simulated"]["median_label"],
                                       "p90_label": lt["simulated"]["p90_label"]}}
    body["reclassified"] = reclassified
    body["reclassified_note"] = (
        "Ce rapport a été relu avec le classement en vigueur : une demande dont une étape a été simulée n'est "
        "plus comptée parmi les réussites." if reclassified else None)
    return body


def compose(conn: Conn, project: dict[str, Any], week_start: date, *, until: datetime | None = None) -> dict[str, Any]:
    tz = project_tz(conn, project)
    since, end = bounds(week_start, tz)
    until = min(until or end, end)
    done = _changes(conn, project["id"], since, until)
    created = conn.execute(
        "SELECT count(*) AS n FROM changes WHERE project_id = %s AND created_at >= %s AND created_at < %s",
        (project["id"], since, until),
    ).fetchone()
    items = leadtime._items(conn, [project["id"]], since, until)
    lt = leadtime._summary(items)
    deps = conn.execute("SELECT * FROM deployments WHERE project_id = %s AND status = 'active'",
                        (project["id"],)).fetchall()
    drift = conn.execute(
        """
        SELECT count(*) AS n FROM deployments d JOIN LATERAL (
            SELECT status FROM drift_scans s WHERE s.deployment_id = d.id ORDER BY started_at DESC LIMIT 1
        ) s ON true WHERE d.project_id = %s AND d.status = 'active' AND s.status = 'drift'
        """,
        (project["id"],),
    ).fetchone()
    coach = conn.execute(
        """
        SELECT count(DISTINCT t.id) AS turns,
               count(f.id) FILTER (WHERE f.decision = 'applied') AS applied,
               count(f.id) FILTER (WHERE f.decision = 'dismissed') AS dismissed
        FROM coach_turns t LEFT JOIN coach_feedback f ON f.turn_id = t.id
        WHERE t.project_id = %s AND t.created_at >= %s AND t.created_at < %s
        """,
        (project["id"], since, until),
    ).fetchone()
    nxt_start, nxt_end = end, end + timedelta(days=7)
    freezes = conn.execute(
        "SELECT f.starts_at, f.ends_at, f.reason, e.name FROM calendar_freezes f JOIN environments e "
        "ON e.id = f.environment_id WHERE f.project_id = %s AND f.cancelled_at IS NULL AND f.ends_at > %s "
        "AND f.starts_at < %s ORDER BY f.starts_at",
        (project["id"], nxt_start, nxt_end),
    ).fetchall()
    leases = conn.execute(
        "SELECT count(*) AS n FROM deployment_leases WHERE project_id = %s AND state IN ('active', 'reminded') "
        "AND expires_on < %s",
        (project["id"], (nxt_end + timedelta(days=7)).astimezone(tz).date()),
    ).fetchone()
    waiting = conn.execute(
        "SELECT count(*) AS n FROM changes WHERE project_id = %s AND state IN ('plan_ready', 'approved')",
        (project["id"],),
    ).fetchone()
    outcomes = _outcomes(conn, done)
    simulated, failed = outcomes["simulated"], outcomes["failed"]
    updates = _updates(conn, project, deps)
    decided = int(coach["applied"] if coach else 0) + int(coach["dismissed"] if coach else 0)
    highlights = []
    if failed:
        highlights.append(f"{failed} demande(s) en échec : à examiner.")
    if simulated:
        highlights.append(f"{simulated} demande(s) terminée(s) en simulation : rien de réel n'a été modifié "
                          "pour les étapes simulées.")
    if lt["bottleneck"]:
        highlights.append(f"Étape la plus longue des réussites réelles : {lt['bottleneck'].lower()} "
                          f"({lt['median_label']} en médiane).")
    if drift and drift["n"]:
        highlights.append(f"{drift['n']} écart(s) de configuration ouverts.")
    if updates:
        highlights.append(f"{updates} mise(s) à jour disponible(s).")
    if not highlights:
        highlights.append("Semaine calme : rien à signaler.")
    return {
        "project": {"slug": project["slug"], "name": project["name"]},
        "week_start": week_start.isoformat(),
        "week_end": (week_start + timedelta(days=6)).isoformat(),
        "timezone": tz.key,
        "partial": until < end,
        "changes": {
            "created": int(created["n"]) if created else 0,
            **outcomes,
            "waiting_now": int(waiting["n"]) if waiting else 0,
        },
        # T03 : délai des réussites réelles ; les demandes terminées en simulation ont le leur, à part.
        "lead_time": {"count": lt["count"], "median_label": lt["median_label"], "p90_label": lt["p90_label"],
                      "bottleneck": lt["bottleneck"],
                      "simulated": {"count": lt["simulated"]["count"],
                                    "median_label": lt["simulated"]["median_label"],
                                    "p90_label": lt["simulated"]["p90_label"]}},
        "fleet": {"deployments": len(deps), "failed_services": sum(1 for d in deps if d["service_status"] == "failed"),
                  "drift": int(drift["n"]) if drift else 0, "updates": updates},
        "assistant": {"turns": int(coach["turns"]) if coach else 0, "applied": int(coach["applied"]) if coach else 0,
                      "dismissed": int(coach["dismissed"]) if coach else 0,
                      "acceptance_rate": round(100 * int(coach["applied"]) / decided) if coach and decided else None},
        "next_week": {
            "freezes": [{"environment": f["name"], "from": f["starts_at"].isoformat(), "to": f["ends_at"].isoformat(),
                         "reason": f["reason"]} for f in freezes],
            "leases_expiring": int(leases["n"]) if leases else 0,
        },
        "highlights": highlights,
        "links": {"dashboard": "/tableau-de-bord", "project": f"/projets/{project['slug']}",
                  "lead_times": f"/delais?projet={project['slug']}", "fleet": f"/projets/{project['slug']}/etat"},
    }


# --- Abonnements -------------------------------------------------------------------------------------


def _latest(conn: Conn, user_id: UUID, project_id: UUID, channel: str) -> dict[str, Any] | None:
    row: dict[str, Any] | None = conn.execute(
        "SELECT * FROM report_subscriptions WHERE user_id = %s AND project_id = %s AND channel = %s "
        "ORDER BY created_at DESC, id DESC LIMIT 1",
        (user_id, project_id, channel),
    ).fetchone()
    return row


def subscription(conn: Conn, user_id: UUID, project_id: UUID) -> dict[str, Any]:
    app = _latest(conn, user_id, project_id, "app")
    mail = _latest(conn, user_id, project_id, "email")
    channel = channels.email_channel(conn)
    return {
        "app": bool(app and app["enabled"]),
        "email": {
            "available": channel is not None,
            "enabled": bool(mail and mail["enabled"]) and channel is not None,
            "simulated": bool(channel and channel["mode"] == "simulated"),
            "label": None if channel else "non disponible : aucun canal e-mail configuré par l'administrateur",
        },
        "since": app["created_at"].isoformat() if app else None,
    }


def set_subscription(conn: Conn, principal: Principal, project: dict[str, Any], body: Any,
                     request_id: str | None = None) -> dict[str, Any]:
    require_project(principal, project["id"])
    if not isinstance(body, dict) or set(body) - {"channel", "enabled"}:
        raise ApiError(422, "field_not_allowed", "champs attendus : channel, enabled", field="/")
    channel = body.get("channel", "app")
    if channel not in CHANNELS:
        raise ApiError(422, "invalid_channel", "canal attendu : app ou email", field="/channel")
    if channel == "email" and body.get("enabled") is True and channels.email_channel(conn) is None:
        raise ApiError(422, "channel_unavailable", "aucun canal e-mail configuré : l'envoi n'est pas disponible",
                       field="/channel")
    enabled = body.get("enabled")
    if not isinstance(enabled, bool):
        raise ApiError(422, "invalid_value", "enabled attendu : vrai ou faux", field="/enabled")
    conn.execute(
        "INSERT INTO report_subscriptions (id, user_id, project_id, channel, enabled) VALUES (%s, %s, %s, %s, %s)",
        (uuid7(), principal.user_id, project["id"], channel, enabled),
    )
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="report.subscription",
                 outcome="ok", project_id=project["id"], targets={"project": project["slug"]},
                 policy_decision={"channel": channel, "enabled": enabled}, request_id=request_id)
    return subscription(conn, principal.user_id, project["id"])


def _subscribers(conn: Conn, project_id: UUID) -> list[UUID]:
    rows = conn.execute(
        "SELECT DISTINCT ON (user_id) user_id, enabled FROM report_subscriptions WHERE project_id = %s "
        "AND channel = 'app' ORDER BY user_id, created_at DESC, id DESC",
        (project_id,),
    ).fetchall()
    out = []
    for r in rows:
        if not r["enabled"]:
            continue
        user = conn.execute("SELECT status FROM users WHERE id = %s", (r["user_id"],)).fetchone()
        if user is None or user["status"] != "active":
            continue
        bindings = load_bindings(conn, r["user_id"])
        # Le droit est relu à l'envoi : un rôle retiré arrête le rapport.
        if any(b.project_id == project_id or (b.project_id is None and b.role == "auditor") for b in bindings):
            out.append(r["user_id"])
    return out


# --- Génération --------------------------------------------------------------------------------------


def view(conn: Conn, row: dict[str, Any]) -> dict[str, Any]:
    return {**reread(conn, row), "id": str(row["id"]), "generated_at": row["generated_at"].isoformat(),
            "source": row["source"]}


def generate(conn: Conn, project: dict[str, Any], week_start: date, *, source: str) -> dict[str, Any] | None:
    """Compose et enregistre le rapport d'une semaine révolue ; None s'il existe déjà."""
    body = compose(conn, project, week_start)
    row = conn.execute(
        "INSERT INTO weekly_reports (id, project_id, week_start, timezone, body, source, generated_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (project_id, week_start) DO NOTHING RETURNING *",
        (uuid7(), project["id"], week_start, body["timezone"], Jsonb(body), source, clock.now()),
    ).fetchone()
    if row is None:
        return None
    # Les canaux Teams, Slack et e-mail suivent le journal d'événements (vague 6a).
    events.emit(conn, type="report.weekly", source="system", project_id=project["id"],
                data={"week_start": week_start.isoformat(), "week_label": week_start.strftime("%d/%m/%Y")},
                dedupe_key=f"report.weekly:{project['id']}:{week_start.isoformat()}")
    for user_id in _subscribers(conn, project["id"]):
        notifications.notify_user(
            conn,
            user_id=user_id,
            title=f"Rapport de la semaine du {week_start.strftime('%d/%m')} : {project['name']}",
            body=" ".join(body["highlights"])[:900],
            href=f"/projets/{project['slug']}/rapports/{week_start.isoformat()}",
            dedupe_key=f"report.weekly:{project['id']}:{week_start.isoformat()}",
            kind="weekly_report",
            project_id=project["id"],
        )
    return row


def sweep(conn: Conn) -> dict[str, int]:
    """Faucheuse : à partir du lundi 7 h locales, le rapport de la semaine écoulée de chaque projet."""
    now = clock.now()
    made = 0
    for project in conn.execute("SELECT * FROM projects ORDER BY slug").fetchall():
        tz = project_tz(conn, project)
        local = now.astimezone(tz)
        week = last_complete_week(now, tz)
        due = datetime.combine(week + timedelta(days=7), time(SEND_HOUR), tz)
        if local < due:
            continue
        exists = conn.execute("SELECT 1 FROM weekly_reports WHERE project_id = %s AND week_start = %s",
                              (project["id"], week)).fetchone()
        if exists is None and generate(conn, project, week, source="schedule") is not None:
            made += 1
    return {"weekly_reports": made}


# --- Lecture -----------------------------------------------------------------------------------------


def list_for_project(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    require_project(principal, project["id"])
    rows = conn.execute(
        "SELECT * FROM weekly_reports WHERE project_id = %s ORDER BY week_start DESC LIMIT 26",
        (project["id"],),
    ).fetchall()
    # Les compteurs de la liste sont relus avec le classement en vigueur, comme la page du rapport.
    items = []
    for r in rows:
        counts = reread(conn, r)["changes"]
        items.append({"week_start": r["week_start"].isoformat(), "generated_at": r["generated_at"].isoformat(),
                      "highlights": r["body"].get("highlights"), "succeeded": counts["succeeded"],
                      "simulated": counts["simulated"], "failed": counts["failed"],
                      "success_rate": counts["success_rate"]})
    return {
        "project": {"slug": project["slug"], "name": project["name"]},
        "items": items,
        "subscription": subscription(conn, principal.user_id, project["id"]),
        "schedule": f"chaque lundi à partir de {SEND_HOUR} h ({project_tz(conn, project).key})",
    }


def get(conn: Conn, principal: Principal, project: dict[str, Any], week: str) -> dict[str, Any]:
    require_project(principal, project["id"])
    try:
        week_start = date.fromisoformat(week)
    except ValueError as exc:
        raise ApiError(422, "invalid_week", "semaine attendue : AAAA-MM-JJ (lundi)", field="/week") from exc
    row = conn.execute("SELECT * FROM weekly_reports WHERE project_id = %s AND week_start = %s",
                       (project["id"], week_start)).fetchone()
    if row is None:
        raise not_found("rapport")
    return view(conn, row)


def preview(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    """Semaine en cours jusqu'à maintenant ; rien n'est enregistré ni envoyé."""
    require_project(principal, project["id"])
    tz = project_tz(conn, project)
    local = clock.now().astimezone(tz).date()
    monday = local - timedelta(days=local.weekday())
    return {**compose(conn, project, monday, until=clock.now()), "preview": True}
