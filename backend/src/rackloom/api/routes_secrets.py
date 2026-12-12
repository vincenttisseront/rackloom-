"""Rotation guidée des secrets (ADR-0023, vague 6b)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Request

from .. import projects, rotation
from .deps import csrf_guard, unit_of_work

router = APIRouter(tags=["rotation des secrets"], dependencies=[Depends(csrf_guard)])


@router.get("/admin/secrets")
def platform_secrets(request: Request) -> dict[str, Any]:
    """Identifiants des connecteurs : âge, échéance, renouvellement en cours ; jamais une valeur."""
    with unit_of_work(request) as u:
        return rotation.platform(u.conn, u.p)


@router.put("/admin/secrets/policy")
def platform_policy(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Âge maximal des secrets de la plateforme (30, 60, 90, 180 ou 365 jours), avec motif."""
    with unit_of_work(request, write=True) as u:
        return rotation.set_policy(u.conn, u.p, None, body, u.request_id)


@router.post("/admin/secrets/rotations")
def platform_propose(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Nouvelle valeur scellée et contrôle propre au type ; rien ne bascule encore."""
    with unit_of_work(request, write=True) as u:
        return rotation.propose(u.conn, u.p, body, u.request_id)


@router.post("/admin/secrets/rotations/{rotation_id}/cutover")
def platform_cutover(rotation_id: UUID, request: Request) -> dict[str, Any]:
    """Bascule vers la nouvelle valeur ; l'ancienne reste disponible pour un retour."""
    with unit_of_work(request, write=True) as u:
        return rotation.cutover(u.conn, u.p, rotation_id, u.request_id)


@router.post("/admin/secrets/rotations/{rotation_id}/revert")
def platform_revert(rotation_id: UUID, request: Request) -> dict[str, Any]:
    """Retour à l'ancienne valeur ; la valeur candidate est effacée."""
    with unit_of_work(request, write=True) as u:
        return rotation.revert(u.conn, u.p, rotation_id, u.request_id)


@router.post("/admin/secrets/rotations/{rotation_id}/retire")
def platform_retire(rotation_id: UUID, request: Request) -> dict[str, Any]:
    """Efface l'ancienne valeur une fois les jobs en cours terminés."""
    with unit_of_work(request, write=True) as u:
        return rotation.retire(u.conn, u.p, rotation_id, u.request_id)


@router.get("/projects/{project}/secrets")
def project_secrets(project: str, request: Request) -> dict[str, Any]:
    """Secrets d'applications et identifiants de comptes de service : âge et version en service par lieu."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return rotation.project_view(u.conn, u.p, p)


@router.put("/projects/{project}/secrets/policy")
def project_policy(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Âge maximal propre au projet (administrateur du projet)."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return rotation.set_policy(u.conn, u.p, p, body, u.request_id)


@router.post("/projects/{project}/secrets/rotate")
def project_rotate(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Scelle une nouvelle version ; ce qui est en service garde sa valeur."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return rotation.rotate(u.conn, u.p, p, body, u.request_id)


@router.post("/projects/{project}/secrets/roll-out")
def project_roll_out(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ouvre une demande ordinaire par environnement ou machine qui garde l'ancienne valeur."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return rotation.roll_out(u.conn, u.p, p, body, u.request_id)


@router.post("/projects/{project}/secrets/retire")
def project_retire(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Efface une ancienne valeur qui n'est plus en service ni attendue."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return rotation.retire_version(u.conn, u.p, p, body, u.request_id)
