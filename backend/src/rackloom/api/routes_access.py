"""Accès Linux et comptes de service d'un projet (ADR-0022, vague 3) : déclaration versionnée,
instantané avant modification, application par machine via une demande approuvée."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Request

from .. import accounts, apps, projects
from ..accounts import applies
from ..changes import service
from ..errors import ApiError, not_found
from .deps import csrf_guard, idempotent, unit_of_work
from .routes_apps import _expected, _only

router = APIRouter(tags=["accès linux"], dependencies=[Depends(csrf_guard)])


def _versions(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "version": v["version"],
            "digest": v["digest"],
            "reason": v["reason"],
            "author": v["author_name"],
            "created_at": v["created_at"].isoformat(timespec="seconds"),
            "restored_from": v["restored_from"],
            "grants": len(v["declaration"].get("grants") or []),
            "service_accounts": len(v["declaration"].get("service_accounts") or []),
        }
        for v in rows
    ]


@router.get("/projects/{project}/linux-access")
def get_access(project: str, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        versions = accounts.list_versions(u.conn, p["id"])
        return {
            "project": {"slug": p["slug"], "name": p["name"], "code": p["code"]},
            "current": accounts.version_view(versions[0] if versions else None),
            "versions": _versions(versions),
            "hosts": applies.hosts_overview(u.conn, p),
            "applies": [applies.view(u.conn, r, full=False) for r in applies.list_for_project(u.conn, p["id"])],
            "credentials": applies.credentials_status(u.conn, p),
            "can_edit": apps.can_edit(u.p, p),
            "schema": accounts.schema_view(u.conn, p),
        }


@router.get("/projects/{project}/linux-access/versions/{version}")
def get_access_version(project: str, version: int, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        row = accounts.get_version(u.conn, p["id"], version)
        if row is None:
            raise not_found("version d'accès")
        return {"version": accounts.version_view(row), "rows": accounts.compare(row["snapshot"], row["declaration"])}


@router.post("/projects/{project}/linux-access/preview")
def preview_access(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Instantané avant modification : déclaration en service figée et comparaison, sans rien écrire."""
    _only(body, {"declaration"})
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return accounts.preview(u.conn, u.p, p, body.get("declaration"))


@router.post("/projects/{project}/linux-access")
def publish_access(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"declaration", "reason", "expected_version"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            row = accounts.publish(
                u.conn,
                u.p,
                p,
                body.get("declaration"),
                reason=str(body.get("reason") or ""),
                expected_version=_expected(body),
            )
            return accounts.version_view(row) or {}

        return idempotent(u, request, body, act)


@router.post("/projects/{project}/linux-access/restore")
def restore_access(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Revenir à une version : crée une nouvelle version au contenu de l'ancienne."""
    _only(body, {"version", "reason", "expected_version"})
    version = body.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ApiError(422, "invalid_value", "numéro de version attendu", field="/version")
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            row = accounts.restore(
                u.conn, u.p, p, version, reason=str(body.get("reason") or ""), expected_version=_expected(body)
            )
            return accounts.version_view(row) or {}

        return idempotent(u, request, body, act)


@router.put("/projects/{project}/linux-access/credentials/{name}")
def set_credential(project: str, name: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Scelle le secret d'un compte de service : jamais relu, jamais réaffiché."""
    _only(body, {"value"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return applies.set_credential(u.conn, u.p, p, name, body.get("value"), request_id=u.request_id)


@router.post("/projects/{project}/linux-access/apply-preview")
def preview_apply(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Comptes rendus, blocages, instantané de ce qui est appliqué et comparaison : rien n'est écrit."""
    _only(body, {"environment", "host_deployment_id"})
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return applies.preview(u.conn, u.p, p, body)


@router.post("/projects/{project}/linux-access/applies")
def create_apply(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ouvre la demande d'application des accès sur une machine (plan, approbation, exécution)."""
    _only(body, {"environment", "host_deployment_id", "reason", "expected_digest"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            return applies.create(u.conn, u.p, p, body, request_id=u.request_id)

        return idempotent(u, request, body, act)


@router.get("/access-applies/{apply_id}")
def get_apply(apply_id: UUID, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        return applies.view(u.conn, applies.get(u.conn, u.p, apply_id))


@router.get("/changes/{change_id}/access-apply")
def get_change_apply(change_id: UUID, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        change = service.get_change(u.conn, u.p, change_id)
        row = applies.for_change(u.conn, change["id"])
        if row is None:
            raise not_found("application d'accès")
        return applies.view(u.conn, row)
