"""Tableau de bord, délais de bout en bout, capacité et coût (ADR-0023, vague 5a). Lecture seule."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from .. import insights, projects
from ..errors import ApiError
from ..insights import ai_quality, capacity, leadtime
from .deps import csrf_guard, unit_of_work

router = APIRouter(tags=["tableau de bord et indicateurs"], dependencies=[Depends(csrf_guard)])


def _days(days: int) -> int:
    if days not in leadtime.PERIODS:
        raise ApiError(422, "invalid_period", "période attendue : 7, 30 ou 90 jours", field="/days")
    return days


@router.get("/dashboard")
def dashboard(request: Request) -> dict[str, Any]:
    """Santé de vos projets : demandes par étape, services, écarts, mises à jour, baux, gels, délai médian."""
    with unit_of_work(request) as u:
        return insights.dashboard(u.conn, u.p)


@router.get("/insights/lead-times")
def lead_times(request: Request, days: int = Query(30), project: str | None = Query(None)) -> dict[str, Any]:
    """Délai de bout en bout des demandes abouties, par étape, sur vos projets (ou un seul)."""
    with unit_of_work(request) as u:
        visible = capacity.visible_projects(u.conn, u.p)
        if project is not None:
            visible = [projects.get_project(u.conn, u.p, project)]
        return leadtime.report(u.conn, capacity.project_ids(visible), days=_days(days))


@router.get("/insights/capacity")
def capacity_overview(request: Request) -> dict[str, Any]:
    """Allocation, demandes en attente et coût déclaré par projet ; marge de la plateforme pour l'administrateur."""
    with unit_of_work(request) as u:
        return capacity.overview(u.conn, u.p, capacity.visible_projects(u.conn, u.p))


@router.get("/insights/ai-quality")
def ai_quality_report(request: Request, days: int = Query(30)) -> dict[str, Any]:
    """Qualité de l'IA : refus du serveur, suggestions retenues ou écartées, banc d'évaluation. Comptes seuls."""
    with unit_of_work(request) as u:
        return ai_quality.report(u.conn, u.p, days=_days(days))
