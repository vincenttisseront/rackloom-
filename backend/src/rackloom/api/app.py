"""Application FastAPI : préfixe /api/v1, erreurs normalisées, en-têtes de sécurité, identifiant de requête."""

from __future__ import annotations

import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import connectors, egress
from ..config import get_settings
from ..db import get_pool
from ..errors import ApiError
from . import (
    routes_access,
    routes_admin,
    routes_appliance_update,
    routes_apps,
    routes_assembly,
    routes_auth,
    routes_blueprints,
    routes_changes,
    routes_channels,
    routes_chat,
    routes_ci,
    routes_ci_oidc,
    routes_coach,
    routes_directory,
    routes_discovery,
    routes_environments,
    routes_express,
    routes_fleet,
    routes_follow,
    routes_governance,
    routes_identity_audit,
    routes_insights,
    routes_intake,
    routes_integrations,
    routes_itsm,
    routes_projects,
    routes_reports,
    routes_repos,
    routes_resources,
    routes_runners,
    routes_safety,
    routes_schedule,
    routes_search,
    routes_secrets,
    routes_studio,
    routes_telemetry,
)

log = logging.getLogger(__name__)


PREFIX = "/api/v1"


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


NO_STORE = "no-store"


def _pointer(loc: tuple[Any, ...]) -> str:
    parts = [str(p) for p in loc if p not in ("body", "query", "path")]
    return "/" + "/".join(parts)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    profile = settings.profile
    if profile == "production":
        with get_pool().connection() as conn:
            connectors.refuse_simulated_in_production(conn, profile)
    if settings.egress_allow_file is not None:
        with get_pool().connection() as conn:
            egress.sync_allowlist(conn)
    _sync_directory_dns()
    yield


def _sync_directory_dns() -> None:
    """ADR-0021 : après une mise à jour, recopier le DN des comptes de l'annuaire sans attendre l'opérateur."""
    from ..identity import directory_login

    try:
        with get_pool().connection() as conn:
            directory_login.sync_for_missing_dn(conn)
            conn.commit()
    except Exception:  # noqa: BLE001 — le démarrage de l'API ne dépend pas de l'annuaire
        logging.getLogger("rackloom.api").warning("synchronisation de l'annuaire non demandée au démarrage")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Rackloom",
        version="0.1.0",
        openapi_url=f"{PREFIX}/openapi.json",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        incoming = request.headers.get("x-request-id", "")
        request.state.request_id = incoming if incoming.isalnum() and len(incoming) <= 64 else secrets.token_hex(8)
        response = await call_next(request)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        if request.url.path.startswith(PREFIX):
            response.headers.setdefault("Cache-Control", NO_STORE)
        response.headers["X-Request-Id"] = request.state.request_id
        return response

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(exc.to_dict(), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {"loc": (), "msg": "requête invalide"}
        body = {"code": "invalid_request", "message": "requête invalide", "field": _pointer(tuple(first["loc"]))}
        if first.get("type") == "extra_forbidden":
            body["code"] = "unknown_field"
            body["message"] = f"champ « {first['loc'][-1]} » refusé"
        return JSONResponse(body, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return JSONResponse({"code": code, "message": str(exc.detail)}, status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        log.exception("erreur inattendue", extra={"request_id": getattr(request.state, "request_id", None)})
        return JSONResponse(
            {
                "code": "internal_error",
                "message": "erreur interne",
                "details": {"request_id": getattr(request.state, "request_id", None)},
            },
            status_code=500,
        )

    for module in (
        routes_auth,
        routes_projects,
        routes_environments,
        routes_changes,
        routes_follow,
        routes_resources,
        routes_chat,
        routes_ci,
        routes_admin,
        routes_integrations,
        routes_directory,
        routes_governance,
        routes_identity_audit,
        routes_studio,
        routes_runners,
        routes_itsm,
        routes_telemetry,
        routes_appliance_update,
        routes_intake,
        routes_apps,
        routes_access,
        routes_ci_oidc,
        routes_repos,
        routes_assembly,
        routes_coach,
        routes_blueprints,
        routes_safety,
        routes_schedule,
        routes_fleet,
        routes_discovery,
        routes_insights,
        routes_reports,
        routes_search,
        routes_channels,
        routes_secrets,
        routes_express,
    ):
        app.include_router(module.router, prefix=PREFIX)
    app.include_router(routes_identity_audit.scim_router, prefix=PREFIX)
    app.include_router(routes_runners.runner_router, prefix=PREFIX)
    app.include_router(routes_itsm.webhook_router, prefix=PREFIX)
    app.include_router(routes_ci_oidc.machine_router, prefix=PREFIX)
    app.include_router(routes_telemetry.agent_router, prefix=PREFIX)
    app.include_router(routes_admin.health, prefix=PREFIX)
    return app


app = create_app()
