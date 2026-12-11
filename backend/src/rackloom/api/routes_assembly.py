"""Plan d'assemblage depuis une phrase (DP06) et import de rôles AWX (DP15 voie A), ADR-0022 vague 5."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Request, Response

from .. import assembly, awximport, projects
from .deps import csrf_guard, idempotent, unit_of_work
from .routes_apps import _expected, _only

router = APIRouter(tags=["assemblage"], dependencies=[Depends(csrf_guard)])


# --- Plan d'assemblage ---------------------------------------------------------------------------


@router.get("/projects/{project}/assembly")
def get_assembly(project: str, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return assembly.view(u.conn, u.p, p)


@router.post("/projects/{project}/assembly/propose")
def propose_assembly(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Brouillon de l'assistant, revalidé par le serveur et consigné ; rien n'est créé."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return idempotent(u, request, body, lambda: assembly.propose(u.conn, u.p, p, body))


@router.post("/projects/{project}/assembly/preview")
def preview_assembly(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"plan"})
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return assembly.preview(u.conn, u.p, p, body.get("plan"))


@router.post("/projects/{project}/assembly")
def publish_assembly(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"plan", "reason", "expected_version", "proposal_id"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            row = assembly.publish(
                u.conn,
                u.p,
                p,
                body.get("plan"),
                reason=body.get("reason"),
                expected_version=_expected(body),
                proposal_id=body.get("proposal_id"),
            )
            return assembly.version_view(row) or {}

        return idempotent(u, request, body, act)


@router.post("/projects/{project}/assembly/restore")
def restore_assembly(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"version", "reason", "expected_version"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            row = assembly.restore(
                u.conn, u.p, p, body.get("version"), reason=body.get("reason"), expected_version=_expected(body)
            )
            return assembly.version_view(row) or {}

        return idempotent(u, request, body, act)


@router.get("/projects/{project}/assembly/versions/{version}")
def assembly_version(project: str, version: int, request: Request) -> dict[str, Any]:
    from ..errors import not_found
    from ..identity.authz import require_project

    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        require_project(u.p, p["id"])
        row = assembly.get_version(u.conn, p["id"], version)
        if row is None:
            raise not_found("version")
        return {
            **(assembly.version_view(row) or {}),
            "rows": assembly.compare(row["snapshot"], row["plan"]),
        }


# --- Import de rôles AWX -------------------------------------------------------------------------


@router.get("/admin/awx-imports")
def awx_imports(request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        return {
            **awximport.sources_view(),
            **awximport.schema_view(),
            "imports": awximport.history(u.conn, u.p),
            "can_import": u.p.has_role("template_author"),
            "can_see_perimeter": u.p.is_platform_admin,
        }


@router.post("/admin/awx-imports/analyze")
def awx_analyze(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Lecture seule : constats, modules, variables ; aucun contenu n'est conservé."""
    with unit_of_work(request) as u:
        return awximport.analyze(u.conn, u.p, body)


@router.post("/admin/awx-imports/preview")
def awx_preview(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    with unit_of_work(request) as u:
        return awximport.preview(u.conn, u.p, body)


@router.post("/admin/awx-imports")
def awx_record(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    with unit_of_work(request, write=True) as u:
        return idempotent(u, request, body, lambda: awximport.record(u.conn, u.p, body))


@router.post("/admin/awx-imports/archive")
def awx_archive(request: Request, body: dict[str, Any] = Body(...)) -> Response:
    """Dossier d'import en tar.gz reproductible, refusé tant qu'un constat bloque."""
    with unit_of_work(request, write=True) as u:
        filename, content = awximport.archive(u.conn, u.p, body)
    return Response(
        content,
        media_type="application/gzip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )


@router.get("/admin/awx-perimeter")
def awx_perimeter(request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        return awximport.perimeter(u.conn, u.p)
