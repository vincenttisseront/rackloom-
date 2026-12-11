"""Collecte d'inventaire vCenter périodique (ADR-0019).

Une seule collecte planifiée (`payload.scheduled = true`) attend en file pour le connecteur `vcenter` ;
son heure suit la dernière collecte terminée, manuelle ou automatique. `ensure` est idempotent : la
faucheuse du worker l'appelle à chaque tour, l'écran d'administration et la fin de chaque collecte aussi.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from ..db import Conn
from ..ids import uuid7

SLUG = "vcenter"
DEFAULT_MINUTES = 60
INTERVAL_MIN, INTERVAL_MAX = 15, 1440
CHOICES = (0, 15, 30, 60, 120, 240, 720, 1440)
# Éléments conservés : ceux des N derniers instantanés réussis par connecteur (les lignes d'instantané restent).
KEEP_SNAPSHOTS = 3


def interval(cfg: dict[str, Any]) -> int:
    """Minutes entre deux collectes ; 0 = manuelle. Absent : valeur par défaut (collecte automatique)."""
    value = cfg.get("collect_interval_minutes")
    if value is None:
        return DEFAULT_MINUTES
    return int(value) if isinstance(value, int) and INTERVAL_MIN <= value <= INTERVAL_MAX else 0


def _row(conn: Conn) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM connectors WHERE slug = %s AND kind = 'vsphere'", (SLUG,)).fetchone()


def _ready(conn: Conn, row: dict[str, Any] | None) -> bool:
    if row is None or row["mode"] != "real" or row["circuit_state"] == "open":
        return False
    cfg = row["config"] or {}
    return bool(cfg.get("url") and cfg.get("username") and "password" in (row["secret_refs"] or {}))


def planned(conn: Conn) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM jobs WHERE kind = 'inventory_refresh' AND state = 'queued' "
        "AND payload->>'scheduled' = 'true' ORDER BY run_after LIMIT 1"
    ).fetchone()


def _cancel(conn: Conn) -> None:
    conn.execute(
        "UPDATE jobs SET state = 'cancelled', finished_at = now(), updated_at = now() "
        "WHERE kind = 'inventory_refresh' AND state = 'queued' AND payload->>'scheduled' = 'true'"
    )


def next_run(conn: Conn, row: dict[str, Any], minutes: int) -> datetime:
    from ..clock import now

    last = conn.execute(
        "SELECT max(finished_at) AS at FROM jobs WHERE kind = 'inventory_refresh' "
        "AND payload->>'connector_id' = %s AND finished_at IS NOT NULL",
        (str(row["id"]),),
    ).fetchone()
    base = (last or {}).get("at") or now()
    return max(base + timedelta(minutes=minutes), now())


def ensure(conn: Conn) -> dict[str, Any] | None:
    """Planifie, recale ou annule la prochaine collecte automatique. Renvoie le job planifié, s'il y en a un."""
    from ..executions import queue

    row = _row(conn)
    minutes = interval((row or {}).get("config") or {})
    if row is None or not minutes or not _ready(conn, row):
        _cancel(conn)
        return None
    busy = conn.execute(
        "SELECT 1 FROM jobs WHERE kind = 'inventory_refresh' AND payload->>'connector_id' = %s "
        "AND (state IN ('leased', 'running') OR (state = 'queued' "
        "AND coalesce(payload->>'scheduled', 'false') = 'false'))",
        (str(row["id"]),),
    ).fetchone()
    current = planned(conn)
    if busy is not None:
        # Une collecte est déjà en cours ou demandée : la suivante sera recalée à sa fin.
        return current
    at = next_run(conn, row, minutes)
    if current is not None:
        if abs((current["run_after"] - at).total_seconds()) > 60:
            current = conn.execute(
                "UPDATE jobs SET run_after = %s, updated_at = now() WHERE id = %s RETURNING *",
                (at, current["id"]),
            ).fetchone()
        return current
    return queue.enqueue(
        conn,
        kind="inventory_refresh",
        payload={"connector_id": str(row["id"]), "scheduled": True, "requested_by": None},
        idempotency_key=f"inventory_refresh:scheduled:{uuid7()}",
        run_after=at,
        max_attempts=1,
    )


def prune(conn: Conn, connector_id: Any) -> int:
    """Supprime les éléments des instantanés anciens ; les lignes d'instantané (provenance) sont gardées."""
    cur = conn.execute(
        "DELETE FROM inventory_items WHERE connector_id = %s AND snapshot_id NOT IN ("
        "SELECT id FROM inventory_snapshots WHERE connector_id = %s AND status = 'ok' "
        "ORDER BY observed_at DESC LIMIT %s)",
        (connector_id, connector_id, KEEP_SNAPSHOTS),
    )
    return cur.rowcount or 0
