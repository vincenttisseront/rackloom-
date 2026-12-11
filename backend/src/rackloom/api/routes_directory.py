"""Administration › Source des utilisateurs (ADR-0017) : SSO OIDC ou annuaire LDAPS.

Mêmes règles que les écrans vCenter et Ollama : administrateur de plateforme, réauthentification fraîche
pour toute écriture, mot de passe du compte de service en écriture seule (scellé, relu par le worker seul),
adresse enregistrée comme endpoint approuvé, audit. L'aperçu et la synchronisation sont des jobs du
worker : l'API ne parle jamais à l'annuaire.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Request
from pydantic import ValidationError

from .. import audit, egress, secrets
from ..connectors import capabilities_for, ldaps
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..identity import directory, oidc, reauth
from ..identity.authz import require_admin
from .deps import csrf_guard, unit_of_work
from .routes_integrations import _approve, _audit_verify_change, _endpoint_ca, _ensure_connector, _only, verifies
from .views import iso

router = APIRouter(tags=["administration"], dependencies=[Depends(csrf_guard)])

CONFIG_FIELDS = (
    "url",
    "bind_dn",
    "base_dn",
    "user_filter",
    "attr_id",
    "attr_email",
    "attr_name",
    "attr_groups",
    "attr_login",
)


def identity_summary(conn: Conn) -> dict[str, Any]:
    """Résumé sans secret pour /platform/status (accueil, « Premiers pas »)."""
    out = directory.summary(conn)
    out["sso_enabled"] = oidc.enabled(conn)
    row = directory.directory_row(conn)
    out["ldaps"]["verify_certificate"] = verifies((row or {}).get("config"))
    return out


def _job_view(job: dict[str, Any] | None) -> dict[str, Any] | None:
    if job is None:
        return None
    result = job["result"] or {}
    payload = job["payload"] or {}
    return {
        "id": str(job["id"]),
        "state": job["state"],
        "dry_run": bool(payload.get("dry_run")),
        "scheduled": bool(payload.get("scheduled")),
        "created_at": iso(job["created_at"]),
        "run_after": iso(job["run_after"]),
        "finished_at": iso(job["finished_at"]),
        "message": result.get("message"),
        "code": result.get("error"),
        "counts": result.get("counts"),
        "skipped": result.get("skipped"),
        "samples": result.get("samples"),
        "groups": result.get("groups"),
        "individuals": result.get("individuals"),
        "safety": result.get("safety"),
        "tls_verified": result.get("tls_verified"),
        "certificate_sha256": result.get("certificate_sha256"),
    }


def _view(conn: Conn) -> dict[str, Any]:
    row = directory.directory_row(conn)
    cfg = (row or {}).get("config") or {}
    ca = None
    if row is not None and cfg.get("url"):
        host, port = ldaps.endpoint(cfg["url"])
        ca = _endpoint_ca(conn, row["id"], "ldaps", host, port)
    counts = {
        r["provisioned_by"]: r["n"]
        for r in conn.execute(
            "SELECT provisioned_by, count(*) AS n FROM users WHERE kind <> 'service' AND status = 'active' "
            "GROUP BY provisioned_by"
        ).fetchall()
    }
    oidc_view = oidc.admin_view(conn)
    next_run = conn.execute(
        "SELECT run_after FROM jobs WHERE kind = 'directory_sync' AND state = 'queued' "
        "AND payload->>'scheduled' = 'true' ORDER BY run_after LIMIT 1"
    ).fetchone()
    running = directory.pending_job(conn)
    return {
        "source": directory.source(conn),
        "sso": {
            "enabled": oidc_view["enabled"],
            "issuer_url": oidc_view["issuer_url"] or None,
            "groups_claim": oidc_view["groups_claim"],
        },
        "ldaps": {
            **{k: cfg.get(k) for k in CONFIG_FIELDS},
            # Configurations antérieures à l'ADR-0020 : identifiant de connexion du préréglage.
            "attr_login": cfg.get("attr_login")
            or (ldaps.PRESETS.get(str(cfg.get("preset") or ""), {}).get("attr_login") if cfg.get("url") else None),
            "preset": cfg.get("preset"),
            "sync_interval_minutes": directory.interval(cfg),
            "configured": bool(cfg.get("url") and cfg.get("bind_dn") and cfg.get("base_dn")),
            "password": "défini" if directory.PASSWORD in ((row or {}).get("secret_refs") or {}) else None,
            "ca_imported": bool(ca and ca["ca_bundle_pem"]),
            "verify_certificate": verifies(cfg),
            "last_test_at": iso(row["last_test_at"]) if row else None,
            "last_test_result": row["last_test_result"] if row else None,
            "ready": directory.ldaps_ready(conn),
        },
        "presets": ldaps.PRESETS,
        "interval_bounds": [directory.INTERVAL_MIN, directory.INTERVAL_MAX],
        "running": _job_view(running),
        "last_preview": _job_view(directory.last_job(conn, dry_run=True)),
        "last_sync": _job_view(directory.last_job(conn, dry_run=False)),
        "next_sync_at": iso(next_run["run_after"]) if next_run else None,
        "users_by_source": counts,
        "mappings": oidc_view["mappings"],
    }


@router.get("/admin/identity-source")
def get_identity_source(request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        require_admin(u.p)
        return _view(u.conn)


@router.put("/admin/identity-source")
def put_identity_source(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Choisit la source des comptes : `sso` (création à la connexion) ou `ldaps` (synchronisation)."""
    _only(body, {"source"})
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="changer la source des utilisateurs")
        before = directory.source(u.conn)
        after = directory.set_source(u.conn, u.p, body.get("source"), u.request_id)
        if after == "ldaps" and before != "ldaps":
            # Bascule vers l'annuaire : première synchronisation tout de suite, sans autre clic.
            directory.enqueue_sync(u.conn, dry_run=False, requested_by=u.p.user_id, request_id=u.request_id)
        directory.reschedule(u.conn)
        return _view(u.conn)


def _interval(value: Any) -> int:
    if value is None:
        return 0
    if not isinstance(value, int) or isinstance(value, bool):
        raise ApiError(422, "invalid_config", "intervalle en minutes attendu", field="/sync_interval_minutes")
    if value != 0 and not directory.INTERVAL_MIN <= value <= directory.INTERVAL_MAX:
        raise ApiError(
            422,
            "invalid_config",
            f"intervalle entre {directory.INTERVAL_MIN} et {directory.INTERVAL_MAX} minutes, ou 0 (manuel)",
            field="/sync_interval_minutes",
        )
    return value


@router.put("/admin/directory")
def put_directory(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Enregistre l'annuaire LDAPS. Mot de passe facultatif (conservé si absent), jamais renvoyé."""
    _only(body, {*CONFIG_FIELDS, "preset", "password", "ca_pem", "verify_certificate", "sync_interval_minutes"})
    preset = body.get("preset")
    if preset is not None and preset not in ldaps.PRESETS:
        raise ApiError(422, "invalid_config", "préréglage attendu : active_directory ou openldap", field="/preset")
    defaults = ldaps.PRESETS[preset or "active_directory"]
    password = body.get("password")
    if password is not None and (not isinstance(password, str) or not password or len(password) > 4096):
        raise ApiError(422, "invalid_secret", "mot de passe attendu", field="/password")
    ca_pem = body.get("ca_pem")
    if isinstance(ca_pem, str) and not ca_pem.strip():
        ca_pem = None
    verify_value = body.get("verify_certificate")
    if verify_value is not None and not isinstance(verify_value, bool):
        raise ApiError(422, "invalid_config", "verify_certificate attendu : true ou false", field="/verify_certificate")
    minutes = _interval(body.get("sync_interval_minutes"))
    try:
        cfg = ldaps.DirectoryConfig.model_validate({**{k: body.get(k) for k in CONFIG_FIELDS}, "ca_pem": ca_pem})
    except ValidationError as exc:
        err = exc.errors()[0]
        field = "/" + "/".join(str(p) for p in err["loc"])
        raise ApiError(422, "invalid_config", str(err["msg"]).removeprefix("Value error, "), field=field) from None
    for name, label in (
        ("url", "adresse ldaps://hôte[:port]"),
        ("bind_dn", "DN du compte de service"),
        ("base_dn", "base de recherche"),
    ):
        if getattr(cfg, name) is None:
            raise ApiError(422, "invalid_config", f"{label} requis", field=f"/{name}")
    assert cfg.url is not None
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="configurer l'annuaire LDAPS")
        before_row = directory.directory_row(u.conn)
        before = verifies((before_row or {}).get("config"))
        verify = before if verify_value is None else verify_value
        row = _ensure_connector(u.conn, directory.SLUG, directory.KIND)
        host, port = ldaps.endpoint(cfg.url)
        ca_imported = _approve(u.conn, row["id"], "ldaps", host, port, cfg.ca_pem)
        refs = dict(row["secret_refs"] or {})
        if password is not None:
            ref = f"secret://connectors/{row['slug']}/{directory.PASSWORD}"
            secrets.put(u.conn, ref, password.encode(), u.p.user_id)
            refs[directory.PASSWORD] = ref
        config = {
            "url": cfg.url,
            "bind_dn": cfg.bind_dn,
            "base_dn": cfg.base_dn,
            "user_filter": cfg.user_filter or defaults["user_filter"],
            "attr_id": cfg.attr_id or defaults["attr_id"],
            "attr_email": cfg.attr_email or defaults["attr_email"],
            "attr_name": cfg.attr_name or defaults["attr_name"],
            "attr_groups": cfg.attr_groups or defaults["attr_groups"],
            "attr_login": cfg.attr_login or defaults["attr_login"],
            "preset": preset or (before_row or {}).get("config", {}).get("preset") or "active_directory",
            "sync_interval_minutes": minutes,
            "ca_imported": ca_imported,
            "verify_certificate": verify,
        }
        row = u.conn.execute(  # type: ignore[assignment]
            "UPDATE connectors SET config = %s, secret_refs = %s, config_version = config_version + 1, "
            "capabilities = %s WHERE id = %s RETURNING *",
            (Jsonb(config), Jsonb(refs), Jsonb(capabilities_for(directory.KIND, "real")), row["id"]),
        ).fetchone()
        audit.record(
            u.conn,
            actor_type="user",
            actor_id=str(u.p.user_id),
            action="directory.configure",
            outcome="ok",
            targets={
                "connector": row["slug"],
                "url": cfg.url,
                "base_dn": cfg.base_dn,
                "secret_changed": password is not None,
                "verify_certificate": verify,
                "sync_interval_minutes": minutes,
            },
            versions={"config_version": row["config_version"]},
            request_id=u.request_id,
        )
        _audit_verify_change(u, row["slug"], cfg.url, before, verify)
        egress.sync_allowlist(u.conn)
        directory.reschedule(u.conn)
        return _view(u.conn)


@router.post("/admin/directory/preview")
def preview_directory(request: Request) -> dict[str, Any]:
    """Aperçu sans écriture : bind, recherche et comparaison aux comptes, dans un job du worker."""
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        if not directory.ldaps_ready(u.conn):
            raise ApiError(409, "not_configured", ldaps.REASONS["not_configured"])
        job = directory.enqueue_sync(u.conn, dry_run=True, requested_by=u.p.user_id, request_id=u.request_id)
        return {"job": _job_view(job)}


@router.post("/admin/directory/sync")
def sync_directory(request: Request) -> dict[str, Any]:
    """Synchronisation immédiate ; seulement quand l'annuaire est la source des comptes."""
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="synchroniser les utilisateurs depuis l'annuaire")
        if directory.source(u.conn) != "ldaps":
            raise ApiError(409, "not_source", "choisissez d'abord l'annuaire LDAPS comme source des utilisateurs")
        if not directory.ldaps_ready(u.conn):
            raise ApiError(409, "not_configured", ldaps.REASONS["not_configured"])
        job = directory.enqueue_sync(u.conn, dry_run=False, requested_by=u.p.user_id, request_id=u.request_id)
        return {"job": _job_view(job)}
