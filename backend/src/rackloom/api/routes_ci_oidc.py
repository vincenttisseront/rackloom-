"""CI sans secret long (DP13) et porte de qualité (DP16), ADR-0022 vague 4."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Request

from .. import apps, ci, projects, quality
from ..ci import exchange
from ..config import get_settings
from ..errors import ApiError, not_found
from ..identity import reauth
from ..identity.authz import require_admin
from .deps import bearer_token, csrf_guard, idempotent, unit_of_work
from .routes_apps import _expected, _only

router = APIRouter(tags=["ci et qualité"], dependencies=[Depends(csrf_guard)])
# Appels machine : jeton OIDC de la CI, session CI ou jeton de source d'analyse ; aucun cookie.
machine_router = APIRouter(tags=["ci et qualité (machines)"])


def _versions(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "version": v["version"],
            "digest": v["digest"],
            "reason": v["reason"],
            "author": v["author_name"],
            "created_at": v["created_at"].isoformat(timespec="seconds"),
            "restored_from": v["restored_from"],
            "trusts": len(v["declaration"].get("trusts") or []),
        }
        for v in rows
    ]


def workflow_example(project: dict[str, Any], issuer: dict[str, Any] | None, trust: dict[str, Any] | None) -> str:
    """Exemple GitHub Actions : aucun secret stocké dans la CI, jeton OIDC échangé à chaque exécution."""
    origin = get_settings().public_origin.rstrip("/")
    audience = issuer["definition"]["audience"] if issuer else "<audience>"
    app = trust["apps"][0] if trust else "<application>"
    env = trust["environments"][0] if trust else "<environnement>"
    return "\n".join(
        [
            "permissions:",
            "  id-token: write   # jeton OIDC de courte durée, aucun secret Rackloom dans la CI",
            "  contents: read",
            "steps:",
            "  - name: Proposer l'image à Rackloom",
            "    env:",
            "      IMAGE: ${{ steps.build.outputs.image }}   # registre/chemin:étiquette@sha256:…",
            "    run: |",
            '      OIDC=$(curl -sSf -H "Authorization: bearer $ACTIONS_ID_TOKEN_REQUEST_TOKEN" \\',
            f'        "$ACTIONS_ID_TOKEN_REQUEST_URL&audience={audience}" | jq -r .value)',
            f"      ACCESS=$(curl -sSf -X POST {origin}/api/v1/ci/oidc/exchange \\",
            "        -H 'Content-Type: application/json' \\",
            f'        -d "{{\\"project\\":\\"{project["slug"]}\\",\\"token\\":\\"$OIDC\\"}}" \\',
            "        | jq -r .access_token)",
            f"      curl -sSf -X POST {origin}/api/v1/ci/apps/{app}/deliveries \\",
            "        -H \"Authorization: Bearer $ACCESS\" -H 'Content-Type: application/json' \\",
            f'        -d "{{\\"environment\\":\\"{env}\\",\\"image\\":\\"$IMAGE\\"}}"',
            "      # La demande attend l'approbation d'une personne habilitée dans Rackloom.",
        ]
    )


# --- Confiance CI d'un projet -------------------------------------------------------------------


@router.get("/projects/{project}/ci")
def get_ci(project: str, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        versions = ci.list_versions(u.conn, p["id"])
        cur = versions[0] if versions else None
        first = (cur["declaration"]["trusts"] or [None])[0] if cur else None
        issuer = next((r for r in ci.issuers(u.conn) if first and r["slug"] == first["issuer"]), None)
        return {
            "project": {"slug": p["slug"], "name": p["name"]},
            "current": ci.version_view(cur),
            "versions": _versions(versions),
            "activity": exchange.recent(u.conn, p["id"]),
            "can_edit": apps.can_edit(u.p, p),
            "schema": ci.schema_view(u.conn, p),
            "workflow_example": workflow_example(p, issuer, first),
            "session_minutes": int(exchange.SESSION_TTL.total_seconds() // 60),
        }


@router.get("/projects/{project}/ci/versions/{version}")
def get_ci_version(project: str, version: int, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        row = ci.get_version(u.conn, p["id"], version)
        if row is None:
            raise not_found("version de la confiance CI")
        return {"version": ci.version_view(row), "rows": ci.compare_trust(row["snapshot"], row["declaration"])}


@router.post("/projects/{project}/ci/preview")
def preview_ci(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Instantané avant modification : confiance en vigueur figée et comparaison, sans rien écrire."""
    _only(body, {"declaration"})
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        return ci.preview(u.conn, u.p, p, body.get("declaration"))


@router.post("/projects/{project}/ci")
def publish_ci(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"declaration", "reason", "expected_version"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            row = ci.publish(
                u.conn, u.p, p, body.get("declaration"), reason=body.get("reason"), expected_version=_expected(body)
            )
            return ci.version_view(row) or {}

        return idempotent(u, request, body, act)


@router.post("/projects/{project}/ci/restore")
def restore_ci(project: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Revenir à une version : crée une nouvelle version au contenu de l'ancienne."""
    _only(body, {"version", "reason", "expected_version"})
    with unit_of_work(request, write=True) as u:
        p = projects.get_project(u.conn, u.p, project)

        def act() -> dict[str, Any]:
            row = ci.restore(
                u.conn, u.p, p, body.get("version"), reason=body.get("reason"), expected_version=_expected(body)
            )
            return ci.version_view(row) or {}

        return idempotent(u, request, body, act)


# --- Administration : émetteurs CI et sources d'analyse -----------------------------------------


@router.get("/admin/ci")
def admin_ci(request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        require_admin(u.p)
        return {
            "issuers": [ci.issuer_view(r) for r in ci.issuers(u.conn)],
            "presets": ci.PRESETS,
            "sources": quality.list_sources(u.conn),
            "verdict_contract": {
                "path": "/api/v1/quality/verdicts",
                "fields": ["image", "verdict", "counts", "scanned_at", "report_ref"],
                "verdicts": list(quality.VERDICTS),
            },
        }


@router.post("/admin/ci/issuers/preview")
def preview_issuer(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"slug", "definition"})
    with unit_of_work(request) as u:
        return ci.preview_issuer(u.conn, u.p, body.get("slug"), body.get("definition"))


@router.post("/admin/ci/issuers")
def publish_issuer(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Nouvelle version d'un émetteur : administrateur réauthentifié, motif, instantané montré."""
    _only(body, {"slug", "definition", "reason", "expected_version"})
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="déclarer un émetteur CI")

        def act() -> dict[str, Any]:
            return ci.publish_issuer(
                u.conn,
                u.p,
                body.get("slug"),
                body.get("definition"),
                reason=body.get("reason"),
                expected_version=_expected(body),
            )

        return idempotent(u, request, body, act)


@router.post("/admin/quality/sources")
def create_quality_source(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Déclare une source d'analyse ; son jeton n'est montré qu'une fois."""
    _only(body, {"slug", "title", "reason"})
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="déclarer une source d'analyse")
        return quality.create_source(
            u.conn, u.p, slug=body.get("slug"), title=body.get("title"), reason=body.get("reason")
        )


@router.post("/admin/quality/sources/{slug}/revoke")
def revoke_quality_source(slug: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"reason"})
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="révoquer une source d'analyse")
        return quality.revoke_source(u.conn, u.p, slug, reason=body.get("reason"))


# --- Qualité d'une application ------------------------------------------------------------------


@router.get("/projects/{project}/apps/{slug}/quality")
def app_quality(project: str, slug: str, request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        p = projects.get_project(u.conn, u.p, project)
        app = apps.require_app(u.conn, p["id"], slug)
        versions = apps.list_versions(u.conn, app["id"])
        by_version = []
        for v in versions[:10]:
            image = v["definition"]["image"]
            try:
                _repo, digest = quality.split_image(image)
            except ApiError:
                continue
            by_version.append(
                {
                    "version": v["version"],
                    "image": apps.short_image(image),
                    "digest": digest,
                    "verdict": quality.verdict_view(quality.latest(u.conn, digest)),
                }
            )
        gates = []
        cur = versions[0] if versions else None
        for env in projects.environments(u.conn, p["id"]):
            policy = projects.current_policy(u.conn, env["id"])
            rules = dict((policy or {}).get("rules") or {})
            gate = (
                quality.evaluate(u.conn, rules, cur["definition"]["image"], production=env["kind"] == "prod")
                if cur
                else None
            )
            gates.append({"environment": env["slug"], "name": env["name"], "gate": gate})
        return {
            "versions": by_version,
            "gates": gates,
            "history": quality.history(u.conn, [v["digest"] for v in by_version]),
            "current_version": cur["version"] if cur else None,
        }


# --- Appels machine -----------------------------------------------------------------------------


@machine_router.post("/ci/oidc/exchange")
def ci_exchange(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Échange un jeton OIDC de CI contre une session courte et étroite (aucun secret long)."""
    with unit_of_work(request, write=True, anonymous=True) as u:
        return exchange.exchange(u.conn, body)


@machine_router.post("/ci/apps/{slug}/deliveries")
def ci_deliver(slug: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Propose une image : nouvelle version si elle change, demande de livraison soumise, approbation humaine."""
    with unit_of_work(request, write=True, anonymous=True) as u:
        return exchange.deliver(u.conn, bearer_token(request), slug, body, request_id=u.request_id)


@machine_router.post("/quality/verdicts")
def quality_verdict(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Verdict d'une source d'analyse (Scanoria) pour une empreinte d'image : ajout seul."""
    with unit_of_work(request, write=True, anonymous=True) as u:
        source = quality.resolve_source(u.conn, bearer_token(request))
        if source is None:
            raise ApiError(401, "quality_source_refused", "jeton de source d'analyse absent ou révoqué")
        return quality.ingest(u.conn, source, body) or {}
