"""Notifications Teams, Slack et e-mail (ADR-0023, vague 6a)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Request

from .. import channels, projects
from ..channels import send
from ..identity.authz import require_admin
from .deps import csrf_guard, unit_of_work

router = APIRouter(tags=["notifications Teams, Slack, e-mail"], dependencies=[Depends(csrf_guard)])


@router.get("/admin/notification-channels")
def channel_list(request: Request) -> dict[str, Any]:
    """Canaux configurés (mode, destination, secret « défini »), envois des 7 derniers jours par état."""
    with unit_of_work(request) as u:
        return channels.list_admin(u.conn, u.p)


@router.post("/admin/notification-channels")
def channel_create(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ajoute un canal Teams, Slack ou e-mail (simulé par défaut en démonstration)."""
    with unit_of_work(request, write=True) as u:
        return channels.create(u.conn, u.p, body, u.request_id)


@router.put("/admin/notification-channels/{channel_id}")
def channel_update(channel_id: UUID, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Nom, activation et, pour l'e-mail, relais SMTP (STARTTLS ou TLS, jamais en clair)."""
    with unit_of_work(request, write=True) as u:
        return channels.update(u.conn, u.p, channel_id, body, u.request_id)


@router.put("/admin/notification-channels/{channel_id}/secret")
def channel_secret(channel_id: UUID, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Adresse du webhook ou mot de passe SMTP : scellé, jamais réaffiché (réauthentification requise)."""
    with unit_of_work(request, write=True) as u:
        return channels.put_secret(u.conn, u.p, channel_id, body, u.request_id)


@router.post("/admin/notification-channels/{channel_id}/test")
def channel_test(channel_id: UUID, request: Request) -> dict[str, Any]:
    """Met en file un message d'essai (à votre adresse pour l'e-mail) ; le worker l'expédie."""
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        row = channels.get(u.conn, channel_id)
        delivery = send.enqueue_test(u.conn, row["id"], u.p.user_id)
        return {"delivery_id": str(delivery), "status": "pending", "simulated": row["mode"] == "simulated"}


@router.get("/projects/{project}/notifications")
def project_routes(project: str, request: Request) -> dict[str, Any]:
    """Règles de diffusion du projet vers Teams ou Slack, et derniers messages envoyés."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return channels.project_routes(u.conn, u.p, p)


@router.post("/projects/{project}/notifications/routes")
def project_route_add(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Envoie les catégories choisies du projet vers un canal Teams ou Slack (opérateur ou admin du projet)."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return channels.add_route(u.conn, u.p, p, body, u.request_id)


@router.post("/projects/{project}/notifications/routes/{route_id}/revoke")
def project_route_revoke(project: str, route_id: UUID, request: Request) -> dict[str, Any]:
    """Retire une règle de diffusion."""
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return channels.revoke_route(u.conn, u.p, p, route_id, u.request_id)


@router.get("/me/notification-preferences")
def my_preferences(request: Request) -> dict[str, Any]:
    """Vos envois par e-mail (adresse masquée) ; non disponible sans canal e-mail."""
    with unit_of_work(request) as u:
        return channels.preferences(u.conn, u.p)


@router.put("/me/notification-preferences")
def my_preferences_set(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Catégories reçues par e-mail pour vos projets."""
    with unit_of_work(request, write=True) as u:
        return channels.set_preferences(u.conn, u.p, body, u.request_id)
