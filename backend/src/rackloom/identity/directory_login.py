"""Connexion par le mot de passe de l'annuaire LDAPS (ADR-0021).

Quand l'annuaire est la source des comptes, un compte qu'il a importé se connecte avec son identifiant
(e-mail ou identifiant de l'annuaire, `sAMAccountName` ou `uid`) et le mot de passe de l'annuaire.
Rackloom vérifie ce mot de passe par un bind LDAPS sur le DN que la synchronisation a recopié : aucun
compte de service, aucune recherche, et l'appel réseau a lieu entre deux transactions (invariant 15).
Le mot de passe saisi n'est ni stocké, ni journalisé, ni audité.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from .. import audit
from ..config import get_settings
from ..connectors import ldaps
from ..db import Conn
from ..errors import ApiError
from . import directory, service


@dataclass(frozen=True)
class Target:
    user_id: UUID
    email: str
    dn: str
    url: str
    ca_pem: str | None
    verify: bool


@dataclass(frozen=True)
class Outcome:
    ok: bool
    failure: str | None = None


def available(conn: Conn) -> bool:
    """La page de connexion propose l'identifiant de l'annuaire : annuaire source, adresse approuvée."""
    return _endpoint(conn) is not None


def _endpoint(conn: Conn) -> tuple[str, str | None, bool] | None:
    if directory.source(conn) != "ldaps":
        return None
    row = directory.directory_row(conn)
    cfg = (row or {}).get("config") or {}
    url = cfg.get("url")
    if row is None or not url:
        return None
    host, port = ldaps.endpoint(str(url))
    ep = conn.execute(
        "SELECT ca_bundle_pem FROM approved_endpoints WHERE connector_id = %s AND scheme = 'ldaps' "
        "AND host = %s AND port = %s",
        (row["id"], host, port),
    ).fetchone()
    if ep is None:
        return None
    # ADR-0014 étendu par l'ADR-0017 : seule la valeur false enregistrée désactive la vérification.
    return str(url), ep["ca_bundle_pem"], cfg.get("verify_certificate") is not False


def _target(conn: Conn, user: dict[str, Any]) -> Target | None:
    endpoint = _endpoint(conn)
    if endpoint is None or not user.get("directory_dn"):
        return None
    url, ca_pem, verify = endpoint
    return Target(user["id"], str(user["email"]), str(user["directory_dn"]), url, ca_pem, verify)


def _find(conn: Conn, identifier: str) -> dict[str, Any] | None:
    ident = identifier.strip().lower()
    if not ident or len(ident) > 256:
        return None
    rows = conn.execute(
        "SELECT * FROM users WHERE provisioned_by = 'ldap' AND kind = 'human' AND directory_dn IS NOT NULL "
        "AND (email = %s OR lower(directory_login) = %s) LIMIT 2",
        (ident, ident),
    ).fetchall()
    # Un identifiant qui désigne deux comptes ne connecte personne.
    return dict(rows[0]) if len(rows) == 1 else None


def prepare(conn: Conn, identifier: str) -> Target | ApiError | None:
    """Compte de l'annuaire à vérifier par bind, erreur de débit, ou None (connexion locale habituelle)."""
    user = _find(conn, identifier)
    if user is None:
        return None
    target = _target(conn, user)
    if target is None:
        return None
    if service.rate_limited(conn, target.email):
        audit.record(conn, actor_type="anonymous", actor_id=None, action="auth.login",
                     outcome="rate_limited", targets={"email": target.email, "method": "ldap"})
        return ApiError(429, "rate_limited", "trop de tentatives, réessayez plus tard")
    return target


def prepare_for_user(conn: Conn, user_id: UUID) -> Target | None:
    """Réauthentification (F12) d'un compte de l'annuaire : même bind que la connexion."""
    row = conn.execute(
        "SELECT * FROM users WHERE id = %s AND provisioned_by = 'ldap' AND kind = 'human'", (user_id,)
    ).fetchone()
    return _target(conn, dict(row)) if row else None


def check(target: Target, password: str) -> Outcome:
    """Appel réseau : à faire hors transaction."""
    try:
        return Outcome(ldaps.verify_user(target.url, target.dn, password, target.ca_pem, verify=target.verify))
    except ldaps.LdapsError as exc:
        return Outcome(False, exc.code)


def unavailable(failure: str) -> ApiError:
    reason = ldaps.REASONS.get(failure, failure)
    return ApiError(503, "directory_unavailable", f"annuaire injoignable, connexion impossible : {reason}")


def finish(conn: Conn, target: Target, outcome: Outcome, client: str,
           previous_token: str | None) -> service.NewSession | ApiError:
    """Après le bind : relit le compte (il a pu changer pendant l'appel) et ouvre la session."""
    if outcome.failure:
        audit.record(conn, actor_type="anonymous", actor_id=None, action="auth.login",
                     outcome="directory_unavailable",
                     targets={"email": target.email, "method": "ldap", "code": outcome.failure})
        return unavailable(outcome.failure)
    user = conn.execute("SELECT * FROM users WHERE id = %s", (target.user_id,)).fetchone()
    valid = (
        outcome.ok
        and user is not None
        and user["status"] == "active"
        and user["kind"] == "human"
        and user["provisioned_by"] == "ldap"
        and user["directory_dn"] == target.dn
        and not (get_settings().profile == "production" and user["is_demo"])
    )
    if not valid or user is None:
        return service.login_denied(conn, target.email, client)
    return service.complete_login(conn, dict(user), target.email, client, previous_token, method="ldap")
