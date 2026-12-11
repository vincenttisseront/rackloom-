"""DP13 (ADR-0022) : CI sans secret long.

Deux objets déclaratifs, versionnés et immuables, chacun montré avec son instantané avant
modification :
- l'émetteur OIDC d'une CI (administrateur) : URL d'émetteur, audience, noms des revendications,
  clés publiques seulement ;
- la confiance CI d'un projet : quels dépôts, sur quelles branches ou étiquettes, peuvent proposer
  quelles applications dans quels environnements. La production ne s'y trouve que cochée.

Une CI ne reçoit jamais de jeton long : elle échange son jeton OIDC contre une session courte
(`exchange.py`) qui ne sait que proposer une livraison. L'approbation reste humaine (invariant 12).
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from authlib.jose import JsonWebKey
from authlib.jose.errors import JoseError

from .. import audit, projects
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..identity.authz import Principal, require_admin
from ..ids import uuid7

ISSUER_SCHEMA = "rackloom.ci-issuer/v1"
TRUST_SCHEMA = "rackloom.ci-trust/v1"
SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
AUDIENCE_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,200}$")
CLAIM_RE = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
KID_RE = re.compile(r"^[A-Za-z0-9._=-]{1,120}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}(/[A-Za-z0-9_.-]{1,100}){1,4}$")
REF_RE = re.compile(r"^refs/(heads|tags)/[A-Za-z0-9._/-]{0,200}\*?$")
PRIVATE_MEMBERS = {"d", "p", "q", "dp", "dq", "qi", "k", "oth"}
CLAIM_KEYS = ("repository", "ref", "sha", "workflow")
TECHNICAL_KEYS = {"token", "secret", "password", "jwks", "audience", "issuer_url", "url", "role", "roles", "scope"}

PRESETS = [
    {
        "value": "github-actions",
        "label": "GitHub Actions",
        "issuer": "https://token.actions.githubusercontent.com",
        "claims": {"repository": "repository", "ref": "ref", "sha": "sha", "workflow": "workflow_ref"},
    },
    {
        "value": "gitlab",
        "label": "GitLab CI",
        "issuer": "",
        "claims": {"repository": "project_path", "ref": "ref_path", "sha": "sha", "workflow": "ci_config_ref_uri"},
    },
]

TRUST_STEPS = [
    {
        "id": "depots",
        "title": "Dépôts et branches",
        "help": [
            "Indiquez le dépôt tel que la CI le nomme (propriétaire/nom) et les références autorisées : une "
            "branche (refs/heads/main) ou une famille d'étiquettes (refs/tags/v*). L'étoile n'est admise qu'en fin.",
            "Un dépôt ou une branche absents de la liste ne reçoivent aucune session : le refus est consigné.",
        ],
    },
    {
        "id": "portee",
        "title": "Applications et environnements",
        "help": [
            "La CI ne peut que proposer une nouvelle image pour les applications cochées, dans les environnements "
            "cochés. Elle ne change ni l'exposition, ni la configuration, ni les secrets.",
            "La production n'est jamais incluse par défaut. Même cochée, chaque livraison attend l'approbation "
            "d'une personne distincte.",
        ],
    },
    {
        "id": "verifier",
        "title": "Vérifier et publier",
        "help": [
            "La comparaison montre la confiance en vigueur figée (l'instantané) face à la nouvelle. Publier ne "
            "crée aucune session ni aucune demande.",
        ],
    },
]


def _bad(field: str, message: str, code: str = "invalid_value") -> ApiError:
    return ApiError(422, code, message, field=field)


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def _only(raw: dict[str, Any], allowed: set[str], base: str) -> None:
    for key in raw:
        if key in TECHNICAL_KEYS and key not in allowed:
            raise _bad(f"{base}/{key}", f"« {key} » est choisi par Rackloom ou l'administrateur", "locked_field")
        if key not in allowed:
            raise _bad(f"{base}/{key}", f"champ « {key} » refusé", "unknown_field")


# --- Émetteurs ----------------------------------------------------------------------------------


def validate_issuer(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise _bad("/definition", "objet attendu")
    allowed = {"schema", "title", "issuer", "audience", "claims", "jwks"}
    for key in raw:
        if key not in allowed:
            raise _bad(f"/definition/{key}", f"champ « {key} » refusé", "unknown_field")
    if raw.get("schema", ISSUER_SCHEMA) != ISSUER_SCHEMA:
        raise _bad("/definition/schema", "schéma inattendu")
    title = raw.get("title")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 80:
        raise _bad("/definition/title", "titre requis (80 caractères au plus)")
    issuer = raw.get("issuer")
    parts = urlsplit(issuer) if isinstance(issuer, str) else None
    if (
        parts is None
        or parts.scheme != "https"
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
        or len(str(issuer)) > 300
    ):
        raise _bad("/definition/issuer", "URL d'émetteur https attendue, sans identifiant ni paramètre")
    audience = raw.get("audience")
    if not isinstance(audience, str) or not AUDIENCE_RE.match(audience):
        raise _bad("/definition/audience", "audience attendue (lettres, chiffres, . _ : / -)")
    claims_raw = raw.get("claims")
    if not isinstance(claims_raw, dict) or set(claims_raw) - set(CLAIM_KEYS):
        raise _bad("/definition/claims", "revendications attendues : repository, ref, sha, workflow")
    claims: dict[str, str | None] = {}
    for key in CLAIM_KEYS:
        value = claims_raw.get(key)
        if value in (None, "") and key in ("sha", "workflow"):
            claims[key] = None
            continue
        if not isinstance(value, str) or not CLAIM_RE.match(value):
            raise _bad(f"/definition/claims/{key}", "nom de revendication attendu")
        claims[key] = value
    jwks = raw.get("jwks")
    if not isinstance(jwks, dict) or set(jwks) != {"keys"} or not isinstance(jwks["keys"], list):
        raise _bad("/definition/jwks", 'jeu de clés JWKS attendu : {"keys": [...]}')
    if not 1 <= len(jwks["keys"]) <= 10:
        raise _bad("/definition/jwks", "entre 1 et 10 clés publiques")
    keys = []
    for i, key in enumerate(jwks["keys"]):
        base = f"/definition/jwks/keys/{i}"
        if not isinstance(key, dict):
            raise _bad(base, "clé JWK attendue")
        if PRIVATE_MEMBERS & set(key):
            raise _bad(base, "clé privée refusée : collez seulement les clés publiques", "private_key_refused")
        if key.get("kty") not in ("RSA", "EC", "OKP"):
            raise _bad(f"{base}/kty", "type de clé attendu : RSA, EC ou OKP")
        if not isinstance(key.get("kid"), str) or not KID_RE.match(key["kid"]):
            raise _bad(f"{base}/kid", "identifiant de clé (kid) requis")
        if key.get("use", "sig") != "sig":
            raise _bad(f"{base}/use", "clé de signature attendue")
        keys.append({k: v for k, v in key.items() if isinstance(v, str)})
    try:
        JsonWebKey.import_key_set({"keys": keys})
    except (JoseError, ValueError, TypeError) as exc:
        raise _bad("/definition/jwks", "clés publiques illisibles") from exc
    if len({k["kid"] for k in keys}) != len(keys):
        raise _bad("/definition/jwks", "identifiants de clé en double")
    return {
        "schema": ISSUER_SCHEMA,
        "title": title.strip(),
        "issuer": str(issuer).rstrip("/"),
        "audience": audience,
        "claims": claims,
        "jwks": {"keys": sorted(keys, key=lambda k: k["kid"])},
    }


def _dash(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for row in rows:
        for side in ("before", "after"):
            if row[side] is None:
                row[side] = "—"
    return rows


def key_digest(key: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(key)).hexdigest()[:12]


def compare_issuer(before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def add(field: str, label: str, b: Any, a: Any) -> None:
        if b is None and before is not None and a is None:
            return
        change = (
            "added"
            if before is None or (b is None and a is not None)
            else "removed"
            if a is None
            else ("unchanged" if b == a else "modified")
        )
        rows.append({"field": field, "label": label, "before": b, "after": a, "change": change})

    b = before or {}
    add("title", "Titre", b.get("title"), after["title"])
    add("issuer", "Émetteur", b.get("issuer"), after["issuer"])
    add("audience", "Audience", b.get("audience"), after["audience"])
    for key in CLAIM_KEYS:
        add(f"claims.{key}", f"Revendication « {key} »", (b.get("claims") or {}).get(key), after["claims"].get(key))
    old_keys = {k["kid"]: k for k in (b.get("jwks") or {}).get("keys", [])}
    new_keys = {k["kid"]: k for k in after["jwks"]["keys"]}
    for kid in sorted(set(old_keys) | set(new_keys)):
        bk, ak = old_keys.get(kid), new_keys.get(kid)
        rows.append(
            {
                "field": f"key.{kid}",
                "label": f"Clé {kid}",
                "before": f"{bk['kty']} · {key_digest(bk)}" if bk else None,
                "after": f"{ak['kty']} · {key_digest(ak)}" if ak else None,
                "change": "added"
                if bk is None
                else "removed"
                if ak is None
                else ("unchanged" if bk == ak else "modified"),
            }
        )
    return _dash(rows)


def _issuer_current(conn: Conn, slug: str) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT i.id AS issuer_id, i.slug, v.*, u.display_name AS author_name FROM ci_issuers i "
        "JOIN ci_issuer_versions v ON v.issuer_id = i.id LEFT JOIN users u ON u.id = v.created_by "
        "WHERE i.slug = %s ORDER BY v.version DESC LIMIT 1",
        (slug,),
    ).fetchone()


def issuers(conn: Conn) -> list[dict[str, Any]]:
    """Dernière version de chaque émetteur."""
    return conn.execute(
        "SELECT DISTINCT ON (i.slug) i.id AS issuer_id, i.slug, v.*, u.display_name AS author_name "
        "FROM ci_issuers i JOIN ci_issuer_versions v ON v.issuer_id = i.id LEFT JOIN users u ON u.id = v.created_by "
        "ORDER BY i.slug, v.version DESC"
    ).fetchall()


def issuer_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    d = row["definition"]
    return {
        "slug": row["slug"],
        "version": row["version"],
        "digest": row["digest"],
        "title": d["title"],
        "issuer": d["issuer"],
        "audience": d["audience"],
        "claims": d["claims"],
        "keys": [{"kid": k["kid"], "kty": k["kty"], "fingerprint": key_digest(k)} for k in d["jwks"]["keys"]],
        "definition": d,
        "reason": row["reason"],
        "created_at": row["created_at"].isoformat(timespec="seconds"),
        "author": row.get("author_name"),
    }


def preview_issuer(conn: Conn, principal: Principal, slug: Any, raw: Any) -> dict[str, Any]:
    require_admin(principal)
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        raise _bad("/slug", "identifiant attendu : lettres minuscules, chiffres et tirets")
    definition = validate_issuer(raw)
    cur = _issuer_current(conn, slug)
    rows = compare_issuer(cur["definition"] if cur else None, definition)
    return {
        "snapshot": issuer_view(cur),
        "rows": rows,
        "changed": sum(1 for r in rows if r["change"] != "unchanged"),
        "digest": digest(definition),
    }


def publish_issuer(
    conn: Conn, principal: Principal, slug: Any, raw: Any, *, reason: Any, expected_version: Any
) -> dict[str, Any]:
    require_admin(principal)
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        raise _bad("/slug", "identifiant attendu : lettres minuscules, chiffres et tirets")
    reason_s = str(reason or "").strip()
    if not reason_s or len(reason_s) > 500:
        raise _bad("/reason", "motif requis (500 caractères au plus)", "invalid_reason")
    definition = validate_issuer(raw)
    # Verrou consultatif : le rôle de l'API n'a pas le droit UPDATE exigé par SELECT … FOR UPDATE.
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"ci_issuer:{slug}",))
    issuer = conn.execute("SELECT * FROM ci_issuers WHERE slug = %s", (slug,)).fetchone()
    cur = _issuer_current(conn, slug) if issuer else None
    cur_no = cur["version"] if cur else 0
    if expected_version != cur_no:
        raise ApiError(
            409,
            "stale_snapshot",
            f"l'émetteur a changé depuis l'aperçu (version {cur_no}) : relisez la comparaison",
            details={"current_version": cur_no},
        )
    new_digest = digest(definition)
    if cur is not None and cur["digest"] == new_digest:
        raise ApiError(422, "no_change", "aucune différence avec la version courante")
    clash = [
        r["slug"] for r in issuers(conn) if r["slug"] != slug and r["definition"]["issuer"] == definition["issuer"]
    ]
    if clash:
        raise _bad("/definition/issuer", f"émetteur déjà déclaré sous « {clash[0]} »", "already_exists")
    if issuer is None:
        issuer = conn.execute(
            "INSERT INTO ci_issuers (id, slug, created_by) VALUES (%s, %s, %s) RETURNING *",
            (uuid7(), slug, principal.user_id),
        ).fetchone()
        assert issuer is not None
    rows = compare_issuer(cur["definition"] if cur else None, definition)
    row = conn.execute(
        "INSERT INTO ci_issuer_versions (id, issuer_id, version, digest, definition, reason, previous_version, "
        "previous_digest, snapshot, created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            issuer["id"],
            cur_no + 1,
            new_digest,
            Jsonb(definition),
            reason_s,
            cur_no or None,
            cur["digest"] if cur else None,
            Jsonb(cur["definition"]) if cur else None,
            principal.user_id,
        ),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="ci.issuer.publish",
        outcome="ok",
        targets={"issuer": slug, "version": row["version"], "digest": new_digest},
        policy_decision={"reason": reason_s, "changed": [r["field"] for r in rows if r["change"] != "unchanged"]},
    )
    return issuer_view({**row, "slug": slug}) or {}


# --- Confiance CI d'un projet -------------------------------------------------------------------


def _ref_ok(ref: str) -> bool:
    return bool(REF_RE.match(ref)) and "*" not in ref[:-1] and ".." not in ref


def validate_trust(raw: Any, *, issuer_slugs: set[str], env_slugs: set[str], app_slugs: set[str]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise _bad("/declaration", "objet attendu")
    _only(raw, {"schema", "trusts"}, "/declaration")
    if raw.get("schema", TRUST_SCHEMA) != TRUST_SCHEMA:
        raise _bad("/declaration/schema", "schéma inattendu")
    trusts_raw = raw.get("trusts") or []
    if not isinstance(trusts_raw, list) or len(trusts_raw) > 10:
        raise _bad("/declaration/trusts", "10 dépôts au plus")
    trusts = []
    seen: set[tuple[str, str]] = set()
    for i, t in enumerate(trusts_raw):
        base = f"/declaration/trusts/{i}"
        if not isinstance(t, dict):
            raise _bad(base, "objet attendu")
        _only(t, {"issuer", "repository", "refs", "environments", "apps"}, base)
        issuer = t.get("issuer")
        if issuer not in issuer_slugs:
            raise _bad(f"{base}/issuer", "émetteur CI non déclaré par l'administrateur", "issuer_unknown")
        repo = t.get("repository")
        if not isinstance(repo, str) or not REPO_RE.match(repo) or ".." in repo:
            raise _bad(f"{base}/repository", "dépôt attendu : propriétaire/nom")
        refs = t.get("refs")
        if not isinstance(refs, list) or not 1 <= len(refs) <= 10:
            raise _bad(f"{base}/refs", "entre 1 et 10 références")
        for j, ref in enumerate(refs):
            if not isinstance(ref, str) or not _ref_ok(ref) or ref in ("refs/heads/*", "refs/tags/*", "refs/*"):
                raise _bad(
                    f"{base}/refs/{j}",
                    "référence attendue : refs/heads/<branche> ou refs/tags/<préfixe>*, jamais toutes les branches",
                )
        envs = t.get("environments")
        if not isinstance(envs, list) or not envs:
            raise _bad(f"{base}/environments", "au moins un environnement, coché explicitement")
        for j, e in enumerate(envs):
            if e not in env_slugs:
                raise _bad(f"{base}/environments/{j}", "environnement inconnu dans ce projet")
        apps = t.get("apps")
        if not isinstance(apps, list) or not apps:
            raise _bad(f"{base}/apps", "au moins une application")
        for j, a in enumerate(apps):
            if a not in app_slugs:
                raise _bad(f"{base}/apps/{j}", "application inconnue dans ce projet")
        key = (issuer, repo.lower())
        if key in seen:
            raise _bad(f"{base}/repository", "dépôt déjà déclaré pour cet émetteur", "duplicate")
        seen.add(key)
        trusts.append(
            {
                "issuer": issuer,
                "repository": repo,
                "refs": sorted(set(refs)),
                "environments": sorted(set(envs)),
                "apps": sorted(set(apps)),
            }
        )
    trusts.sort(key=lambda x: (str(x["issuer"]), str(x["repository"]).lower()))
    return {"schema": TRUST_SCHEMA, "trusts": trusts}


def trust_rows(declaration: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [
        {
            "key": f"{t['issuer']}:{t['repository'].lower()}",
            "issuer": t["issuer"],
            "repository": t["repository"],
            "refs": t["refs"],
            "environments": t["environments"],
            "apps": t["apps"],
        }
        for t in (declaration or {}).get("trusts", [])
    ]


def _trust_line(t: dict[str, Any]) -> str:
    return f"{', '.join(t['refs'])} → {', '.join(t['apps'])} · {', '.join(t['environments'])}"


def compare_trust(before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    old = {r["key"]: r for r in trust_rows(before)}
    new = {r["key"]: r for r in trust_rows(after)}
    rows = []
    for key in sorted(set(old) | set(new)):
        b, a = old.get(key), new.get(key)
        ref = a or b
        assert ref is not None
        rows.append(
            {
                "field": key,
                "label": f"{ref['repository']} ({ref['issuer']})",
                "before": _trust_line(b) if b else None,
                "after": _trust_line(a) if a else None,
                "change": "added"
                if b is None
                else "removed"
                if a is None
                else ("unchanged" if _trust_line(b) == _trust_line(a) else "modified"),
            }
        )
    return _dash(rows)


def _scope(conn: Conn, project: dict[str, Any]) -> dict[str, set[str]]:
    from ..apps import list_apps

    return {
        "issuer_slugs": {r["slug"] for r in issuers(conn)},
        "env_slugs": {e["slug"] for e in projects.environments(conn, project["id"])},
        "app_slugs": {a["slug"] for a in list_apps(conn, project["id"])},
    }


def current(conn: Conn, project_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_ci_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.project_id = %s ORDER BY v.version DESC LIMIT 1",
        (project_id,),
    ).fetchone()


def get_version(conn: Conn, project_id: UUID, version: int) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_ci_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.project_id = %s AND v.version = %s",
        (project_id, version),
    ).fetchone()


def list_versions(conn: Conn, project_id: UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_ci_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.project_id = %s ORDER BY v.version DESC",
        (project_id,),
    ).fetchall()


def version_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "version": row["version"],
        "digest": row["digest"],
        "declaration": row["declaration"],
        "trusts": trust_rows(row["declaration"]),
        "reason": row["reason"],
        "previous_version": row.get("previous_version"),
        "restored_from": row.get("restored_from"),
        "created_at": row["created_at"].isoformat(timespec="seconds"),
        "author": row.get("author_name"),
    }


def preview(conn: Conn, principal: Principal, project: dict[str, Any], raw: Any) -> dict[str, Any]:
    from ..apps import require_editor

    require_editor(principal, project)
    declaration = validate_trust(raw, **_scope(conn, project))
    cur = current(conn, project["id"])
    rows = compare_trust(cur["declaration"] if cur else None, declaration)
    return {
        "snapshot": version_view(cur),
        "rows": rows,
        "changed": sum(1 for r in rows if r["change"] != "unchanged"),
        "digest": digest(declaration),
    }


def publish(
    conn: Conn,
    principal: Principal,
    project: dict[str, Any],
    raw: Any,
    *,
    reason: Any,
    expected_version: Any,
    restored_from: int | None = None,
) -> dict[str, Any]:
    from ..apps import require_editor

    require_editor(principal, project)
    if principal.is_service:
        raise ApiError(403, "service_identity_forbidden", "une identité de service ne modifie pas la confiance CI")
    reason_s = str(reason or "").strip()
    if not reason_s or len(reason_s) > 500:
        raise _bad("/reason", "motif requis (500 caractères au plus)", "invalid_reason")
    declaration = validate_trust(raw, **_scope(conn, project))
    conn.execute("SELECT id FROM projects WHERE id = %s FOR UPDATE", (project["id"],))
    cur = current(conn, project["id"])
    cur_no = cur["version"] if cur else 0
    if expected_version != cur_no:
        raise ApiError(
            409,
            "stale_snapshot",
            f"la confiance CI a changé depuis l'aperçu (version {cur_no}) : relisez la comparaison",
            details={"current_version": cur_no},
        )
    new_digest = digest(declaration)
    if cur is not None and cur["digest"] == new_digest:
        raise ApiError(422, "no_change", "aucune différence avec la version courante")
    rows = compare_trust(cur["declaration"] if cur else None, declaration)
    row = conn.execute(
        "INSERT INTO project_ci_versions (id, project_id, version, digest, declaration, reason, previous_version, "
        "previous_digest, snapshot, restored_from, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            project["id"],
            cur_no + 1,
            new_digest,
            Jsonb(declaration),
            reason_s,
            cur_no or None,
            cur["digest"] if cur else None,
            Jsonb(cur["declaration"]) if cur else None,
            restored_from,
            principal.user_id,
        ),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="ci.trust.restore" if restored_from else "ci.trust.publish",
        outcome="ok",
        project_id=project["id"],
        targets={"version": row["version"], "digest": new_digest, "previous_digest": row["previous_digest"]},
        policy_decision={"reason": reason_s, "changed": [r["field"] for r in rows if r["change"] != "unchanged"]},
    )
    return row


def restore(
    conn: Conn, principal: Principal, project: dict[str, Any], version: Any, *, reason: Any, expected_version: Any
) -> dict[str, Any]:
    if not isinstance(version, int) or isinstance(version, bool):
        raise _bad("/version", "numéro de version attendu")
    old = get_version(conn, project["id"], version)
    if old is None:
        raise ApiError(404, "not_found", f"version {version} introuvable")
    return publish(
        conn,
        principal,
        project,
        old["declaration"],
        reason=reason,
        expected_version=expected_version,
        restored_from=version,
    )


def schema_view(conn: Conn, project: dict[str, Any]) -> dict[str, Any]:
    from ..apps import list_apps

    return {
        "steps": TRUST_STEPS,
        "issuers": [
            {"slug": r["slug"], "title": r["definition"]["title"], "issuer": r["definition"]["issuer"]}
            for r in issuers(conn)
        ],
        "environments": [
            {"slug": e["slug"], "name": e["name"], "kind": e["kind"]}
            for e in projects.environments(conn, project["id"])
        ],
        "apps": [{"slug": a["slug"]} for a in list_apps(conn, project["id"])],
    }
