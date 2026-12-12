"""Capacité et coût (ADR-0023, vague 5a, évolution 14), en lecture seule.

Par projet : ressources allouées (déploiements actifs, par environnement), en attente (demandes résolues pas
encore allouées) et coût mensuel **seulement** si des tarifs sont déclarés (`pricing_rates`, F29) ; sinon
« non disponible ». Pour la plateforme (administrateur, auditeur global) : marge des clusters et datastores de
l'inventaire et projection au rythme des 30 derniers jours. Aucune réservation, aucun montant inventé.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from .. import clock, consumption
from ..db import Conn
from ..identity.authz import Principal
from ..inventory import capacity as inv_capacity
from ..inventory import latest_snapshot

UNITS = {"vcpu": "vCPU", "memory_mb": "Mio", "disk_gb": "Gio"}
WINDOW_DAYS = 30


def _money(minor: int | None, currency: str | None) -> str | None:
    if minor is None or currency is None:
        return None
    return f"{minor / 100:,.2f} {currency}".replace(",", " ").replace(".", ",")


def project_rows(conn: Conn, projects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for p in projects:
        allocated, hosts, sources = consumption._allocated_from_deployments(conn, p["id"])
        pending, pending_hosts, _ = consumption._estimated_from_changes(conn, p["id"])
        rates = consumption.active_rates(conn, p["id"])
        billing = consumption._billing(allocated, rates)
        pending_billing = consumption._billing(pending, rates) if pending_hosts else None
        by_env: dict[str, dict[str, Any]] = {}
        for s in sources:
            env = by_env.setdefault(s["environment"], {"environment": s["environment"], "hosts": 0,
                                                       "vcpu": 0, "memory_mb": 0, "disk_gb": 0})
            env["hosts"] += 1
            for r in UNITS:
                env[r] += int(s.get(r) or 0)
        out.append(
            {
                "project": p["slug"],
                "project_name": p["name"],
                "hosts": hosts,
                "allocated": allocated,
                "pending_hosts": pending_hosts,
                "pending": pending,
                "environments": sorted(by_env.values(), key=lambda e: e["environment"]),
                "cost": {
                    "available": billing is not None,
                    "period": billing["period"] if billing else None,
                    "total": _money(billing["total_minor"], billing["currency"]) if billing else None,
                    "pending_total": _money(pending_billing["total_minor"], pending_billing["currency"])
                    if pending_billing else None,
                    "simulated": bool(billing and billing["simulated"]),
                    "label": None if billing else "non disponible : aucun tarif déclaré",
                },
            }
        )
    return out


def _growth(conn: Conn) -> dict[str, float]:
    """Ressources des déploiements actifs créés sur la fenêtre, ramenées à la semaine (toute la plateforme)."""
    since = clock.now() - timedelta(days=WINDOW_DAYS)
    totals = {r: 0 for r in UNITS}
    for d in conn.execute(
        "SELECT instances FROM deployments WHERE status = 'active' AND created_at >= %s", (since,)
    ).fetchall():
        for inst in d["instances"] or []:
            if isinstance(inst, dict) and not inst.get("existing"):
                for r in UNITS:
                    totals[r] += int(inst.get(r) or 0)
    return {r: v * 7 / WINDOW_DAYS for r, v in totals.items()}


def _resource(label: str, unit: str, free: int | None, total: int | None, per_week: float,
              factor: int = 1) -> dict[str, Any]:
    if free is None or total is None or total <= 0:
        return {"label": label, "unit": unit, "available": False, "note": "mesure absente de l'inventaire"}
    margin = (total * inv_capacity.settings()["min_free_bps"]) // 10_000
    usable = free - margin
    rate = per_week * factor
    weeks = round(usable / rate, 1) if rate > 0 and usable > 0 else None
    return {
        "label": label,
        "unit": unit,
        "available": True,
        "free": free,
        "total": total,
        "used_percent": round(100 * (total - free) / total),
        "margin": margin,
        "per_week": round(rate),
        "weeks_left": weeks,
        "projection": (
            "sous la marge minimale" if usable <= 0
            else "aucune croissance sur 30 jours" if weeks is None
            else "marge suffisante pour plus d'un an à ce rythme" if weeks > 52
            else f"marge atteinte dans ~{round(weeks)} semaine(s) à ce rythme" if weeks >= 10
            else f"marge atteinte dans ~{weeks} semaine(s) à ce rythme"
        ),
        "tone": "bad" if usable <= 0 or (weeks is not None and weeks < 4)
        else "warn" if weeks is not None and weeks < 12 else "ok",
    }


def platform(conn: Conn) -> dict[str, Any]:
    snap = latest_snapshot(conn)
    if snap is None:
        return {"available": False, "note": "aucun inventaire collecté"}
    rows = conn.execute(
        "SELECT kind, name, attributes, observed_at FROM inventory_items WHERE snapshot_id = %s "
        "AND kind IN ('cluster', 'datastore') ORDER BY kind, name",
        (snap["id"],),
    ).fetchall()
    growth = _growth(conn)

    def num(attrs: dict[str, Any], *keys: str) -> int | None:
        return inv_capacity._num(attrs, *keys)

    clusters, datastores = [], []
    sums = {"cpu_free": 0, "cpu_total": 0, "mem_free": 0, "mem_total": 0, "ds_free": 0, "ds_total": 0}
    for r in rows:
        a = dict(r["attributes"] or {})
        if r["kind"] == "cluster":
            cpu_f, cpu_t = num(a, "cpu_mhz_free", "cpu_free_mhz"), num(a, "cpu_mhz_total", "cpu_total_mhz")
            mem_f, mem_t = num(a, "memory_mb_free"), num(a, "memory_mb_total")
            clusters.append({"name": r["name"], "resources": [
                _resource("Processeur", "MHz", cpu_f, cpu_t, 0),
                _resource("Mémoire", "Mio", mem_f, mem_t, 0),
            ]})
            sums["cpu_free"] += cpu_f or 0
            sums["cpu_total"] += cpu_t or 0
            sums["mem_free"] += mem_f or 0
            sums["mem_total"] += mem_t or 0
        else:
            f, t = num(a, "free_gb"), num(a, "capacity_gb")
            datastores.append({"name": r["name"], "resources": [_resource("Stockage", "Gio", f, t, 0)]})
            sums["ds_free"] += f or 0
            sums["ds_total"] += t or 0
    observed = snap.get("observed_at")
    return {
        "available": True,
        "observed_at": observed.isoformat() if observed else None,
        "simulated": (conn.execute("SELECT mode FROM connectors WHERE id = %s", (snap["connector_id"],))
                      .fetchone() or {}).get("mode") == "simulated",
        "totals": [
            # 1 vCPU ≈ 1000 MHz, comme le contrôle de capacité F05.
            _resource("Processeur", "MHz", sums["cpu_free"] or None, sums["cpu_total"] or None,
                      growth["vcpu"], 1000),
            _resource("Mémoire", "Mio", sums["mem_free"] or None, sums["mem_total"] or None, growth["memory_mb"]),
            _resource("Stockage", "Gio", sums["ds_free"] or None, sums["ds_total"] or None, growth["disk_gb"]),
        ],
        "growth_per_week": {r: round(v, 1) for r, v in growth.items()},
        "clusters": clusters,
        "datastores": datastores,
        "note": "Mesure de l'inventaire, sans réservation ; la projection suit le rythme des 30 derniers jours.",
    }


def overview(conn: Conn, principal: Principal, projects: list[dict[str, Any]]) -> dict[str, Any]:
    rows = project_rows(conn, projects)
    totals = {r: sum(int(p["allocated"].get(r) or 0) for p in rows) for r in UNITS}
    pending = {r: sum(int(p["pending"].get(r) or 0) for p in rows) for r in UNITS}
    can_platform = principal.is_platform_admin or principal.is_global_auditor
    return {
        "projects": rows,
        "totals": totals,
        "pending": pending,
        "units": UNITS,
        "platform": platform(conn) if can_platform else None,
        "note": "Allocation = déploiements actifs ; en attente = demandes résolues pas encore exécutées. "
        "Le coût n'apparaît que si un tarif est déclaré.",
    }


def visible_projects(conn: Conn, principal: Principal) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM projects ORDER BY name").fetchall()
    return [p for p in rows if principal.can_see_project(p["id"])]


def project_ids(projects: list[dict[str, Any]]) -> list[UUID]:
    return [p["id"] for p in projects]
