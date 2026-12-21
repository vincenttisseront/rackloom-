"""Parcours express « Déployer une application » : lecture de la phrase, prérequis et plan, envoi en approbation.

Deux routes seulement : `evaluate` ne fait que lire ; `submit` ouvre la demande de livraison existante et la
soumet au plan. L'approbation et l'exécution restent celles de la demande.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Request

from ..errors import forbidden
from ..express import checks
from .deps import csrf_guard, idempotent, unit_of_work

router = APIRouter(tags=["parcours express"], dependencies=[Depends(csrf_guard)])


@router.post("/express/deploy/evaluate")
def evaluate(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Reformulation, questions manquantes, grille des prérequis et plan de déploiement : rien n'est écrit."""
    with unit_of_work(request) as u:
        assert u.p is not None
        if u.p.is_service:
            raise forbidden("une identité de service n'utilise pas les assistants")
        return checks.evaluate(u.conn, u.p, body)


@router.post("/express/deploy/submit")
def submit(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ouvre la demande de livraison (même chemin que la page de l'application) et la soumet au plan."""
    with unit_of_work(request, write=True) as u:
        assert u.p is not None
        if u.p.is_service:
            raise forbidden("une identité de service n'utilise pas les assistants")

        def act() -> dict[str, Any]:
            return checks.submit(u.conn, u.p, body, request_id=u.request_id)

        return idempotent(u, request, body, act)
