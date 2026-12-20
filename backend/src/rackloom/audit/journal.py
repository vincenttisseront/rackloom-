"""Lecture du journal d'audit (T14) : périmètre explicite, filtres, noms et libellés en clair.

Le journal reste en ajout seul : ce module ne fait que lire. Périmètre :
- auditeur global : tout le journal ;
- auditeur d'un projet : les entrées de ce projet, rien d'autre ;
- administrateur de plateforme : les entrées hors projet (décision D7), plus les projets où il est auditeur.
Hors périmètre : 404 si le projet n'est pas visible, 403 s'il l'est sans le rôle d'auditeur.
"""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from ..changes.transitions import STATES
from ..db import Conn
from ..errors import ApiError, forbidden, not_found
from ..identity.authz import Principal
from . import labels, verify

TZ = ZoneInfo("Europe/Paris")
MAX_LIMIT = 500


def _uuid(value: Any) -> UUID | None:
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        return None
    try:
        return UUID(value)
    except ValueError:
        return None


def _names(rows: list[dict[str, Any]]) -> str:
    return ", ".join(f"« {r['name']} »" for r in rows)


def scope(conn: Conn, principal: Principal) -> dict[str, Any]:
    """Ce que cette personne peut lire du journal, dit en clair."""
    if principal.is_global_auditor:
        return {
            "kind": "all",
            "label": "Tout le journal : tous les projets et la plateforme",
            "platform": True,
            "project_ids": None,
            "projects": [],
        }
    ids = sorted(
        {b.project_id for b in principal.bindings if b.role == "auditor" and b.project_id is not None}, key=str
    )
    platform = principal.is_platform_admin
    if not ids and not platform:
        raise forbidden("rôle auditeur requis")
    rows = conn.execute("SELECT id, slug, name FROM projects WHERE id = ANY(%s) ORDER BY name", (ids,)).fetchall()
    projects = [{"id": str(r["id"]), "slug": r["slug"], "name": r["name"]} for r in rows]
    if platform and not rows:
        kind, label = (
            "platform",
            (
                "Entrées de la plateforme uniquement : le journal d'un projet ne se lit qu'avec le rôle "
                "d'auditeur sur ce projet."
            ),
        )
    elif platform:
        kind, label = (
            "platform_projects",
            f"Entrées de la plateforme et du projet {_names(rows)}"
            if len(rows) == 1
            else f"Entrées de la plateforme et des projets {_names(rows)}",
        )
    else:
        kind = "projects"
        label = (
            f"Journal du projet {_names(rows)} uniquement"
            if len(rows) == 1
            else f"Journal des projets {_names(rows)} uniquement"
        )
    return {
        "kind": kind,
        "label": label,
        "platform": platform,
        "project_ids": [r["id"] for r in rows],
        "projects": projects,
    }


def _scope_clause(sc: dict[str, Any]) -> tuple[str, list[Any]]:
    if sc["project_ids"] is None:
        return "TRUE", []
    if sc["platform"]:
        return "(project_id IS NULL OR project_id = ANY(%s))", [sc["project_ids"]]
    return "project_id = ANY(%s)", [sc["project_ids"]]


def _in_scope(sc: dict[str, Any], project_id: UUID) -> bool:
    return sc["project_ids"] is None or project_id in sc["project_ids"]


def _project(conn: Conn, principal: Principal, sc: dict[str, Any], ref: str) -> dict[str, Any]:
    pid = _uuid(ref)
    row = conn.execute(
        "SELECT id, slug, name FROM projects WHERE id = %s"
        if pid
        else "SELECT id, slug, name FROM projects WHERE slug = %s",
        (pid or ref,),
    ).fetchone()
    if row is None or not principal.can_see_project(row["id"]):
        raise not_found("projet")
    if not _in_scope(sc, row["id"]):
        raise forbidden("rôle auditeur requis sur ce projet")
    return row


def _change(conn: Conn, principal: Principal, sc: dict[str, Any], ref: str) -> dict[str, Any]:
    cid = _uuid(ref)
    text = ref.strip().upper()
    if cid is not None:
        row = conn.execute("SELECT id, seq, title, project_id FROM changes WHERE id = %s", (cid,)).fetchone()
    elif text.startswith("CHG-") and text[4:].isdigit():
        row = conn.execute("SELECT id, seq, title, project_id FROM changes WHERE seq = %s", (int(text[4:]),)).fetchone()
    else:
        raise ApiError(422, "invalid_change", "demande attendue sous la forme CHG-0012", field="/change")
    if row is None or not principal.can_see_project(row["project_id"]):
        raise not_found("demande")
    if not _in_scope(sc, row["project_id"]):
        raise forbidden("rôle auditeur requis sur le projet de cette demande")
    return row


def _day(value: str | None, field: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ApiError(422, "invalid_date", "date attendue au format AAAA-MM-JJ", field=f"/{field}") from exc


def _ref(seq: int) -> str:
    return f"CHG-{seq:04d}"


def _value(value: Any, key: str, names: dict[str, str]) -> str:
    if isinstance(value, bool):
        return "Oui" if value else "Non"
    if value is None:
        return "—"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, default=str)
    text = str(value)
    if key == "role" and text in labels.ROLES:
        return labels.ROLES[text]
    if key in ("from", "to", "state") and text in STATES:
        return STATES[text]
    return names.get(text, text)


def _details(entry: dict[str, Any], names: dict[str, str]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for source in ("targets", "versions", "policy_decision"):
        block = entry.get(source)
        if not isinstance(block, dict):
            continue
        for key, value in block.items():
            if value in (None, "", [], {}):
                continue
            name = str(key)
            out.append({"key": name, "label": labels.DETAIL_KEYS.get(name, name), "value": _value(value, name, names)})
    return out


def _lookup(
    conn: Conn, rows: list[dict[str, Any]]
) -> tuple[dict[str, str], dict[UUID, dict[str, Any]], dict[UUID, dict[str, Any]], dict[str, str]]:
    """Noms des personnes, demandes, projets et environnements cités par ces entrées."""
    ids: set[UUID] = set()
    for r in rows:
        for v in (r["actor_id"], r["correlation_id"], r["project_id"]):
            u = _uuid(v)
            if u:
                ids.add(u)
        for block in (r["targets"], r["versions"], r["policy_decision"]):
            if isinstance(block, dict):
                for v in block.values():
                    u = _uuid(v)
                    if u:
                        ids.add(u)
    idl = list(ids)
    users = {
        str(x["id"]): x["display_name"]
        for x in conn.execute("SELECT id, display_name FROM users WHERE id = ANY(%s)", (idl,)).fetchall()
    }
    changes = {
        x["id"]: x
        for x in conn.execute("SELECT id, seq, title, project_id FROM changes WHERE id = ANY(%s)", (idl,)).fetchall()
    }
    projects = {
        x["id"]: x for x in conn.execute("SELECT id, slug, name FROM projects WHERE id = ANY(%s)", (idl,)).fetchall()
    }
    envs = {
        str(x["id"]): x["name"]
        for x in conn.execute("SELECT id, name FROM environments WHERE id = ANY(%s)", (idl,)).fetchall()
    }
    names: dict[str, str] = {**envs, **users}
    for c in changes.values():
        names[str(c["id"])] = f"{_ref(c['seq'])} · {c['title']}" if c["title"] else _ref(c["seq"])
    for p in projects.values():
        names[str(p["id"])] = p["name"]
    return users, changes, projects, names


def _actor(r: dict[str, Any], users: dict[str, str]) -> dict[str, Any]:
    kind = r["actor_type"]
    type_label = labels.ACTOR_TYPES.get(kind, "Autre acteur")
    name = users.get(str(r["actor_id"]))
    if name is None:
        if kind == "assistant":
            name = "Assistant IA (fictif, simulé)" if r["actor_id"] == "fake" else "Assistant IA"
        elif kind in ("user", "service"):
            name = "Personne inconnue"
        else:
            name = type_label
    return {"type": kind, "type_label": type_label, "id": r["actor_id"], "name": name}


def _entry(
    r: dict[str, Any],
    users: dict[str, str],
    changes: dict[UUID, dict[str, Any]],
    projects: dict[UUID, dict[str, Any]],
    names: dict[str, str],
) -> dict[str, Any]:
    targets = r["targets"] if isinstance(r["targets"], dict) else {}
    change = None
    for ref in (_uuid(r["correlation_id"]), _uuid(targets.get("change"))):
        if ref is not None and ref in changes:
            change = changes[ref]
            break
    project = projects.get(r["project_id"]) if r["project_id"] else None
    return {
        "id": r["id"],
        "at": r["at"].isoformat(),
        "action": r["action"],
        "action_label": labels.action_label(r["action"], r["versions"], targets, STATES),
        "family_label": labels.family_label(r["action"]),
        "ai": r["action"] in labels.AI_ACTIONS or r["actor_type"] == "assistant",
        "simulated": targets.get("simulated") is True or r["action"] == "dryrun.run" or r["actor_id"] == "fake",
        "actor": _actor(r, users),
        "project": {"id": str(project["id"]), "slug": project["slug"], "name": project["name"]} if project else None,
        "change": {"id": str(change["id"]), "ref": _ref(change["seq"]), "title": change["title"]} if change else None,
        "outcome": r["outcome"],
        "outcome_label": labels.outcome_label(r["outcome"], STATES),
        "details": _details(r, names),
        # Champs bruts conservés pour l'export et la compatibilité ; déjà expurgés à l'écriture.
        "actor_type": r["actor_type"],
        "actor_id": r["actor_id"],
        "project_id": str(r["project_id"]) if r["project_id"] else None,
        "correlation_id": str(r["correlation_id"]) if r["correlation_id"] else None,
        "targets": r["targets"],
        "versions": r["versions"],
        "policy_decision": r["policy_decision"],
        "request_id": r["request_id"],
        "hash": r["hash"],
    }


def read(
    conn: Conn,
    principal: Principal,
    *,
    project: str | None = None,
    change: str | None = None,
    actor: str | None = None,
    action: str | None = None,
    family: str | None = None,
    since: str | None = None,
    until: str | None = None,
    before: int | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    sc = scope(conn, principal)
    base_clause, base_params = _scope_clause(sc)
    clauses, params = [base_clause], list(base_params)
    applied: dict[str, Any] = {}
    if project:
        p = _project(conn, principal, sc, project)
        clauses.append("project_id = %s")
        params.append(p["id"])
        applied["project"] = {"id": str(p["id"]), "slug": p["slug"], "name": p["name"]}
    if change:
        c = _change(conn, principal, sc, change)
        clauses.append("(correlation_id = %s OR targets->>'change' = %s OR targets->>'change' = %s)")
        params.extend([c["id"], str(c["id"]), _ref(c["seq"])])
        applied["change"] = {"id": str(c["id"]), "ref": _ref(c["seq"]), "title": c["title"]}
    if actor:
        if _uuid(actor) is None:
            raise ApiError(422, "invalid_actor", "personne inconnue", field="/actor")
        clauses.append("actor_id = %s")
        params.append(str(_uuid(actor)))
        name = conn.execute("SELECT display_name FROM users WHERE id = %s", (_uuid(actor),)).fetchone()
        applied["actor"] = {"id": str(_uuid(actor)), "name": name["display_name"] if name else "Personne inconnue"}
    if action:
        clauses.append("action = %s")
        params.append(action)
        applied["action"] = {"code": action, "label": labels.action_label(action)}
    if family:
        fams = [f for f in family.split(",") if f in labels.FAMILIES]
        if not fams:
            raise ApiError(422, "invalid_family", "famille d'actions inconnue", field="/family")
        clauses.append("split_part(action, '.', 1) = ANY(%s)")
        params.append(fams)
        applied["family"] = {"codes": fams, "label": labels.FAMILIES[fams[0]]}
    d_since, d_until = _day(since, "since"), _day(until, "until")
    if d_since and d_until and d_until < d_since:
        raise ApiError(422, "invalid_period", "la fin de période précède son début", field="/until")
    if d_since:
        clauses.append("at >= %s")
        params.append(datetime.combine(d_since, time.min, TZ))
        applied["since"] = d_since.isoformat()
    if d_until:
        clauses.append("at < %s")
        params.append(datetime.combine(d_until + timedelta(days=1), time.min, TZ))
        applied["until"] = d_until.isoformat()
    page_clauses = list(clauses)
    page_params = list(params)
    if before is not None:
        page_clauses.append("id < %s")
        page_params.append(before)
    size = max(1, min(int(limit), MAX_LIMIT))
    rows = conn.execute(
        "SELECT id, at, actor_type, actor_id, action, project_id, correlation_id, targets, versions, "
        f"policy_decision, outcome, request_id, hash FROM audit_log WHERE {' AND '.join(page_clauses)} "
        "ORDER BY id DESC LIMIT %s",
        (*page_params, size + 1),
    ).fetchall()
    more = len(rows) > size
    rows = rows[:size]
    users, changes, projects_by_id, names = _lookup(conn, rows)
    people = conn.execute(
        f"SELECT DISTINCT u.id, u.display_name FROM audit_log a JOIN users u ON u.id::text = a.actor_id "
        f"WHERE {base_clause} AND a.actor_type IN ('user', 'service') ORDER BY u.display_name",
        tuple(base_params),
    ).fetchall()
    if sc["project_ids"] is None:
        visible = conn.execute("SELECT id, slug, name FROM projects ORDER BY name").fetchall()
        options_projects = [{"id": str(r["id"]), "slug": r["slug"], "name": r["name"]} for r in visible]
    else:
        options_projects = sc["projects"]
    chain = verify(conn)
    if sc["project_ids"] is not None and not sc["platform"]:
        # L'auditeur d'un projet sait si la chaîne est intègre, pas combien d'entrées compte la plateforme.
        chain = {"ok": chain["ok"], "checked": None, "first_bad_id": chain["first_bad_id"]}
    return {
        "scope": {k: sc[k] for k in ("kind", "label", "platform", "projects")},
        "filters": applied,
        "entries": [_entry(r, users, changes, projects_by_id, names) for r in rows],
        "has_more": more,
        "next_before": rows[-1]["id"] if more and rows else None,
        "options": {
            "projects": options_projects,
            "people": [{"id": str(r["id"]), "name": r["display_name"]} for r in people],
            "actions": labels.catalog(),
        },
        "chain": chain,
        "empty_notice": None
        if rows
        else (
            "Aucune entrée ne correspond à ces filtres dans votre périmètre."
            if applied
            else "Aucune entrée dans votre périmètre pour l'instant."
        ),
    }


def can_read(principal: Principal, project_id: UUID) -> bool:
    """Le lien « Voir dans le journal » d'une demande n'est offert qu'à qui peut lire ce journal."""
    return principal.is_global_auditor or any(
        b.role == "auditor" and b.project_id == project_id for b in principal.bindings
    )
