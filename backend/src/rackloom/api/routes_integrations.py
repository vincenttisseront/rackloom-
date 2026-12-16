"""Écrans guidés d'administration : vCenter (inventaire) et Ollama externe (assistant).

Mêmes règles que les routes génériques des connecteurs : administrateur de plateforme,
réauthentification fraîche pour toute écriture, secret en écriture seule (jamais renvoyé),
URL enregistrée comme endpoint approuvé, audit. Aucun appel externe pendant une transaction
(invariant 15) : les tests lisent la configuration, la ferment, appellent, puis enregistrent.
La collecte d'inventaire est un job du worker, seul à pouvoir révéler le mot de passe.

Vérification du certificat (ADR-0014) : active par défaut ; sa désactivation est un choix explicite
de l'administrateur (`verify_certificate: false`), réauthentifié, audité à part
(`connector.tls_verification_disabled`) et signalé en permanence sur l'écran et sur l'accueil.
"""

from __future__ import annotations

import json
import re
import ssl
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from fastapi import APIRouter, Body, Depends, Request
from pydantic import ValidationError

from .. import audit, egress, model_token, secrets
from ..config import get_settings
from ..connectors import capabilities_for, circuit, vsphere
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..identity import reauth
from ..identity.authz import require_admin
from ..ids import uuid7
from ..inventory import browse, schedule
from .deps import csrf_guard, unit_of_work
from .views import iso

router = APIRouter(tags=["administration"], dependencies=[Depends(csrf_guard)])

VCENTER_SLUG = "vcenter"
OLLAMA_SLUG = "ollama"
PASSWORD = "password"  # noqa: S105 — nom de la référence, pas une valeur
MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
# Caractères visibles seulement : rien qui puisse casser l'en-tête Authorization.
TOKEN_RE = re.compile(rf"^[\x21-\x7e]{{1,{model_token.MAX_LENGTH}}}$")


def _only(body: dict[str, Any], allowed: set[str]) -> None:
    extra = set(body) - allowed
    if extra:
        raise ApiError(422, "unknown_field", f"champ « {sorted(extra)[0]} » refusé", field=f"/{sorted(extra)[0]}")


def _ensure_connector(conn: Conn, slug: str, kind: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM connectors WHERE slug = %s", (slug,)).fetchone()
    if row is not None:
        if row["kind"] != kind or row["mode"] != "real":
            raise ApiError(409, "connector_conflict", f"un connecteur « {slug} » d'un autre type existe déjà")
        return row
    created: dict[str, Any] = conn.execute(  # type: ignore[assignment]
        "INSERT INTO connectors (id, slug, kind, mode, capabilities) VALUES (%s, %s, %s, 'real', %s) RETURNING *",
        (uuid7(), slug, kind, Jsonb(capabilities_for(kind, "real"))),
    ).fetchone()
    return created


def _endpoint_ca(conn: Conn, connector_id: UUID, scheme: str, host: str, port: int) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT ca_bundle_pem FROM approved_endpoints WHERE connector_id = %s AND scheme = %s "
        "AND host = %s AND port = %s",
        (connector_id, scheme, host, port),
    ).fetchone()


def _approve(conn: Conn, connector_id: UUID, scheme: str, host: str, port: int, ca_pem: str | None) -> bool:
    """Enregistre l'endpoint ; une CA fournie remplace la précédente, sinon la CA déjà importée est gardée."""
    if ca_pem is not None:
        conn.execute(
            "INSERT INTO approved_endpoints (id, connector_id, scheme, host, port, ca_bundle_pem) "
            "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (connector_id, scheme, host, port) "
            "DO UPDATE SET ca_bundle_pem = EXCLUDED.ca_bundle_pem",
            (uuid7(), connector_id, scheme, host, port, ca_pem),
        )
    else:
        conn.execute(
            "INSERT INTO approved_endpoints (id, connector_id, scheme, host, port) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (connector_id, scheme, host, port) DO NOTHING",
            (uuid7(), connector_id, scheme, host, port),
        )
    ep = _endpoint_ca(conn, connector_id, scheme, host, port)
    return bool(ep and ep["ca_bundle_pem"])


def _verify_flag(body: dict[str, Any], current: dict[str, Any] | None) -> bool:
    """Absent : la valeur enregistrée est conservée (vraie par défaut). Présent : booléen strict."""
    value = body.get("verify_certificate")
    if value is None:
        return verifies((current or {}).get("config"))
    if not isinstance(value, bool):
        raise ApiError(422, "invalid_config", "verify_certificate attendu : true ou false", field="/verify_certificate")
    return value


def verifies(config: dict[str, Any] | None) -> bool:
    """Seule la valeur `false` explicitement enregistrée désactive la vérification."""
    return (config or {}).get("verify_certificate") is not False


def _audit_verify_change(u: Any, slug: str, url: str, before: bool, after: bool) -> None:
    if before == after:
        return
    audit.record(
        u.conn,
        actor_type="user",
        actor_id=str(u.p.user_id),
        action="connector.tls_verification_enabled" if after else "connector.tls_verification_disabled",
        outcome="ok",
        targets={"connector": slug, "url": url, "verify_certificate": after},
        request_id=u.request_id,
    )


def _job_view(job: dict[str, Any] | None) -> dict[str, Any] | None:
    if job is None:
        return None
    result = job["result"] or {}
    return {
        "id": str(job["id"]),
        "state": job["state"],
        "created_at": iso(job["created_at"]),
        "finished_at": iso(job["finished_at"]),
        "message": result.get("message"),
        "code": result.get("error"),
        "items": result.get("items"),
        "counts": result.get("counts"),
        "scheduled": bool((job["payload"] or {}).get("scheduled")),
    }


# --- vCenter -----------------------------------------------------------------------------------


def _vcenter_row(conn: Conn) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM connectors WHERE slug = %s AND kind = 'vsphere'", (VCENTER_SLUG,)).fetchone()


def vcenter_summary(conn: Conn) -> dict[str, Any]:
    """Résumé sans secret, aussi exposé par /platform/status (tuile d'accueil, premiers pas)."""
    row = _vcenter_row(conn)
    if row is None:
        return {"configured": False, "credentials": False, "last_test": None, "mode": None, "verify_certificate": True}
    cfg = row["config"] or {}
    return {
        "configured": bool(cfg.get("url")),
        "credentials": bool(cfg.get("username")) and PASSWORD in (row["secret_refs"] or {}),
        "last_test": (row["last_test_result"] or {}).get("status"),
        "mode": row["mode"],
        "verify_certificate": verifies(cfg),
    }


def _vcenter_view(conn: Conn) -> dict[str, Any]:
    row = _vcenter_row(conn)
    simulated = [
        r["slug"]
        for r in conn.execute("SELECT slug FROM connectors WHERE kind = 'vsphere' AND mode = 'simulated'").fetchall()
    ]
    view: dict[str, Any] = {
        **vcenter_summary(conn),
        "simulated_connectors": simulated,
        "connector": None,
        "inventory": None,
        "collection": None,
    }
    if row is None:
        return view
    cfg = row["config"] or {}
    ca = None
    if cfg.get("url"):
        host, port = vsphere.endpoint(cfg["url"])
        ca = _endpoint_ca(conn, row["id"], "https", host, port)
    view["connector"] = {
        "id": str(row["id"]),
        "slug": row["slug"],
        "url": cfg.get("url"),
        "username": cfg.get("username"),
        "ca_imported": bool(ca and ca["ca_bundle_pem"]),
        "verify_certificate": verifies(cfg),
        "password": "défini" if PASSWORD in (row["secret_refs"] or {}) else None,
        "capabilities": row["capabilities"],
        "circuit": {**circuit.summary(row), "opened_at": iso(row.get("circuit_opened_at"))},
        "last_test_at": iso(row["last_test_at"]),
        "last_test_result": row["last_test_result"],
    }
    snap = conn.execute(
        "SELECT * FROM inventory_snapshots WHERE connector_id = %s ORDER BY observed_at DESC LIMIT 1", (row["id"],)
    ).fetchone()
    ok = conn.execute(
        "SELECT * FROM inventory_snapshots WHERE connector_id = %s AND status = 'ok' ORDER BY observed_at DESC LIMIT 1",
        (row["id"],),
    ).fetchone()
    if snap is not None:
        counts = {}
        if ok is not None:
            counts = {
                r["kind"]: r["n"]
                for r in conn.execute(
                    "SELECT kind, count(*) AS n FROM inventory_items WHERE snapshot_id = %s GROUP BY kind",
                    (ok["id"],),
                ).fetchall()
            }
        age = (datetime.now(UTC) - ok["observed_at"]).total_seconds() if ok else None
        view["inventory"] = {
            "observed_at": iso(ok["observed_at"]) if ok else None,
            "item_count": ok["item_count"] if ok else 0,
            "counts": counts,
            "stale": age is None or age > get_settings().inventory_max_age_hours * 3600,
            "last_error": (
                {"at": iso(snap["observed_at"]), "message": snap["error"]} if snap["status"] == "error" else None
            ),
        }
    job = conn.execute(
        "SELECT * FROM jobs WHERE kind = 'inventory_refresh' AND payload->>'connector_id' = %s "
        "AND NOT (state = 'queued' AND coalesce(payload->>'scheduled', 'false') = 'true') "
        "ORDER BY coalesce(finished_at, 'infinity') DESC, created_at DESC LIMIT 1",
        (str(row["id"]),),
    ).fetchone()
    view["collection"] = _job_view(job)
    planned = schedule.planned(conn)
    view["schedule"] = {
        "interval_minutes": schedule.interval(cfg),
        "choices": list(schedule.CHOICES),
        "next_run_at": iso(planned["run_after"]) if planned else None,
    }
    return view


@router.get("/admin/vcenter")
def get_vcenter(request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        require_admin(u.p)
        return _vcenter_view(u.conn)


@router.get("/admin/inventory")
def get_inventory(request: Request) -> dict[str, Any]:
    """Dernière collecte réussie, en lecture seule : clusters, hôtes, stockage, réseaux, machines."""
    with unit_of_work(request) as u:
        require_admin(u.p)
        return browse.view(u.conn, get_settings().inventory_max_age_hours)


@router.put("/admin/vcenter")
def put_vcenter(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Enregistre l'URL, le compte, la CA (facultative), le mot de passe (facultatif, écriture seule) et
    la vérification du certificat (facultative, conservée si absente)."""
    _only(body, {"url", "username", "ca_pem", "password", "verify_certificate", "collect_interval_minutes"})
    password = body.get("password")
    if password is not None and (not isinstance(password, str) or not password or len(password) > 4096):
        raise ApiError(422, "invalid_secret", "mot de passe attendu", field="/password")
    ca_pem = body.get("ca_pem")
    if isinstance(ca_pem, str) and not ca_pem.strip():
        ca_pem = None
    try:
        cfg = vsphere.VsphereConfig.model_validate(
            {"url": body.get("url"), "username": body.get("username"), "ca_pem": ca_pem}
        )
    except ValidationError as exc:
        err = exc.errors()[0]
        field = "/" + "/".join(str(p) for p in err["loc"])
        raise ApiError(422, "invalid_config", str(err["msg"]).removeprefix("Value error, "), field=field) from None
    if cfg.url is None:
        raise ApiError(422, "invalid_config", "URL du vCenter requise (https://hôte[:port])", field="/url")
    if cfg.username is None:
        raise ApiError(422, "invalid_config", "compte de lecture requis", field="/username")
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="configurer le vCenter")
        before_row = _vcenter_row(u.conn)
        before = verifies((before_row or {}).get("config"))
        verify = _verify_flag(body, before_row)
        minutes = _collect_interval(body, before_row)
        row = _ensure_connector(u.conn, VCENTER_SLUG, "vsphere")
        host, port = vsphere.endpoint(cfg.url)
        ca_imported = _approve(u.conn, row["id"], "https", host, port, cfg.ca_pem)
        refs = dict(row["secret_refs"] or {})
        if password is not None:
            ref = f"secret://connectors/{row['slug']}/{PASSWORD}"
            secrets.put(u.conn, ref, password.encode(), u.p.user_id)
            refs[PASSWORD] = ref
        config = {
            "url": cfg.url,
            "username": cfg.username,
            "ca_imported": ca_imported,
            "verify_certificate": verify,
            "collect_interval_minutes": minutes,
        }
        row = u.conn.execute(  # type: ignore[assignment]
            "UPDATE connectors SET config = %s, secret_refs = %s, config_version = config_version + 1, "
            "capabilities = %s WHERE id = %s RETURNING *",
            (Jsonb(config), Jsonb(refs), Jsonb(capabilities_for("vsphere", "real")), row["id"]),
        ).fetchone()
        audit.record(
            u.conn,
            actor_type="user",
            actor_id=str(u.p.user_id),
            action="connector.update",
            outcome="ok",
            targets={
                "connector": row["slug"],
                "url": cfg.url,
                "secret_changed": password is not None,
                "verify_certificate": verify,
                "collect_interval_minutes": minutes,
            },
            versions={"config_version": row["config_version"]},
            request_id=u.request_id,
        )
        _audit_verify_change(u, row["slug"], cfg.url, before, verify)
        egress.sync_allowlist(u.conn)
        schedule.ensure(u.conn)
        return _vcenter_view(u.conn)


def _collect_interval(body: dict[str, Any], before_row: dict[str, Any] | None) -> int:
    """ADR-0019 : minutes entre deux collectes automatiques (0 = manuelle) ; absent, la valeur en place."""
    if "collect_interval_minutes" not in body:
        return schedule.interval((before_row or {}).get("config") or {})
    value = body["collect_interval_minutes"]
    if isinstance(value, bool) or not isinstance(value, int) or value not in schedule.CHOICES:
        choices = ", ".join(str(c) for c in schedule.CHOICES)
        raise ApiError(
            422,
            "invalid_config",
            f"intervalle de collecte attendu parmi {choices} minutes (0 = manuelle)",
            field="/collect_interval_minutes",
        )
    return int(value)


def _record_test(request: Request, slug: str, result: dict[str, Any]) -> None:
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        row = u.conn.execute("SELECT * FROM connectors WHERE slug = %s", (slug,)).fetchone()
        if row is None:
            return
        u.conn.execute(
            "UPDATE connectors SET last_test_at = now(), last_test_result = %s WHERE id = %s",
            (Jsonb(result), row["id"]),
        )
        if result["status"] == "failed":
            circuit.record_failure(
                u.conn,
                row["id"],
                str(result.get("message") or "test échoué"),
                actor_type="user",
                actor_id=str(u.p.user_id),
            )
        elif result["status"] == "ok":
            circuit.note_success(
                u.conn, row["id"], actor_type="user", actor_id=str(u.p.user_id), request_id=u.request_id
            )
        audit.record(
            u.conn,
            actor_type="user",
            actor_id=str(u.p.user_id),
            action="connector.test",
            outcome=str(result["status"]),
            targets={"connector": slug, "tls_verified": result.get("tls_verified")},
            request_id=u.request_id,
        )


@router.post("/admin/vcenter/test")
def test_vcenter(request: Request) -> dict[str, Any]:
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        row = _vcenter_row(u.conn)
        url = ((row or {}).get("config") or {}).get("url")
        ca: dict[str, Any] | None = None
        if row is not None and url:
            host, port = vsphere.endpoint(url)
            ca = _endpoint_ca(u.conn, row["id"], "https", host, port)
    # Transaction refermée : la négociation TLS n'a lieu qu'ensuite (invariant 15).
    if row is None or not url:
        result = vsphere.failure("not_configured")
    elif ca is None:
        result = vsphere.failure("endpoint_not_approved")
    else:
        result = vsphere.test_connection(host, port, ca["ca_bundle_pem"], verify=verifies(row["config"]))
    result["at"] = datetime.now(UTC).isoformat()
    if row is not None:
        _record_test(request, VCENTER_SLUG, result)
    return result


def enqueue_inventory_refresh(conn: Conn, principal: Any, row: dict[str, Any], request_id: str | None) -> dict:
    """Met en file une collecte (classe read) ; une collecte déjà en file ou en cours est renvoyée telle quelle."""
    from ..executions import queue

    running = conn.execute(
        "SELECT * FROM jobs WHERE kind = 'inventory_refresh' AND payload->>'connector_id' = %s "
        "AND (state IN ('leased', 'running') OR (state = 'queued' "
        "AND coalesce(payload->>'scheduled', 'false') = 'false')) ORDER BY created_at DESC LIMIT 1",
        (str(row["id"]),),
    ).fetchone()
    if running is not None:
        return running
    job = queue.enqueue(
        conn,
        kind="inventory_refresh",
        payload={"connector_id": str(row["id"]), "requested_by": str(principal.user_id)},
        idempotency_key=f"inventory_refresh:{row['id']}:{uuid7()}",
    )
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="inventory.refresh_queued",
        outcome="ok",
        targets={"connector": row["slug"], "job_id": str(job["id"])},
        request_id=request_id,
    )
    return job


@router.post("/admin/vcenter/collect")
def collect_vcenter(request: Request) -> dict[str, Any]:
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        row = _vcenter_row(u.conn)
        summary = vcenter_summary(u.conn)
        if row is None or not summary["configured"]:
            raise ApiError(409, "not_configured", vsphere.REASONS["not_configured"])
        if not summary["credentials"]:
            raise ApiError(409, "credentials_missing", vsphere.REASONS["credentials_missing"])
        if circuit.summary(row)["state"] == "open":
            raise ApiError(409, "circuit_open", "disjoncteur ouvert : testez la connexion pour le refermer")
        job = enqueue_inventory_refresh(u.conn, u.p, row, u.request_id)
        return {"collection": _job_view(job)}


# --- Ollama externe ----------------------------------------------------------------------------


def _ollama_url(value: Any) -> tuple[str, str, str, int]:
    if not isinstance(value, str) or not value.strip():
        raise ApiError(
            422, "invalid_config", "URL d'Ollama requise, par exemple http://ia.exemple.lan:11434", field="/url"
        )
    parts = urlsplit(value.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ApiError(422, "invalid_config", "URL attendue sous la forme http(s)://hôte[:port]", field="/url")
    if parts.username or parts.password or parts.query or parts.fragment or parts.path not in ("", "/"):
        raise ApiError(
            422, "invalid_config", "URL attendue sous la forme http(s)://hôte[:port], sans chemin", field="/url"
        )
    try:
        port = parts.port or (443 if parts.scheme == "https" else 11434)
    except ValueError:
        raise ApiError(422, "invalid_config", "port invalide", field="/url") from None
    host = parts.hostname.lower()
    if host == "ollama.com" or host.endswith(".ollama.com"):
        raise ApiError(
            422, "cloud_refused", "service cloud refusé : l'assistant n'utilise qu'un modèle sur site", field="/url"
        )
    return f"{parts.scheme}://{host}:{port}", parts.scheme, host, port


def _ollama_row(conn: Conn) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM connectors WHERE slug = %s AND kind = 'model'", (OLLAMA_SLUG,)).fetchone()


def ollama_summary(conn: Conn) -> dict[str, Any]:
    row = _ollama_row(conn)
    cfg = (row or {}).get("config") or {}
    settings = get_settings()
    return {
        "ollama_configured": bool(cfg.get("url") or settings.ollama_url),
        "model": cfg.get("model") or (settings.ollama_model if settings.ollama_url else None),
        # Ne concerne que https : en http il n'y a pas de certificat (signalé par `unencrypted`).
        "ollama_verify_certificate": not (str(cfg.get("url") or "").startswith("https://") and not verifies(cfg)),
    }


def _ollama_view(conn: Conn) -> dict[str, Any]:
    from .. import chat

    row = _ollama_row(conn)
    cfg = (row or {}).get("config") or {}
    assistant = chat.assistant_settings(conn)
    settings = get_settings()
    scheme = urlsplit(cfg["url"]).scheme if cfg.get("url") else None
    token_meta = model_token.configured(conn, row["id"]) if row else None
    return {
        **ollama_summary(conn),
        "url": cfg.get("url"),
        "ca_imported": bool(cfg.get("ca_imported")),
        "verify_certificate": verifies(cfg),
        "unencrypted": scheme == "http",
        "from_environment": bool(settings.ollama_url) and not cfg.get("url"),
        # ADR-0015 : on dit seulement si un jeton est enregistré, et depuis quand ; jamais sa valeur.
        "api_token": "défini" if token_meta else None,
        "api_token_set_at": iso(token_meta["set_at"]) if token_meta else None,
        "last_test_at": iso(row["last_test_at"]) if row else None,
        "last_test_result": row["last_test_result"] if row else None,
        "assistant": {"adapter": assistant["adapter"], "available": assistant["available"]},
        "profile": settings.profile,
    }


@router.get("/admin/ollama")
def get_ollama(request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        require_admin(u.p)
        return _ollama_view(u.conn)


@router.put("/admin/ollama")
def put_ollama(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"url", "model", "ca_pem", "verify_certificate", "api_token", "clear_api_token"})
    url, scheme, host, port = _ollama_url(body.get("url"))
    api_token, clear_token = _token_change(body, scheme)
    # Le modèle peut être choisi après coup, dans la liste lue sur le serveur (POST /admin/ollama/models).
    model = body.get("model")
    if isinstance(model, str) and not model.strip():
        model = None
    if model is not None and (not isinstance(model, str) or not MODEL_RE.match(model.strip()) or "://" in model):
        raise ApiError(422, "invalid_model", "nom de modèle attendu, par exemple llama3.1:8b", field="/model")
    model = model.strip() if model else None
    ca_pem = body.get("ca_pem")
    if isinstance(ca_pem, str) and not ca_pem.strip():
        ca_pem = None
    if ca_pem is not None:
        if scheme != "https":
            raise ApiError(422, "invalid_config", "une CA ne s'importe que pour une URL https", field="/ca_pem")
        try:
            ca_pem = vsphere.VsphereConfig.model_validate({"ca_pem": ca_pem}).ca_pem
        except ValidationError as exc:
            msg = str(exc.errors()[0]["msg"]).removeprefix("Value error, ")
            raise ApiError(422, "invalid_config", msg, field="/ca_pem") from None
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="configurer l'assistant")
        before_row = _ollama_row(u.conn)
        before_cfg = (before_row or {}).get("config") or {}
        before = verifies(before_cfg)
        verify = _verify_flag(body, before_row)
        if scheme != "https":
            if body.get("verify_certificate") is False:
                raise ApiError(
                    422,
                    "invalid_config",
                    "la vérification du certificat ne concerne qu'une URL https",
                    field="/verify_certificate",
                )
            verify = True
        row = _ensure_connector(u.conn, OLLAMA_SLUG, "model")
        ca_imported = _approve(u.conn, row["id"], scheme, host, port, ca_pem)
        config = {"url": url, "model": model, "ca_imported": ca_imported, "verify_certificate": verify}
        row = u.conn.execute(  # type: ignore[assignment]
            "UPDATE connectors SET config = %s, config_version = config_version + 1 WHERE id = %s RETURNING *",
            (Jsonb(config), row["id"]),
        ).fetchone()
        token_changed = api_token is not None
        if api_token is not None:
            model_token.store(u.conn, row["id"], api_token, u.p.user_id)
        # Un jeton ne suit pas un changement d'adresse : il irait à un autre serveur. Il faut le ressaisir.
        moved = bool(before_cfg.get("url")) and before_cfg.get("url") != url
        token_cleared = not token_changed and (clear_token or moved) and model_token.clear(u.conn, row["id"])
        audit.record(
            u.conn,
            actor_type="user",
            actor_id=str(u.p.user_id),
            action="connector.update",
            outcome="ok",
            targets={
                "connector": row["slug"],
                "url": url,
                "model": model,
                "verify_certificate": verify,
                "token_changed": token_changed,
                "token_cleared": token_cleared,
            },
            versions={"config_version": row["config_version"]},
            request_id=u.request_id,
        )
        _audit_verify_change(u, row["slug"], url, before, verify)
        egress.sync_allowlist(u.conn)
        return _ollama_view(u.conn)


def _token_change(body: dict[str, Any], scheme: str) -> tuple[str | None, bool]:
    """Jeton facultatif, en écriture seule : absent ou vide, l'enregistré est conservé."""
    token = body.get("api_token")
    if isinstance(token, str):
        token = token.strip() or None
    if token is not None and (not isinstance(token, str) or not TOKEN_RE.match(token)):
        raise ApiError(
            422,
            "invalid_secret",
            "jeton attendu : caractères visibles, sans espace ni retour à la ligne",
            field="/api_token",
        )
    if isinstance(token, str) and token.lower().startswith("bearer"):
        raise ApiError(422, "invalid_secret", "collez le jeton seul, sans le préfixe « Bearer »", field="/api_token")
    clear = body.get("clear_api_token", False)
    if not isinstance(clear, bool):
        raise ApiError(422, "invalid_config", "clear_api_token attendu : true ou false", field="/clear_api_token")
    if token is not None and clear:
        raise ApiError(422, "invalid_config", "remplacer et effacer le jeton à la fois", field="/clear_api_token")
    if token is not None and scheme != "https":
        raise ApiError(
            422,
            "token_requires_https",
            "un jeton ne s'envoie qu'à une URL https (il circulerait en clair)",
            field="/api_token",
        )
    return token, clear


def _read_token(conn: Conn, row: dict[str, Any] | None) -> tuple[str | None, dict[str, Any] | None]:
    """(jeton, échec) : un jeton enregistré mais illisible bloque l'appel au lieu de partir sans lui."""
    if row is None:
        return None, None
    try:
        return model_token.reveal(conn, row["id"]), None
    except Exception:  # noqa: BLE001 — clé absente ou chiffré corrompu ; ne rien divulguer
        return None, ollama_failure("token_unreadable", "jeton illisible : enregistrez-le de nouveau")


def ollama_failure(code: str, message: str) -> dict[str, Any]:
    return {"status": "failed", "simulated": False, "code": code, "message": message}


def probe_ollama(
    url: str,
    model: str,
    ca_pem: str | None,
    timeout: float = 10.0,
    *,
    verify_certificate: bool = True,
    token: str | None = None,
) -> dict[str, Any]:
    """GET /api/tags : le serveur répond-il, et le modèle choisi est-il installé ?"""
    https = url.startswith("https://")
    verify: ssl.SSLContext | bool = vsphere.ssl_context(ca_pem, verify=verify_certificate) if https else True
    tls_verified = None if not https else verify_certificate
    unverified_note = (
        " ; certificat NON vérifié : l'identité du serveur n'est pas garantie"
        if https and not verify_certificate
        else ""
    )
    try:
        resp = httpx.get(f"{url}/api/tags", timeout=timeout, verify=verify, headers=model_token.auth_headers(token))
    except httpx.ProxyError:
        return ollama_failure("proxy_refused", vsphere.REASONS["proxy_refused"])
    except httpx.TimeoutException:
        return ollama_failure("timeout", "délai dépassé : Ollama ne répond pas")
    except httpx.ConnectError as exc:
        if "CERTIFICATE_VERIFY_FAILED" in str(exc):
            return ollama_failure("tls_untrusted", "certificat refusé : importez la CA du serveur Ollama")
        return ollama_failure("unreachable", "Ollama injoignable : vérifiez l'adresse, le port et le pare-feu")
    except httpx.HTTPError:
        return ollama_failure("unreachable", "Ollama injoignable")
    if resp.status_code in (502, 504) and "x-ollama" not in {k.lower() for k in resp.headers}:
        return ollama_failure("unreachable", "Ollama injoignable : vérifiez l'adresse, le port et le pare-feu")
    if resp.status_code == 401:
        return ollama_failure(
            "unauthorized",
            "jeton refusé (HTTP 401) : vérifiez le jeton d'accès (envoyé en Authorization: Bearer)"
            if token
            else (
                "authentification exigée (HTTP 401) et aucun jeton enregistré : saisissez le jeton d'accès "
                "du proxy puis cliquez sur Enregistrer"
            ),
        )
    if resp.status_code == 403:
        return ollama_failure("forbidden", "accès refusé (HTTP 403) par le relais de sortie ou par le serveur")
    if resp.status_code != 200:
        return ollama_failure("http_error", f"réponse inattendue d'Ollama (HTTP {resp.status_code})")
    try:
        payload = json.loads(resp.text)
        names = sorted({str(m.get("name") or m.get("model")) for m in payload.get("models", [])})[:100]
    except (ValueError, AttributeError, TypeError):
        return ollama_failure("invalid_response", "réponse inattendue : ce serveur ne semble pas être Ollama")
    if not model:
        return {
            "status": "ok" if names else "failed",
            "simulated": False,
            **({} if names else {"code": "no_models"}),
            "message": (
                f"{len(names)} modèle(s) installé(s) sur le serveur"
                if names
                else "Ollama répond, mais aucun modèle n'est installé (ollama pull <modèle>)"
            )
            + unverified_note,
            "models": names,
            "model_present": None,
            "tls_verified": tls_verified,
        }
    present = model in names or f"{model}:latest" in names
    if not present:
        return {
            "status": "failed",
            "simulated": False,
            "code": "model_missing",
            "message": f"Ollama répond, mais le modèle « {model} » n'est pas installé (ollama pull {model})"
            + unverified_note,
            "models": names,
            "model_present": False,
            "tls_verified": tls_verified,
        }
    return {
        "status": "ok",
        "simulated": False,
        "message": f"Ollama répond et le modèle « {model} » est installé" + unverified_note,
        "models": names,
        "model_present": True,
        "tls_verified": tls_verified,
    }


@router.post("/admin/ollama/test")
def test_ollama(request: Request) -> dict[str, Any]:
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        row = _ollama_row(u.conn)
        cfg = (row or {}).get("config") or {}
        ca = None
        if row is not None and cfg.get("url"):
            parts = urlsplit(cfg["url"])
            ca = _endpoint_ca(u.conn, row["id"], parts.scheme, parts.hostname or "", parts.port or 0)
        token, token_failure = _read_token(u.conn, row)
    if row is None or not cfg.get("url"):
        result = ollama_failure("not_configured", "URL d'Ollama non configurée")
    elif ca is None:
        result = ollama_failure("endpoint_not_approved", "endpoint non approuvé : enregistrez de nouveau l'URL")
    elif token_failure is not None:
        result = token_failure
    else:
        result = probe_ollama(
            cfg["url"], cfg.get("model") or "", ca["ca_bundle_pem"], verify_certificate=verifies(cfg), token=token
        )
    result["at"] = datetime.now(UTC).isoformat()
    if row is not None:
        _record_test(request, OLLAMA_SLUG, result)
    return result


def _ollama_target_for_probe(
    request: Request,
) -> tuple[dict[str, Any] | None, dict[str, Any], dict[str, Any] | None, tuple[str | None, dict[str, Any] | None]]:
    with unit_of_work(request) as u:
        require_admin(u.p)
        row = _ollama_row(u.conn)
        cfg = (row or {}).get("config") or {}
        ca = None
        if row is not None and cfg.get("url"):
            parts = urlsplit(cfg["url"])
            ca = _endpoint_ca(u.conn, row["id"], parts.scheme, parts.hostname or "", parts.port or 0)
        token = _read_token(u.conn, row)
    return row, cfg, ca, token


@router.post("/admin/ollama/models")
def list_ollama_models(request: Request) -> dict[str, Any]:
    """Modèles installés sur le serveur Ollama enregistré (GET /api/tags par le relais de sortie).

    Lecture seule : n'enregistre rien et ne change pas le dernier test. Transaction refermée avant l'appel.
    """
    row, cfg, ca, (token, token_failure) = _ollama_target_for_probe(request)
    if row is None or not cfg.get("url"):
        return ollama_failure("not_configured", "enregistrez d'abord l'adresse du serveur Ollama")
    if ca is None:
        return ollama_failure("endpoint_not_approved", "endpoint non approuvé : enregistrez de nouveau l'URL")
    if token_failure is not None:
        return token_failure
    result = probe_ollama(cfg["url"], "", ca["ca_bundle_pem"], verify_certificate=verifies(cfg), token=token)
    result["at"] = datetime.now(UTC).isoformat()
    return result
