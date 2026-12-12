"""Recherche globale ⌘K (ADR-0023, vague 6a). Lecture seule, filtrée par périmètre."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from .. import search
from .deps import csrf_guard, unit_of_work

router = APIRouter(tags=["recherche"], dependencies=[Depends(csrf_guard)])


@router.get("/search")
def search_all(request: Request, q: str = Query(..., max_length=200)) -> dict[str, Any]:
    """Projets, demandes (CHG-0012 ou titre), machines et applications de vos projets."""
    with unit_of_work(request) as u:
        return search.query(u.conn, u.p, q)
