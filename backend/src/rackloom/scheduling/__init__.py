"""Calendrier du projet, exécution planifiée, rappels et récurrences (ADR-0023, évolutions 8 et 10).

Le calendrier réunit, pour chaque environnement du projet, l'état d'écriture actuel (gel d'urgence,
gel planifié, hors fenêtre, ouvert), la prochaine ouverture, une semaine de fenêtres et les demandes
qui attendent. L'impact d'une fenêtre ou d'un gel se calcule avant de l'enregistrer, en lecture seule ;
l'enregistrement reste celui du calendrier (`projects.calendars`, droit approbateur).

Rien ici ne démarre un job : une heure demandée ne fait que retarder le premier job d'écriture créé à
l'approbation, et l'admission est toujours évaluée au démarrage réel (invariant 10).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from .. import clock, projects
from ..changes import service
from ..db import Conn
from ..errors import ApiError
from ..identity.authz import Principal, require_project
from ..projects import calendars, freezes

# Jobs créés à l'approbation et retenus par `run_after` (fenêtre, heure demandée).
WAIT_KINDS = ("tf_apply", "vm_restore", "service_restart", "lease_retire", "app_deploy", "access_apply", "host_patch")
DAY_LABELS = ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim.")
STATE_LABELS = {
    "frozen": "Gelé (gel d'urgence)",
    "calendar_frozen": "Gel planifié en cours",
    "outside_change_window": "Hors fenêtre",
    "in_window": "Dans une fenêtre",
    "open": "Ouvert (aucune fenêtre)",
}


def _iso(value: Any) -> str | None:
    return value.isoformat() if isinstance(value, datetime) else None


def _hm(t: time) -> str:
    return t.strftime("%H:%M")


def _day_cells(
    conn: Conn, environment_id: UUID, windows: list[dict[str, Any]], tz: ZoneInfo, start: date, days: int = 7
) -> list[dict[str, Any]]:
    """Une semaine : plages ouvertes (heure locale) et gels planifiés qui recouvrent chaque jour."""
    first = datetime(start.year, start.month, start.day, tzinfo=tz).astimezone(UTC)
    last = first + timedelta(days=days + 1)
    planned = conn.execute(
        "SELECT * FROM calendar_freezes WHERE environment_id = %s AND cancelled_at IS NULL "
        "AND starts_at < %s AND ends_at > %s ORDER BY starts_at",
        (environment_id, last, first),
    ).fetchall()
    cells = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        wd = day.weekday()
        slots: list[str] = []
        for w in windows:
            s, e, wdays = w["start_local"], w["end_local"], set(w["weekdays"])
            if s < e:
                if wd in wdays:
                    slots.append(f"{_hm(s)}–{_hm(e)}")
            else:
                if (wd - 1) % 7 in wdays:
                    slots.append(f"00:00–{_hm(e)}")
                if wd in wdays:
                    slots.append(f"{_hm(s)}–24:00")
        day_start = datetime(day.year, day.month, day.day, tzinfo=tz)
        day_end = day_start + timedelta(days=1)
        frozen = []
        for f in planned:
            fs, fe = f["starts_at"].astimezone(tz), f["ends_at"].astimezone(tz)
            if fs < day_end and fe > day_start:
                frm = "00:00" if fs <= day_start else fs.strftime("%H:%M")
                to = "24:00" if fe >= day_end else fe.strftime("%H:%M")
                frozen.append({"from": frm, "to": to, "reason": f["reason"]})
        all_day_frozen = any(x["from"] == "00:00" and x["to"] == "24:00" for x in frozen)
        cells.append(
            {
                "date": day.isoformat(),
                "label": f"{DAY_LABELS[wd]} {day.day:02d}/{day.month:02d}",
                "open": [] if all_day_frozen else (sorted(slots) if windows else ["toute la journée"]),
                "frozen": frozen,
            }
        )
    return cells


def waiting(conn: Conn, environment_id: UUID) -> list[dict[str, Any]]:
    """Demandes approuvées dont le premier job d'écriture attend son heure (fenêtre ou heure demandée)."""
    now = clock.now()
    rows = conn.execute(
        "SELECT DISTINCT ON (c.id) c.id, c.seq, c.title, c.state, j.run_after, j.kind FROM jobs j "
        "JOIN changes c ON c.id = j.change_id WHERE c.environment_id = %s AND j.state = 'queued' "
        "AND j.kind = ANY(%s) AND j.run_after > %s ORDER BY c.id, j.run_after",
        (environment_id, list(WAIT_KINDS), now),
    ).fetchall()
    from . import start as start_mod

    out = []
    for r in sorted(rows, key=lambda x: x["run_after"]):
        sched = start_mod.current(conn, r["id"])
        asked = sched["not_before"] if sched and sched["not_before"] else None
        out.append(
            {
                "change_id": str(r["id"]),
                "ref": service.change_ref(r),
                "title": r["title"],
                "run_after": r["run_after"].isoformat(),
                "because": "heure demandée" if asked and asked >= r["run_after"] - timedelta(seconds=1) else "fenêtre",
            }
        )
    return out


def scheduled(conn: Conn, environment_id: UUID) -> list[dict[str, Any]]:
    """Demandes pas encore approuvées qui portent une heure d'exécution demandée."""
    from . import start as start_mod

    rows = conn.execute(
        "SELECT c.id, c.seq, c.title, c.state FROM changes c WHERE c.environment_id = %s AND c.state = ANY(%s) "
        "AND EXISTS (SELECT 1 FROM change_schedules s WHERE s.change_id = c.id) ORDER BY c.seq",
        (environment_id, list(start_mod.SCHEDULABLE)),
    ).fetchall()
    out = []
    for r in rows:
        sched = start_mod.current(conn, r["id"])
        if not sched or not sched["not_before"]:
            continue
        out.append(
            {
                "change_id": str(r["id"]),
                "ref": service.change_ref(r),
                "title": r["title"],
                "state": r["state"],
                "not_before": sched["not_before"].isoformat(),
            }
        )
    return out


def _env_state(conn: Conn, env: dict[str, Any]) -> dict[str, Any]:
    immediate = freezes.active(conn, env["id"])
    state = calendars.writable(conn, env["id"])
    if immediate is not None:
        code = "frozen"
        reason = f"gelé par {immediate['frozen_by_name']} : {immediate['reason']}"
    else:
        code = str(state["code"])
        reason = str(state["reason"])
    nxt = state.get("next_open") if not state["ok"] else None
    if code == "calendar_frozen" and nxt is None:
        nxt = state.get("until")
    return {
        "code": code,
        "label": STATE_LABELS.get(code, code),
        "reason": reason,
        "writable": immediate is None and bool(state["ok"]),
        "next_open": _iso(nxt),
        "immediate_freeze": None
        if immediate is None
        else {
            "reason": immediate["reason"],
            "frozen_by": immediate["frozen_by_name"],
            "frozen_at": _iso(immediate["frozen_at"]),
        },
    }


def project_calendar(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    require_project(principal, project["id"])
    envs = []
    for env in projects.environments(conn, project["id"]):
        tz_name = calendars.timezone_of(conn, env["id"])
        tz = ZoneInfo(tz_name)
        summary = calendars.summary(conn, env["id"])
        windows = calendars.active_windows(conn, env["id"])
        today = clock.now().astimezone(tz).date()
        envs.append(
            {
                "id": str(env["id"]),
                "slug": env["slug"],
                "name": env["name"],
                "is_production": bool(env["is_production"]),
                "timezone": tz_name,
                "state": _env_state(conn, env),
                "windows": summary["windows"],
                "calendar_freezes": summary["calendar_freezes"],
                "week": _day_cells(conn, env["id"], windows, tz, today),
                "waiting": waiting(conn, env["id"]),
                "scheduled": scheduled(conn, env["id"]),
                "can_manage": calendars.can_manage(principal, env),
            }
        )
    return {
        "project": {"slug": project["slug"], "name": project["name"]},
        "now": clock.now().isoformat(),
        "environments": envs,
        "note": (
            "Une fenêtre ou un gel retarde le démarrage des écritures approuvées ; rien n'est relancé ni "
            "annulé. L'admission revérifie au démarrage réel."
        ),
    }


def _env_of(conn: Conn, project: dict[str, Any], slug: Any) -> dict[str, Any]:
    env = next((e for e in projects.environments(conn, project["id"]) if e["slug"] == slug), None)
    if env is None:
        raise ApiError(422, "unknown_environment", "environnement inconnu pour ce projet", field="/environment")
    return env


def impact(conn: Conn, principal: Principal, project: dict[str, Any], body: Any) -> dict[str, Any]:
    """Ce que changerait une fenêtre ou un gel planifié, avant de l'enregistrer. Aucune écriture."""
    require_project(principal, project["id"])
    if not isinstance(body, dict):
        raise ApiError(422, "field_not_allowed", "objet attendu", field="/")
    allowed = {"environment", "kind", "weekdays", "start_local", "end_local", "starts_at", "ends_at", "label",
               "reason"}
    for key in body:
        if key not in allowed:
            raise ApiError(422, "field_not_allowed", f"champ « {key} » refusé", field=f"/{key}")
    env = _env_of(conn, project, body.get("environment"))
    kind = body.get("kind")
    tz_name = calendars.timezone_of(conn, env["id"])
    tz = ZoneInfo(tz_name)
    windows = calendars.active_windows(conn, env["id"])
    now = clock.now()
    pending = [
        {**w, "at": datetime.fromisoformat(w["run_after"])} for w in waiting(conn, env["id"])
    ] + [{**s, "at": datetime.fromisoformat(s["not_before"])} for s in scheduled(conn, env["id"])]
    affected: list[dict[str, Any]] = []
    lines: list[str] = []
    if kind == "freeze":
        starts = calendars._parse_instant(body.get("starts_at"), "starts_at", tz)
        ends = calendars._parse_instant(body.get("ends_at"), "ends_at", tz)
        if ends <= starts:
            raise ApiError(422, "invalid_period", "la fin doit être après le début", field="/ends_at")
        if ends <= now:
            raise ApiError(422, "invalid_period", "la période est déjà passée", field="/ends_at")
        for p in pending:
            if starts <= p["at"] < ends:
                affected.append({**_public(p), "moved_to": ends.isoformat(), "why": "dans la période de gel"})
        hours = (ends - starts).total_seconds() / 3600
        lines.append(
            f"Aucune écriture ne démarrera dans {env['name']} du {starts.astimezone(tz):%d/%m %H:%M} au "
            f"{ends.astimezone(tz):%d/%m %H:%M} ({tz_name}), soit {hours:.0f} h."
        )
        if starts <= now:
            lines.append("Le gel commence immédiatement.")
        title = "Gel planifié"
    elif kind == "window":
        weekdays = body.get("weekdays")
        if not isinstance(weekdays, list) or not weekdays:
            raise ApiError(422, "weekdays_required", "au moins un jour de la semaine", field="/weekdays")
        try:
            days = sorted({int(d) for d in weekdays})
        except (TypeError, ValueError) as exc:
            raise ApiError(422, "invalid_weekdays", "jours 0 (lundi) à 6 (dimanche)", field="/weekdays") from exc
        if any(d < 0 or d > 6 for d in days):
            raise ApiError(422, "invalid_weekdays", "jours 0 (lundi) à 6 (dimanche)", field="/weekdays")
        start = calendars._parse_time(body.get("start_local"), "start_local")
        end = calendars._parse_time(body.get("end_local"), "end_local")
        if start == end:
            raise ApiError(422, "invalid_window", "début et fin identiques", field="/end_local")
        candidate = {"weekdays": days, "start_local": start, "end_local": end}
        after = [dict(w) for w in windows] + [candidate]
        if not windows:
            lines.append(
                f"Première fenêtre de {env['name']} : en dehors des fenêtres, plus aucune écriture ne démarrera."
            )
            for p in pending:
                local = p["at"].astimezone(tz)
                if not any(calendars._in_window(local, w) for w in after):
                    affected.append({**_public(p), "moved_to": None, "why": "hors de la nouvelle fenêtre"})
        else:
            lines.append(f"Fenêtre ajoutée aux {len(windows)} fenêtre(s) existante(s) : elle ouvre davantage.")
        label = ", ".join(calendars.WEEKDAY_NAMES[d] for d in days)
        lines.append(f"Ouverte {label} de {_hm(start)} à {_hm(end)} ({tz_name}).")
        title = "Fenêtre de déploiement"
    else:
        raise ApiError(422, "invalid_kind", "type attendu : window ou freeze", field="/kind")
    if affected:
        lines.append(f"{len(affected)} demande(s) démarreraient plus tard ; aucune n'est annulée.")
    else:
        lines.append("Aucune demande approuvée ou planifiée n'est retardée.")
    if env["is_production"]:
        lines.append("Environnement de production.")
    return {
        "title": title,
        "environment": {"slug": env["slug"], "name": env["name"], "timezone": tz_name},
        "lines": lines,
        "affected": affected,
        "can_manage": calendars.can_manage(principal, env),
        "environment_id": str(env["id"]),
    }


def _public(p: dict[str, Any]) -> dict[str, Any]:
    return {"change_id": p["change_id"], "ref": p["ref"], "title": p["title"], "at": p["at"].isoformat()}


def sweep(conn: Conn) -> dict[str, int]:
    """Tour de la faucheuse du worker : rappels d'exécution, heures manquées, récurrences échues."""
    from . import recurring, start

    out = start.remind(conn)
    out.update(recurring.run_due(conn))
    return out
