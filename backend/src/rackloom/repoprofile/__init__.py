"""DP03 (ADR-0022) : lecture du dépôt pour pré-remplir la fiche projet et l'application.

Une lecture garde l'empreinte des fichiers lus et les faits extraits, jamais leur contenu. Les faits
sont des suggestions : l'humain coche ce qu'il reprend, puis passe par l'assistant habituel
(instantané avant modification, comparaison, publication). Sources : fichiers collés, exemples de
démonstration (simulés) ; la lecture directe sur GitHub est non disponible tant que l'accès de
l'appliance à GitHub n'est pas défini.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from .. import audit
from ..canonical import digest
from ..db import Conn, Jsonb
from ..errors import ApiError, not_found
from ..identity.authz import Principal
from ..ids import uuid7
from . import analyzers, demo

SOURCES = {"pasted": "Fichiers collés", "demo": "Exemple de démonstration", "github": "Dépôt GitHub"}
GITHUB_UNAVAILABLE = (
    "Lecture directe sur GitHub non disponible : l'accès de l'appliance à GitHub (GitHub App et son "
    "périmètre) reste à définir. Collez les fichiers ou utilisez un exemple."
)


def sources_view() -> list[dict[str, Any]]:
    return [
        {"id": "pasted", "label": SOURCES["pasted"], "available": True, "simulated": False},
        {
            "id": "demo",
            "label": SOURCES["demo"],
            "available": True,
            "simulated": True,
            "demos": [{"id": k, "title": v["title"]} for k, v in demo.REPOS.items()],
        },
        {
            "id": "github",
            "label": SOURCES["github"],
            "available": False,
            "simulated": False,
            "reason": GITHUB_UNAVAILABLE,
        },
    ]


def _bad(exc: analyzers.FilesInvalid) -> ApiError:
    return ApiError(422, exc.code, str(exc), field=exc.field)


def _read(body: Any) -> tuple[str, str, list[dict[str, str]], bool]:
    if not isinstance(body, dict):
        raise ApiError(422, "invalid_value", "objet attendu")
    extra = sorted(set(body) - {"source", "files", "demo"})
    if extra:
        raise ApiError(422, "unknown_field", f"champ « {extra[0]} » refusé", field=f"/{extra[0]}")
    source = body.get("source")
    if source == "github":
        raise ApiError(409, "github_unavailable", GITHUB_UNAVAILABLE, field="/source")
    if source == "demo":
        repo = demo.REPOS.get(str(body.get("demo")))
        if repo is None:
            raise ApiError(422, "invalid_value", "exemple inconnu", field="/demo")
        files = [dict(f) for f in repo["files"]]  # type: ignore[attr-defined]
        return "demo", str(repo["title"]), files, True
    if source != "pasted":
        raise ApiError(422, "invalid_value", "source attendue : pasted, demo ou github", field="/source")
    try:
        files = analyzers.check_files(body.get("files"))
    except analyzers.FilesInvalid as exc:
        raise _bad(exc) from exc
    return "pasted", f"Fichiers collés ({len(files)})", files, False


def _counts(facts: list[dict[str, Any]]) -> dict[str, int]:
    return {t: sum(1 for f in facts if f["target"] == t) for t in analyzers.TARGETS}


def analyze(conn: Conn, principal: Principal, project: dict[str, Any], body: Any) -> dict[str, Any]:
    """Aperçu : faits tirés des fichiers, rien n'est écrit."""
    from ..apps import require_editor

    require_editor(principal, project)
    source, label, files, simulated = _read(body)
    facts = analyzers.analyze(files)["facts"]
    return {
        "source": source,
        "source_label": SOURCES[source],
        "label": label,
        "simulated": simulated,
        "files": analyzers.file_rows(files),
        "facts": facts,
        "counts": _counts(facts),
    }


def record(
    conn: Conn, principal: Principal, project: dict[str, Any], body: Any, *, request_id: str | None = None
) -> dict[str, Any]:
    result = analyze(conn, principal, project, body)
    dig = digest({"files": result["files"], "facts": result["facts"]})
    row = conn.execute(
        "INSERT INTO repo_profiles (id, project_id, source, label, files, facts, digest, simulated, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            project["id"],
            result["source"],
            result["label"],
            Jsonb(result["files"]),
            Jsonb(result["facts"]),
            dig,
            result["simulated"],
            principal.user_id,
        ),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="repo.profile.record",
        outcome="ok",
        project_id=project["id"],
        targets={
            "profile": str(row["id"]),
            "source": result["source"],
            "files": [{"path": f["path"], "sha256": f["sha256"]} for f in result["files"]],
            "digest": dig,
        },
        policy_decision={"counts": result["counts"], "simulated": result["simulated"]},
        request_id=request_id,
    )
    return view(conn, row)


def view(conn: Conn, row: dict[str, Any], *, full: bool = True) -> dict[str, Any]:
    author = (
        conn.execute("SELECT display_name FROM users WHERE id = %s", (row["created_by"],)).fetchone()
        if row.get("created_by")
        else None
    )
    out: dict[str, Any] = {
        "id": str(row["id"]),
        "source": row["source"],
        "source_label": SOURCES[row["source"]],
        "label": row["label"],
        "simulated": row["simulated"],
        "digest": row["digest"],
        "counts": _counts(row["facts"]),
        "files": row["files"],
        "created_at": row["created_at"].isoformat(timespec="seconds"),
        "author": author["display_name"] if author else None,
    }
    if full:
        out["facts"] = row["facts"]
    return out


def list_for_project(conn: Conn, project_id: UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT * FROM repo_profiles WHERE project_id = %s ORDER BY created_at DESC LIMIT 50", (project_id,)
    ).fetchall()


def get(conn: Conn, project: dict[str, Any], profile_id: Any) -> dict[str, Any]:
    try:
        pid = UUID(str(profile_id))
    except ValueError as exc:
        raise not_found("lecture de dépôt") from exc
    row = conn.execute("SELECT * FROM repo_profiles WHERE id = %s AND project_id = %s", (pid, project["id"])).fetchone()
    if row is None:
        raise not_found("lecture de dépôt")
    return row


def suggest(
    conn: Conn,
    principal: Principal,
    project: dict[str, Any],
    profile_id: Any,
    body: Any,
    *,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Faits cochés → parties de fiche et d'application, à revoir dans leurs assistants."""
    from ..apps import require_editor
    from ..intake import current as context_current

    require_editor(principal, project)
    row = get(conn, project, profile_id)
    if not isinstance(body, dict) or set(body) - {"facts"}:
        raise ApiError(422, "unknown_field", "seul « facts » est attendu", field="/")
    try:
        parts = analyzers.suggest(row["facts"], body.get("facts"))
    except analyzers.FilesInvalid as exc:
        raise _bad(exc) from exc
    ctx_row = context_current(conn, project["id"])
    fiche_now = dict((ctx_row or {}).get("context") or {})
    fiche_merged = dict(fiche_now)
    if "app_kind" in parts["fiche"]:
        fiche_merged["app_kind"] = parts["fiche"]["app_kind"]
    if "dependencies" in parts["fiche"]:
        known = list(analyzers.DEPENDENCY_LABELS)
        merged = set(fiche_now.get("dependencies") or []) | set(parts["fiche"]["dependencies"])
        fiche_merged["dependencies"] = sorted(merged, key=known.index)
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="repo.profile.suggest",
        outcome="ok",
        project_id=project["id"],
        targets={"profile": str(row["id"]), "facts": list(dict.fromkeys(body.get("facts") or []))},
        policy_decision={"app_fields": sorted(parts["app"]), "fiche_fields": sorted(parts["fiche"])},
        request_id=request_id,
    )
    return {
        "profile_id": str(row["id"]),
        "app": parts["app"],
        "fiche": parts["fiche"],
        "fiche_merged": fiche_merged if parts["fiche"] else None,
        "fiche_version": (ctx_row or {}).get("version"),
        "notice": "Suggestions tirées du dépôt : relisez-les dans l'assistant avant de publier.",
    }
