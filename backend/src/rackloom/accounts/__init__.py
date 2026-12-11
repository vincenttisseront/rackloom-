"""Accès Linux d'un projet et comptes de service (ADR-0022, DP11, DP12).

La déclaration d'accès ne contient que du besoin : qui accède (un rôle du projet, donc les groupes
de l'annuaire qui le donnent, ou une personne membre du projet), à quel niveau (lecture,
exploitation, administration), dans quels environnements, et quels comptes de service le projet
attend. Identifiants, UID, groupes, règles sudo et principaux SSH sont choisis par le résolveur
(`resolver.accounts`). Un champ technique est refusé (422 `locked_field`).

Chaque publication crée une version immuable, avec l'instantané de la version remplacée et la
comparaison avant / après ; revenir en arrière crée une nouvelle version.
"""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from .. import audit, projects
from ..canonical import digest
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..identity.authz import Principal
from ..ids import uuid7
from ..resolver.accounts import LEVEL_LABELS, LEVELS

SCHEMA = "rackloom.linux-access-declaration/v1"
ROLES = {"operator": "Opérateurs", "approver": "Approbateurs", "auditor": "Auditeurs"}
SA_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,15}$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}$")
TECHNICAL_KEYS = {
    "login", "username", "uid", "gid", "group", "groups", "sudo", "sudoers", "shell", "home", "principals",
    "ssh_key", "public_key", "authorized_keys", "password", "password_hash", "host", "hosts", "ip", "address",
    "command", "commands", "ansible_user", "become",
}  # fmt: skip
GRANT_KEYS = {"subject", "level", "environments"}
SA_KEYS = {"name", "purpose", "environments", "data_dir", "credential"}
MAX_GRANTS, MAX_SERVICE_ACCOUNTS = 50, 20

STEPS = [
    {
        "id": "personnes",
        "title": "Qui accède",
        "help": [
            "Choisissez un rôle du projet (les membres viennent de l'annuaire par ses groupes) ou une personne "
            "déjà membre du projet. Rackloom en déduit l'identifiant Linux : jamais de saisie libre.",
            "Lecture : connexion sans droit d'administration. Exploitation : en plus, état, journal et "
            "redémarrage des services du template. Administration : sudo complet, seulement si la politique "
            "de l'environnement l'autorise.",
            "Sans environnement coché, l'accès vaut partout sauf en production : la production se demande "
            "explicitement.",
        ],
    },
    {
        "id": "services",
        "title": "Comptes de service",
        "help": [
            "Un compte de service exécute un traitement (sauvegarde, batch, agent). Il n'a ni shell ni "
            "connexion SSH, et aucun droit sudo.",
            "Si le traitement a besoin d'un secret, cochez « Secret scellé » : vous le scellez ensuite dans "
            "Rackloom, seul le worker le dépose sur la machine, lisible par ce compte uniquement.",
        ],
    },
    {
        "id": "verifier",
        "title": "Vérifier et publier",
        "help": [
            "Comparez la déclaration en service (instantané figé) et la nouvelle. Publier ne touche aucune "
            "machine : l'application est une demande approuvée, machine par machine.",
        ],
    },
]


def _bad(field: str, message: str, code: str = "invalid_value") -> ApiError:
    return ApiError(422, code, message, field=field)


def _check_keys(raw: dict[str, Any], allowed: set[str], base: str) -> None:
    for key in raw:
        if key in TECHNICAL_KEYS:
            raise _bad(f"{base}/{key}", "valeur technique choisie par Rackloom : non modifiable", "locked_field")
        if key not in allowed:
            raise _bad(f"{base}/{key}", "champ inconnu", "unknown_field")


def _envs(raw: Any, field: str, env_slugs: set[str]) -> list[str]:
    if raw in (None, []):
        return []
    if not isinstance(raw, list) or len(raw) > 10:
        raise _bad(field, "liste d'environnements attendue")
    out = []
    for i, slug in enumerate(raw):
        if not isinstance(slug, str) or slug not in env_slugs:
            raise _bad(f"{field}/{i}", "environnement inconnu dans ce projet")
        if slug not in out:
            out.append(slug)
    return sorted(out)


def validate(raw: Any, *, env_slugs: set[str], member_emails: set[str]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise _bad("/declaration", "objet attendu")
    _check_keys(raw, {"schema", "grants", "service_accounts"}, "")
    if raw.get("schema", SCHEMA) != SCHEMA:
        raise _bad("/schema", f"schéma attendu : {SCHEMA}")
    grants_raw = raw.get("grants") or []
    sas_raw = raw.get("service_accounts") or []
    if not isinstance(grants_raw, list) or len(grants_raw) > MAX_GRANTS:
        raise _bad("/grants", f"liste attendue ({MAX_GRANTS} au plus)")
    if not isinstance(sas_raw, list) or len(sas_raw) > MAX_SERVICE_ACCOUNTS:
        raise _bad("/service_accounts", f"liste attendue ({MAX_SERVICE_ACCOUNTS} au plus)")
    grants = []
    seen_subjects = set()
    for i, g in enumerate(grants_raw):
        base = f"/grants/{i}"
        if not isinstance(g, dict):
            raise _bad(base, "objet attendu")
        _check_keys(g, GRANT_KEYS, base)
        subject = g.get("subject")
        if not isinstance(subject, dict):
            raise _bad(f"{base}/subject", "qui accède : rôle du projet ou personne", "missing_field")
        _check_keys(subject, {"kind", "ref"}, f"{base}/subject")
        kind, ref = subject.get("kind"), subject.get("ref")
        if kind == "role":
            if ref not in ROLES:
                raise _bad(f"{base}/subject/ref", "rôle du projet attendu (opérateurs, approbateurs, auditeurs)")
        elif kind == "user":
            if not isinstance(ref, str) or not EMAIL_RE.match(ref):
                raise _bad(f"{base}/subject/ref", "adresse e-mail d'un membre du projet attendue")
            ref = ref.strip().lower()
            if ref not in member_emails:
                raise _bad(f"{base}/subject/ref", "cette personne n'est pas membre du projet", "subject_unknown")
        else:
            raise _bad(f"{base}/subject/kind", "« role » ou « user » attendu")
        level = g.get("level")
        if level not in LEVELS:
            raise _bad(f"{base}/level", "niveau attendu : lecture, exploitation ou administration")
        envs = _envs(g.get("environments"), f"{base}/environments", env_slugs)
        key = (kind, ref, tuple(envs))
        if key in seen_subjects:
            raise _bad(base, "ce sujet a déjà un accès pour ces environnements", "duplicate")
        seen_subjects.add(key)
        grants.append({"subject": {"kind": kind, "ref": ref}, "level": level, "environments": envs})
    service_accounts = []
    names = set()
    for i, sa in enumerate(sas_raw):
        base = f"/service_accounts/{i}"
        if not isinstance(sa, dict):
            raise _bad(base, "objet attendu")
        _check_keys(sa, SA_KEYS, base)
        name = sa.get("name")
        if not isinstance(name, str) or not SA_NAME_RE.match(name):
            raise _bad(f"{base}/name", "nom court en minuscules (lettres, chiffres, -), 2 à 16 caractères")
        if name in names:
            raise _bad(f"{base}/name", "nom déjà utilisé", "duplicate")
        names.add(name)
        purpose = sa.get("purpose")
        if not isinstance(purpose, str) or not purpose.strip() or len(purpose) > 120:
            raise _bad(f"{base}/purpose", "à quoi sert ce compte (120 caractères au plus)", "missing_field")
        for flag in ("data_dir", "credential"):
            if not isinstance(sa.get(flag, False), bool):
                raise _bad(f"{base}/{flag}", "oui ou non attendu")
        service_accounts.append(
            {
                "name": name,
                "purpose": purpose.strip(),
                "environments": _envs(sa.get("environments"), f"{base}/environments", env_slugs),
                "data_dir": bool(sa.get("data_dir", False)),
                "credential": bool(sa.get("credential", False)),
            }
        )
    grants.sort(key=lambda g: (g["subject"]["kind"], g["subject"]["ref"], g["environments"]))
    service_accounts.sort(key=lambda s: str(s["name"]))
    return {"schema": SCHEMA, "grants": grants, "service_accounts": service_accounts}


# --- Présentation ----------------------------------------------------------------------------


def subject_label(subject: dict[str, Any]) -> str:
    if subject["kind"] == "role":
        return f"{ROLES.get(subject['ref'], subject['ref'])} du projet"
    return subject["ref"]


def _env_label(envs: list[str]) -> str:
    return ", ".join(envs) if envs else "tous sauf production"


def grant_rows(declaration: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [
        {
            "key": f"{g['subject']['kind']}:{g['subject']['ref']}:{','.join(g['environments'])}",
            "subject": subject_label(g["subject"]),
            "subject_kind": g["subject"]["kind"],
            "level": g["level"],
            "level_label": LEVEL_LABELS[g["level"]],
            "environments": _env_label(g["environments"]),
        }
        for g in (declaration or {}).get("grants") or []
    ]


def service_rows(declaration: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [
        {
            "key": sa["name"],
            "name": sa["name"],
            "purpose": sa["purpose"],
            "environments": _env_label(sa["environments"]),
            "data_dir": sa["data_dir"],
            "credential": sa["credential"],
        }
        for sa in (declaration or {}).get("service_accounts") or []
    ]


def _line(kind: str, row: dict[str, Any]) -> str:
    if kind == "grant":
        return f"{row['level_label']} · {row['environments']}"
    extras = [x for x, on in (("données", row["data_dir"]), ("secret scellé", row["credential"])) if on]
    return f"{row['purpose']} · {row['environments']}" + (f" · {', '.join(extras)}" if extras else "")


def compare(before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    """Avant / après, ligne par ligne : accès par sujet, comptes de service par nom."""
    rows = []
    for kind, fn, label_key in (("grant", grant_rows, "subject"), ("service", service_rows, "name")):
        old = {r["key"]: r for r in fn(before)}
        new = {r["key"]: r for r in fn(after)}
        for key in list(new) + [k for k in old if k not in new]:
            o, n = old.get(key), new.get(key)
            ov = _line(kind, o) if o else "—"
            nv = _line(kind, n) if n else "—"
            change = "added" if o is None else "removed" if n is None else ("unchanged" if ov == nv else "modified")
            label = (n or o or {})[label_key]
            rows.append(
                {
                    "field": f"{kind}:{key}",
                    "label": ("Accès : " if kind == "grant" else "Compte de service : ") + label,
                    "before": ov,
                    "after": nv,
                    "change": change,
                }
            )
    return rows


def schema_view(conn: Conn, project: dict[str, Any]) -> dict[str, Any]:
    envs = projects.environments(conn, project["id"])
    return {
        "steps": STEPS,
        "levels": [{"value": k, "label": LEVEL_LABELS[k]} for k in LEVELS],
        "roles": [{"value": k, "label": v} for k, v in ROLES.items()],
        "environments": [{"slug": e["slug"], "name": e["name"], "kind": e["kind"]} for e in envs],
        "members": [
            {"email": m["email"], "display_name": m["display_name"]} for m in projects.members(conn, project["id"])
        ],
    }


# --- Membres ---------------------------------------------------------------------------------


def members_for(conn: Conn, project_id: UUID, environment_id: UUID) -> list[dict[str, Any]]:
    """Membres humains actifs du projet et leurs rôles valables dans l'environnement."""
    rows = conn.execute(
        """
        SELECT u.id AS user_id, u.email, u.display_name, u.directory_login, u.provisioned_by,
               array_agg(DISTINCT rb.role) AS roles
        FROM role_bindings rb JOIN users u ON u.id = rb.user_id
        WHERE rb.project_id = %s AND rb.revoked_at IS NULL AND u.status = 'active'
          AND COALESCE(u.kind, 'human') <> 'service'
          AND (rb.environment_id IS NULL OR rb.environment_id = %s)
        GROUP BY u.id ORDER BY u.email
        """,
        (project_id, environment_id),
    ).fetchall()
    return [dict(r, roles=list(r["roles"] or [])) for r in rows]


# --- Versions --------------------------------------------------------------------------------


def current(conn: Conn, project_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_access_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.project_id = %s ORDER BY v.version DESC LIMIT 1",
        (project_id,),
    ).fetchone()


def get_version(conn: Conn, project_id: UUID, version: int) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM project_access_versions WHERE project_id = %s AND version = %s", (project_id, version)
    ).fetchone()


def list_versions(conn: Conn, project_id: UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_access_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.project_id = %s ORDER BY v.version DESC",
        (project_id,),
    ).fetchall()


def _validate_for(conn: Conn, project: dict[str, Any], raw: Any) -> dict[str, Any]:
    env_slugs = {e["slug"] for e in projects.environments(conn, project["id"])}
    emails = {str(m["email"]).lower() for m in projects.members(conn, project["id"])}
    return validate(raw, env_slugs=env_slugs, member_emails=emails)


def preview(conn: Conn, principal: Principal, project: dict[str, Any], raw: Any) -> dict[str, Any]:
    from ..apps import require_editor

    require_editor(principal, project)
    declaration = _validate_for(conn, project, raw)
    cur = current(conn, project["id"])
    rows = compare(cur["declaration"] if cur else None, declaration)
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
    reason: str,
    expected_version: int | None,
    restored_from: int | None = None,
) -> dict[str, Any]:
    from ..apps import require_editor

    require_editor(principal, project)
    reason = (reason or "").strip()
    if not reason or len(reason) > 500:
        raise _bad("/reason", "motif requis (500 caractères au plus)", "invalid_reason")
    declaration = _validate_for(conn, project, raw)
    conn.execute("SELECT id FROM projects WHERE id = %s FOR UPDATE", (project["id"],))
    cur = current(conn, project["id"])
    cur_no = cur["version"] if cur else 0
    if expected_version is None or expected_version != cur_no:
        raise ApiError(
            409,
            "stale_snapshot",
            f"l'accès du projet a changé depuis l'aperçu (version {cur_no}) : relisez la comparaison",
            details={"current_version": cur_no},
        )
    new_digest = digest(declaration)
    if cur is not None and cur["digest"] == new_digest:
        raise ApiError(422, "no_change", "aucune différence avec la version courante")
    rows = compare(cur["declaration"] if cur else None, declaration)
    row = conn.execute(
        "INSERT INTO project_access_versions (id, project_id, version, digest, declaration, reason, "
        "previous_version, previous_digest, snapshot, restored_from, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            project["id"],
            cur_no + 1,
            new_digest,
            Jsonb(declaration),
            reason,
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
        action="access.version.restore" if restored_from else "access.version.publish",
        outcome="ok",
        project_id=project["id"],
        targets={"version": row["version"], "digest": new_digest, "previous_digest": row["previous_digest"]},
        policy_decision={"reason": reason, "changed": [r["field"] for r in rows if r["change"] != "unchanged"]},
    )
    return row


def restore(
    conn: Conn,
    principal: Principal,
    project: dict[str, Any],
    version: int,
    *,
    reason: str,
    expected_version: int | None,
) -> dict[str, Any]:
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


def version_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    declaration = row["declaration"]
    return {
        "version": row["version"],
        "digest": row["digest"],
        "declaration": declaration,
        "grants": grant_rows(declaration),
        "service_accounts": service_rows(declaration),
        "reason": row["reason"],
        "previous_version": row.get("previous_version"),
        "restored_from": row.get("restored_from"),
        "created_at": row["created_at"].isoformat(timespec="seconds"),
        "author": row.get("author_name"),
    }
