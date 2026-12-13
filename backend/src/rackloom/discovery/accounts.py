"""Coffre des comptes de service SSH de la découverte (ADR-0025).

Un compte est soit le certificat court de l'ADR-0024 (`rackloom-discover`, aucun secret), soit un compte existant
des machines avec un mot de passe ou une clé privée. Le secret est scellé à la saisie (l'API ne peut plus le
relire), rattaché à un connecteur `ssh_account` pour suivre l'écran Secrets (âge, rotation guidée, retrait), et
n'est déchiffré que par le worker pour être remis au runner sur son entrée standard. Il n'est jamais renvoyé,
journalisé, audité ni montré à l'assistant.

Un compte par défaut sert à toutes les machines ; un autre compte peut être affecté à certaines machines.
"""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa

from .. import audit, secrets
from ..connectors import capabilities_for
from ..db import Conn, Jsonb
from ..errors import ApiError, not_found
from ..hosts import fingerprint as key_fingerprint
from ..ids import uuid7
from ..secrets import versions

CONNECTOR_KIND = "ssh_account"
AUTHS = ("password", "key")
ELEVATIONS = ("none", "sudo", "sudo_password")
SECRET_NAMES = {"password": "password", "key": "private_key"}
AUTH_LABELS = {
    "certificate": "Certificat court signé par Rackloom",
    "password": "Mot de passe",
    "key": "Clé privée",
}
ELEVATION_LABELS = {
    "none": "Sans élévation (le compte lit Docker lui-même)",
    "sudo": "sudo sans mot de passe",
    "sudo_password": "sudo avec le mot de passe du compte",
}
MAX_ACCOUNTS = 100
_USER = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}$")


def _bad(field: str, message: str, code: str = "invalid_value") -> ApiError:
    return ApiError(422, code, message, field=field)


def check_name(value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 80:
        raise _bad("/name", "nom du compte attendu (80 caractères au plus)")
    return value.strip()


def check_username(value: Any) -> str:
    text = value.strip() if isinstance(value, str) else ""
    if not _USER.match(text):
        raise _bad("/username", "identifiant Linux attendu : lettres, chiffres, « _ . @ - », 64 caractères au plus")
    return text


def check_elevation(auth: str, value: Any) -> str:
    if value not in ELEVATIONS:
        raise _bad("/elevation", "élévation attendue : none, sudo ou sudo_password")
    if value == "sudo_password" and auth != "password":
        raise _bad("/elevation", "sudo avec mot de passe demande un compte à mot de passe")
    return str(value)


def check_password(value: Any) -> str:
    if not isinstance(value, str) or not value or len(value) > 1024:
        raise _bad("/secret", "mot de passe attendu (1024 caractères au plus)", "invalid_secret")
    if any(c in value for c in "\r\n\x00"):
        raise _bad("/secret", "le mot de passe ne peut pas contenir de retour à la ligne", "invalid_secret")
    return value


def normalize_private_key(value: Any) -> tuple[str, str, str]:
    """(clé privée OpenSSH sans chiffrement, clé publique, empreinte). Le clair ne sort pas de cette fonction."""
    if not isinstance(value, str) or not value.strip() or len(value) > 16384:
        raise _bad("/secret", "clé privée attendue (format OpenSSH ou PEM)", "invalid_secret")
    raw = value.strip().replace("\r\n", "\n").encode() + b"\n"
    try:
        key: Any = (
            serialization.load_ssh_private_key(raw, password=None)
            if b"OPENSSH PRIVATE KEY" in raw
            else serialization.load_pem_private_key(raw, password=None)
        )
    except TypeError:
        raise _bad(
            "/secret",
            "clé protégée par une phrase de passe : retirez-la sur un poste de confiance "
            "(ssh-keygen -p -N '' -f <fichier>) puis collez-la",
            "encrypted_key",
        ) from None
    except (ValueError, UnsupportedAlgorithm):
        raise _bad("/secret", "clé privée illisible (format OpenSSH ou PEM attendu)", "invalid_secret") from None
    if isinstance(key, rsa.RSAPrivateKey):
        if key.key_size < 2048:
            raise _bad("/secret", "clé RSA de 2048 bits au moins", "weak_key")
    elif not isinstance(key, (ed25519.Ed25519PrivateKey, ec.EllipticCurvePrivateKey)):
        raise _bad("/secret", "type de clé non pris en charge : ed25519, ECDSA ou RSA", "invalid_secret")
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH, serialization.NoEncryption()
    ).decode()
    public = key.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH).decode()
    return private, public, key_fingerprint(public)


def check_secret(auth: str, value: Any) -> tuple[str, str | None, str | None]:
    """(valeur à sceller, clé publique, empreinte)."""
    if auth == "password":
        return check_password(value), None, None
    return normalize_private_key(value)


# ── Lecture ─────────────────────────────────────────────────────────────────────────────────────────────────


def get_account(conn: Conn, account_id: UUID) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM discovery_accounts WHERE id = %s", (account_id,)).fetchone()
    if row is None:
        raise not_found("compte")
    return dict(row)


def certificate_account(conn: Conn) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM discovery_accounts WHERE auth = 'certificate'").fetchone()
    if row is None:
        row = conn.execute(
            "INSERT INTO discovery_accounts (id, name, username, auth, elevation) VALUES "
            "(%s, 'Certificats Rackloom', 'rackloom-discover', 'certificate', 'sudo') RETURNING *",
            (uuid7(),),
        ).fetchone()
        assert row is not None
    return dict(row)


def default_id(conn: Conn) -> UUID | None:
    row = conn.execute("SELECT default_account_id FROM discovery_settings WHERE id = 1").fetchone()
    return row["default_account_id"] if row else None


def effective(conn: Conn, target: dict[str, Any], cache: dict[Any, Any] | None = None) -> dict[str, Any] | None:
    """Compte de la machine, sinon le compte par défaut, sinon aucun."""
    aid = target.get("account_id") or default_id(conn)
    if aid is None:
        return None
    if cache is not None and aid in cache:
        return cache[aid]
    row = conn.execute("SELECT * FROM discovery_accounts WHERE id = %s", (aid,)).fetchone()
    acc = dict(row) if row else None
    if cache is not None:
        cache[aid] = acc
    return acc


def secret_ref(conn: Conn, account: dict[str, Any]) -> str | None:
    if account["connector_id"] is None:
        return None
    row = conn.execute("SELECT secret_refs FROM connectors WHERE id = %s", (account["connector_id"],)).fetchone()
    refs = (row or {}).get("secret_refs") or {}
    ref = refs.get(SECRET_NAMES[account["auth"]])
    return str(ref) if ref else None


def usable(conn: Conn, account: dict[str, Any] | None) -> bool:
    """Un compte sert s'il a son secret (ou, pour le certificat, une autorité de découverte active)."""
    if account is None:
        return False
    if account["auth"] == "certificate":
        from .. import sshca

        return sshca.discovery_ca(conn) is not None
    ref = secret_ref(conn, account)
    return bool(ref) and secrets.exists(conn, ref)  # type: ignore[arg-type]


def view(conn: Conn) -> list[dict[str, Any]]:
    certificate_account(conn)
    default = default_id(conn)
    counts = {
        r["account_id"]: r["n"]
        for r in conn.execute(
            "SELECT account_id, count(*) AS n FROM discovery_targets WHERE account_id IS NOT NULL GROUP BY account_id"
        ).fetchall()
    }
    out = []
    for a in conn.execute("SELECT * FROM discovery_accounts ORDER BY (auth = 'certificate') DESC, name").fetchall():
        ref = secret_ref(conn, a)
        sealed = versions.sealed_at(conn, ref) if ref else None
        out.append(
            {
                "id": str(a["id"]),
                "name": a["name"],
                "username": a["username"],
                "auth": a["auth"],
                "auth_label": AUTH_LABELS[a["auth"]],
                "elevation": a["elevation"],
                "elevation_label": ELEVATION_LABELS[a["elevation"]] if a["auth"] != "certificate" else None,
                "public_key": a["public_key"],
                "public_fingerprint": a["public_fingerprint"],
                "is_default": a["id"] == default,
                "targets": int(counts.get(a["id"], 0)),
                "usable": usable(conn, a),
                "secret_sealed_at": sealed.isoformat() if sealed else None,
                "connector_id": str(a["connector_id"]) if a["connector_id"] else None,
            }
        )
    return out


# ── Écritures (administrateur réauthentifié, vérifié par la route) ──────────────────────────────────────────


def create(conn: Conn, actor: UUID, body: dict[str, Any], request_id: str | None) -> dict[str, Any]:
    name = check_name(body.get("name"))
    username = check_username(body.get("username"))
    auth = body.get("auth")
    if auth not in AUTHS:
        raise _bad("/auth", "authentification attendue : password ou key")
    elevation = check_elevation(str(auth), body.get("elevation", "sudo"))
    value, public, fp = check_secret(str(auth), body.get("secret"))
    if conn.execute("SELECT 1 FROM discovery_accounts WHERE lower(name) = lower(%s)", (name,)).fetchone():
        raise ApiError(409, "already_listed", "un compte porte déjà ce nom", field="/name")
    n = conn.execute("SELECT count(*) AS n FROM discovery_accounts").fetchone()
    if n and int(n["n"]) >= MAX_ACCOUNTS:
        raise ApiError(409, "too_many_accounts", f"{MAX_ACCOUNTS} comptes au plus")
    aid = uuid7()
    slug = f"ssh-account-{str(aid)[-12:]}"
    secret_name = SECRET_NAMES[str(auth)]
    ref = f"secret://connectors/{slug}/{secret_name}"
    secrets.put(conn, ref, value.encode(), actor)
    del value
    connector = conn.execute(
        "INSERT INTO connectors (id, slug, kind, mode, config, secret_refs, capabilities) "
        "VALUES (%s, %s, %s, 'real', %s, %s, %s) RETURNING id",
        (
            uuid7(),
            slug,
            CONNECTOR_KIND,
            Jsonb({"account_name": name, "username": username}),
            Jsonb({secret_name: ref}),
            Jsonb(capabilities_for(CONNECTOR_KIND, "real")),
        ),
    ).fetchone()
    assert connector is not None
    conn.execute(
        "INSERT INTO discovery_accounts (id, name, username, auth, elevation, connector_id, public_key, "
        "public_fingerprint, created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (aid, name, username, auth, elevation, connector["id"], public, fp, actor),
    )
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(actor),
        action="discovery.account.create",
        outcome="ok",
        targets={"account": name, "username": username, "auth": auth, "elevation": elevation, "fingerprint": fp},
        request_id=request_id,
    )
    if body.get("default") is True or default_id(conn) is None:
        set_default(conn, actor, aid, request_id)
    return get_account(conn, aid)


def update(conn: Conn, actor: UUID, account_id: UUID, body: dict[str, Any], request_id: str | None) -> None:
    acc = get_account(conn, account_id)
    if acc["auth"] == "certificate":
        raise ApiError(409, "certificate_account", "le compte à certificats se règle par le script d'installation")
    name = check_name(body.get("name", acc["name"]))
    username = check_username(body.get("username", acc["username"]))
    elevation = check_elevation(acc["auth"], body.get("elevation", acc["elevation"]))
    if conn.execute(
        "SELECT 1 FROM discovery_accounts WHERE lower(name) = lower(%s) AND id <> %s", (name, account_id)
    ).fetchone():
        raise ApiError(409, "already_listed", "un compte porte déjà ce nom", field="/name")
    conn.execute(
        "UPDATE discovery_accounts SET name = %s, username = %s, elevation = %s, updated_at = now() WHERE id = %s",
        (name, username, elevation, account_id),
    )
    conn.execute(
        "UPDATE connectors SET config = config || %s WHERE id = %s",
        (Jsonb({"account_name": name, "username": username}), acc["connector_id"]),
    )
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(actor),
        action="discovery.account.update",
        outcome="ok",
        targets={"account": name, "username": username, "elevation": elevation},
        request_id=request_id,
    )


def delete(conn: Conn, actor: UUID, account_id: UUID, request_id: str | None) -> None:
    acc = get_account(conn, account_id)
    if acc["auth"] == "certificate":
        raise ApiError(
            409,
            "certificate_account",
            "le compte à certificats ne se supprime pas ; retirez-le des "
            "machines par le script d'installation (--remove)",
        )
    if default_id(conn) == account_id:
        raise ApiError(409, "default_account", "choisissez d'abord un autre compte par défaut")
    used = conn.execute("SELECT count(*) AS n FROM discovery_targets WHERE account_id = %s", (account_id,)).fetchone()
    if used and int(used["n"]):
        raise ApiError(
            409,
            "account_in_use",
            f"compte affecté à {used['n']} machine(s) : affectez-leur un autre compte d'abord",
            details={"targets": int(used["n"])},
        )
    row = conn.execute("SELECT secret_refs FROM connectors WHERE id = %s", (acc["connector_id"],)).fetchone()
    for ref in ((row or {}).get("secret_refs") or {}).values():
        versions.erase(conn, str(ref), project_id=None, by=actor)
    for r in conn.execute(
        "SELECT candidate_ref FROM connector_credential_rotations WHERE connector_id = %s "
        "AND status IN ('proposed', 'validated', 'failed')",
        (acc["connector_id"],),
    ).fetchall():
        versions.erase(conn, str(r["candidate_ref"]), project_id=None, by=actor)
    conn.execute(
        "UPDATE connector_credential_rotations SET status = 'failed', failure_reason = 'compte supprimé' "
        "WHERE connector_id = %s AND status IN ('proposed', 'validated')",
        (acc["connector_id"],),
    )
    # Le connecteur reste (historique des rotations) mais ne porte plus de secret : il sort de l'écran Secrets.
    conn.execute(
        "UPDATE connectors SET secret_refs = '{}'::jsonb, config = config || %s WHERE id = %s",
        (Jsonb({"deleted": True}), acc["connector_id"]),
    )
    conn.execute("DELETE FROM discovery_accounts WHERE id = %s", (account_id,))
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(actor),
        action="discovery.account.delete",
        outcome="ok",
        targets={"account": acc["name"], "username": acc["username"]},
        request_id=request_id,
    )


def set_default(conn: Conn, actor: UUID | None, account_id: UUID | None, request_id: str | None) -> None:
    name = None
    if account_id is not None:
        acc = get_account(conn, account_id)
        name = acc["name"]
        if acc["auth"] == "certificate":
            from .. import sshca

            sshca.ensure_discovery_ca(conn)
    conn.execute(
        "INSERT INTO discovery_settings (id, default_account_id, updated_by, updated_at) VALUES (1, %s, %s, now()) "
        "ON CONFLICT (id) DO UPDATE SET default_account_id = EXCLUDED.default_account_id, "
        "updated_by = EXCLUDED.updated_by, updated_at = now()",
        (account_id, actor),
    )
    conn.execute(
        "UPDATE discovery_targets SET status = 'ready', status_detail = NULL, updated_at = now() "
        "WHERE status IN ('no_account', 'auth_failed', 'not_installed') AND account_id IS NULL"
    )
    audit.record(
        conn,
        actor_type="user" if actor else "system",
        actor_id=str(actor) if actor else "discovery",
        action="discovery.account.default",
        outcome="ok",
        targets={"account": name},
        request_id=request_id,
    )


def assign(conn: Conn, actor: UUID, target_ids: list[UUID], account_id: UUID | None, request_id: str | None) -> int:
    """Affecte un compte à des machines ; None : elles reprennent le compte par défaut."""
    name = get_account(conn, account_id)["name"] if account_id is not None else None
    done = 0
    for tid in target_ids:
        row = conn.execute(
            "UPDATE discovery_targets SET account_id = %s, status = CASE WHEN status IN ('no_account', "
            "'auth_failed', 'not_installed') THEN 'ready' ELSE status END, status_detail = CASE WHEN status IN "
            "('no_account', 'auth_failed', 'not_installed') THEN NULL ELSE status_detail END, updated_at = now() "
            "WHERE id = %s RETURNING address",
            (account_id, tid),
        ).fetchone()
        if row is None:
            raise not_found("machine")
        audit.record(
            conn,
            actor_type="user",
            actor_id=str(actor),
            action="discovery.account.assign",
            outcome="ok",
            targets={"address": row["address"], "account": name or "compte par défaut"},
            request_id=request_id,
        )
        done += 1
    return done


# ── Rotation guidée (écran Secrets) ─────────────────────────────────────────────────────────────────────────


def account_for_connector(conn: Conn, connector_id: UUID) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM discovery_accounts WHERE connector_id = %s", (connector_id,)).fetchone()
    return dict(row) if row else None


def rotation_probe(conn: Conn, connector: dict[str, Any], secret_name: str, value: str) -> tuple[str, dict[str, Any]]:
    """(valeur à sceller, contrôle) pour la rotation d'un compte SSH ; l'essai réel suit la bascule."""
    acc = account_for_connector(conn, connector["id"])
    if acc is None:
        raise ApiError(409, "account_missing", "compte SSH supprimé")
    if secret_name == SECRET_NAMES["key"]:
        private, public, fp = normalize_private_key(value)
        return private, {
            "status": "deferred",
            "simulated": False,
            "message": f"Clé valide ({fp}). Posez la nouvelle clé publique sur les machines, basculez, puis "
            "testez la connexion depuis l'écran Découverte",
            "public_key": public,
            "fingerprint": fp,
            "previous_public_key": acc["public_key"],
            "previous_fingerprint": acc["public_fingerprint"],
        }
    return check_password(value), {
        "status": "deferred",
        "simulated": False,
        "message": "Mot de passe scellé. Basculez, puis testez la connexion depuis l'écran Découverte",
    }


def apply_public_key(conn: Conn, connector_id: UUID, probe: dict[str, Any], *, revert: bool) -> None:
    pub = probe.get("previous_public_key" if revert else "public_key")
    fp = probe.get("previous_fingerprint" if revert else "fingerprint")
    if pub:
        conn.execute(
            "UPDATE discovery_accounts SET public_key = %s, public_fingerprint = %s, updated_at = now() "
            "WHERE connector_id = %s",
            (pub, fp, connector_id),
        )


# ── Worker : matériel remis au runner (entrée standard seulement) ───────────────────────────────────────────


def runner_secret(conn: Conn, account: dict[str, Any]) -> dict[str, str]:
    """Déchiffre le secret d'un compte (rôle worker uniquement). KeyError si absent ou retiré."""
    ref = secret_ref(conn, account)
    if not ref:
        raise KeyError(str(account["id"]))
    value = secrets.reveal(conn, ref).decode()
    return {"password": value} if account["auth"] == "password" else {"private_key": value}
