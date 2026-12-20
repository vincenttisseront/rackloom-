"""Notifications vers Teams, Slack et l'e-mail (ADR-0023, vague 6a, évolution 19).

Un canal est un connecteur (`connectors`, mode réel ou simulé) : le profil `production` refuse un canal
simulé, l'adresse du webhook ou le mot de passe SMTP est scellé (`secret://channels/<canal>/…`) et n'est
jamais relu par l'API, l'hôte de destination est ajouté aux endpoints approuvés du relais de sortie.
Un message ne porte qu'un titre court, le nom du projet et un lien vers la page authentifiée de Rackloom :
répondre à un message n'approuve rien (invariant 12) et aucune donnée technique ni aucun secret n'y figure.

Les règles de diffusion d'un projet (canal Teams ou Slack, catégories) sont posées par un opérateur ou
l'administrateur du projet ; l'e-mail personnel est un choix de chaque personne, relu à chaque envoi avec
ses droits. La faucheuse du worker lit le journal d'événements, prépare les envois et les expédie hors
transaction (invariant 15).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from .. import audit, egress, secrets
from ..config import get_settings
from ..db import Conn, Jsonb
from ..errors import ApiError, forbidden, not_found
from ..identity import reauth
from ..identity.authz import Principal, require_admin, require_project
from ..ids import uuid7

KINDS = {"teams": "Microsoft Teams", "slack": "Slack", "email": "E-mail (SMTP)"}
CATEGORIES = {
    "approvals": "Demandes à approuver",
    "failures": "Échecs et résultats incertains",
    # T03 : l'abonnement couvre les deux fins ; chaque message dit laquelle (réussie ou terminée en simulation).
    "successes": "Demandes terminées : réussies ou en simulation",
    "calendar": "Gels et calendrier",
    "fleet": "Écarts de configuration et baux",
    "reports": "Rapport hebdomadaire",
    "secrets": "Secrets à renouveler",
}
PERSONAL = ("approvals", "failures", "successes", "calendar", "fleet", "secrets")
SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,40}$")
HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[a-z0-9.-]{1,190}\.[a-z]{2,}$", re.IGNORECASE)
SECURITY = ("starttls", "tls")


def _bad(field: str, message: str, code: str = "invalid_value") -> ApiError:
    return ApiError(422, code, message, field=field)


def _only(body: Any, allowed: set[str]) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise _bad("/", "objet attendu")
    extra = set(body) - allowed
    if extra:
        raise ApiError(422, "field_not_allowed", f"champ non admis : {sorted(extra)[0]}", field=f"/{sorted(extra)[0]}")
    return body


# --- Canaux (administration) --------------------------------------------------------------------------


def view(row: dict[str, Any], *, deliveries: dict[str, int] | None = None) -> dict[str, Any]:
    cfg = row.get("config") or {}
    return {
        "id": str(row["id"]),
        "slug": row["slug"],
        "kind": row["kind"],
        "kind_label": KINDS[row["kind"]],
        "title": row["title"],
        "enabled": row["enabled"],
        "mode": row["mode"],
        "simulated": row["mode"] == "simulated",
        "secret": "défini" if (row.get("secret_refs") or {}).get(_secret_name(row["kind"])) else "à saisir",
        "destination": cfg.get("host"),
        "email": {k: cfg.get(k) for k in ("smtp_host", "smtp_port", "security", "from_address", "username")}
        if row["kind"] == "email" else None,
        "ready": _ready(row),
        "last_test_at": row["last_test_at"].isoformat() if row.get("last_test_at") else None,
        "last_test_result": row.get("last_test_result"),
        "deliveries": deliveries or {},
    }


def _secret_name(kind: str) -> str:
    return "password" if kind == "email" else "webhook_url"


def _ready(row: dict[str, Any]) -> bool:
    if not row["enabled"]:
        return False
    if row["mode"] == "simulated":
        return True
    cfg = row.get("config") or {}
    if row["kind"] == "email":
        return bool(cfg.get("smtp_host") and cfg.get("from_address"))
    return bool((row.get("secret_refs") or {}).get("webhook_url"))


def _rows(conn: Conn, where: str = "", params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT n.*, c.mode, c.config, c.secret_refs, c.last_test_at, c.last_test_result FROM notification_channels n "
        f"JOIN connectors c ON c.id = n.connector_id {where} ORDER BY n.kind, n.title",
        params,
    ).fetchall()


def get(conn: Conn, channel_id: UUID) -> dict[str, Any]:
    rows = _rows(conn, "WHERE n.id = %s", (channel_id,))
    if not rows:
        raise not_found("canal")
    return rows[0]


def list_admin(conn: Conn, principal: Principal) -> dict[str, Any]:
    require_admin(principal)
    counts: dict[str, dict[str, int]] = {}
    for r in conn.execute(
        "SELECT channel_id, status, count(*) AS n FROM channel_deliveries WHERE created_at > now() - interval '7 days' "
        "GROUP BY 1, 2"
    ).fetchall():
        counts.setdefault(str(r["channel_id"]), {})[r["status"]] = int(r["n"])
    return {
        "channels": [view(r, deliveries=counts.get(str(r["id"]))) for r in _rows(conn)],
        "kinds": [{"key": k, "label": v} for k, v in KINDS.items()],
        "profile": get_settings().profile,
        "note": "Un message ne porte qu'un titre, le projet et un lien vers Rackloom ; y répondre n'approuve rien.",
    }


def create(conn: Conn, principal: Principal, body: Any, request_id: str | None = None) -> dict[str, Any]:
    require_admin(principal)
    body = _only(body, {"kind", "title", "slug", "mode"})
    kind = body.get("kind")
    if kind not in KINDS:
        raise _bad("/kind", "type attendu : teams, slack ou email")
    title = body.get("title")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
        raise _bad("/title", "nom de 1 à 120 caractères")
    mode = body.get("mode", "simulated" if get_settings().profile == "demo" else "real")
    if mode not in ("real", "simulated"):
        raise _bad("/mode", "mode attendu : real ou simulated")
    if mode == "simulated" and get_settings().profile == "production":
        raise _bad("/mode", "le profil production refuse un canal simulé", "simulated_in_production")
    slug = body.get("slug") or _slugify(f"{kind}-{title}")
    if not SLUG_RE.match(slug):
        raise _bad("/slug", "identifiant en minuscules (lettres, chiffres, -), 2 à 41 caractères")
    if conn.execute("SELECT 1 FROM notification_channels WHERE slug = %s", (slug,)).fetchone():
        raise ApiError(409, "conflict", "un canal porte déjà cet identifiant", field="/slug")
    connector = conn.execute(
        "INSERT INTO connectors (id, slug, kind, mode, capabilities, config) VALUES (%s, %s, %s, %s, %s, %s) "
        "RETURNING *",
        (uuid7(), f"channel-{slug}", f"channel_{kind}", mode, Jsonb({"notify": {"available": True, "mode": mode}}),
         Jsonb({})),
    ).fetchone()
    assert connector is not None
    row = conn.execute(
        "INSERT INTO notification_channels (id, connector_id, slug, kind, title, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (uuid7(), connector["id"], slug, kind, title.strip(), principal.user_id),
    ).fetchone()
    assert row is not None
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="channel.create", outcome="ok",
                 targets={"channel": slug, "kind": kind}, policy_decision={"mode": mode}, request_id=request_id)
    return view(get(conn, row["id"]))


def _slugify(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9-]+", "-", plain)).strip("-")[:41].strip("-")


def update(conn: Conn, principal: Principal, channel_id: UUID, body: Any,
           request_id: str | None = None) -> dict[str, Any]:
    require_admin(principal)
    row = get(conn, channel_id)
    body = _only(body, {"title", "enabled", "smtp_host", "smtp_port", "security", "from_address", "username"})
    title = body.get("title", row["title"])
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
        raise _bad("/title", "nom de 1 à 120 caractères")
    enabled = body.get("enabled", row["enabled"])
    if not isinstance(enabled, bool):
        raise _bad("/enabled", "vrai ou faux")
    cfg = dict(row["config"] or {})
    smtp_keys = {"smtp_host", "smtp_port", "security", "from_address", "username"}
    if smtp_keys & set(body):
        if row["kind"] != "email":
            raise ApiError(422, "field_not_allowed", "réglages SMTP réservés à un canal e-mail", field="/smtp_host")
        host = str(body.get("smtp_host", cfg.get("smtp_host") or "")).strip().lower()
        if not HOST_RE.match(host) or len(host) > 253:
            raise _bad("/smtp_host", "nom d'hôte du relais SMTP attendu (sans schéma ni port)")
        port = body.get("smtp_port", cfg.get("smtp_port") or 587)
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            raise _bad("/smtp_port", "port de 1 à 65535")
        security = body.get("security", cfg.get("security") or "starttls")
        if security not in SECURITY:
            raise _bad("/security", "chiffrement attendu : starttls ou tls (jamais en clair)")
        sender = str(body.get("from_address", cfg.get("from_address") or "")).strip()
        if not EMAIL_RE.match(sender):
            raise _bad("/from_address", "adresse d'expédition attendue")
        username = body.get("username", cfg.get("username"))
        if username is not None and (not isinstance(username, str) or len(username) > 200):
            raise _bad("/username", "identifiant de 200 caractères au plus")
        cfg.update({"smtp_host": host, "smtp_port": port, "security": security, "from_address": sender,
                    "username": username or None, "host": host})
        _approve_endpoint(conn, row["connector_id"], "smtp", host, port)
    conn.execute("UPDATE notification_channels SET title = %s, enabled = %s, updated_at = now() WHERE id = %s",
                 (title.strip(), enabled, row["id"]))
    conn.execute("UPDATE connectors SET config = %s, config_version = config_version + 1 WHERE id = %s",
                 (Jsonb(cfg), row["connector_id"]))
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="channel.update", outcome="ok",
                 targets={"channel": row["slug"]}, policy_decision={"enabled": enabled}, request_id=request_id)
    egress.sync_allowlist(conn)
    return view(get(conn, row["id"]))


def _approve_endpoint(conn: Conn, connector_id: UUID, scheme: str, host: str, port: int) -> None:
    # Un canal n'a qu'une destination : la ligne existante est réécrite (le rôle API ne supprime rien).
    row = conn.execute("SELECT id FROM approved_endpoints WHERE connector_id = %s ORDER BY created_at LIMIT 1",
                       (connector_id,)).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO approved_endpoints (id, connector_id, scheme, host, port) VALUES (%s, %s, %s, %s, %s)",
            (uuid7(), connector_id, scheme, host, port),
        )
    else:
        conn.execute("UPDATE approved_endpoints SET scheme = %s, host = %s, port = %s WHERE id = %s",
                     (scheme, host, port, row["id"]))


def parse_webhook(value: str) -> tuple[str, int]:
    """Hôte et port d'une adresse de webhook https sans identifiant ; jamais le chemin (secret)."""
    parts = urlsplit(value.strip())
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host or parts.username or parts.password or not HOST_RE.match(host):
        raise _bad("/value", "adresse https du webhook attendue (sans identifiant)", "invalid_secret")
    return host, parts.port or 443


def set_destination(conn: Conn, connector_id: UUID, host: str, port: int) -> None:
    """Destination approuvée d'un canal webhook (relais de sortie)."""
    row = conn.execute("SELECT config FROM connectors WHERE id = %s", (connector_id,)).fetchone()
    cfg = dict((row or {}).get("config") or {})
    cfg["host"] = host
    _approve_endpoint(conn, connector_id, "https", host, port)
    conn.execute("UPDATE connectors SET config = %s WHERE id = %s", (Jsonb(cfg), connector_id))
    egress.sync_allowlist(conn)


def put_secret(conn: Conn, principal: Principal, channel_id: UUID, body: Any,
               request_id: str | None = None) -> dict[str, Any]:
    """Adresse du webhook (Teams, Slack) ou mot de passe SMTP : scellé, jamais relu ni réaffiché."""
    require_admin(principal)
    reauth.require_fresh(principal, action="saisir le secret d'un canal de notification")
    row = get(conn, channel_id)
    value = _only(body, {"value"}).get("value")
    if not isinstance(value, str) or not value or len(value) > 2048:
        raise _bad("/value", "valeur attendue (2048 caractères au plus)", "invalid_secret")
    name = _secret_name(row["kind"])
    if conn.execute("SELECT 1 FROM connector_credential_rotations WHERE connector_id = %s "
                    "AND status IN ('proposed', 'validated', 'cutover')", (row["connector_id"],)).fetchone():
        raise ApiError(409, "rotation_in_progress", "un renouvellement est en cours : terminez-le dans « Secrets »")
    cfg = dict(row["config"] or {})
    if row["kind"] != "email":
        host, port = parse_webhook(value)
        cfg["host"] = host
        set_destination(conn, row["connector_id"], host, port)
    ref = f"secret://channels/{row['slug']}/{name}"
    secrets.put(conn, ref, value.strip().encode() if row["kind"] != "email" else value.encode(), principal.user_id)
    conn.execute(
        "UPDATE connectors SET secret_refs = %s, config_version = config_version + 1 WHERE id = %s",
        (Jsonb({**(row["secret_refs"] or {}), name: ref}), row["connector_id"]),
    )
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="channel.secret.put",
                 outcome="ok", targets={"channel": row["slug"], "secret": name}, request_id=request_id)
    egress.sync_allowlist(conn)
    return {"channel": row["slug"], "secret": name, "status": "défini", "destination": cfg.get("host")}


def email_channel(conn: Conn) -> dict[str, Any] | None:
    for row in _rows(conn, "WHERE n.kind = 'email' AND n.enabled"):
        if _ready(row):
            return row
    return None


# --- Diffusion d'un projet ----------------------------------------------------------------------------


def _may_route(principal: Principal, project_id: UUID) -> None:
    require_project(principal, project_id)
    if principal.has_role("project_admin", project_id) or principal.has_role("operator", project_id):
        return
    raise forbidden("rôle opérateur ou administrateur du projet requis")


def _categories(raw: Any, allowed: tuple[str, ...] | list[str], field: str = "/categories") -> list[str]:
    if not isinstance(raw, list) or not all(isinstance(c, str) for c in raw):
        raise _bad(field, "liste de catégories attendue")
    unknown = [c for c in raw if c not in allowed]
    if unknown:
        raise _bad(field, f"catégorie inconnue : {unknown[0]}")
    return [c for c in allowed if c in raw]


def project_routes(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    require_project(principal, project["id"])
    rows = conn.execute(
        "SELECT r.*, n.title, n.kind, n.slug, u.display_name AS by FROM notification_routes r "
        "JOIN notification_channels n ON n.id = r.channel_id JOIN users u ON u.id = r.created_by "
        "WHERE r.project_id = %s AND r.revoked_at IS NULL ORDER BY r.created_at",
        (project["id"],),
    ).fetchall()
    deliveries = conn.execute(
        "SELECT d.category, d.status, d.payload->>'title' AS title, d.created_at, d.delivered_at, n.title AS channel, "
        "n.kind FROM channel_deliveries d JOIN notification_channels n ON n.id = d.channel_id "
        "WHERE d.project_id = %s AND d.user_id IS NULL ORDER BY d.created_at DESC LIMIT 20",
        (project["id"],),
    ).fetchall()
    channels = [r for r in _rows(conn, "WHERE n.kind <> 'email' AND n.enabled")]
    can = principal.has_role("project_admin", project["id"]) or principal.has_role("operator", project["id"])
    return {
        "project": {"slug": project["slug"], "name": project["name"]},
        "routes": [{"id": str(r["id"]), "channel": {"slug": r["slug"], "title": r["title"], "kind": r["kind"],
                                                   "kind_label": KINDS[r["kind"]]},
                    "categories": [{"key": c, "label": CATEGORIES[c]} for c in r["categories"]],
                    "by": r["by"], "created_at": r["created_at"].isoformat()} for r in rows],
        "channels": [{"slug": c["slug"], "title": c["title"], "kind": c["kind"], "kind_label": KINDS[c["kind"]],
                      "simulated": c["mode"] == "simulated", "ready": _ready(c)} for c in channels],
        "categories": [{"key": k, "label": v} for k, v in CATEGORIES.items()],
        "deliveries": [{"category": CATEGORIES.get(d["category"], d["category"]), "status": d["status"],
                        "title": d["title"], "channel": d["channel"], "kind": d["kind"],
                        "created_at": d["created_at"].isoformat(),
                        "delivered_at": d["delivered_at"].isoformat() if d["delivered_at"] else None}
                       for d in deliveries],
        "can_edit": can,
    }


def add_route(conn: Conn, principal: Principal, project: dict[str, Any], body: Any,
              request_id: str | None = None) -> dict[str, Any]:
    _may_route(principal, project["id"])
    body = _only(body, {"channel", "categories"})
    channel = conn.execute("SELECT * FROM notification_channels WHERE slug = %s AND enabled", (body.get("channel"),)
                           ).fetchone()
    if channel is None or channel["kind"] == "email":
        raise _bad("/channel", "canal Teams ou Slack actif attendu")
    cats = _categories(body.get("categories"), list(CATEGORIES))
    if not cats:
        raise _bad("/categories", "au moins une catégorie")
    if conn.execute("SELECT 1 FROM notification_routes WHERE project_id = %s AND channel_id = %s "
                    "AND revoked_at IS NULL", (project["id"], channel["id"])).fetchone():
        raise ApiError(409, "conflict", "ce canal reçoit déjà les messages du projet : retirez la règle d'abord",
                       field="/channel")
    conn.execute(
        "INSERT INTO notification_routes (id, project_id, channel_id, categories, created_by) "
        "VALUES (%s, %s, %s, %s, %s)",
        (uuid7(), project["id"], channel["id"], cats, principal.user_id),
    )
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="channel.route.add", outcome="ok",
                 project_id=project["id"], targets={"channel": channel["slug"]},
                 policy_decision={"categories": cats}, request_id=request_id)
    return project_routes(conn, principal, project)


def revoke_route(conn: Conn, principal: Principal, project: dict[str, Any], route_id: UUID,
                 request_id: str | None = None) -> dict[str, Any]:
    _may_route(principal, project["id"])
    row = conn.execute(
        "UPDATE notification_routes SET revoked_at = now(), revoked_by = %s WHERE id = %s AND project_id = %s "
        "AND revoked_at IS NULL RETURNING id",
        (principal.user_id, route_id, project["id"]),
    ).fetchone()
    if row is None:
        raise not_found("règle de diffusion")
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="channel.route.revoke",
                 outcome="ok", project_id=project["id"], targets={"route": str(route_id)}, request_id=request_id)
    return project_routes(conn, principal, project)


# --- E-mail personnel ---------------------------------------------------------------------------------


def _mask(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:1]}…@{domain}"


def personal_categories(conn: Conn, user_id: UUID) -> list[str]:
    row = conn.execute("SELECT categories FROM email_preferences WHERE user_id = %s ORDER BY created_at DESC, id DESC "
                       "LIMIT 1", (user_id,)).fetchone()
    return list(row["categories"]) if row else []


def preferences(conn: Conn, principal: Principal) -> dict[str, Any]:
    channel = email_channel(conn)
    return {
        "email": {
            "available": channel is not None,
            "simulated": bool(channel and channel["mode"] == "simulated"),
            "label": None if channel else "non disponible : aucun canal e-mail configuré par l'administrateur",
            "address": _mask(principal.email) if principal.email else None,
            "categories": personal_categories(conn, principal.user_id),
        },
        "categories": [{"key": k, "label": CATEGORIES[k]} for k in PERSONAL],
        "note": "Seulement les projets où vous avez un rôle ; « Demandes à approuver » seulement si vous approuvez.",
    }


def set_preferences(conn: Conn, principal: Principal, body: Any, request_id: str | None = None) -> dict[str, Any]:
    cats = _categories(_only(body, {"categories"}).get("categories"), PERSONAL)
    if cats and email_channel(conn) is None:
        raise ApiError(422, "channel_unavailable", "aucun canal e-mail configuré : l'envoi n'est pas disponible",
                       field="/categories")
    conn.execute("INSERT INTO email_preferences (id, user_id, categories) VALUES (%s, %s, %s)",
                 (uuid7(), principal.user_id, cats))
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="channel.email.preferences",
                 outcome="ok", policy_decision={"categories": cats}, request_id=request_id)
    return preferences(conn, principal)
