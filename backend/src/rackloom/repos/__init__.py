"""DP14 (ADR-0022) : dépôts GitHub standardisés.

Trois objets, chacun montré avec son instantané avant modification :
- les gabarits de dépôt, versions immuables du catalogue (`catalog/repos/<slug>/<version>/repo.yaml`) ;
- les organisations GitHub autorisées (administrateur, déclaration versionnée) ;
- le dossier de dépôts d'un projet (besoin : nom, organisation autorisée, gabarit, application,
  environnement de livraison), versionné, avec retour à une version.

Le résolveur (`resolver/repos.py`) en tire les réglages et les fichiers du dépôt avec leur
provenance. La création sur GitHub est non disponible tant que l'accès de l'appliance à GitHub
(GitHub App et périmètre) n'est pas défini : le dossier rendu se télécharge et se relit.
"""

from __future__ import annotations

import gzip
import io
import re
import tarfile
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml

from .. import audit, projects
from ..canonical import digest
from ..config import get_settings
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..identity.authz import Principal, require_admin
from ..ids import uuid7
from ..resolver import repos as resolver

TEMPLATE_SCHEMA = "rackloom.repo-template/v1"
GITHUB_ISSUER = "https://token.actions.githubusercontent.com"
SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,40}$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,99}$")
ORG_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
FILE_PATH_RE = re.compile(r"^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+){0,4}$")
TEMPLATE_KEYS = {"schema", "slug", "version", "title", "description", "settings", "files"}
SETTING_KEYS = {"visibility", "default_branch", "merge_methods", "delete_branch_on_merge", "protection"}
PROTECTION_KEYS = set(resolver.PROTECTION_LABELS)
ENTRY_KEYS = {"name", "organization", "template", "app", "environment"}
TECHNICAL_KEYS = {
    "visibility",
    "default_branch",
    "protection",
    "branch_protection",
    "files",
    "workflow",
    "workflows",
    "webhooks",
    "secrets",
    "token",
    "collaborators",
    "teams",
    "permissions",
    "settings",
    "registry",
    "audience",
    "url",
}
CREATION = {
    "available": False,
    "label": "Création sur GitHub non disponible",
    "reason": (
        "L'accès de l'appliance à GitHub (GitHub App limitée à la création et au réglage des dépôts) reste à "
        "définir. Le dossier rendu se télécharge ; une fois l'accès défini, la création passera par une demande "
        "approuvée."
    ),
}
STEPS = [
    {
        "id": "depot",
        "title": "Dépôt",
        "help": [
            "Nommez le dépôt et choisissez son organisation parmi celles autorisées par l'administrateur.",
            "Le nom reste en minuscules ; Rackloom ne crée jamais de dépôt public.",
        ],
    },
    {
        "id": "livraison",
        "title": "Gabarit et livraison",
        "help": [
            "Le gabarit fixe les réglages (branche protégée, revue, contrôles) et les fichiers du dépôt.",
            "Choisissez l'application construite et l'environnement où la CI propose ses livraisons.",
            "La production n'est jamais proposée par défaut : elle se choisit explicitement.",
        ],
    },
    {
        "id": "verifier",
        "title": "Vérifier et publier",
        "help": ["Comparez avec le dossier en vigueur, figé ci-contre, puis publiez une nouvelle version."],
    },
]


def _bad(field: str, message: str, code: str = "invalid_value") -> ApiError:
    return ApiError(422, code, message, field=field)


# --- Gabarits ------------------------------------------------------------------------------------


class TemplateInvalid(Exception):
    pass


def check_template(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or raw.get("schema") != TEMPLATE_SCHEMA:
        raise TemplateInvalid(f"schéma {TEMPLATE_SCHEMA} attendu")
    unknown = sorted(set(raw) - TEMPLATE_KEYS)
    if unknown:
        raise TemplateInvalid(f"clé inconnue : {unknown[0]}")
    if not SLUG_RE.match(str(raw.get("slug"))) or not VERSION_RE.match(str(raw.get("version"))):
        raise TemplateInvalid("slug ou version invalide")
    if not isinstance(raw.get("title"), str) or not raw["title"].strip():
        raise TemplateInvalid("titre requis")
    settings = raw.get("settings")
    if not isinstance(settings, dict) or set(settings) - SETTING_KEYS:
        raise TemplateInvalid("réglages inconnus")
    if settings.get("visibility") not in ("private", "internal"):
        raise TemplateInvalid("un gabarit Rackloom ne crée que des dépôts privés ou internes")
    protection = settings.get("protection")
    if not isinstance(protection, dict) or set(protection) - PROTECTION_KEYS:
        raise TemplateInvalid("protection de branche attendue")
    if protection.get("allow_force_pushes") or protection.get("allow_deletions"):
        raise TemplateInvalid("poussée forcée et suppression de la branche protégée interdites")
    if not isinstance(protection.get("required_reviews"), int) or not 1 <= protection["required_reviews"] <= 6:
        raise TemplateInvalid("au moins une approbation requise")
    files = raw.get("files")
    if not isinstance(files, list) or not 1 <= len(files) <= 20:
        raise TemplateInvalid("entre 1 et 20 fichiers")
    seen = set()
    for spec in files:
        if not isinstance(spec, dict) or set(spec) - {"path", "title", "content"}:
            raise TemplateInvalid("fichier attendu : path, title, content")
        path = spec.get("path")
        if not isinstance(path, str) or not FILE_PATH_RE.match(path) or ".." in path or path in seen:
            raise TemplateInvalid(f"chemin de fichier invalide : {path}")
        seen.add(path)
        content = spec.get("content")
        if not isinstance(content, str) or len(content.encode("utf-8")) > 32 * 1024:
            raise TemplateInvalid(f"{path} : contenu texte de 32 Kio au plus")
        unknown_ph = resolver.placeholders_in(content) - set(resolver.PLACEHOLDERS)
        if unknown_ph:
            raise TemplateInvalid(f"{path} : repère inconnu [[{sorted(unknown_ph)[0]}]]")
    return dict(raw)


def load_catalog(conn: Conn, catalog_dir: Path) -> dict[str, int]:
    """Charge `catalog/repos`. Idempotent ; refuse une version déjà chargée dont le contenu a changé."""
    root = catalog_dir / "repos"
    counts = {"loaded": 0, "unchanged": 0}
    if not root.is_dir():
        return counts
    for path in sorted(root.glob("*/*/repo.yaml")):
        with path.open(encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)
        try:
            body = check_template(raw)
        except TemplateInvalid as exc:
            raise TemplateInvalid(f"{path.parent.parent.name}/{path.parent.name} : {exc}") from exc
        if body["slug"] != path.parent.parent.name or body["version"] != path.parent.name:
            raise TemplateInvalid(f"{path} : slug ou version incohérents avec le chemin")
        dig = digest(body)
        row = conn.execute(
            "SELECT digest FROM repo_templates WHERE slug = %s AND version = %s", (body["slug"], body["version"])
        ).fetchone()
        if row is not None:
            if row["digest"] != dig:
                raise TemplateInvalid(
                    f"{body['slug']}@{body['version']} : version déjà chargée avec un autre contenu "
                    "(un gabarit chargé est immuable : créez une nouvelle version)"
                )
            counts["unchanged"] += 1
            continue
        conn.execute(
            "INSERT INTO repo_templates (id, slug, version, title, body, digest) VALUES (%s, %s, %s, %s, %s, %s)",
            (uuid7(), body["slug"], body["version"], body["title"], Jsonb(body), dig),
        )
        counts["loaded"] += 1
    return counts


def templates(conn: Conn) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM repo_templates").fetchall()
    return sorted(rows, key=lambda r: (r["slug"], tuple(int(p) for p in r["version"].split("."))))


def template_view(row: dict[str, Any]) -> dict[str, Any]:
    body = row["body"]
    return {
        "ref": f"{row['slug']}@{row['version']}",
        "slug": row["slug"],
        "version": row["version"],
        "title": row["title"],
        "description": body.get("description") or "",
        "digest": row["digest"],
        "settings": resolver.settings_rows(body),
        "files": [{"path": f["path"], "title": f.get("title") or f["path"]} for f in body["files"]],
    }


def _template(conn: Conn, ref: str) -> dict[str, Any] | None:
    slug, _, version = ref.partition("@")
    return conn.execute("SELECT * FROM repo_templates WHERE slug = %s AND version = %s", (slug, version)).fetchone()


# --- Organisations GitHub autorisées (administrateur) --------------------------------------------


def validate_settings(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or set(raw) - {"organizations"}:
        raise _bad("/settings", "seul « organizations » est attendu", "unknown_field")
    orgs = raw.get("organizations")
    if not isinstance(orgs, list) or not 1 <= len(orgs) <= 10:
        raise _bad("/settings/organizations", "entre 1 et 10 organisations")
    out: list[str] = []
    for i, org in enumerate(orgs):
        if not isinstance(org, str) or not ORG_RE.match(org.strip()):
            raise _bad(f"/settings/organizations/{i}", "nom d'organisation GitHub attendu (lettres, chiffres, -)")
        if org.strip().lower() in {o.lower() for o in out}:
            raise _bad(f"/settings/organizations/{i}", f"{org} déclarée deux fois")
        out.append(org.strip())
    return {"organizations": sorted(out, key=str.lower)}


def settings_current(conn: Conn) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM github_settings_versions v "
        "LEFT JOIN users u ON u.id = v.created_by ORDER BY v.version DESC LIMIT 1"
    ).fetchone()


def organizations(conn: Conn) -> list[str]:
    cur = settings_current(conn)
    return list((cur or {}).get("settings", {}).get("organizations") or [])


def compare_settings(before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    old = {o.lower(): o for o in (before or {}).get("organizations") or []}
    new = {o.lower(): o for o in after.get("organizations") or []}
    rows = []
    for key in sorted(old.keys() | new.keys()):
        change = "unchanged" if key in old and key in new else "added" if key in new else "removed"
        rows.append(
            {
                "field": f"organization:{key}",
                "label": f"Organisation {new.get(key) or old.get(key)}",
                "before": old.get(key) or "—",
                "after": new.get(key) or "—",
                "change": change,
            }
        )
    return rows


def settings_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "version": row["version"],
        "digest": row["digest"],
        "settings": row["settings"],
        "reason": row["reason"],
        "created_at": row["created_at"].isoformat(timespec="seconds"),
        "author": row.get("author_name"),
    }


def preview_settings(conn: Conn, principal: Principal, raw: Any) -> dict[str, Any]:
    require_admin(principal)
    settings = validate_settings(raw)
    cur = settings_current(conn)
    rows = compare_settings(cur["settings"] if cur else None, settings)
    return {
        "snapshot": settings_view(cur),
        "rows": rows,
        "changed": sum(1 for r in rows if r["change"] != "unchanged"),
        "digest": digest(settings),
    }


def publish_settings(
    conn: Conn, principal: Principal, raw: Any, *, reason: Any, expected_version: Any
) -> dict[str, Any]:
    require_admin(principal)
    reason_s = str(reason or "").strip()
    if not reason_s or len(reason_s) > 500:
        raise _bad("/reason", "motif requis (500 caractères au plus)", "invalid_reason")
    settings = validate_settings(raw)
    # Verrou consultatif : le rôle de l'API n'a pas le droit exigé par LOCK TABLE.
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('github_settings'))")
    cur = settings_current(conn)
    cur_no = cur["version"] if cur else 0
    if expected_version != cur_no:
        raise ApiError(
            409,
            "stale_snapshot",
            f"les organisations autorisées ont changé (version {cur_no}) : relisez la comparaison",
            details={"current_version": cur_no},
        )
    new_digest = digest(settings)
    if cur is not None and cur["digest"] == new_digest:
        raise ApiError(422, "no_change", "aucune différence avec la version courante")
    rows = compare_settings(cur["settings"] if cur else None, settings)
    row = conn.execute(
        "INSERT INTO github_settings_versions (id, version, digest, settings, reason, previous_version, "
        "previous_digest, snapshot, created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            cur_no + 1,
            new_digest,
            Jsonb(settings),
            reason_s,
            cur_no or None,
            cur["digest"] if cur else None,
            Jsonb(cur["settings"]) if cur else None,
            principal.user_id,
        ),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="github.settings.publish",
        outcome="ok",
        targets={"version": row["version"], "digest": new_digest, "previous_digest": row["previous_digest"]},
        policy_decision={"reason": reason_s, "changed": [r["label"] for r in rows if r["change"] != "unchanged"]},
    )
    return row


# --- Dossier de dépôts d'un projet ---------------------------------------------------------------


def _scope(conn: Conn, project: dict[str, Any]) -> dict[str, Any]:
    from ..apps import list_apps

    return {
        "orgs": organizations(conn),
        "templates": {f"{r['slug']}@{r['version']}" for r in templates(conn)},
        "apps": {a["slug"] for a in list_apps(conn, project["id"])},
        "envs": {e["slug"] for e in projects.environments(conn, project["id"])},
    }


def validate(raw: Any, *, orgs: list[str], templates: set[str], apps: set[str], envs: set[str]) -> dict[str, Any]:
    if not isinstance(raw, dict) or set(raw) - {"repositories"}:
        raise _bad("/declaration", "seul « repositories » est attendu", "unknown_field")
    items = raw.get("repositories")
    if not isinstance(items, list) or len(items) > 5:
        raise _bad("/declaration/repositories", "5 dépôts au plus")
    by_lower = {o.lower(): o for o in orgs}
    out: list[dict[str, Any]] = []
    for i, item in enumerate(items):
        base = f"/declaration/repositories/{i}"
        if not isinstance(item, dict):
            raise _bad(base, "dépôt attendu")
        for key in item:
            if key in TECHNICAL_KEYS:
                raise _bad(f"{base}/{key}", f"« {key} » est fixé par le gabarit ou par Rackloom", "locked_field")
            if key not in ENTRY_KEYS:
                raise _bad(f"{base}/{key}", f"champ « {key} » refusé", "unknown_field")
        name = item.get("name")
        if not isinstance(name, str) or not NAME_RE.match(name) or name.endswith(".git"):
            raise _bad(f"{base}/name", "nom en minuscules (lettres, chiffres, . _ -), 100 caractères au plus")
        org = item.get("organization")
        if not isinstance(org, str) or org.lower() not in by_lower:
            raise _bad(
                f"{base}/organization", "organisation non autorisée par l'administrateur", "organization_not_allowed"
            )
        template = item.get("template")
        if template not in templates:
            raise _bad(f"{base}/template", "gabarit inconnu", "template_unknown")
        app = item.get("app")
        if app not in apps:
            raise _bad(f"{base}/app", "application non définie dans le projet", "app_not_defined")
        env = item.get("environment")
        if env not in envs:
            raise _bad(f"{base}/environment", "environnement du projet attendu, choisi explicitement")
        entry = {
            "name": name,
            "organization": by_lower[org.lower()],
            "template": template,
            "app": app,
            "environment": env,
        }
        if any(e["name"] == name and e["organization"] == entry["organization"] for e in out):
            raise _bad(f"{base}/name", f"{entry['organization']}/{name} déclaré deux fois")
        out.append(entry)
    return {"repositories": out}


def _line(e: dict[str, Any]) -> str:
    return f"gabarit {e['template']}, application {e['app']}, livraison en {e['environment']}"


def compare(before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    old = {f"{e['organization']}/{e['name']}": e for e in (before or {}).get("repositories") or []}
    new = {f"{e['organization']}/{e['name']}": e for e in after.get("repositories") or []}
    rows = []
    for key in sorted(old.keys() | new.keys()):
        o, n = old.get(key), new.get(key)
        change = "added" if o is None else "removed" if n is None else "unchanged" if o == n else "modified"
        rows.append(
            {
                "field": key,
                "label": f"Dépôt {key}",
                "before": _line(o) if o else "—",
                "after": _line(n) if n else "—",
                "change": change,
            }
        )
    return rows


def current(conn: Conn, project_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_repo_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.project_id = %s ORDER BY v.version DESC LIMIT 1",
        (project_id,),
    ).fetchone()


def get_version(conn: Conn, project_id: UUID, version: int) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_repo_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.project_id = %s AND v.version = %s",
        (project_id, version),
    ).fetchone()


def list_versions(conn: Conn, project_id: UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_repo_versions v "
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
        "reason": row["reason"],
        "previous_version": row.get("previous_version"),
        "restored_from": row.get("restored_from"),
        "created_at": row["created_at"].isoformat(timespec="seconds"),
        "author": row.get("author_name"),
    }


def preview(conn: Conn, principal: Principal, project: dict[str, Any], raw: Any) -> dict[str, Any]:
    from ..apps import require_editor

    require_editor(principal, project)
    declaration = validate(raw, **_scope(conn, project))
    cur = current(conn, project["id"])
    rows = compare(cur["declaration"] if cur else None, declaration)
    return {
        "snapshot": version_view(cur),
        "rows": rows,
        "changed": sum(1 for r in rows if r["change"] != "unchanged"),
        "digest": digest(declaration),
        "rendered": [render_entry(conn, project, e) for e in declaration["repositories"]],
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
        raise ApiError(403, "service_identity_forbidden", "une identité de service ne modifie pas le dossier de dépôts")
    reason_s = str(reason or "").strip()
    if not reason_s or len(reason_s) > 500:
        raise _bad("/reason", "motif requis (500 caractères au plus)", "invalid_reason")
    declaration = validate(raw, **_scope(conn, project))
    conn.execute("SELECT id FROM projects WHERE id = %s FOR UPDATE", (project["id"],))
    cur = current(conn, project["id"])
    cur_no = cur["version"] if cur else 0
    if expected_version != cur_no:
        raise ApiError(
            409,
            "stale_snapshot",
            f"le dossier de dépôts a changé depuis l'aperçu (version {cur_no}) : relisez la comparaison",
            details={"current_version": cur_no},
        )
    new_digest = digest(declaration)
    if cur is not None and cur["digest"] == new_digest:
        raise ApiError(422, "no_change", "aucune différence avec la version courante")
    rows = compare(cur["declaration"] if cur else None, declaration)
    row = conn.execute(
        "INSERT INTO project_repo_versions (id, project_id, version, digest, declaration, reason, previous_version, "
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
        action="repo.dossier.restore" if restored_from else "repo.dossier.publish",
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


# --- Rendu ---------------------------------------------------------------------------------------


def _github_issuer(conn: Conn) -> dict[str, Any] | None:
    from .. import ci

    for row in ci.issuers(conn):
        if row["definition"]["issuer"] == GITHUB_ISSUER:
            return dict(row["definition"])
    return None


def _ci_trust(conn: Conn, project: dict[str, Any], entry: dict[str, Any], branch: str) -> dict[str, Any]:
    from .. import ci

    cur = ci.current(conn, project["id"])
    repo = f"{entry['organization']}/{entry['name']}".lower()
    ref = f"refs/heads/{branch}"
    for t in ((cur or {}).get("declaration") or {}).get("trusts") or []:
        refs_ok = any(r == ref or (r.endswith("*") and ref.startswith(r[:-1])) for r in t["refs"])
        if (
            t["repository"].lower() == repo
            and refs_ok
            and entry["app"] in t["apps"]
            and entry["environment"] in t["environments"]
        ):
            return {"status": "ok", "label": f"Confiance CI déclarée (version {cur['version']})"}
    return {
        "status": "missing",
        "label": "Confiance CI à déclarer : sans elle, la CI de ce dépôt ne peut rien proposer",
        "prefill": {
            "repository": f"{entry['organization']}/{entry['name']}",
            "refs": [ref],
            "apps": [entry["app"]],
            "environments": [entry["environment"]],
        },
    }


def render_entry(conn: Conn, project: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    from ..intake import current as context_current

    tpl = _template(conn, entry["template"])
    if tpl is None:
        raise ApiError(409, "template_unknown", f"gabarit {entry['template']} introuvable")
    ctx = context_current(conn, project["id"])
    env = next((e for e in projects.environments(conn, project["id"]) if e["slug"] == entry["environment"]), None)
    policy = projects.current_policy(conn, env["id"]) if env else None
    registries = list((((policy or {}).get("rules") or {}).get("containers") or {}).get("allowed_registries") or [])
    result = resolver.render(
        template=tpl["body"],
        entry=entry,
        project={"slug": project["slug"]},
        context=(ctx or {}).get("context"),
        context_version=(ctx or {}).get("version"),
        registries=registries,
        issuer=_github_issuer(conn),
        origin=get_settings().public_origin,
        organizations=organizations(conn),
    )
    result["entry"] = entry
    result["ci_trust"] = _ci_trust(conn, project, entry, tpl["body"]["settings"].get("default_branch", "main"))
    result["creation"] = CREATION
    return result


def archive(conn: Conn, principal: Principal, project: dict[str, Any], repository: str) -> tuple[str, bytes]:
    """Dossier rendu du dépôt, en archive tar.gz reproductible (mêmes octets pour le même rendu)."""
    cur = current(conn, project["id"])
    entry = next(
        (
            e
            for e in ((cur or {}).get("declaration") or {}).get("repositories") or []
            if f"{e['organization']}/{e['name']}".lower() == repository.lower()
        ),
        None,
    )
    if entry is None:
        raise ApiError(404, "not_found", "dépôt absent du dossier en vigueur")
    result = render_entry(conn, project, entry)
    if result["blocked"]:
        first = result["blocked"][0]
        raise ApiError(422, first["code"], first["message"], details={"blocked": result["blocked"]})
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for f in result["files"]:
            data = f["content"].encode("utf-8")
            info = tarfile.TarInfo(f"{entry['name']}/{f['path']}")
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            tar.addfile(info, io.BytesIO(data))
    packed = gzip.compress(raw.getvalue(), mtime=0)
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="repo.dossier.export",
        outcome="ok",
        project_id=project["id"],
        targets={
            "repository": result["repository"],
            "digest": result["digest"],
            "version": cur["version"] if cur else 0,
        },
    )
    return f"{entry['name']}-rackloom.tar.gz", packed


def schema_view(conn: Conn, project: dict[str, Any]) -> dict[str, Any]:
    from ..apps import list_apps

    return {
        "steps": STEPS,
        "organizations": organizations(conn),
        "templates": [template_view(r) for r in templates(conn)],
        "apps": [{"slug": a["slug"]} for a in list_apps(conn, project["id"])],
        "environments": [
            {"slug": e["slug"], "name": e["name"], "kind": e["kind"]}
            for e in projects.environments(conn, project["id"])
        ],
        "creation": CREATION,
    }
