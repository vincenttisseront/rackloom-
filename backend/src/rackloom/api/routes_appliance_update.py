"""ADR-0012 : mise à jour de l'appliance (administrateur de plateforme, session et CSRF).

Ces routes ne parlent ni au moteur de conteneurs ni à l'hôte : elles déposent une
demande à schéma fermé pour `rackloom-update` et lisent l'état qu'il publie.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from .. import appliance_update
from .deps import csrf_guard, unit_of_work

router = APIRouter(tags=["mise à jour de l'appliance"], dependencies=[Depends(csrf_guard)])


class UpdateRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["check", "download", "apply", "rollback"]
    version: str | None = Field(default=None, pattern=appliance_update.VERSION_RE.pattern)


@router.get("/admin/appliance-update")
def get_appliance_update(request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        return appliance_update.status(u.p)


@router.post("/admin/appliance-update/requests", status_code=202)
def post_appliance_update_request(request: Request, body: UpdateRequestBody) -> dict[str, Any]:
    with unit_of_work(request, write=True) as u:
        return appliance_update.submit(u.conn, u.p, body.action, body.version, request_id=u.request_id)


@router.put("/admin/appliance-update/upload", status_code=202)
async def put_appliance_update_upload(request: Request) -> dict[str, Any]:
    """Archive hors ligne `rackloom-X.Y.Z-update.tar` (corps brut, application/x-tar).

    Aucune connexion base n'est tenue pendant le transfert ; l'hôte vérifie la signature.
    """
    with unit_of_work(request, write=True) as u:
        appliance_update.check_upload_allowed(u.p)
    size = await appliance_update.receive_upload(request.stream())
    with unit_of_work(request, write=True) as u:
        return {**appliance_update.request_import(u.conn, u.p, size, request_id=u.request_id), "size_bytes": size}
