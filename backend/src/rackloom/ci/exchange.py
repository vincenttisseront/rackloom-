"""DP13 : échange d'un jeton OIDC de CI contre une session courte, puis proposition de livraison.

Le jeton OIDC est vérifié (signature par les clés publiques déclarées, émetteur, audience, durée,
jti à usage unique) puis confronté à la confiance CI du projet. Tout refus répond le même 401 à
l'appelant ; le motif précis est consigné pour les membres du projet. La session ne sait faire
qu'une chose : proposer une nouvelle image pour une application et un environnement de sa portée.
Elle ne peut ni approuver, ni modifier une autre valeur, ni lire autre chose.
"""

from __future__ import annotations

import fnmatch
import hashlib
from datetime import timedelta
from typing import Any
from uuid import UUID

from authlib.jose import JsonWebKey, JsonWebToken
from authlib.jose.errors import JoseError

from .. import audit, clock, projects
from ..db import Conn
from ..errors import ApiError
from ..identity.authz import Binding, Principal
from ..ids import uuid7
from ..security import new_token, token_hash
from . import current, issuers

TOKEN_PREFIX = "rlci_"  # noqa: S105 (préfixe, pas un secret)
SESSION_TTL = timedelta(minutes=15)
MAX_TOKEN_LIFETIME = 3600
ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "ES256", "ES384", "EdDSA"]


class Refused(Exception):
    def __init__(
        self,
        code: str,
        *,
        project_id: UUID | None = None,
        issuer: str | None = None,
        repository: str | None = None,
        ref: str | None = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.project_id = project_id
        self.issuer = issuer
        self.repository = repository
        self.ref = ref


REFUSAL_LABELS = {
    "malformed": "jeton illisible",
    "issuer_unknown": "émetteur non déclaré",
    "signature_invalid": "signature invalide ou clé inconnue",
    "expired": "jeton expiré ou pas encore valide",
    "audience_mismatch": "audience inattendue",
    "lifetime_too_long": "durée de vie du jeton trop longue",
    "jti_missing": "identifiant de jeton (jti) absent",
    "jti_replayed": "jeton déjà échangé",
    "claims_missing": "revendications de dépôt ou de référence absentes",
    "project_unknown": "projet inconnu",
    "no_trust": "aucune confiance CI publiée pour ce projet",
    "repository_not_trusted": "dépôt non autorisé",
    "ref_not_trusted": "branche ou étiquette non autorisée",
}


def _clip(value: Any, n: int = 200) -> str | None:
    if value is None:
        return None
    text = "".join(ch for ch in str(value) if ch.isprintable())
    return text[:n]


def _record(
    conn: Conn,
    *,
    outcome: str,
    code: str,
    project_id: UUID | None,
    issuer: str | None,
    repository: str | None,
    ref: str | None,
    session_id: UUID | None = None,
) -> None:
    conn.execute(
        "INSERT INTO ci_attempts (id, project_id, issuer_slug, repository, ref, outcome, code, session_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (uuid7(), project_id, _clip(issuer, 40), _clip(repository), _clip(ref), outcome, code, session_id),
    )


def ref_matches(ref: str, patterns: list[str]) -> bool:
    for pattern in patterns:
        if pattern.endswith("*"):
            if ref.startswith(pattern[:-1]) and fnmatch.fnmatchcase(ref, pattern):
                return True
        elif ref == pattern:
            return True
    return False


def _ci_user(conn: Conn, project: dict[str, Any]) -> UUID:
    """Identité de service du projet pour les demandes nées de la CI (aucun jeton long)."""
    email = f"ci-{project['slug']}@rackloom-ci.internal"
    row = conn.execute("SELECT id FROM users WHERE email = %s", (email,)).fetchone()
    if row:
        return UUID(str(row["id"]))
    from ..identity.service import create_user

    user_id = create_user(conn, email, f"CI ({project['name']})", new_token(48))
    conn.execute("UPDATE users SET kind = 'service' WHERE id = %s", (user_id,))
    conn.execute(
        "INSERT INTO role_bindings (id, user_id, role, project_id) VALUES (%s, %s, 'operator', %s)",
        (uuid7(), user_id, project["id"]),
    )
    return user_id


def _verify(conn: Conn, token: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Renvoie (émetteur, revendications) ; lève Refused sans jamais exposer le motif à l'appelant."""
    if not isinstance(token, str) or token.count(".") != 2 or len(token) > 8192:
        raise Refused("malformed")
    known = {r["definition"]["issuer"]: r for r in issuers(conn)}
    chosen: dict[str, Any] = {}

    def key_for(header: dict[str, Any], payload: dict[str, Any]) -> Any:
        iss = str(payload.get("iss") or "").rstrip("/")
        row = known.get(iss)
        if row is None:
            raise Refused("issuer_unknown", issuer=_clip(iss, 40))
        chosen["row"] = row
        kid = header.get("kid")
        if not isinstance(kid, str):
            raise Refused("signature_invalid", issuer=row["slug"])
        return JsonWebKey.import_key_set(row["definition"]["jwks"]).find_by_kid(kid)

    try:
        claims = JsonWebToken(ALGORITHMS).decode(token, key_for)
    except Refused:
        raise
    except (JoseError, ValueError, TypeError) as exc:
        raise Refused("signature_invalid" if chosen else "malformed", issuer=chosen.get("row", {}).get("slug")) from exc
    row = chosen["row"]
    definition = row["definition"]
    try:
        claims.validate(now=int(clock.now().timestamp()), leeway=30)
    except JoseError as exc:
        raise Refused("expired", issuer=row["slug"]) from exc
    if claims.get("exp") is None or claims.get("iat") is None:
        raise Refused("expired", issuer=row["slug"])
    aud = claims.get("aud")
    if definition["audience"] not in (aud if isinstance(aud, list) else [aud]):
        raise Refused("audience_mismatch", issuer=row["slug"])
    if int(claims["exp"]) - int(claims["iat"]) > MAX_TOKEN_LIFETIME:
        raise Refused("lifetime_too_long", issuer=row["slug"])
    if not claims.get("jti"):
        raise Refused("jti_missing", issuer=row["slug"])
    return row, dict(claims)


def exchange(conn: Conn, body: Any) -> dict[str, Any]:
    if not isinstance(body, dict) or set(body) - {"project", "token"}:
        raise ApiError(422, "unknown_field", "champs attendus : project, token")
    try:
        return _exchange(conn, body)
    except Refused as r:
        _record(
            conn,
            outcome="refused",
            code=r.code,
            project_id=r.project_id,
            issuer=r.issuer,
            repository=r.repository,
            ref=r.ref,
        )
        audit.record(
            conn,
            actor_type="system",
            actor_id="ci:oidc",
            action="ci.oidc.exchange",
            outcome="refused",
            project_id=r.project_id,
            targets={"code": r.code, "issuer": r.issuer},
        )
        raise ApiError(401, "ci_token_refused", "jeton CI refusé", commit=True) from None


def _exchange(conn: Conn, body: dict[str, Any]) -> dict[str, Any]:
    row, claims = _verify(conn, str(body.get("token") or ""))
    names = row["definition"]["claims"]
    repository = _clip(claims.get(names["repository"]))
    ref = _clip(claims.get(names["ref"]))
    if not repository or not ref:
        raise Refused("claims_missing", issuer=row["slug"])
    project = (
        conn.execute("SELECT * FROM projects WHERE slug = %s", (str(body["project"]),)).fetchone()
        if isinstance(body.get("project"), str)
        else None
    )
    if project is None:
        raise Refused("project_unknown", issuer=row["slug"], repository=repository, ref=ref)
    pid = project["id"]
    trust_row = current(conn, pid)
    if trust_row is None:
        raise Refused("no_trust", project_id=pid, issuer=row["slug"], repository=repository, ref=ref)
    trusts = [
        t
        for t in trust_row["declaration"]["trusts"]
        if t["issuer"] == row["slug"] and t["repository"].lower() == repository.lower()
    ]
    if not trusts:
        raise Refused("repository_not_trusted", project_id=pid, issuer=row["slug"], repository=repository, ref=ref)
    trust = next((t for t in trusts if ref_matches(ref, t["refs"])), None)
    if trust is None:
        raise Refused("ref_not_trusted", project_id=pid, issuer=row["slug"], repository=repository, ref=ref)
    jti_hash = hashlib.sha256(f"{row['definition']['issuer']}|{claims['jti']}".encode()).hexdigest()
    if conn.execute("SELECT 1 FROM ci_sessions WHERE jti_hash = %s", (jti_hash,)).fetchone():
        raise Refused("jti_replayed", project_id=pid, issuer=row["slug"], repository=repository, ref=ref)
    user_id = _ci_user(conn, project)
    token = TOKEN_PREFIX + new_token(32)
    expires_at = clock.now() + SESSION_TTL
    session_id = uuid7()
    sha = _clip(claims.get(names["sha"]), 64) if names.get("sha") else None
    workflow = _clip(claims.get(names["workflow"])) if names.get("workflow") else None
    conn.execute(
        "INSERT INTO ci_sessions (id, project_id, ci_version, issuer_id, user_id, token_hash, jti_hash, repository, "
        "ref, sha, workflow, environments, apps, expires_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            session_id,
            pid,
            trust_row["version"],
            row["issuer_id"],
            user_id,
            token_hash(token),
            jti_hash,
            repository,
            ref,
            sha,
            workflow,
            trust["environments"],
            trust["apps"],
            expires_at,
        ),
    )
    _record(
        conn,
        outcome="accepted",
        code="accepted",
        project_id=pid,
        issuer=row["slug"],
        repository=repository,
        ref=ref,
        session_id=session_id,
    )
    audit.record(
        conn,
        actor_type="system",
        actor_id="ci:oidc",
        action="ci.oidc.exchange",
        outcome="ok",
        project_id=pid,
        targets={"session_id": str(session_id), "repository": repository, "ref": ref, "issuer": row["slug"]},
    )
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_at": expires_at.isoformat(timespec="seconds"),
        "project": project["slug"],
        "environments": trust["environments"],
        "apps": trust["apps"],
    }


def resolve(conn: Conn, token: str | None) -> tuple[dict[str, Any], Principal] | None:
    if not token or not token.startswith(TOKEN_PREFIX):
        return None
    row = conn.execute(
        "SELECT s.*, u.email, u.display_name, u.status FROM ci_sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token_hash = %s",
        (token_hash(token),),
    ).fetchone()
    if row is None or row["expires_at"] <= clock.now() or row["status"] != "active":
        return None
    envs = projects.environments(conn, row["project_id"])
    bindings = [Binding("operator", row["project_id"], e["id"]) for e in envs if e["slug"] in row["environments"]]
    principal = Principal(
        user_id=row["user_id"],
        email=row["email"],
        display_name=row["display_name"],
        session_id=row["id"],
        auth_method="ci_oidc",
        auth_time=row["created_at"],
        bindings=bindings,
        kind="service",
        service_project_id=row["project_id"],
    )
    return row, principal


def deliver(conn: Conn, token: str | None, slug: str, body: Any, *, request_id: str | None) -> dict[str, Any]:
    """Propose l'image d'une application dans un environnement : nouvelle version si l'image change,
    puis une demande de livraison soumise. Seule une personne habilitée l'approuvera."""
    from ..apps import current as app_current
    from ..apps import get_app, publish, releases, short_image
    from ..changes import service

    resolved = resolve(conn, token)
    if resolved is None:
        raise ApiError(401, "ci_session_invalid", "session CI absente, expirée ou révoquée")
    session, principal = resolved
    if not isinstance(body, dict) or set(body) - {"environment", "image"}:
        key = sorted(set(body) - {"environment", "image"})[0] if isinstance(body, dict) else "/"
        code = "locked_field" if isinstance(body, dict) else "invalid_value"
        raise ApiError(
            422, code, f"la CI ne propose que l'image et l'environnement (« {key} » refusé)", field=f"/{key}"
        )
    project = conn.execute("SELECT * FROM projects WHERE id = %s", (session["project_id"],)).fetchone()
    assert project is not None
    env_slug = body.get("environment")
    if slug not in session["apps"] or env_slug not in session["environments"]:
        raise ApiError(403, "ci_scope_refused", "application ou environnement hors de la portée de cette session CI")
    app = get_app(conn, project["id"], slug)
    cur = app_current(conn, app["id"]) if app else None
    if app is None or cur is None:
        raise ApiError(409, "app_not_defined", "application sans définition publiée : définissez-la d'abord")
    image = body.get("image")
    if not isinstance(image, str):
        raise ApiError(422, "missing_field", "image requise", field="/image")
    sha7 = (session["sha"] or "")[:7]
    reason = f"CI {session['repository']}@{session['ref']}" + (f" ({sha7})" if sha7 else "")
    version_row = cur
    if image != cur["definition"]["image"]:
        definition = {**cur["definition"], "image": image}
        version_row = publish(
            conn, principal, project, slug, definition, reason=reason, expected_version=cur["version"]
        )
    preview = releases.preview(
        conn, principal, project, slug, {"environment": env_slug, "version": version_row["version"]}
    )
    if preview["blocked"]:
        first = preview["blocked"][0]
        raise ApiError(
            422,
            first["code"],
            first["message"],
            field=first.get("field"),
            details={"blocked": preview["blocked"], "app_version": version_row["version"]},
        )
    release = releases.create(
        conn,
        principal,
        project,
        slug,
        {
            "environment": env_slug,
            "version": version_row["version"],
            "reason": reason,
            "expected_digest": preview["digest"],
        },
        request_id=request_id,
    )
    change_id = UUID(str(release["change_id"]))
    change = service.get_change(conn, principal, change_id)
    submitted = service.submit(conn, principal, change_id, change["current_revision_no"], request_id)
    conn.execute("UPDATE ci_sessions SET deliveries = deliveries + 1 WHERE id = %s", (session["id"],))
    audit.record(
        conn,
        actor_type="service",
        actor_id=str(principal.user_id),
        action="ci.delivery.create",
        outcome="ok",
        project_id=project["id"],
        targets={
            "app": slug,
            "version": version_row["version"],
            "environment": env_slug,
            "change_id": str(change_id),
            "session_id": str(session["id"]),
            "image": short_image(image),
        },
    )
    return {
        "app": slug,
        "app_version": version_row["version"],
        "new_version": version_row is not cur,
        "environment": env_slug,
        "change_id": str(change_id),
        "change_path": f"/demandes/{change_id}",
        "state": (submitted.get("change") or {}).get("state"),
        "approval": "requise : une personne habilitée approuve dans Rackloom",
    }


def recent(conn: Conn, project_id: UUID, limit: int = 20) -> dict[str, Any]:
    sessions = conn.execute(
        "SELECT s.*, i.slug AS issuer_slug FROM ci_sessions s JOIN ci_issuers i ON i.id = s.issuer_id "
        "WHERE s.project_id = %s ORDER BY s.created_at DESC LIMIT %s",
        (project_id, limit),
    ).fetchall()
    attempts = conn.execute(
        "SELECT * FROM ci_attempts WHERE project_id = %s AND outcome = 'refused' ORDER BY created_at DESC LIMIT %s",
        (project_id, limit),
    ).fetchall()
    now = clock.now()
    return {
        "sessions": [
            {
                "id": str(s["id"]),
                "issuer": s["issuer_slug"],
                "repository": s["repository"],
                "ref": s["ref"],
                "sha": (s["sha"] or "")[:12] or None,
                "workflow": s["workflow"],
                "environments": s["environments"],
                "apps": s["apps"],
                "ci_version": s["ci_version"],
                "deliveries": s["deliveries"],
                "created_at": s["created_at"].isoformat(timespec="seconds"),
                "expires_at": s["expires_at"].isoformat(timespec="seconds"),
                "active": s["expires_at"] > now,
            }
            for s in sessions
        ],
        "refusals": [
            {
                "issuer": a["issuer_slug"],
                "repository": a["repository"],
                "ref": a["ref"],
                "code": a["code"],
                "label": REFUSAL_LABELS.get(a["code"], a["code"]),
                "created_at": a["created_at"].isoformat(timespec="seconds"),
            }
            for a in attempts
        ],
    }
