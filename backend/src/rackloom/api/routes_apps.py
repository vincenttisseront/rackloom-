"""Applications conteneurisées (ADR-0022, vague 2) : définitions versionnées, aperçu avant
modification, livraisons approuvées, retour à la version précédente, profils d'exposition et
politique « conteneurs et exposition » des environnements."""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Request

from .. import apps, projects, quality
from ..apps import exposure, observe, releases
from ..changes import service
from ..errors import ApiError, not_found
from ..identity import reauth
from ..identity.authz import require_admin
from ..resolver import containers
from .deps import csrf_guard, idempotent, unit_of_work

router = APIRouter(tags=["applications"], dependencies=[Depends(csrf_guard)])

REGISTRY_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+(:\d{2,5})?$")


def _only(body: dict[str, Any], allowed: set[str]) -> None:
    extra = sorted(set(body) - allowed)
    if extra:
        raise ApiError(422, "unknown_field", f"champ « {extra[0]} » refusé", field=f"/{extra[0]}")


def _expected(body: dict[str, Any]) -> int | None:
    value = body.get("expected_version")
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ApiError(422, "invalid_value", "version attendue invalide", field="/expected_version")
    return value


def _versions(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "version": v["version"],
            "digest": v["digest"],
            "reason": v["reason"],
            "author": v["author_name"],
            "created_at": v["created_at"].isoformat(timespec="seconds"),
            "restored_from": v["restored_from"],
            "previous_digest": v["previous_digest"],
            "image": apps.short_image(v["definition"]["image"]),
        }
        for v in rows
    ]


@router.get("/projects/{project}/apps")
def list_apps(project: str, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return {
            "project": {"slug": p["slug"], "name": p["name"]},
            "apps": [releases.app_summary(u.conn, p, a) for a in apps.list_apps(u.conn, p["id"])],
            "can_edit": apps.can_edit(u.p, p),
            "schema": apps.fields_view(),
            "host_template": releases.template_hint(u.conn),
            "environments": [
                {
                    "slug": e["slug"],
                    "name": e["name"],
                    "kind": e["kind"],
                    "hosts": len(releases.hosts(u.conn, p["id"], e["id"])),
                }
                for e in projects.environments(u.conn, p["id"])
            ],
        }


@router.get("/projects/{project}/apps/{slug}")
def get_app(project: str, slug: str, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        app = apps.require_app(u.conn, p["id"], slug)
        versions = apps.list_versions(u.conn, app["id"])
        rollbacks = []
        for env in projects.environments(u.conn, p["id"]):
            target = releases.rollback_target(u.conn, app["id"], env["id"])
            running = releases.deployed(u.conn, app["id"], env["id"])
            if target is not None and running is not None:
                rollbacks.append(
                    {
                        "environment": env["slug"],
                        "running_version": running["app_version"],
                        "target_version": target["app_version"],
                        "target_release_id": str(target["id"]),
                        "host_deployment_id": str(target["host_deployment_id"]),
                    }
                )
        return {
            "project": {"slug": p["slug"], "name": p["name"]},
            "slug": app["slug"],
            "summary": releases.app_summary(u.conn, p, app),
            "current": apps.version_view(versions[0] if versions else None),
            "versions": _versions(versions),
            "releases": [releases.view(u.conn, r, full=False) for r in releases.list_for_app(u.conn, app["id"])],
            "secrets": releases.secrets_status(u.conn, p, app),
            "rollbacks": rollbacks,
            "observations": observe.for_app(u.conn, p, app),
            "can_edit": apps.can_edit(u.p, p),
            "schema": apps.fields_view(),
        }


@router.get("/projects/{project}/apps/{slug}/versions/{version}")
def get_app_version(project: str, slug: str, version: int, request: Request) -> dict[str, Any]:
    """Une version et la comparaison avec l'instantané qu'elle a remplacé."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        app = apps.require_app(u.conn, p["id"], slug)
        row = apps.get_version(u.conn, app["id"], version)
        if row is None:
            raise not_found("version d'application")
        return {"version": apps.version_view(row), "rows": apps.compare(row["snapshot"], row["definition"])}


@router.post("/projects/{project}/apps/preview")
def preview_app(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Instantané avant modification : version courante figée et comparaison, sans rien écrire."""
    _only(body, {"slug", "definition"})
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return apps.preview(u.conn, u.p, p, body.get("slug"), body.get("definition"))


@router.post("/projects/{project}/apps")
def publish_app(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Crée l'application (version 1) ou publie une nouvelle version."""
    _only(body, {"slug", "definition", "reason", "expected_version"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            row = apps.publish(
                u.conn,
                u.p,
                p,
                body.get("slug"),
                body.get("definition"),
                reason=str(body.get("reason") or ""),
                expected_version=_expected(body),
            )
            return apps.version_view(row) or {}

        return idempotent(u, request, body, act)


@router.post("/projects/{project}/apps/{slug}/restore")
def restore_app(project: str, slug: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Revenir à une version : crée une nouvelle version au contenu de l'ancienne."""
    _only(body, {"version", "reason", "expected_version"})
    version = body.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ApiError(422, "invalid_value", "numéro de version attendu", field="/version")
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            row = apps.restore(
                u.conn, u.p, p, slug, version, reason=str(body.get("reason") or ""), expected_version=_expected(body)
            )
            return apps.version_view(row) or {}

        return idempotent(u, request, body, act)


@router.put("/projects/{project}/apps/{slug}/secrets/{name}")
def set_app_secret(
    project: str, slug: str, name: str, request: Request, body: dict[str, Any] = Body(...)
) -> dict[str, Any]:
    """Scelle la valeur d'un secret déclaré : jamais relue, jamais réaffichée."""
    _only(body, {"value"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)
        return releases.set_secret(u.conn, u.p, p, slug, name, body.get("value"), request_id=u.request_id)


@router.post("/projects/{project}/apps/{slug}/release-preview")
def preview_release(project: str, slug: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Rendu technique, blocages, instantané de ce qui tourne et comparaison : rien n'est écrit."""
    _only(body, {"version", "environment", "host_deployment_id"})
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return releases.preview(u.conn, u.p, p, slug, body)


@router.post("/projects/{project}/apps/{slug}/releases")
def create_release(project: str, slug: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ouvre la demande de livraison (plan, approbation, exécution)."""
    _only(body, {"version", "environment", "host_deployment_id", "reason", "expected_digest", "rollback_of"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            return releases.create(u.conn, u.p, p, slug, body, request_id=u.request_id)

        return idempotent(u, request, body, act)


@router.post("/projects/{project}/apps/{slug}/observe")
def observe_app(project: str, slug: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Lecture de l'état des conteneurs (job en lecture seule) : rien n'est corrigé."""
    _only(body, {"environment"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            return observe.request(u.conn, u.p, p, slug, body.get("environment"))

        return idempotent(u, request, body, act)


@router.get("/app-releases/{release_id}")
def get_release(release_id: UUID, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        return releases.view(u.conn, releases.get(u.conn, u.p, release_id))


@router.get("/changes/{change_id}/app-release")
def get_change_release(change_id: UUID, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        change = service.get_change(u.conn, u.p, change_id)
        row = releases.for_change(u.conn, change["id"])
        if row is None:
            raise not_found("livraison")
        return releases.view(u.conn, row)


@router.get("/exposure-profiles")
def list_exposure_profiles(request: Request) -> list[dict[str, Any]]:
    with unit_of_work(request) as u:
        assert u.p is not None
        return [exposure.view(r) or {} for r in exposure.list_all(u.conn)]


@router.get("/exposure-profiles/{slug}/{version}")
def get_exposure_profile(slug: str, version: str, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        assert u.p is not None
        row = exposure.get(u.conn, slug, version)
        if row is None:
            raise not_found("profil d'exposition")
        return exposure.view(row) or {}


@router.get("/admin/environments/{environment_id}/containers")
def get_container_policy(environment_id: UUID, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        require_admin(u.p)
        env = projects.get_environment(u.conn, environment_id)
        if env is None:
            raise not_found("environnement")
        return {"environment": env["slug"], **releases.registry_status(u.conn, env["id"])}


@router.post("/admin/environments/{environment_id}/containers")
def set_container_policy(environment_id: UUID, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Registres d'images approuvés et règles d'exposition : nouvelle version de la politique."""
    _only(
        body,
        {"allowed_registries", "public_exposure", "partner_ranges", "domain", "linux_admin_allowed", "quality_gate",
         "reason"},
    )
    registries = body.get("allowed_registries") or []
    if not isinstance(registries, list) or len(registries) > 10:
        raise ApiError(422, "invalid_value", "10 registres au plus", field="/allowed_registries")
    for i, reg in enumerate(registries):
        if not isinstance(reg, str) or not REGISTRY_RE.match(reg):
            raise ApiError(
                422, "invalid_value", "nom de registre attendu (sans schéma)", field=f"/allowed_registries/{i}"
            )
    public = body.get("public_exposure", False)
    if not isinstance(public, bool):
        raise ApiError(422, "invalid_value", "« public_exposure » : vrai ou faux", field="/public_exposure")
    ranges_raw = body.get("partner_ranges") or []
    if not isinstance(ranges_raw, list) or len(ranges_raw) > 20:
        raise ApiError(422, "invalid_value", "20 plages au plus", field="/partner_ranges")
    try:
        ranges = containers.check_ranges(ranges_raw)
    except ValueError as exc:
        raise ApiError(422, "invalid_value", "plage CIDR invalide", field="/partner_ranges") from exc
    linux_admin = body.get("linux_admin_allowed", False)
    if not isinstance(linux_admin, bool):
        raise ApiError(422, "invalid_value", "« linux_admin_allowed » : vrai ou faux", field="/linux_admin_allowed")
    gate = quality.validate_gate(body.get("quality_gate"))
    domain = body.get("domain") or None
    if domain is not None and (not isinstance(domain, str) or not exposure.DOMAIN_RE.match(domain)):
        raise ApiError(422, "invalid_value", "nom de domaine attendu", field="/domain")
    reason = str(body.get("reason") or "").strip()
    if not reason or len(reason) > 500:
        raise ApiError(422, "invalid_reason", "motif requis (500 caractères au plus)", field="/reason")
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="modifier la politique d'un environnement")
        env = projects.get_environment(u.conn, environment_id)
        if env is None:
            raise not_found("environnement")

        def act() -> dict[str, Any]:
            cur = projects.current_policy(u.conn, env["id"])
            rules = dict((cur or {}).get("rules") or {})
            rules["containers"] = {"allowed_registries": sorted(set(registries))}
            exposure_rules: dict[str, Any] = {"public_allowed": public, "partner_ranges": ranges}
            if domain:
                exposure_rules["domain"] = domain
            rules["exposure"] = exposure_rules
            rules["linux_access"] = {"admin_allowed": linux_admin}
            rules["quality_gate"] = gate
            row = projects.add_policy_version(u.conn, env["id"], rules, u.p.user_id, reason)
            return {
                "environment": env["slug"],
                "policy_version": row["version"],
                **releases.registry_status(u.conn, env["id"]),
            }

        return idempotent(u, request, body, act)
