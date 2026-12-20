"""Traçabilité du cadrage jusqu'au changement (ADR-0022, idée n° 19).

À la soumission d'une révision, on fige une trace : version de la fiche projet, grille « prêt à
déployer » et suite de questions en vigueur. La vue de traçabilité d'une demande met côte à côte ce
que l'assistant a proposé (tours de conversation revalidés) et ce que l'humain a enregistré. Une
réponse du modèle n'est jamais stockée comme une décision : elle reste une proposition citée.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from ..db import Conn, Jsonb
from ..ids import uuid7
from . import current as current_context
from . import suites as suites_mod


def record_submission(
    conn: Conn, change: dict[str, Any], revision_no: int, readiness: dict[str, Any] | None, actor_id: UUID
) -> None:
    ctx = current_context(conn, change["project_id"])
    suite = suites_mod.latest(conn, "need")
    conn.execute(
        "INSERT INTO intake_traces (id, project_id, change_id, kind, context_version, context_digest, "
        "suite_slug, suite_version, suite_digest, payload, created_by) "
        "VALUES (%s, %s, %s, 'submission', %s, %s, %s, %s, %s, %s, %s)",
        (
            uuid7(),
            change["project_id"],
            change["id"],
            ctx["version"] if ctx else None,
            ctx["digest"] if ctx else None,
            suite["slug"] if suite else None,
            suite["version"] if suite else None,
            suite["digest"] if suite else None,
            Jsonb({"revision_no": revision_no, "readiness": readiness}),
            actor_id,
        ),
    )


def _value_label(value: Any) -> str:
    if value is None or value == "":
        return "—"
    return str(value)


def for_change(conn: Conn, change: dict[str, Any], version: dict[str, Any] | None) -> dict[str, Any]:
    """Vue de traçabilité : appelée après le contrôle de périmètre de la demande."""
    traces = conn.execute(
        "SELECT * FROM intake_traces WHERE change_id = %s ORDER BY created_at", (change["id"],)
    ).fetchall()
    turns = conn.execute(
        "SELECT m.id, m.role, m.content, m.model, m.validation_outcome, m.data, m.created_at "
        "FROM chat_messages m JOIN chat_conversations c ON c.id = m.conversation_id "
        "WHERE c.change_id = %s ORDER BY m.id",
        (change["id"],),
    ).fetchall()
    proposed: dict[str, list[Any]] = {}
    turn_rows = []
    for t in turns:
        data = t["data"] or {}
        if t["role"] == "assistant":
            for p in data.get("need_patch") or []:
                proposed.setdefault(p["path"], []).append(p["value"])
        turn_rows.append(
            {
                "at": t["created_at"].isoformat(timespec="seconds"),
                "role": "Humain" if t["role"] == "user" else "Assistant",
                "text": t["content"][:600],
                "model": t["model"],
                "outcome": t["validation_outcome"],
                "questions": [q.get("text") for q in data.get("questions") or []],
                "proposals": [f"{p['path']} = {p['value']}" for p in data.get("need_patch") or []],
            }
        )
    final_rows = []
    if version is not None:
        need = version["need"]
        values = {
            "/service/template": (need.get("service") or {}).get("template"),
            "/environment": need.get("environment"),
        }
        values.update({f"/inputs/{k}": v for k, v in (need.get("inputs") or {}).items()})
        for pointer, value in values.items():
            if value is None:
                continue
            offers = proposed.get(pointer, [])
            if change["kind"] == "app_deploy":
                # T09 : valeurs de portage d'une livraison, produites par Rackloom ; personne ne les a saisies.
                origin = "Calculé par Rackloom pour le plan et l'approbation (saisi par personne)"
            elif value in offers:
                origin = "Proposé par l'assistant, confirmé par l'humain"
            elif offers:
                origin = "Proposition de l'assistant écartée, valeur saisie par l'humain"
            else:
                origin = "Saisi par l'humain"
            final_rows.append(
                {
                    "field": pointer,
                    "value": _value_label(value),
                    "proposed": ", ".join(_value_label(v) for v in offers) or "—",
                    "origin": origin,
                }
            )
    return {
        "change_id": str(change["id"]),
        "submissions": [
            {
                "at": t["created_at"].isoformat(timespec="seconds"),
                "revision_no": (t["payload"] or {}).get("revision_no"),
                "context_version": t["context_version"],
                "context_digest": t["context_digest"],
                "suite": (
                    {"slug": t["suite_slug"], "version": t["suite_version"], "digest": t["suite_digest"]}
                    if t["suite_slug"]
                    else None
                ),
                "readiness": (t["payload"] or {}).get("readiness"),
            }
            for t in traces
        ],
        "conversation": turn_rows,
        "decisions": final_rows,
    }
