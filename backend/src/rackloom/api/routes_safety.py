"""Simulation à blanc et retour arrière en un clic (ADR-0023, vague 3)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Request

from .. import dryrun, projects, rollback
from ..errors import ApiError
from .deps import csrf_guard, idempotent, unit_of_work
from .routes_apps import _only

router = APIRouter(tags=["sécurité des changements"], dependencies=[Depends(csrf_guard)])


@router.post("/projects/{project}/dry-run")
def dry_run_need(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Simule un besoin (même schéma que la demande) sans rien créer ; seule la trace est consignée."""
    _only(body, {"need"})
    if "need" not in body:
        raise ApiError(422, "missing_field", "besoin attendu", field="/need")
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return dryrun.run(u.conn, u.p, p, body["need"])


@router.post("/changes/{change_id}/dry-run")
def dry_run_change(change_id: UUID, request: Request, body: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    """Simule la version courante d'une demande, sans la soumettre."""
    _only(body, set())
    with unit_of_work(request, write=True) as u:
        return dryrun.for_change(u.conn, u.p, change_id)


@router.get("/projects/{project}/dry-runs")
def dry_run_history(project: str, request: Request) -> dict[str, Any]:
    """Dernières simulations à blanc du projet."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return {"items": dryrun.history(u.conn, p["id"])}


@router.get("/projects/{project}/rollback")
def rollback_candidates(project: str, request: Request) -> dict[str, Any]:
    """Ce qui peut revenir à l'état précédent, environnement par environnement, et l'historique."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return {"project": {"slug": p["slug"], "name": p["name"]}, **rollback.candidates(u.conn, u.p, p)}


@router.post("/projects/{project}/rollback/preview")
def rollback_preview(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ce que le retour changerait, recalculé maintenant ; rien n'est écrit."""
    _only(body, {"item"})
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return rollback.preview(u.conn, u.p, p, body)


@router.post("/projects/{project}/rollback")
def rollback_prepare(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ouvre la demande de retour arrière, à soumettre puis approuver comme les autres."""
    _only(body, {"item", "reason", "digest"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return idempotent(u, request, body, lambda: rollback.prepare(u.conn, u.p, p, body, u.request_id))
