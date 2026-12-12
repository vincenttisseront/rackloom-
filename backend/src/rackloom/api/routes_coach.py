"""Accompagnement IA des étapes, brouillons d'assistant et validation en direct (ADR-0023, vague 1)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, Request

from .. import coach
from ..coach import drafts
from .deps import csrf_guard, idempotent, unit_of_work

router = APIRouter(tags=["accompagnement"], dependencies=[Depends(csrf_guard)])


@router.get("/coach/wizards/{wizard}")
def coach_wizard(wizard: str, request: Request, project: str | None = Query(None)) -> dict[str, Any]:
    """Accompagnement en vigueur de chaque étape et derniers conseils de la personne."""
    with unit_of_work(request) as u:
        recent = coach.recent(u.conn, u.p, wizard, project)
        return {**coach.guidance(u.conn, wizard), "recent": recent}


@router.post("/coach/assist")
def coach_assist(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Conseils de l'assistant pour une étape, revalidés et consignés ; rien n'est appliqué."""
    with unit_of_work(request, write=True) as u:
        return idempotent(u, request, body, lambda: coach.assist(u.conn, u.p, body))


@router.post("/coach/check")
def coach_check(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Validation en direct d'un champ (déterministe, sans modèle, sans trace)."""
    with unit_of_work(request) as u:
        return coach.live_check(u.conn, u.p, body)


@router.post("/coach/turns/{turn_id}/feedback")
def coach_feedback(turn_id: UUID, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """La personne applique ou écarte une suggestion : décision consignée, une seule fois."""
    with unit_of_work(request, write=True) as u:
        return coach.feedback(u.conn, u.p, turn_id, body)


@router.get("/me/drafts")
def my_drafts(request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        return {"drafts": drafts.mine(u.conn, u.p)}


@router.get("/drafts/{wizard}")
def get_draft(
    wizard: str, request: Request, project: str | None = Query(None), key: str | None = Query(None)
) -> dict[str, Any]:
    with unit_of_work(request) as u:
        return drafts.get(u.conn, u.p, wizard, project, key)


@router.put("/drafts/{wizard}")
def put_draft(
    wizard: str,
    request: Request,
    body: dict[str, Any] = Body(...),
    project: str | None = Query(None),
    key: str | None = Query(None),
) -> dict[str, Any]:
    """Enregistre la saisie en cours (dernière écriture, contrôle de révision facultatif) ; aucun secret."""
    with unit_of_work(request, write=True) as u:
        return drafts.put(u.conn, u.p, wizard, project, key, body)


@router.delete("/drafts/{wizard}")
def delete_draft(
    wizard: str, request: Request, project: str | None = Query(None), key: str | None = Query(None)
) -> dict[str, Any]:
    with unit_of_work(request, write=True) as u:
        drafts.delete(u.conn, u.p, wizard, project, key)
        return {"deleted": True}
