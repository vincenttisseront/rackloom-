"""État du parc, dérive continue et mises à jour des conteneurs (ADR-0023, vague 4b)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Request

from .. import fleet, projects
from ..fleet import actions
from .deps import csrf_guard, idempotent, unit_of_work

router = APIRouter(tags=["état du parc et mises à jour"], dependencies=[Depends(csrf_guard)])


@router.get("/projects/{project}/fleet")
def fleet_status(project: str, request: Request) -> dict[str, Any]:
    """Serveurs, conteneurs d'infrastructure, applications : attendu, observé, mises à jour, politiques."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return fleet.status(u.conn, u.p, p)


@router.post("/projects/{project}/fleet/check")
def fleet_check(project: str, request: Request, body: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    """Lit tout le projet maintenant : dérive des machines, observation des conteneurs. Rien n'est corrigé."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return fleet.check_now(u.conn, u.p, p)


@router.put("/projects/{project}/fleet/checks")
def fleet_checks(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Vérification continue : intervalle (0 = désactivée, 60, 360 ou 1440 minutes) et motif."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return fleet.set_checks(u.conn, u.p, p, body, u.request_id)


@router.post("/projects/{project}/fleet/hosts/{deployment_id}/observe")
def fleet_observe_host(project: str, deployment_id: UUID, request: Request) -> dict[str, Any]:
    """Met en file la lecture des conteneurs d'infrastructure d'un hôte d'applications."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return fleet.observe_host(u.conn, u.p, p, deployment_id)


@router.put("/projects/{project}/fleet/policy")
def fleet_policy(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Mise à jour manuelle ou automatique (demande ouverte et déposée seule, approbation humaine)."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return actions.set_policy(u.conn, u.p, p, body, u.request_id)


@router.post("/projects/{project}/fleet/update")
def fleet_update(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ouvre la demande de mise à jour (dernière version d'une application, socle plus récent d'un hôte)."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return idempotent(u, request, body, lambda: actions.prepare(u.conn, u.p, p, body, action="update",
                                                                     request_id=u.request_id))


@router.post("/projects/{project}/fleet/reconcile")
def fleet_reconcile(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ouvre la demande de remise en conformité (même besoin ou même version, recalculés)."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return idempotent(u, request, body, lambda: actions.prepare(u.conn, u.p, p, body, action="reconcile",
                                                                     request_id=u.request_id))
