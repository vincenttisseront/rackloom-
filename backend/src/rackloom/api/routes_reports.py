"""Rapport hebdomadaire par projet (ADR-0023, vague 5b)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Request

from .. import projects, reports
from .deps import csrf_guard, unit_of_work

router = APIRouter(tags=["rapports hebdomadaires"], dependencies=[Depends(csrf_guard)])


@router.get("/projects/{project}/reports")
def report_list(project: str, request: Request) -> dict[str, Any]:
    """Rapports des dernières semaines, abonnement de la personne connectée et heure d'envoi."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return reports.list_for_project(u.conn, u.p, p)


@router.get("/projects/{project}/reports/preview")
def report_preview(project: str, request: Request) -> dict[str, Any]:
    """Aperçu de la semaine en cours jusqu'à maintenant ; rien n'est enregistré ni envoyé."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return reports.preview(u.conn, u.p, p)


@router.get("/projects/{project}/reports/{week}")
def report_get(project: str, week: str, request: Request) -> dict[str, Any]:
    """Rapport enregistré d'une semaine (lundi au format AAAA-MM-JJ)."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return reports.get(u.conn, u.p, p, week)


@router.put("/projects/{project}/reports/subscription")
def report_subscription(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """S'abonner ou se désabonner du rapport dans Rackloom ; l'e-mail n'est pas encore disponible."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return reports.set_subscription(u.conn, u.p, p, body, u.request_id)
