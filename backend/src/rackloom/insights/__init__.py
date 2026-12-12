"""Tableau de bord, délais, capacité et coût (ADR-0023, vague 5a, évolutions 13, 14, 16).

Tout est en lecture seule et filtré par périmètre (invariant 8) : un projet hors périmètre n'apparaît pas.
Chaque chiffre renvoie vers la page où l'on agit ; rien ici n'approuve ni ne déclenche quoi que ce soit.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from .. import apps, clock, fleet, inbox, projects, scheduling
from ..apps import releases
from ..db import Conn
from ..identity.authz import Principal
from . import capacity, leadtime

GROUPS = {
    "to_complete": ("À compléter", ("draft", "needs_info", "resolution_blocked", "plan_failed", "rejected",
                                    "plan_expired")),
    "to_approve": ("À approuver", ("plan_ready",)),
    "approved": ("Approuvées, en attente de démarrage", ("approved",)),
    "running": ("En cours", ("validated", "planning", "executing", "verifying", "reconciling")),
    "attention": ("À examiner", ("blocked", "uncertain", "partially_succeeded")),
}
LEASE_DAYS = 14


def _updates(conn: Conn, project: dict[str, Any], deps: list[dict[str, Any]]) -> int:
    count = 0
    envs = projects.environments(conn, project["id"])
    for app in apps.list_apps(conn, project["id"]):
        latest = apps.current(conn, app["id"])
        for env in envs:
            running = releases.deployed(conn, app["id"], env["id"])
            if running and latest and latest["version"] > running["app_version"]:
                count += 1
    for dep in deps:
        if fleet.is_app_host(conn, dep) and fleet.upgrade_available(conn, dep):
            count += 1
    return count


def _project_card(conn: Conn, principal: Principal, p: dict[str, Any]) -> dict[str, Any]:
    now = clock.now()
    deps = conn.execute(
        "SELECT * FROM deployments WHERE project_id = %s AND status = 'active'", (p["id"],)
    ).fetchall()
    service: dict[str, int] = {}
    for d in deps:
        service[d["service_status"]] = service.get(d["service_status"], 0) + 1
    states = {
        r["state"]: r["n"]
        for r in conn.execute(
            "SELECT state, count(*) AS n FROM changes WHERE project_id = %s GROUP BY state", (p["id"],)
        ).fetchall()
    }
    groups = [{"key": k, "label": label, "count": sum(states.get(s, 0) for s in sts)}
              for k, (label, sts) in GROUPS.items()]
    week = conn.execute(
        "SELECT t.to_state, count(DISTINCT t.change_id) AS n FROM state_transitions t JOIN changes c "
        "ON c.id = t.change_id WHERE c.project_id = %s AND t.to_state IN ('succeeded', 'failed') AND t.at >= %s "
        "GROUP BY t.to_state",
        (p["id"], now - timedelta(days=7)),
    ).fetchall()
    done = {r["to_state"]: r["n"] for r in week}
    drift_row = conn.execute(
        """
        SELECT count(*) AS n FROM deployments d JOIN LATERAL (
            SELECT status FROM drift_scans s WHERE s.deployment_id = d.id ORDER BY started_at DESC LIMIT 1
        ) s ON true WHERE d.project_id = %s AND d.status = 'active' AND s.status = 'drift'
        """,
        (p["id"],),
    ).fetchone()
    drift = int(drift_row["n"]) if drift_row else 0
    lease_row = conn.execute(
        "SELECT count(*) AS n FROM deployment_leases WHERE project_id = %s AND state IN ('active', 'reminded') "
        "AND expires_on <= %s",
        (p["id"], (now + timedelta(days=LEASE_DAYS)).date()),
    ).fetchone()
    leases = int(lease_row["n"]) if lease_row else 0
    envs = []
    for env in projects.environments(conn, p["id"]):
        st = scheduling._env_state(conn, env)
        envs.append({"slug": env["slug"], "name": env["name"], "is_production": bool(env["is_production"]),
                     "state": st["code"], "label": st["label"], "writable": st["writable"]})
    lt = leadtime.report(conn, [p["id"]], days=30)["summary"]
    updates = _updates(conn, p, deps)
    attention = []
    for g in groups:
        if g["key"] in ("to_approve", "attention", "to_complete") and g["count"]:
            attention.append({"label": f"{g['count']} {g['label'].lower()}", "href": "/", "tone":
                              "bad" if g["key"] == "attention" else "warn"})
    if service.get("failed"):
        attention.append({"label": f"{service['failed']} service(s) en échec", "href": f"/projets/{p['slug']}",
                          "tone": "bad"})
    if drift:
        attention.append({"label": f"{drift} écart(s) de configuration", "href": f"/projets/{p['slug']}/etat",
                          "tone": "bad"})
    if updates:
        attention.append({"label": f"{updates} mise(s) à jour disponible(s)", "href": f"/projets/{p['slug']}/etat",
                          "tone": "warn"})
    if leases:
        attention.append({"label": f"{leases} bail(s) à échéance sous {LEASE_DAYS} jours",
                          "href": f"/projets/{p['slug']}", "tone": "warn"})
    frozen = [e for e in envs if not e["writable"]]
    for e in frozen:
        attention.append({"label": f"{e['name']} : {e['label'].lower()}", "href": f"/projets/{p['slug']}/calendrier",
                          "tone": "warn"})
    return {
        "slug": p["slug"],
        "name": p["name"],
        "roles": principal.roles_for(p["id"]),
        "deployments": len(deps),
        "service": service,
        "groups": groups,
        "week": {"succeeded": done.get("succeeded", 0), "failed": done.get("failed", 0)},
        "drift": drift,
        "updates": updates,
        "leases_expiring": leases,
        "environments": envs,
        "lead_time": {"count": lt["count"], "median_label": lt["median_label"], "bottleneck": lt["bottleneck"]},
        "attention": attention,
    }


def dashboard(conn: Conn, principal: Principal) -> dict[str, Any]:
    visible = capacity.visible_projects(conn, principal)
    cards = [_project_card(conn, principal, p) for p in visible]
    box = inbox.build(conn, principal)
    lt = leadtime.report(conn, capacity.project_ids(visible), days=30)
    keys = ("deployments", "drift", "updates", "leases_expiring")
    totals: dict[str, Any] = {k: sum(c[k] for c in cards) for k in keys}
    totals["failed_services"] = sum(c["service"].get("failed", 0) for c in cards)
    totals["to_approve"] = sum(g["count"] for c in cards for g in c["groups"] if g["key"] == "to_approve")
    totals["week_succeeded"] = sum(c["week"]["succeeded"] for c in cards)
    totals["week_failed"] = sum(c["week"]["failed"] for c in cards)
    return {
        "projects": cards,
        "totals": totals,
        "mine": {"actions": len(box["mine"]), "waiting": len(box["waiting"])},
        "lead_time": {"median_label": lt["summary"]["median_label"], "count": lt["summary"]["count"],
                      "bottleneck": lt["summary"]["bottleneck"], "trend": lt["trend"]},
        "generated_at": clock.now().isoformat(),
        "note": "Lecture seule, limitée à vos projets ; chaque ligne mène à la page où l'on agit.",
    }
