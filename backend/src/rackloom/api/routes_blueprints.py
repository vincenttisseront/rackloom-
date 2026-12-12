"""Modèles de projets, parcours guidé et duplication vers un autre environnement (ADR-0023, vague 2)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Request

from .. import assembly, blueprints, duplication, projects
from .deps import csrf_guard, idempotent, unit_of_work
from .routes_apps import _only

router = APIRouter(tags=["parcours"], dependencies=[Depends(csrf_guard)])

BLUEPRINT_KEYS = {"blueprint", "version", "name", "title", "environment", "confirm_production", "skip"}


@router.get("/projects/{project}/blueprints")
def list_blueprints(project: str, request: Request) -> dict[str, Any]:
    """Modèles de projets prêts à l'emploi (dernière version de chacun) et utilisations récentes."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return blueprints.catalog(u.conn, u.p, p)


@router.post("/projects/{project}/blueprints/preview")
def preview_blueprint(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Plan, fiche et application que le modèle préremplira, revalidés pour ce projet ; rien n'est écrit."""
    _only(body, BLUEPRINT_KEYS)
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return blueprints.preview(u.conn, u.p, p, body)


@router.post("/projects/{project}/blueprints/use")
def use_blueprint(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Consigne l'utilisation et renvoie le préremplissage du plan d'assemblage ; rien n'est publié."""
    _only(body, BLUEPRINT_KEYS)
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return idempotent(u, request, body, lambda: blueprints.use(u.conn, u.p, p, body))


@router.get("/projects/{project}/journey")
def get_journey(project: str, request: Request) -> dict[str, Any]:
    """Parcours guidé : étapes du plan publié dans l'ordre des dépendances, état réel, étape suivante."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return assembly.journey(u.conn, u.p, p)


@router.get("/projects/{project}/duplication")
def get_duplication(project: str, request: Request, source: str = "", target: str = "") -> dict[str, Any]:
    """Environnements du projet, contenu de la source face à la cible si elles sont choisies, historique."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        from ..apps import can_edit

        out: dict[str, Any] = {
            "project": {"slug": p["slug"], "name": p["name"]},
            "environments": [duplication._env_view(e) for e in projects.environments(u.conn, p["id"])],
            "history": duplication.history(u.conn, u.p, p),
            "can_edit": can_edit(u.p, p) and not u.p.is_service,
            "inventory": None,
        }
        if source and target:
            out["inventory"] = duplication.inventory(u.conn, u.p, p, {"source": source, "target": target})
        return out


@router.post("/projects/{project}/duplication/preview")
def preview_duplication(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ce que chaque élément deviendra dans la cible (nouvelle résolution, nouveau rendu) ; rien n'est écrit."""
    _only(body, {"source", "target", "items", "confirm_production"})
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return duplication.preview(u.conn, u.p, p, body)


@router.post("/projects/{project}/duplication")
def create_duplication(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ouvre une demande ordinaire par élément pour la cible ; l'approbation habituelle s'applique."""
    _only(body, {"source", "target", "items", "reason", "confirm_production", "digests"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return idempotent(u, request, body, lambda: duplication.create(u.conn, u.p, p, body, u.request_id))
