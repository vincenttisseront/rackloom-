"""Recherche globale ⌘K (ADR-0023, vague 6a, évolution 18).

Lecture seule et filtrée par périmètre côté serveur (invariant 8) : un projet hors périmètre ne donne aucun
résultat, l'administrateur de plateforme sans rôle projet ne trouve aucune donnée de projet (décision D7).
Les entrées de menu sont ajoutées par l'interface depuis sa propre navigation ; masquer n'est pas contrôler,
chaque page revérifie les droits.
"""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from .. import outcome, wording
from ..changes.transitions import STATES
from ..db import Conn
from ..errors import ApiError
from ..identity.authz import Principal

MAX_QUERY = 80
PER_GROUP = 6
REF_RE = re.compile(r"^(?:chg-?)?0*(\d{1,7})$", re.IGNORECASE)


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _projects(conn: Conn, principal: Principal) -> list[dict[str, Any]]:
    visible = principal.visible_project_ids()
    rows = conn.execute("SELECT id, slug, name FROM projects ORDER BY name").fetchall()
    return [r for r in rows if visible is None or r["id"] in visible]


def _rank(text: str, q: str) -> int:
    t, s = text.lower(), q.lower()
    if t == s:
        return 0
    if t.startswith(s):
        return 1
    if any(w.startswith(s) for w in re.split(r"[\s\-_/.]+", t)):
        return 2
    return 3


def query(conn: Conn, principal: Principal, raw: Any) -> dict[str, Any]:
    if not isinstance(raw, str):
        raise ApiError(422, "invalid_query", "texte attendu", field="/q")
    q = " ".join(raw.split())
    if not q or len(q) > MAX_QUERY:
        raise ApiError(422, "invalid_query", f"de 1 à {MAX_QUERY} caractères", field="/q")
    projects = _projects(conn, principal)
    ids: list[UUID] = [p["id"] for p in projects]
    names = {p["id"]: p for p in projects}
    like = _like(q)
    groups: list[dict[str, Any]] = []

    hits = [p for p in projects if q.lower() in p["name"].lower() or q.lower() in p["slug"]]
    if hits:
        hits.sort(key=lambda p: (_rank(p["name"], q), p["name"]))
        groups.append({"key": "projects", "label": "Projets", "items": [
            {"label": p["name"], "detail": p["slug"], "href": f"/projets/{p['slug']}"} for p in hits[:PER_GROUP]]})

    if ids:
        ref = REF_RE.match(q.replace(" ", ""))
        rows = conn.execute(
            """
            SELECT c.id, c.seq, c.title, c.kind, c.state, c.project_id, e.name AS env_name FROM changes c
            LEFT JOIN environments e ON e.id = c.environment_id
            WHERE c.project_id = ANY(%s) AND (c.title ILIKE %s OR c.seq = %s)
            ORDER BY (c.seq = %s) DESC, c.created_at DESC LIMIT 40
            """,
            (ids, like, int(ref.group(1)) if ref else -1, int(ref.group(1)) if ref else -1),
        ).fetchall()
        if rows:
            seq = int(ref.group(1)) if ref else None
            rows = sorted(rows, key=lambda r: (r["seq"] != seq, _rank(r["title"], q)))
            simulated = outcome.simulated_ids(conn, [r["id"] for r in rows[:PER_GROUP]])
            groups.append({"key": "changes", "label": "Demandes", "items": [
                {"label": f"CHG-{r['seq']:04d} {r['title']}", "detail": " · ".join(
                    x for x in (wording.kind_label(r["kind"]), names[r["project_id"]]["name"], r["env_name"],
                                outcome.state_label(r["state"], STATES.get(r["state"], r["state"]),
                                                    r["id"] in simulated))
                    if x),
                 "href": f"/demandes/{r['id']}"} for r in rows[:PER_GROUP]]})

        rows = conn.execute(
            """
            SELECT h.id, h.name, h.project_id, e.name AS env_name FROM hosts h
            JOIN environments e ON e.id = h.environment_id JOIN deployments d ON d.id = h.deployment_id
            WHERE h.project_id = ANY(%s) AND d.status = 'active' AND h.name ILIKE %s
            ORDER BY h.name LIMIT 40
            """,
            (ids, like),
        ).fetchall()
        if rows:
            rows = sorted(rows, key=lambda r: (_rank(r["name"], q), r["name"]))
            groups.append({"key": "hosts", "label": "Machines", "items": [
                {"label": r["name"], "detail": f"{names[r['project_id']]['name']} · {r['env_name']}",
                 "href": f"/machines/{r['id']}"} for r in rows[:PER_GROUP]]})

        rows = conn.execute(
            """
            SELECT a.slug, a.project_id, v.definition->>'title' AS title FROM project_apps a
            JOIN LATERAL (SELECT definition FROM app_versions WHERE app_id = a.id ORDER BY version DESC LIMIT 1) v
            ON true WHERE a.project_id = ANY(%s) AND (a.slug ILIKE %s OR v.definition->>'title' ILIKE %s)
            ORDER BY a.slug LIMIT 40
            """,
            (ids, like, like),
        ).fetchall()
        if rows:
            rows = sorted(rows, key=lambda r: (_rank(r["title"] or r["slug"], q), r["slug"]))
            groups.append({"key": "apps", "label": "Applications", "items": [
                {"label": r["title"] or r["slug"], "detail": f"{names[r['project_id']]['name']} · {r['slug']}",
                 "href": f"/projets/{names[r['project_id']]['slug']}/applications/{r['slug']}"}
                for r in rows[:PER_GROUP]]})

    words = len(q.split())
    compose = None
    if words >= 3 and projects:
        # Une phrase : proposer de la confier à l'assistant « phrase → parcours » (brouillon seulement).
        compose = {"label": "Composer ce besoin avec l'assistant", "projects": [
            {"slug": p["slug"], "name": p["name"], "href": f"/projets/{p['slug']}/assemblage"} for p in projects[:5]]}
    return {"query": q, "groups": groups, "compose": compose,
            "total": sum(len(g["items"]) for g in groups)}
