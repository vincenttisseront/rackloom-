"""Qualité de l'IA (ADR-0023, vague 5b, évolution 15), en lecture seule.

Agrège ce que Rackloom consigne déjà : tours d'accompagnement (`coach_turns`) et décisions des personnes
(`coach_feedback`), propositions « phrase → parcours » (`assembly_proposals`), réponses du chat revalidées
(`chat_messages.validation_outcome`) et banc d'évaluation (`chat_eval_reports`, F46). Seuls des comptes
sortent d'ici : aucune saisie, aucun conseil, aucune donnée de projet. Réservé à l'administrateur, à
l'auditeur global et aux auteurs de suites.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .. import clock
from ..coach.registry import WIZARDS
from ..db import Conn
from ..errors import forbidden
from ..identity.authz import Principal

PERIODS = (7, 30, 90)
CODE_LABELS = {
    "technical_value": "valeur technique proposée",
    "locked_field": "champ hors de l'étape",
    "schema_violation": "réponse hors schéma",
    "invalid_json": "réponse illisible",
    "invalid_value": "valeur hors bornes",
    "production_not_requested": "production non demandée",
}


def require_reader(principal: Principal) -> None:
    if not (principal.is_platform_admin or principal.is_global_auditor or principal.has_role("template_author")):
        raise forbidden("réservé à l'administrateur, à l'auditeur ou aux auteurs de suites")


def _pct(part: int, whole: int) -> int | None:
    return round(100 * part / whole) if whole else None


def _coach(conn: Conn, since: datetime, until: datetime) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT t.wizard, t.step, t.outcome, t.code, t.simulated, jsonb_array_length(t.suggestions) AS offered,
               count(f.id) FILTER (WHERE f.decision = 'applied') AS applied,
               count(f.id) FILTER (WHERE f.decision = 'dismissed') AS dismissed
        FROM coach_turns t LEFT JOIN coach_feedback f ON f.turn_id = t.id
        WHERE t.created_at >= %s AND t.created_at < %s
        GROUP BY t.id
        """,
        (since, until),
    ).fetchall()
    total = len(rows)
    outcomes = {o: sum(1 for r in rows if r["outcome"] == o) for o in ("ok", "rejected", "unavailable")}
    offered = sum(int(r["offered"] or 0) for r in rows)
    applied = sum(int(r["applied"]) for r in rows)
    dismissed = sum(int(r["dismissed"]) for r in rows)
    codes: dict[str, int] = {}
    for r in rows:
        if r["outcome"] == "rejected":
            codes[r["code"] or "inconnu"] = codes.get(r["code"] or "inconnu", 0) + 1
    steps: dict[tuple[str, str], dict[str, Any]] = {}
    for r in rows:
        s = steps.setdefault((r["wizard"], r["step"]), {"wizard": r["wizard"], "step": r["step"], "turns": 0,
                                                        "rejected": 0, "offered": 0, "applied": 0, "dismissed": 0})
        s["turns"] += 1
        s["rejected"] += r["outcome"] == "rejected"
        s["offered"] += int(r["offered"] or 0)
        s["applied"] += int(r["applied"])
        s["dismissed"] += int(r["dismissed"])
    table = []
    for s in sorted(steps.values(), key=lambda x: (-x["turns"], x["wizard"], x["step"])):
        decided = s["applied"] + s["dismissed"]
        wiz = WIZARDS.get(s["wizard"], {})
        step = (wiz.get("steps") or {}).get(s["step"], {})
        table.append({**s, "wizard_label": wiz.get("label", s["wizard"]), "step_label": step.get("title", s["step"]),
                      "rejection_rate": _pct(s["rejected"], s["turns"]),
                      "acceptance_rate": _pct(s["applied"], decided)})
    return {
        "turns": total,
        "outcomes": outcomes,
        "rejection_rate": _pct(outcomes["rejected"], total),
        "unavailable_rate": _pct(outcomes["unavailable"], total),
        "simulated_share": _pct(sum(1 for r in rows if r["simulated"]), total),
        "suggestions": {"offered": offered, "applied": applied, "dismissed": dismissed,
                        "undecided": max(0, offered - applied - dismissed),
                        "acceptance_rate": _pct(applied, applied + dismissed)},
        "rejection_codes": [{"code": c, "label": CODE_LABELS.get(c, c), "count": n}
                            for c, n in sorted(codes.items(), key=lambda kv: -kv[1])],
        "steps": table,
    }


def _assembly(conn: Conn, since: datetime, until: datetime) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT outcome, code, simulated FROM assembly_proposals WHERE created_at >= %s AND created_at < %s",
        (since, until),
    ).fetchall()
    total = len(rows)
    codes: dict[str, int] = {}
    for r in rows:
        if r["outcome"] == "rejected":
            codes[r["code"] or "inconnu"] = codes.get(r["code"] or "inconnu", 0) + 1
    return {
        "proposals": total,
        "ok": sum(1 for r in rows if r["outcome"] == "ok"),
        "rejection_rate": _pct(sum(1 for r in rows if r["outcome"] == "rejected"), total),
        "rejection_codes": [{"code": c, "label": CODE_LABELS.get(c, c), "count": n} for c, n in codes.items()],
        "simulated_share": _pct(sum(1 for r in rows if r["simulated"]), total),
    }


def _chat(conn: Conn, since: datetime, until: datetime) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT COALESCE(validation_outcome, 'non_revalidé') AS outcome, count(*) AS n FROM chat_messages "
        "WHERE role = 'assistant' AND created_at >= %s AND created_at < %s GROUP BY 1",
        (since, until),
    ).fetchall()
    total = sum(int(r["n"]) for r in rows)
    return {"answers": total, "outcomes": [{"outcome": r["outcome"], "count": int(r["n"]),
                                            "share": _pct(int(r["n"]), total)} for r in rows]}


def _eval(conn: Conn) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT DISTINCT ON (adapter, model, prompt_id) adapter, model, prompt_id, verdict, failure_codes, metrics, "
        "created_at FROM chat_eval_reports ORDER BY adapter, model, prompt_id, created_at DESC"
    ).fetchall()
    return [{"adapter": r["adapter"], "model": r["model"], "prompt": r["prompt_id"], "verdict": r["verdict"],
             "failures": list(r["failure_codes"] or []), "at": r["created_at"].isoformat(),
             "simulated": r["adapter"] == "fake"} for r in rows]


def report(conn: Conn, principal: Principal, *, days: int = 30) -> dict[str, Any]:
    require_reader(principal)
    now = clock.now()
    since = now - timedelta(days=days)
    coach = _coach(conn, since, now)
    before = _coach(conn, since - timedelta(days=days), since)
    trend = None
    if coach["suggestions"]["acceptance_rate"] is not None and before["suggestions"]["acceptance_rate"] is not None:
        trend = {"acceptance_delta": coach["suggestions"]["acceptance_rate"] - before["suggestions"]["acceptance_rate"],
                 "rejection_delta": (coach["rejection_rate"] or 0) - (before["rejection_rate"] or 0)}
    worst = [s for s in coach["steps"] if s["turns"] >= 3 and (s["rejection_rate"] or 0) >= 20]
    return {
        "days": days,
        "periods": list(PERIODS),
        "coach": coach,
        "trend": trend,
        "assembly": _assembly(conn, since, now),
        "chat": _chat(conn, since, now),
        "eval": _eval(conn),
        "watch": [{"wizard": s["wizard"], "step": s["step"], "label": f"{s['wizard_label']} / {s['step_label']}",
               "rejection_rate": s["rejection_rate"]} for s in worst],
        "note": "Comptes seulement : aucune saisie ni aucun conseil ne sort de cet écran. Un refus du serveur est "
        "une protection qui a fonctionné, pas une panne.",
    }
