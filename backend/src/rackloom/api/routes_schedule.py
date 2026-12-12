"""Calendrier du projet, heure d'exécution demandée et récurrences (ADR-0023, vague 4a)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Request

from .. import projects, scheduling
from ..scheduling import recurring, start
from .deps import csrf_guard, idempotent, unit_of_work

router = APIRouter(tags=["calendrier et planification"], dependencies=[Depends(csrf_guard)])


@router.get("/projects/{project}/calendar")
def project_calendar(project: str, request: Request) -> dict[str, Any]:
    """État d'écriture, semaine de fenêtres, gels et demandes en attente, par environnement."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return scheduling.project_calendar(u.conn, u.p, p)


@router.post("/projects/{project}/calendar/impact")
def calendar_impact(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ce que changerait une fenêtre ou un gel planifié ; rien n'est enregistré."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return scheduling.impact(u.conn, u.p, p, body)


@router.get("/changes/{change_id}/schedule")
def get_schedule(change_id: UUID, request: Request) -> dict[str, Any]:
    """Heure d'exécution demandée, démarrage prévu compte tenu du calendrier, historique."""
    with unit_of_work(request) as u:
        return start.get(u.conn, u.p, change_id)


@router.put("/changes/{change_id}/schedule")
def set_schedule(change_id: UUID, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Demande « pas avant » (ou l'efface) tant que la demande n'est pas approuvée."""
    with unit_of_work(request, write=True) as u:
        return start.set_schedule(u.conn, u.p, change_id, body, u.request_id)


@router.get("/projects/{project}/recurrences")
def list_recurrences(project: str, request: Request) -> dict[str, Any]:
    """Récurrences du projet et leurs dernières échéances."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return {"items": recurring.list_for_project(u.conn, u.p, p)}


@router.post("/projects/{project}/recurrences/preview")
def preview_recurrence(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Prochaines échéances et machines concernées ; rien n'est enregistré."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return recurring.preview(u.conn, u.p, p, body)


@router.post("/projects/{project}/recurrences")
def create_recurrence(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Crée une récurrence ; chaque échéance ouvre une demande en brouillon, approuvée comme les autres."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return idempotent(u, request, body, lambda: recurring.create(u.conn, u.p, p, body, u.request_id))


@router.post("/recurrences/{plan_id}/{action}")
def recurrence_action(plan_id: UUID, action: str, request: Request,
                      body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Suspendre (pause), reprendre (resume) ou arrêter (revoke) une récurrence, avec un motif."""
    with unit_of_work(request, write=True) as u:
        return recurring.change_state(u.conn, u.p, plan_id, action, body, u.request_id)
