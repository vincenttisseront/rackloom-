"""Lecture du dépôt (DP03) et dépôts GitHub standardisés (DP14), ADR-0022 vague 4b."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query, Request, Response

from .. import projects, repoprofile, repos
from ..errors import not_found
from ..identity import reauth
from ..identity.authz import require_admin
from .deps import csrf_guard, idempotent, unit_of_work
from .routes_apps import _expected, _only

router = APIRouter(tags=["dépôts"], dependencies=[Depends(csrf_guard)])


# --- Lecture du dépôt ----------------------------------------------------------------------------


@router.get("/projects/{project}/repo-profiles")
def list_repo_profiles(project: str, request: Request) -> dict[str, Any]:
    from ..apps import can_edit
    from ..repoprofile import analyzers

    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        from ..intake import current as context_current

        ctx = context_current(u.conn, p["id"])
        return {
            "project": {"slug": p["slug"], "name": p["name"]},
            "can_edit": can_edit(u.p, p),
            "repository": ((ctx or {}).get("context") or {}).get("repository"),
            "sources": repoprofile.sources_view(),
            "allowed_files": list(analyzers.ALLOWED_FILES),
            "limits": {"files": analyzers.MAX_FILES, "file_kib": analyzers.MAX_BYTES // 1024},
            "profiles": [
                repoprofile.view(u.conn, r, full=False) for r in repoprofile.list_for_project(u.conn, p["id"])
            ],
        }


@router.post("/projects/{project}/repo-profiles/analyze")
def analyze_repo(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Aperçu des faits tirés des fichiers : rien n'est écrit, aucun contenu n'est conservé."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return repoprofile.analyze(u.conn, u.p, p, body)


@router.post("/projects/{project}/repo-profiles")
def record_repo_profile(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return idempotent(u, request, body, lambda: repoprofile.record(u.conn, u.p, p, body, request_id=u.request_id))


@router.get("/projects/{project}/repo-profiles/{profile_id}")
def get_repo_profile(project: str, profile_id: str, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return repoprofile.view(u.conn, repoprofile.get(u.conn, p, profile_id))


@router.post("/projects/{project}/repo-profiles/{profile_id}/suggest")
def suggest_from_profile(
    project: str, profile_id: str, request: Request, body: dict[str, Any] = Body(...)
) -> dict[str, Any]:
    """Faits cochés → suggestions pour l'assistant de la fiche ou de l'application (rien n'est publié)."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return repoprofile.suggest(u.conn, u.p, p, profile_id, body, request_id=u.request_id)


# --- Dossier de dépôts d'un projet ---------------------------------------------------------------


def _versions(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "version": v["version"],
            "digest": v["digest"],
            "reason": v["reason"],
            "author": v["author_name"],
            "created_at": v["created_at"].isoformat(timespec="seconds"),
            "restored_from": v["restored_from"],
            "repositories": len(v["declaration"].get("repositories") or []),
        }
        for v in rows
    ]


@router.get("/projects/{project}/repos")
def get_repos(project: str, request: Request) -> dict[str, Any]:
    from ..apps import can_edit

    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        versions = repos.list_versions(u.conn, p["id"])
        cur = versions[0] if versions else None
        entries = (cur["declaration"].get("repositories") or []) if cur else []
        return {
            "project": {"slug": p["slug"], "name": p["name"]},
            "can_edit": can_edit(u.p, p),
            "current": repos.version_view(cur),
            "rendered": [repos.render_entry(u.conn, p, e) for e in entries],
            "versions": _versions(versions),
            "schema": repos.schema_view(u.conn, p),
        }


@router.get("/projects/{project}/repos/versions/{version}")
def get_repos_version(project: str, version: int, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        row = repos.get_version(u.conn, p["id"], version)
        if row is None:
            raise not_found("version du dossier de dépôts")
        return {"version": repos.version_view(row), "rows": repos.compare(row["snapshot"], row["declaration"])}


@router.post("/projects/{project}/repos/preview")
def preview_repos(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Instantané avant modification : dossier en vigueur figé, comparaison et rendu, sans rien écrire."""
    _only(body, {"declaration"})
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return repos.preview(u.conn, u.p, p, body.get("declaration"))


@router.post("/projects/{project}/repos")
def publish_repos(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"declaration", "reason", "expected_version"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            row = repos.publish(
                u.conn, u.p, p, body.get("declaration"), reason=body.get("reason"), expected_version=_expected(body)
            )
            return repos.version_view(row) or {}

        return idempotent(u, request, body, act)


@router.post("/projects/{project}/repos/restore")
def restore_repos(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Revenir à une version : crée une nouvelle version au contenu de l'ancienne."""
    _only(body, {"version", "reason", "expected_version"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            row = repos.restore(
                u.conn, u.p, p, body.get("version"), reason=body.get("reason"), expected_version=_expected(body)
            )
            return repos.version_view(row) or {}

        return idempotent(u, request, body, act)


@router.get("/projects/{project}/repos/archive")
def archive_repo(project: str, request: Request, repository: str = Query(..., max_length=140)) -> Response:
    """Dossier rendu d'un dépôt du dossier en vigueur (tar.gz reproductible) ; droits revérifiés."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        filename, content = repos.archive(u.conn, u.p, p, repository)
    return Response(
        content,
        media_type="application/gzip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )


# --- Administration : organisations GitHub autorisées et gabarits ---------------------------------


@router.get("/admin/github")
def admin_github(request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        require_admin(u.p)
        return {
            "current": repos.settings_view(repos.settings_current(u.conn)),
            "templates": [repos.template_view(r) for r in repos.templates(u.conn)],
            "creation": repos.CREATION,
            "github_issuer": repos.GITHUB_ISSUER,
        }


@router.post("/admin/github/preview")
def preview_github(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"settings"})
    with unit_of_work(request) as u:
        return repos.preview_settings(u.conn, u.p, body.get("settings"))


@router.post("/admin/github")
def publish_github(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Organisations GitHub autorisées : administrateur réauthentifié, motif, instantané montré."""
    _only(body, {"settings", "reason", "expected_version"})
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="autoriser des organisations GitHub")

        def act() -> dict[str, Any]:
            row = repos.publish_settings(
                u.conn, u.p, body.get("settings"), reason=body.get("reason"), expected_version=_expected(body)
            )
            return repos.settings_view(row) or {}

        return idempotent(u, request, body, act)
