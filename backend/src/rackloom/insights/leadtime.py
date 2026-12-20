"""Délai de bout en bout d'une demande (ADR-0023, vague 5a, évolution 16).

Calculé à partir de l'historique des états (`state_transitions`), en lecture seule. Cinq étapes :
préparation (création → dépôt), plan (dépôt → plan prêt), attente d'approbation (plan prêt → approuvée),
attente de démarrage (approuvée → exécution : heure demandée, fenêtre, file) et exécution (exécution →
succès, vérification comprise). Seules les demandes abouties dans la période comptent.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from .. import clock, outcome
from ..db import Conn

STAGES = (
    ("preparation", "Préparation"),
    ("plan", "Plan"),
    ("approval", "Attente d'approbation"),
    ("start", "Attente de démarrage"),
    ("execution", "Exécution"),
)
DONE = ("succeeded", "partially_succeeded")
PERIODS = (7, 30, 90)
REAL_LABEL = "Réussites réelles"
SIMULATED_LABEL = "Terminées en simulation"


def _first(rows: list[tuple[str, datetime]], states: tuple[str, ...], after: datetime | None = None) -> datetime | None:
    for state, at in rows:
        if state in states and (after is None or at >= after):
            return at
    return None


def _last(rows: list[tuple[str, datetime]], states: tuple[str, ...], before: datetime) -> datetime | None:
    found = None
    for state, at in rows:
        if state in states and at <= before:
            found = at
    return found


def stages(created_at: datetime, rows: list[tuple[str, datetime]]) -> dict[str, Any] | None:
    """Durées (secondes) par étape d'une demande aboutie ; None si elle n'est pas passée par l'exécution."""
    started = _first(rows, ("executing",))
    if started is None:
        return None
    finished = _first(rows, DONE, started)
    if finished is None:
        return None
    submitted = _first(rows, ("validated", "planning")) or created_at
    approved = _last(rows, ("approved",), started) or started
    ready = _last(rows, ("plan_ready",), approved) or approved
    submitted = min(submitted, ready)
    points = [created_at, submitted, ready, approved, started, finished]
    durations = {key: max(0.0, (points[i + 1] - points[i]).total_seconds()) for i, (key, _l) in enumerate(STAGES)}
    return {"stages": durations, "total": max(0.0, (finished - created_at).total_seconds()), "finished_at": finished}


def _percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    vals = sorted(values)
    k = (len(vals) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def human(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    s = int(round(seconds))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min"
    if s < 86400:
        h, m = divmod(s // 60, 60)
        return f"{h} h {m:02d}" if m else f"{h} h"
    d, h = divmod(s // 3600, 24)
    return f"{d} j {h} h" if h else f"{d} j"


def _items(conn: Conn, project_ids: list[UUID], since: datetime, until: datetime) -> list[dict[str, Any]]:
    if not project_ids:
        return []
    changes = conn.execute(
        """
        SELECT c.id, c.seq, c.title, c.kind, c.created_at, c.project_id, c.environment_id,
               p.slug AS project_slug, p.name AS project_name, e.slug AS env_slug, e.name AS env_name,
               COALESCE(e.is_production, false) AS is_production
        FROM changes c JOIN projects p ON p.id = c.project_id LEFT JOIN environments e ON e.id = c.environment_id
        WHERE c.project_id = ANY(%s) AND EXISTS (
            SELECT 1 FROM state_transitions t WHERE t.change_id = c.id AND t.to_state = ANY(%s)
            AND t.at >= %s AND t.at < %s)
        """,
        (project_ids, list(DONE), since, until),
    ).fetchall()
    if not changes:
        return []
    rows: dict[UUID, list[tuple[str, datetime]]] = {}
    for t in conn.execute(
        "SELECT change_id, to_state, at FROM state_transitions WHERE change_id = ANY(%s) ORDER BY id",
        ([c["id"] for c in changes],),
    ).fetchall():
        rows.setdefault(t["change_id"], []).append((t["to_state"], t["at"]))
    simulated = outcome.simulated_ids(conn, [c["id"] for c in changes])
    out = []
    for c in changes:
        st = stages(c["created_at"], rows.get(c["id"], []))
        if st is None or not since <= st["finished_at"] < until:
            continue
        out.append({**c, **st, "simulated": c["id"] in simulated})
    return out


def _stats(items: list[dict[str, Any]]) -> dict[str, Any]:
    totals = [i["total"] for i in items]
    per_stage = {key: _percentile([i["stages"][key] for i in items], 0.5) for key, _l in STAGES}
    known = {k: v for k, v in per_stage.items() if v is not None}
    total_median = sum(known.values()) or None
    bottleneck = max(known, key=lambda k: known[k]) if known and total_median else None
    return {
        "count": len(items),
        "median": _percentile(totals, 0.5),
        "median_label": human(_percentile(totals, 0.5)),
        "p90": _percentile(totals, 0.9),
        "p90_label": human(_percentile(totals, 0.9)),
        "stages": [
            {
                "key": key,
                "label": label,
                "median": per_stage[key],
                "median_label": human(per_stage[key]),
                "share": round(100 * (per_stage[key] or 0) / total_median) if total_median else 0,
            }
            for key, label in STAGES
        ],
        "bottleneck": dict(STAGES)[bottleneck] if bottleneck else None,
        "bottleneck_key": bottleneck,
    }


def _summary(items: list[dict[str, Any]]) -> dict[str, Any]:
    """T03 : les délais ne mélangent pas les catégories. Les chiffres de tête (médiane, étapes, étape la plus
    longue) portent sur les demandes réellement abouties ; les demandes terminées en simulation ont leurs
    propres chiffres sous `simulated`."""
    real = [i for i in items if not i.get("simulated")]
    simulated = [i for i in items if i.get("simulated")]
    return {
        **_stats(real),
        "label": REAL_LABEL,
        "real_count": len(real),
        "simulated_count": len(simulated),
        "total_count": len(items),
        "simulated": {**_stats(simulated), "label": SIMULATED_LABEL},
    }


def report(conn: Conn, project_ids: list[UUID], *, days: int = 30) -> dict[str, Any]:
    now = clock.now()
    since = now - timedelta(days=days)
    items = _items(conn, project_ids, since, now)
    previous = _items(conn, project_ids, since - timedelta(days=days), since)
    by_scope: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for i in items:
        by_scope.setdefault((i["project_slug"], i["env_slug"] or ""), []).append(i)
    scopes = []
    for (p_slug, e_slug), group in sorted(by_scope.items()):
        first = group[0]
        scopes.append({"project": p_slug, "project_name": first["project_name"], "environment": e_slug,
                       "environment_name": first["env_name"], "is_production": first["is_production"],
                       **_summary(group)})
    summary = _summary(items)
    # La tendance compare des réussites réelles à des réussites réelles.
    prev = _percentile([i["total"] for i in previous if not i.get("simulated")], 0.5)
    trend = None
    if prev and summary["median"]:
        delta = round(100 * (summary["median"] - prev) / prev)
        trend = {"previous_median_label": human(prev), "delta_percent": delta,
                 "label": "plus rapide" if delta < 0 else ("plus lent" if delta > 0 else "stable")}
    slowest = sorted(items, key=lambda i: i["total"], reverse=True)[:5]
    return {
        "days": days,
        "periods": list(PERIODS),
        "summary": summary,
        "trend": trend,
        "scopes": scopes,
        "slowest": [
            {
                "change_id": str(i["id"]),
                "ref": f"CHG-{i['seq']:04d}",
                "title": i["title"],
                "project": i["project_slug"],
                "environment_name": i["env_name"],
                "total_label": human(i["total"]),
                "simulated": bool(i.get("simulated")),
                "outcome_label": outcome.SIMULATED_LABEL if i.get("simulated") else "Aboutie",
                "stages": [{"key": k, "label": label, "label_value": human(i["stages"][k])} for k, label in STAGES],
                "longest": dict(STAGES)[max(i["stages"], key=lambda k: i["stages"][k])],
            }
            for i in slowest
        ],
        "note": "Calculé sur l'historique des états des demandes abouties de la période ; rien n'est estimé. "
                "Les réussites réelles et les demandes terminées en simulation sont mesurées séparément.",
        "simulated_note": (
            f"{summary['simulated_count']} demande(s) sur {summary['total_count']} terminée(s) en simulation : au "
            "moins une étape simulée, donc pas une réussite réelle. Leur délai n'entre pas dans la médiane des "
            "réussites réelles." if summary["simulated_count"] else None),
    }
