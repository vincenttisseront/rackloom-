"""Consultation de l'inventaire collecté (écran Administration › Inventaire).

Lecture seule, réservée à l'administrateur de plateforme : l'inventaire brut est technique et n'est
filtré par aucun projet (invariant 8 : les projets ne voient que leurs octrois). Rien ici ne déclenche
de collecte ni n'écrit. Les attributs sont recopiés tels qu'observés ; ils sont des données non fiables
(invariant 14) que l'interface échappe à l'affichage.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..db import Conn
from . import latest_snapshot
from .capacity import _num

KINDS = ("datacenter", "cluster", "host", "datastore", "network", "folder", "image", "vm")
HISTORY = 24


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _pct(free: int | None, total: int | None) -> int | None:
    if not total or free is None or total <= 0:
        return None
    used = max(0, min(total, total - free))
    return round(used * 100 / total)


def _item(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "stable_id": row["stable_id"],
        "name": row["name"],
        "parent": row["parent_stable_id"],
        "attributes": dict(row["attributes"] or {}),
    }


def _history(conn: Conn, connector_id: Any) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT observed_at, status, item_count, error FROM inventory_snapshots WHERE connector_id = %s "
        "ORDER BY observed_at DESC LIMIT %s",
        (connector_id, HISTORY),
    ).fetchall()
    return [
        {
            "observed_at": _iso(r["observed_at"]),
            "status": r["status"],
            "item_count": r["item_count"],
            "error": r["error"],
        }
        for r in reversed(rows)
    ]


def view(conn: Conn, max_age_hours: int) -> dict[str, Any]:
    snap = latest_snapshot(conn)
    if snap is None:
        return {"available": False, "note": "Aucun inventaire collecté."}
    connector = (
        conn.execute("SELECT slug, mode FROM connectors WHERE id = %s", (snap["connector_id"],)).fetchone() or {}
    )
    rows = conn.execute(
        "SELECT kind, stable_id, name, parent_stable_id, attributes FROM inventory_items WHERE snapshot_id = %s "
        "ORDER BY kind, lower(name), stable_id",
        (snap["id"],),
    ).fetchall()
    by_kind: dict[str, list[dict[str, Any]]] = {k: [] for k in KINDS}
    names: dict[str, str] = {}
    for r in rows:
        by_kind.setdefault(r["kind"], []).append(_item(r))
        names[r["stable_id"]] = r["name"]

    grants: dict[tuple[str, str], list[str]] = {}
    for g in conn.execute(
        "SELECT g.kind, g.stable_id, p.name AS project, e.name AS environment FROM resource_grants g "
        "JOIN projects p ON p.id = g.project_id LEFT JOIN environments e ON e.id = g.environment_id "
        "WHERE g.revoked_at IS NULL ORDER BY p.name, e.name"
    ).fetchall():
        label = f"{g['project']} / {g['environment']}" if g["environment"] else g["project"]
        grants.setdefault((g["kind"], g["stable_id"]), []).append(label)

    managed = {
        r["vm_stable_id"]: {"project": r["project"], "slug": r["slug"], "host_id": str(r["id"])}
        for r in conn.execute(
            "SELECT h.id, h.vm_stable_id, p.name AS project, p.slug FROM hosts h JOIN projects p ON p.id = h.project_id"
        ).fetchall()
    }
    workloads = {
        r["vm_stable_id"]: {"count": int(r["n"]), "status": r["status"]}
        for r in conn.execute(
            "SELECT t.vm_stable_id, t.status, count(w.id) AS n FROM discovery_targets t "
            "LEFT JOIN discovered_workloads w ON w.target_id = t.id WHERE t.vm_stable_id IS NOT NULL "
            "GROUP BY t.vm_stable_id, t.status"
        ).fetchall()
    }

    for kind, items in by_kind.items():
        for it in items:
            it["granted_to"] = grants.get((kind, it["stable_id"]), [])

    clusters = []
    for c in by_kind["cluster"]:
        a = c["attributes"]
        cpu_f, cpu_t = _num(a, "cpu_mhz_free", "cpu_free_mhz"), _num(a, "cpu_mhz_total", "cpu_total_mhz")
        mem_f, mem_t = _num(a, "memory_mb_free"), _num(a, "memory_mb_total")
        vms = [v for v in by_kind["vm"] if v["attributes"].get("cluster") == c["stable_id"]]
        clusters.append(
            {
                **c,
                "cpu": {"free_mhz": cpu_f, "total_mhz": cpu_t, "used_pct": _pct(cpu_f, cpu_t)},
                "memory": {"free_mb": mem_f, "total_mb": mem_t, "used_pct": _pct(mem_f, mem_t)},
                "ha_enabled": a.get("ha_enabled"),
                "drs_enabled": a.get("drs_enabled"),
                "tags": a.get("tags") if isinstance(a.get("tags"), dict) else {},
                "vm_count": len(vms),
            }
        )
    datastores = []
    for d in by_kind["datastore"]:
        a = d["attributes"]
        free, total = _num(a, "free_gb"), _num(a, "capacity_gb")
        datastores.append(
            {
                **d,
                "type": a.get("type"),
                "free_gb": free,
                "capacity_gb": total,
                "used_pct": _pct(free, total),
                "tags": a.get("tags") if isinstance(a.get("tags"), dict) else {},
            }
        )
    datastores.sort(key=lambda d: (-(d["used_pct"] or -1), d["name"].lower()))

    vms = []
    power = {"poweredOn": 0, "poweredOff": 0, "suspended": 0, "other": 0}
    systems: dict[str, int] = {}
    totals = {"vcpu": 0, "memory_mb": 0, "disk_gb": 0}
    for v in by_kind["vm"]:
        a = v["attributes"]
        state = a.get("power") if a.get("power") in power else "other"
        power[state] += 1
        os_label = str(a.get("guest_os") or a.get("guest_family") or "Système inconnu")[:80]
        systems[os_label] = systems.get(os_label, 0) + 1
        for key in totals:
            n = _num(a, key)
            if n and state == "poweredOn":
                totals[key] += n
        m = managed.get(v["stable_id"])
        w = workloads.get(v["stable_id"])
        vms.append(
            {
                **v,
                "power": state,
                "guest_os": a.get("guest_os"),
                "guest_family": a.get("guest_family"),
                "guest_hostname": a.get("guest_hostname"),
                "guest_ip": a.get("guest_ip"),
                "vcpu": _num(a, "vcpu"),
                "memory_mb": _num(a, "memory_mb"),
                "disk_gb": _num(a, "disk_gb"),
                "cluster": names.get(str(a.get("cluster") or "")) if a.get("cluster") else None,
                "folder": names.get(v["parent"]) if v["parent"] else None,
                "managed": m,
                "external_owner": a.get("managed_by") if not m else None,
                "workloads": w,
            }
        )

    age = (datetime.now(UTC) - snap["observed_at"]).total_seconds()
    managed_count = sum(1 for v in vms if v["managed"])
    return {
        "available": True,
        "snapshot": {
            "observed_at": _iso(snap["observed_at"]),
            "item_count": snap["item_count"],
            "age_seconds": int(age),
            "stale": age > max_age_hours * 3600,
        },
        "connector": {"slug": connector.get("slug"), "simulated": connector.get("mode") != "real"},
        "counts": {k: len(v) for k, v in by_kind.items()},
        "summary": {
            "power": power,
            "systems": [{"label": k, "count": n} for k, n in sorted(systems.items(), key=lambda kv: (-kv[1], kv[0]))],
            "running": totals,
            "managed": managed_count,
            "unmanaged": len(vms) - managed_count,
            "with_containers": sum(1 for v in vms if v["workloads"] and v["workloads"]["count"]),
        },
        "datacenters": by_kind["datacenter"],
        "clusters": clusters,
        "hosts": [
            {
                **h,
                "connection_state": h["attributes"].get("connection_state"),
                "power_state": h["attributes"].get("power_state"),
            }
            for h in by_kind["host"]
        ],
        "datastores": datastores,
        "networks": [
            {
                **n,
                "type": n["attributes"].get("type"),
                "vlan": n["attributes"].get("vlan"),
                "role": n["attributes"].get("role"),
            }
            for n in by_kind["network"]
        ],
        "folders": by_kind["folder"],
        "images": [
            {**i, "guest_os": i["attributes"].get("guest_os"), "os": i["attributes"].get("os")}
            for i in by_kind["image"]
        ],
        "vms": vms,
        "history": _history(conn, snap["connector_id"]),
        "note": "Lecture seule de la dernière collecte réussie ; rien n'est réservé ni modifié.",
    }


def summary(conn: Conn, max_age_hours: int) -> dict[str, Any]:
    """Résumé de plateforme pour le tableau de bord de l'administrateur : comptes, état des machines, fraîcheur."""
    snap = latest_snapshot(conn)
    if snap is None:
        return {"available": False}
    counts = {
        r["kind"]: int(r["n"])
        for r in conn.execute(
            "SELECT kind, count(*) AS n FROM inventory_items WHERE snapshot_id = %s GROUP BY kind", (snap["id"],)
        ).fetchall()
    }
    power = {
        str(r["p"] or "other"): int(r["n"])
        for r in conn.execute(
            "SELECT attributes->>'power' AS p, count(*) AS n FROM inventory_items WHERE snapshot_id = %s "
            "AND kind = 'vm' GROUP BY 1",
            (snap["id"],),
        ).fetchall()
    }
    last = conn.execute(
        "SELECT status, observed_at, error FROM inventory_snapshots WHERE connector_id = %s "
        "ORDER BY observed_at DESC LIMIT 1",
        (snap["connector_id"],),
    ).fetchone()
    mode = (conn.execute("SELECT mode FROM connectors WHERE id = %s", (snap["connector_id"],)).fetchone() or {}).get(
        "mode"
    )
    age = (datetime.now(UTC) - snap["observed_at"]).total_seconds()
    return {
        "available": True,
        "observed_at": _iso(snap["observed_at"]),
        "stale": age > max_age_hours * 3600,
        "simulated": mode != "real",
        "counts": counts,
        "power": power,
        "last_failed": bool(last and last["status"] == "error"),
    }
