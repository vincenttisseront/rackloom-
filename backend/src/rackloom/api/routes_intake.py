"""Cadrage des projets (ADR-0022) : fiche versionnée, aperçu avant modification, grille « prêt à
déployer », questionnaire dérivé du template, suites de prompts et traçabilité d'une demande."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Request

from .. import intake, projects
from ..changes import service
from ..errors import ApiError, not_found
from ..identity import reauth
from ..identity.authz import require_admin
from ..intake import readiness, suites, traces
from .deps import csrf_guard, idempotent, unit_of_work

router = APIRouter(tags=["cadrage"], dependencies=[Depends(csrf_guard)])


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


@router.get("/projects/{project}/context")
def get_context(project: str, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        versions = intake.list_versions(u.conn, p["id"])
        return {
            "project": {"slug": p["slug"], "name": p["name"]},
            "fields": intake.fields_view(),
            "current": intake.version_view(versions[0] if versions else None),
            "versions": [
                {
                    "version": v["version"],
                    "digest": v["digest"],
                    "reason": v["reason"],
                    "author": v["author_name"],
                    "created_at": v["created_at"].isoformat(timespec="seconds"),
                    "restored_from": v["restored_from"],
                    "previous_digest": v["previous_digest"],
                }
                for v in versions
            ],
            "can_edit": intake.can_edit(u.p, p) and not u.p.is_service,
            "suite": suites.view(suites.latest(u.conn, "project_context")),
        }


@router.get("/projects/{project}/context/versions/{version}")
def get_context_version(project: str, version: int, request: Request) -> dict[str, Any]:
    """Une version et la comparaison avec l'instantané qu'elle a remplacé."""
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        row = intake.get_version(u.conn, p["id"], version)
        if row is None:
            raise not_found("version de fiche")
        return {
            "version": intake.version_view(row),
            "rows": intake.compare(row["snapshot"], row["context"]),
        }


@router.post("/projects/{project}/context/preview")
def preview_context(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Instantané avant modification : état courant figé et comparaison, sans rien écrire."""
    _only(body, {"context"})
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return intake.preview(u.conn, u.p, p, body.get("context"))


@router.post("/projects/{project}/context")
def publish_context(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"context", "reason", "expected_version", "suite"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            suite_ref = body.get("suite")
            suite = None
            if suite_ref is not None:
                if not isinstance(suite_ref, dict) or set(suite_ref) != {"slug", "version"}:
                    raise ApiError(422, "invalid_value", "suite : slug et version attendus", field="/suite")
                row = suites.get(u.conn, str(suite_ref["slug"]), str(suite_ref["version"]))
                if row is None or row["target"] != "project_context":
                    raise ApiError(422, "unknown_suite", "suite de cadrage inconnue", field="/suite")
                suite = suites.ref(row)
            row = intake.publish(
                u.conn,
                u.p,
                p,
                body.get("context"),
                reason=str(body.get("reason") or ""),
                expected_version=_expected(body),
                suite=suite,
            )
            return intake.version_view(row) or {}

        return idempotent(u, request, body, act)


@router.post("/projects/{project}/context/restore")
def restore_context(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Revenir à une version : crée une nouvelle version au contenu de l'ancienne."""
    _only(body, {"version", "reason", "expected_version"})
    version = body.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ApiError(422, "invalid_value", "numéro de version attendu", field="/version")
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            row = intake.restore(
                u.conn, u.p, p, version, reason=str(body.get("reason") or ""), expected_version=_expected(body)
            )
            return intake.version_view(row) or {}

        return idempotent(u, request, body, act)


@router.get("/projects/{project}/readiness")
def get_readiness(project: str, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        grids = [readiness.grid(u.conn, p, env) for env in projects.environments(u.conn, p["id"])]
        return {"project": {"slug": p["slug"], "name": p["name"]}, "environments": grids}


@router.get("/projects/{project}/questionnaire")
def get_questionnaire(project: str, request: Request, template: str, environment: str | None = None) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        env = None
        if environment:
            env = next((e for e in projects.environments(u.conn, p["id"]) if e["slug"] == environment), None)
            if env is None:
                raise not_found("environnement")
        return readiness.questionnaire(u.conn, p, template, env)


@router.post("/projects/{project}/questionnaire")
def evaluate_questionnaire(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Même questionnaire, avec les réponses déjà données dans le formulaire (rien n'est écrit)."""
    _only(body, {"template", "environment", "inputs"})
    if not isinstance(body.get("template"), str):
        raise ApiError(422, "missing_field", "service attendu", field="/template")
    inputs = body.get("inputs") or {}
    if not isinstance(inputs, dict):
        raise ApiError(422, "invalid_value", "objet d'entrées attendu", field="/inputs")
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        env = None
        if body.get("environment"):
            env = next((e for e in projects.environments(u.conn, p["id"]) if e["slug"] == body["environment"]), None)
            if env is None:
                raise not_found("environnement")
        return readiness.questionnaire(u.conn, p, body["template"], env, {"inputs": inputs})


@router.get("/prompt-suites")
def list_prompt_suites(request: Request) -> list[dict[str, Any]]:
    with unit_of_work(request) as u:
        assert u.p is not None
        return [suites.view(r, full=False) or {} for r in suites.list_all(u.conn)]


@router.get("/prompt-suites/{slug}/{version}")
def get_prompt_suite(slug: str, version: str, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        assert u.p is not None
        row = suites.get(u.conn, slug, version)
        if row is None:
            raise not_found("suite")
        return suites.view(row) or {}


@router.get("/changes/{change_id}/intake-trace")
def get_intake_trace(change_id: UUID, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        change = service.get_change(u.conn, u.p, change_id)
        version = service.current_version(u.conn, change)
        return traces.for_change(u.conn, change, version)


@router.post("/admin/environments/{environment_id}/readiness")
def set_readiness_policy(environment_id: UUID, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Rend la grille bloquante (ou non) pour un environnement : nouvelle version de sa politique."""
    _only(body, {"required", "reason"})
    if not isinstance(body.get("required"), bool):
        raise ApiError(422, "invalid_value", "« required » : vrai ou faux", field="/required")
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
            rules["readiness"] = {"required": body["required"]}
            row = projects.add_policy_version(u.conn, env["id"], rules, u.p.user_id, reason)
            return {"environment": env["slug"], "policy_version": row["version"], "readiness": rules["readiness"]}

        return idempotent(u, request, body, act)
