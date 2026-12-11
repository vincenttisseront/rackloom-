"""Source des comptes (ADR-0017) : SSO OIDC ou annuaire LDAPS, et synchronisation de l'annuaire.

`sso` : le compte naît à la première connexion SSO, ses rôles suivent les groupes du jeton (lot 4).
`ldaps` : le job `directory_sync` du worker crée, met à jour et désactive les comptes ; les groupes de
l'annuaire donnent les rôles. Le SSO reste utilisable pour se connecter, sans créer de compte. Un compte local
de même e-mail est repris par l'annuaire (ADR-0021) : il devient un compte de l'annuaire, son mot de passe
Rackloom ne sert plus qu'en accès d'urgence, et la connexion se fait par le mot de passe de l'annuaire.

Ce module ne parle jamais à l'annuaire : il planifie et applique à partir d'entrées déjà lues
(`connectors.ldaps`), pour que l'appel réseau reste hors transaction (invariant 15).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from .. import audit
from ..config import get_settings
from ..db import Conn
from ..errors import ApiError
from ..ids import uuid7
from ..security import DUMMY_PASSWORD_HASH
from .authz import Principal

SOURCES = ("sso", "ldaps")
SLUG = "annuaire"
KIND = "directory"
PASSWORD = "password"  # noqa: S105 — nom de la référence, pas une valeur
EXTERNAL_PREFIX = "ldap:"
MANAGED = ("ldap", "sso")
INTERVAL_MIN, INTERVAL_MAX = 15, 1440
SAFETY_MIN = 5
SAMPLE = 10
_CN = re.compile(r"^\s*cn\s*=\s*((?:[^,\\]|\\.)+)", re.IGNORECASE)


# --- Source ------------------------------------------------------------------------------------


def source(conn: Conn) -> str:
    row = conn.execute("SELECT source FROM identity_source_settings WHERE id = 1").fetchone()
    return str(row["source"]) if row else "sso"


def set_source(conn: Conn, principal: Principal, value: Any, request_id: str | None = None) -> str:
    if not principal.is_platform_admin:
        raise ApiError(403, "forbidden", "rôle administrateur de plateforme requis")
    if value not in SOURCES:
        raise ApiError(422, "invalid_source", "source attendue : sso ou ldaps", field="/source")
    before = source(conn)
    if value == "ldaps" and not ldaps_ready(conn):
        raise ApiError(
            409,
            "directory_not_configured",
            "configurez l'annuaire (adresse, compte de service, mot de passe, base) avant d'en faire la source",
        )
    conn.execute(
        "INSERT INTO identity_source_settings (id, source, updated_at, updated_by) VALUES (1, %s, now(), %s) "
        "ON CONFLICT (id) DO UPDATE SET source = EXCLUDED.source, updated_at = now(), updated_by = EXCLUDED.updated_by",
        (value, principal.user_id),
    )
    if before != value:
        audit.record(
            conn,
            actor_type="user",
            actor_id=str(principal.user_id),
            action="identity_source.change",
            outcome="ok",
            targets={"from": before, "to": value},
            request_id=request_id,
        )
    return str(value)


# --- Connecteur annuaire -----------------------------------------------------------------------


def directory_row(conn: Conn) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM connectors WHERE slug = %s AND kind = %s", (SLUG, KIND)).fetchone()


def ldaps_ready(conn: Conn) -> bool:
    row = directory_row(conn)
    cfg = (row or {}).get("config") or {}
    return bool(
        row and cfg.get("url") and cfg.get("bind_dn") and cfg.get("base_dn") and PASSWORD in (row["secret_refs"] or {})
    )


def interval(cfg: dict[str, Any]) -> int:
    value = cfg.get("sync_interval_minutes")
    return int(value) if isinstance(value, int) and INTERVAL_MIN <= value <= INTERVAL_MAX else 0


def last_job(conn: Conn, *, dry_run: bool | None = None) -> dict[str, Any] | None:
    clause = ""
    if dry_run is True:
        clause = " AND payload->>'dry_run' = 'true'"
    elif dry_run is False:
        clause = " AND coalesce(payload->>'dry_run', 'false') = 'false' AND state <> 'queued'"
    return conn.execute(
        "SELECT * FROM jobs WHERE kind = 'directory_sync'" + clause + " ORDER BY created_at DESC LIMIT 1"
    ).fetchone()


def pending_job(conn: Conn) -> dict[str, Any] | None:
    """Synchronisation demandée et pas encore partie (hors replanification future)."""
    return conn.execute(
        "SELECT * FROM jobs WHERE kind = 'directory_sync' AND (state IN ('leased', 'running') "
        "OR (state = 'queued' AND coalesce(payload->>'scheduled', 'false') = 'false')) "
        "ORDER BY created_at DESC LIMIT 1"
    ).fetchone()


def enqueue_sync(
    conn: Conn,
    *,
    dry_run: bool,
    requested_by: UUID | None,
    scheduled: bool = False,
    delay_minutes: int = 0,
    request_id: str | None = None,
) -> dict[str, Any]:
    from ..clock import now
    from ..executions import queue

    if scheduled:
        planned = conn.execute(
            "SELECT * FROM jobs WHERE kind = 'directory_sync' AND state = 'queued' "
            "AND payload->>'scheduled' = 'true' ORDER BY run_after LIMIT 1"
        ).fetchone()
        if planned is not None:
            return planned
    else:
        running = pending_job(conn)
        if running is not None and bool((running["payload"] or {}).get("dry_run")) == dry_run:
            return running
    from datetime import timedelta

    job = queue.enqueue(
        conn,
        kind="directory_sync",
        payload={
            "dry_run": dry_run,
            "scheduled": scheduled,
            "requested_by": str(requested_by) if requested_by else None,
        },
        idempotency_key=f"directory_sync:{uuid7()}",
        run_after=now() + timedelta(minutes=delay_minutes) if delay_minutes else None,
        max_attempts=1,
    )
    if not scheduled:
        audit.record(
            conn,
            actor_type="user" if requested_by else "system",
            actor_id=str(requested_by) if requested_by else None,
            action="directory.sync_queued",
            outcome="ok",
            targets={"job_id": str(job["id"]), "dry_run": dry_run},
            request_id=request_id,
        )
    return job


def reschedule(conn: Conn) -> None:
    """Prochaine synchronisation périodique, si l'annuaire est la source et qu'un intervalle est réglé."""
    row = directory_row(conn)
    minutes = interval((row or {}).get("config") or {})
    if source(conn) != "ldaps" or not minutes:
        conn.execute(
            "UPDATE jobs SET state = 'cancelled', finished_at = now(), updated_at = now() "
            "WHERE kind = 'directory_sync' AND state = 'queued' AND payload->>'scheduled' = 'true'"
        )
        return
    enqueue_sync(conn, dry_run=False, requested_by=None, scheduled=True, delay_minutes=minutes)


# --- Planification -----------------------------------------------------------------------------


def group_keys(dn: str) -> set[str]:
    """Un groupe d'annuaire est reconnu par son DN complet ou par son CN, sans tenir compte de la casse."""
    keys = {dn.strip().lower()}
    match = _CN.match(dn)
    if match:
        keys.add(match.group(1).replace("\\", "").strip().lower())
    return keys


def _mappings(conn: Conn) -> list[dict[str, Any]]:
    return [
        dict(m)
        for m in conn.execute(
            "SELECT idp_group, role, project_id, environment_id, subject_type FROM oidc_group_mappings "
            "ORDER BY idp_group"
        ).fetchall()
    ]


def individuals(conn: Conn) -> list[str]:
    """Utilisateurs désignés nommément (ADR-0020), à aller chercher même hors du filtre."""
    rows = conn.execute(
        "SELECT DISTINCT idp_group FROM oidc_group_mappings WHERE subject_type = 'user' ORDER BY idp_group"
    ).fetchall()
    return [str(r["idp_group"]).strip() for r in rows]


def desired_roles(
    groups: list[str], mappings: list[dict[str, Any]], user_keys: set[str] | None = None
) -> set[tuple[str, UUID | None, UUID | None]]:
    """Rôles d'une entrée : ceux de ses groupes, plus ceux qui la désignent nommément (ADR-0020)."""
    keys: set[str] = set()
    for g in groups:
        keys |= group_keys(g)
    mine = user_keys or set()
    return {
        (m["role"], m["project_id"], m["environment_id"])
        for m in mappings
        if str(m["idp_group"]).strip().lower() in (mine if m.get("subject_type") == "user" else keys)
    }


@dataclass
class Plan:
    create: list[dict[str, Any]] = field(default_factory=list)
    update: list[dict[str, Any]] = field(default_factory=list)
    unchanged: list[dict[str, Any]] = field(default_factory=list)
    deactivate: list[dict[str, Any]] = field(default_factory=list)
    reactivate: list[dict[str, Any]] = field(default_factory=list)
    takeover: list[dict[str, Any]] = field(default_factory=list)
    skipped: Counter[str] = field(default_factory=Counter)
    groups_seen: Counter[str] = field(default_factory=Counter)
    mapped_groups: set[str] = field(default_factory=set)
    individuals: dict[str, str | None] = field(default_factory=dict)
    entries: int = 0

    def counts(self) -> dict[str, int]:
        return {
            "entries": self.entries,
            "create": len(self.create),
            "update": len(self.update),
            "unchanged": len(self.unchanged),
            "deactivate": len(self.deactivate),
            "reactivate": len(self.reactivate),
            "takeover": len(self.takeover),
            "skipped": sum(self.skipped.values()),
        }


def plan(conn: Conn, entries: list[Any]) -> Plan:
    """Compare les entrées lues dans l'annuaire aux comptes Rackloom. N'écrit rien."""
    production = get_settings().profile == "production"
    mappings = _mappings(conn)
    mapped_keys = {str(m["idp_group"]).strip().lower() for m in mappings if m.get("subject_type") != "user"}
    named = {str(m["idp_group"]).strip().lower(): str(m["idp_group"]).strip() for m in mappings
             if m.get("subject_type") == "user"}
    result = Plan(entries=len(entries))
    result.individuals = {label: None for label in named.values()}
    users = [dict(u) for u in conn.execute("SELECT * FROM users").fetchall()]
    by_external = {u["external_id"]: u for u in users if u.get("external_id")}
    by_email = {str(u["email"]).lower(): u for u in users}
    seen_ids: set[UUID] = set()
    seen_emails: set[str] = set()

    for entry in entries:
        for g in entry.groups:
            keys = group_keys(g)
            label = next((k for k in keys if k != g.strip().lower()), g.strip().lower())
            result.groups_seen[label] += 1
            if keys & mapped_keys:
                result.mapped_groups.add(label)
        user_keys: set[str] = entry.keys()
        for key in user_keys & named.keys():
            result.individuals[named[key]] = (entry.email or entry.dn or "").strip().lower()
        email = (entry.email or "").strip().lower()
        if not email or "@" not in email or len(email) > 200:
            result.skipped["no_email"] += 1
            continue
        if production and email.endswith(".invalid"):
            result.skipped["invalid_domain"] += 1
            continue
        if email in seen_emails:
            result.skipped["duplicate_email"] += 1
            continue
        seen_emails.add(email)
        external = f"{EXTERNAL_PREFIX}{entry.external_id}" if entry.external_id else None
        if external and len(external) > 200:
            external = None
        user = (by_external.get(external) if external else None) or by_email.get(email)
        display = (entry.display_name or email).strip()[:200] or email
        item = {
            "email": email,
            "display_name": display,
            "external_id": external,
            "dn": (entry.dn or "").strip()[:1024] or None,
            "login": (entry.login or "").strip()[:256] or None,
            "disabled": entry.disabled,
            "roles": desired_roles(entry.groups, mappings, user_keys),
        }
        if user is None:
            if entry.disabled:
                result.skipped["disabled_in_directory"] += 1
                continue
            result.create.append(item)
            continue
        if user.get("kind") == "service":
            result.skipped["service_identity"] += 1
            continue
        seen_ids.add(user["id"])
        item["user_id"] = user["id"]
        item["managed"] = user.get("provisioned_by") in MANAGED
        item["provisioned_by"] = user.get("provisioned_by")
        item["current"] = {"email": user["email"], "display_name": user["display_name"]}
        if email != str(user["email"]).lower() and email in by_email and by_email[email]["id"] != user["id"]:
            result.skipped["email_conflict"] += 1
            continue
        # ADR-0021 : l'annuaire prévaut sur un compte local de même e-mail, qui devient un compte de l'annuaire.
        if user.get("provisioned_by") == "local":
            item["takeover"] = True
            item["managed"] = True
            result.takeover.append(item)
        if item["managed"] and entry.disabled and user["status"] == "active":
            result.deactivate.append({**item, "reason": "disabled_in_directory"})
            continue
        if item["managed"] and not entry.disabled and user["status"] == "disabled":
            result.reactivate.append(item)
            continue
        changed = (
            email != user["email"]
            or display != user["display_name"]
            or (external is not None and external != user.get("external_id"))
            or user.get("provisioned_by") in ("sso", "local")
            or item["dn"] != user.get("directory_dn")
            or item["login"] != user.get("directory_login")
        )
        (result.update if changed else result.unchanged).append(item)

    for user in users:
        if (
            user["id"] not in seen_ids
            and user.get("provisioned_by") in MANAGED
            and user.get("kind") != "service"
            and user["status"] == "active"
        ):
            result.deactivate.append(
                {"user_id": user["id"], "email": user["email"], "managed": True, "reason": "absent_from_directory"}
            )
    return result


def check_safety(conn: Conn, result: Plan) -> None:
    managed = conn.execute(
        "SELECT count(*) AS n FROM users WHERE provisioned_by = ANY(%s) AND status = 'active' AND kind <> 'service'",
        (list(MANAGED),),
    ).fetchone()
    total = int(managed["n"]) if managed else 0
    if total and not (result.create or result.update or result.unchanged or result.reactivate):
        raise SafetyStop(
            "empty_result",
            "l'annuaire ne renvoie aucun utilisateur exploitable alors que des comptes en dépendent : "
            "synchronisation interrompue, rien n'a été désactivé",
        )
    if len(result.deactivate) > SAFETY_MIN and len(result.deactivate) * 2 > total:
        raise SafetyStop(
            "too_many_deactivations",
            f"{len(result.deactivate)} comptes sur {total} seraient désactivés d'un coup : synchronisation "
            "interrompue par sécurité. Vérifiez la base de recherche et le filtre",
        )


class SafetyStop(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(code)
        self.code = code
        self.message = message


def preview(result: Plan) -> dict[str, Any]:
    """Résumé sans secret pour l'écran : compteurs, échantillons d'e-mails, groupes vus."""
    return {
        "counts": result.counts(),
        "skipped": dict(result.skipped),
        "samples": {
            "create": [i["email"] for i in result.create[:SAMPLE]],
            "update": [i["email"] for i in result.update[:SAMPLE]],
            "deactivate": [i["email"] for i in result.deactivate[:SAMPLE]],
            "reactivate": [i["email"] for i in result.reactivate[:SAMPLE]],
            "takeover": [i["email"] for i in result.takeover[:SAMPLE]],
        },
        "groups": [
            {"name": name, "members": n, "mapped": name in result.mapped_groups}
            for name, n in result.groups_seen.most_common(25)
        ],
        "individuals": [
            {"name": name, "found": match is not None, "account": match}
            for name, match in sorted(result.individuals.items(), key=lambda kv: kv[0].lower())
        ],
    }


# --- Application -------------------------------------------------------------------------------


def _sync_bindings(conn: Conn, user_id: UUID, desired: set[tuple[str, UUID | None, UUID | None]]) -> int:
    """Remplace les rôles `ldap` ; retire les rôles `oidc` restés d'une période où le SSO était la source."""
    existing = conn.execute(
        "SELECT id, role, project_id, environment_id, binding_source FROM role_bindings "
        "WHERE user_id = %s AND revoked_at IS NULL AND binding_source IN ('ldap', 'oidc')",
        (user_id,),
    ).fetchall()
    changes = 0
    have: set[tuple[str, UUID | None, UUID | None]] = set()
    for row in existing:
        key = (row["role"], row["project_id"], row["environment_id"])
        if row["binding_source"] == "ldap" and key in desired:
            have.add(key)
            continue
        conn.execute("UPDATE role_bindings SET revoked_at = now() WHERE id = %s", (row["id"],))
        changes += 1
    for role, project_id, environment_id in sorted(desired - have, key=str):
        conn.execute(
            "INSERT INTO role_bindings (id, user_id, role, project_id, environment_id, granted_by, binding_source) "
            "VALUES (%s, %s, %s, %s, %s, NULL, 'ldap')",
            (uuid7(), user_id, role, project_id, environment_id),
        )
        changes += 1
    return changes


def _deactivate(conn: Conn, user_id: UUID, actor: str, reason: str) -> int:
    from . import scim

    conn.execute(
        "UPDATE users SET status = 'disabled', privilege_epoch = privilege_epoch + 1 WHERE id = %s", (user_id,)
    )
    blocked = scim.block_queued_jobs(conn, user_id, via="l'annuaire")
    audit.record(
        conn,
        actor_type="worker",
        actor_id=actor,
        action="directory.user.deactivate",
        outcome="ok",
        targets={"user_id": str(user_id), "reason": reason, "queued_jobs_blocked": blocked},
    )
    return blocked


def _write_profile(conn: Conn, item: dict[str, Any]) -> None:
    """Profil lu dans l'annuaire ; un compte créé par le SSO ou à la main devient un compte de l'annuaire."""
    conn.execute(
        "UPDATE users SET email = %s, display_name = %s, external_id = COALESCE(%s, external_id), "
        "provisioned_by = CASE WHEN provisioned_by IN ('sso', 'local') THEN 'ldap' ELSE provisioned_by END, "
        "directory_dn = %s, directory_login = %s WHERE id = %s",
        (item["email"], item["display_name"], item["external_id"], item["dn"], item["login"], item["user_id"]),
    )


def apply(conn: Conn, result: Plan, *, actor: str) -> dict[str, int]:
    """Écrit le plan dans une transaction. Les sessions des comptes désactivés deviennent invalides."""
    roles_changed = 0
    for item in result.create:
        # Pas de mot de passe local utilisable : hachage d'un secret aléatoire jamais connu (même coût de
        # vérification qu'un vrai compte, sans payer argon2 pour chaque entrée importée).
        user_id = uuid7()
        conn.execute(
            "INSERT INTO users (id, email, display_name, password_hash, external_id, provisioned_by, "
            "directory_dn, directory_login) VALUES (%s, %s, %s, %s, %s, 'ldap', %s, %s)",
            (user_id, item["email"], item["display_name"], DUMMY_PASSWORD_HASH, item["external_id"], item["dn"],
             item["login"]),
        )
        roles_changed += _sync_bindings(conn, user_id, item["roles"])
        audit.record(
            conn,
            actor_type="worker",
            actor_id=actor,
            action="directory.user.create",
            outcome="ok",
            targets={"user_id": str(user_id), "email": item["email"], "roles": len(item["roles"])},
        )
    for item in result.takeover:
        audit.record(
            conn,
            actor_type="worker",
            actor_id=actor,
            action="directory.user.takeover",
            outcome="ok",
            targets={"user_id": str(item["user_id"]), "email": item["email"]},
        )
    tagged = (
        [(i, True, False) for i in result.update]
        + [(i, False, False) for i in result.unchanged]
        + [(i, True, True) for i in result.reactivate]
    )
    for item, write, reactivate in tagged:
        uid = item["user_id"]
        if write:
            _write_profile(conn, item)
        if reactivate:
            conn.execute(
                "UPDATE users SET status = 'active', privilege_epoch = privilege_epoch + 1 WHERE id = %s", (uid,)
            )
            audit.record(
                conn,
                actor_type="worker",
                actor_id=actor,
                action="directory.user.reactivate",
                outcome="ok",
                targets={"user_id": str(uid)},
            )
        roles_changed += _sync_bindings(conn, uid, item["roles"])
    for item in result.deactivate:
        if item.get("takeover"):
            _write_profile(conn, item)
        _deactivate(conn, item["user_id"], actor, item["reason"])
        conn.execute(
            "UPDATE role_bindings SET revoked_at = now() WHERE user_id = %s AND revoked_at IS NULL "
            "AND binding_source IN ('ldap', 'oidc')",
            (item["user_id"],),
        )
    if result.update:
        audit.record(
            conn,
            actor_type="worker",
            actor_id=actor,
            action="directory.user.update",
            outcome="ok",
            targets={"count": len(result.update), "sample": [i["email"] for i in result.update[:SAMPLE]]},
        )
    return {**result.counts(), "roles_changed": roles_changed}


# --- Vues --------------------------------------------------------------------------------------


def summary(conn: Conn) -> dict[str, Any]:
    """Sans secret ; exposé par /platform/status pour l'accueil et « Premiers pas »."""
    row = directory_row(conn)
    cfg = (row or {}).get("config") or {}
    last = last_job(conn, dry_run=False)
    counts = ((last or {}).get("result") or {}).get("counts") if last else None
    return {
        "source": source(conn),
        "ldaps": {
            "configured": bool(cfg.get("url") and cfg.get("bind_dn") and cfg.get("base_dn")),
            "credentials": PASSWORD in ((row or {}).get("secret_refs") or {}),
            "last_sync_state": last["state"] if last else None,
            "last_sync_at": last["finished_at"].isoformat() if last and last["finished_at"] else None,
            "last_sync_counts": counts,
        },
    }
