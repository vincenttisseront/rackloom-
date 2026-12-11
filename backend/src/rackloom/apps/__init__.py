"""Applications conteneurisées d'un projet (ADR-0022, DP09, DP20).

Une définition d'application ne contient que du besoin : image épinglée par empreinte, port
d'écoute de l'application, chemin de santé, exposition souhaitée, configuration non secrète,
noms des secrets attendus, données à conserver et taille. Tout le reste (réseaux, volumes,
limites, nom d'hôte, routes Traefik) est choisi par le résolveur (`resolver.containers`).
Un champ technique fourni par le demandeur est refusé (422 `locked_field`).

Chaque publication crée une version immuable ; l'état courant est figé avant modification
(« instantané ») et la comparaison avant / après est montrée. Revenir à une version antérieure
crée une nouvelle version au contenu de l'ancienne.
"""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from .. import audit
from ..canonical import digest
from ..db import Conn, Jsonb
from ..errors import ApiError, forbidden, not_found
from ..identity.authz import Principal, require_project
from ..ids import uuid7

SCHEMA = "rackloom.app/v1"
APP_SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
IMAGE_RE = re.compile(
    r"^(?P<registry>[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+(:\d{2,5})?)"
    r"/(?P<path>[a-z0-9]+([._/-][a-z0-9]+)*)(:(?P<tag>[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}))?"
    r"@sha256:(?P<sha>[0-9a-f]{64})$"
)
ENV_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
VOLUME_RE = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
MOUNT_RE = re.compile(r"^/[A-Za-z0-9._/-]{1,200}$")
HEALTH_RE = re.compile(r"^/[A-Za-z0-9._~/-]{0,199}$")
SENSITIVE_RE = re.compile(r"(PASS(WORD|WD)?|SECRET|TOKEN|PRIVATE_?KEY|API_?KEY|CREDENTIAL)", re.IGNORECASE)
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b")
RESERVED_MOUNTS = ("/", "/etc", "/proc", "/sys", "/dev", "/run", "/var/run", "/run/secrets", "/usr", "/bin", "/sbin")
RESERVED_PREFIXES = ("RACKLOOM_", "ANSIBLE_", "DOCKER_")

# Valeurs techniques : jamais fournies par le demandeur, même égales à la valeur résolue.
TECHNICAL_KEYS = {
    "host_port",
    "ports",
    "network",
    "networks",
    "network_mode",
    "hostname",
    "domain",
    "labels",
    "privileged",
    "cap_add",
    "capabilities",
    "command",
    "entrypoint",
    "user",
    "devices",
    "volumes_from",
    "traefik",
    "middlewares",
    "router",
    "certificate",
    "tls",
    "memory",
    "cpus",
    "pids",
    "restart",
    "host",
    "ip",
    "address",
    "registry_credentials",
    "security_opt",
    "sysctls",
    "ulimits",
    "extra_hosts",
    "dns",
}

SIZES = {"small": "Petite", "medium": "Moyenne", "large": "Grande"}
EXPOSURES = {"none": "Aucune (pas de route)", "internal": "Interne", "partner": "Partenaires", "public": "Internet"}

FIELDS: dict[str, dict[str, Any]] = {
    "title": {"label": "Nom affiché", "required": True},
    "image": {"label": "Image (épinglée par empreinte)", "required": True},
    "container_port": {"label": "Port d'écoute de l'application", "required": True},
    "health_path": {"label": "Chemin de santé", "required": False},
    "exposure": {"label": "Exposition", "required": True},
    "size": {"label": "Taille", "required": True},
    "env": {"label": "Configuration (non secrète)", "required": False},
    "secrets": {"label": "Secrets attendus", "required": False},
    "volumes": {"label": "Données conservées", "required": False},
}

STEPS = [
    {
        "id": "image",
        "title": "Image",
        "fields": ["title", "image"],
        "help": (
            "Indiquez l'image construite par votre CI, avec son empreinte sha256 : une étiquette seule "
            "(« latest », « 1.4 ») peut changer sans prévenir et n'est pas acceptée. Le registre doit être "
            "approuvé par la politique de l'environnement."
        ),
    },
    {
        "id": "service",
        "title": "Service",
        "fields": ["container_port", "health_path", "size"],
        "help": (
            "Le port est celui sur lequel l'application écoute dans son conteneur : Rackloom ne publie "
            "aucun port sur l'hôte, le trafic passe par Traefik. Le chemin de santé sert aux contrôles."
        ),
    },
    {
        "id": "exposition",
        "title": "Exposition",
        "fields": ["exposure"],
        "help": (
            "Choisissez qui doit joindre l'application. L'exposition ne peut pas dépasser celle de la fiche "
            "du projet ; Internet exige en plus l'autorisation de la politique de l'environnement."
        ),
    },
    {
        "id": "configuration",
        "title": "Configuration",
        "fields": ["env", "secrets"],
        "help": (
            "Les variables de configuration sont visibles et versionnées : aucun mot de passe ici. "
            "Un secret se déclare par son nom ; sa valeur est scellée à part et n'est jamais réaffichée."
        ),
    },
    {
        "id": "donnees",
        "title": "Données",
        "fields": ["volumes"],
        "help": (
            "Déclarez les répertoires dont le contenu doit survivre à une mise à jour. Rackloom crée "
            "et nomme les volumes ; il ne les supprime jamais automatiquement."
        ),
    },
]


def _bad(field: str, message: str, code: str = "invalid_value") -> ApiError:
    return ApiError(422, code, message, field=field)


def _text(raw: Any, field: str, max_len: int, required: bool) -> str | None:
    if raw in (None, ""):
        if required:
            raise _bad(f"/{field}", f"{FIELDS[field]['label']} requis", "missing_field")
        return None
    if not isinstance(raw, str):
        raise _bad(f"/{field}", "texte attendu")
    text = raw.strip()
    if not text or len(text) > max_len:
        raise _bad(f"/{field}", f"{max_len} caractères au plus")
    return text


def validate(raw: Any) -> dict[str, Any]:
    """Valide une définition complète. Retourne la définition normalisée."""
    if not isinstance(raw, dict):
        raise _bad("/", "objet de définition attendu")
    for key in raw:
        if key in TECHNICAL_KEYS:
            raise _bad(f"/{key}", f"« {key} » est choisi par Rackloom, pas par le demandeur", "locked_field")
        if key not in FIELDS:
            raise _bad(f"/{key}", f"champ « {key} » refusé", "unknown_field")
    out: dict[str, Any] = {"title": _text(raw.get("title"), "title", 80, True)}

    image = _text(raw.get("image"), "image", 400, True)
    assert image is not None
    if "@" not in image:
        raise _bad("/image", "image non épinglée : ajoutez son empreinte @sha256:…", "image_not_pinned")
    if "://" in image or re.search(r"[^/]+:[^/@]*@[^/]+/", image.split("@sha256:")[0]):
        raise _bad("/image", "pas d'identifiant ni de schéma dans la référence d'image", "locked_field")
    m = IMAGE_RE.match(image)
    if m is None:
        raise _bad("/image", "référence attendue : registre/chemin[:étiquette]@sha256:<64 hex>")
    if _IPV4.search(m.group("registry")) or m.group("registry").split(":")[0] == "localhost":
        raise _bad("/image", "registre désigné par son nom, jamais par une adresse", "locked_field")
    out["image"] = image

    port = raw.get("container_port")
    if port is None:
        raise _bad("/container_port", "port d'écoute requis", "missing_field")
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise _bad("/container_port", "port entre 1 et 65535")
    out["container_port"] = port

    health = raw.get("health_path") or "/"
    if not isinstance(health, str) or not HEALTH_RE.match(health) or ".." in health:
        raise _bad("/health_path", "chemin commençant par / (lettres, chiffres, . _ ~ / -)")
    out["health_path"] = health

    exposure = raw.get("exposure")
    if exposure in (None, ""):
        raise _bad("/exposure", "exposition requise", "missing_field")
    if exposure not in EXPOSURES:
        raise _bad("/exposure", f"exposition attendue : {', '.join(EXPOSURES)}")
    out["exposure"] = exposure

    size = raw.get("size") or "small"
    if size not in SIZES:
        raise _bad("/size", f"taille attendue : {', '.join(SIZES)}")
    out["size"] = size

    env_raw = raw.get("env") or []
    if not isinstance(env_raw, list) or len(env_raw) > 30:
        raise _bad("/env", "liste de 30 variables au plus")
    env: list[dict[str, str]] = []
    names: set[str] = set()
    for i, item in enumerate(env_raw):
        if not isinstance(item, dict) or set(item) != {"name", "value"}:
            raise _bad(f"/env/{i}", "variable attendue : {name, value}")
        name, value = item["name"], item["value"]
        if not isinstance(name, str) or not ENV_NAME_RE.match(name):
            raise _bad(f"/env/{i}/name", "nom en MAJUSCULES (lettres, chiffres, _)")
        if name.startswith(RESERVED_PREFIXES):
            raise _bad(f"/env/{i}/name", f"préfixe réservé ({name})", "locked_field")
        if SENSITIVE_RE.search(name):
            raise _bad(f"/env/{i}/name", f"{name} ressemble à un secret : déclarez-le dans Secrets", "secret_in_env")
        if name in names:
            raise _bad(f"/env/{i}/name", f"{name} déclaré deux fois")
        if not isinstance(value, str) or len(value) > 500 or "\n" in value:
            raise _bad(f"/env/{i}/value", "valeur sur une ligne, 500 caractères au plus")
        if _IPV4.search(value):
            raise _bad(
                f"/env/{i}/value",
                "adresse IP : déclarez la dépendance dans la fiche du projet, Rackloom fournit les adresses",
                "locked_field",
            )
        names.add(name)
        env.append({"name": name, "value": value})
    out["env"] = env

    secrets_raw = raw.get("secrets") or []
    if not isinstance(secrets_raw, list) or len(secrets_raw) > 10:
        raise _bad("/secrets", "liste de 10 secrets au plus")
    secrets: list[str] = []
    for i, name in enumerate(secrets_raw):
        if not isinstance(name, str) or not ENV_NAME_RE.match(name) or name.startswith(RESERVED_PREFIXES):
            raise _bad(f"/secrets/{i}", "nom en MAJUSCULES (lettres, chiffres, _)")
        if name in secrets or name in names or f"{name}_FILE" in names:
            raise _bad(f"/secrets/{i}", f"{name} déjà déclaré")
        secrets.append(name)
    out["secrets"] = secrets

    volumes_raw = raw.get("volumes") or []
    if not isinstance(volumes_raw, list) or len(volumes_raw) > 5:
        raise _bad("/volumes", "5 répertoires de données au plus")
    volumes: list[dict[str, str]] = []
    for i, item in enumerate(volumes_raw):
        if not isinstance(item, dict) or set(item) != {"name", "mount_path"}:
            raise _bad(f"/volumes/{i}", "donnée attendue : {name, mount_path}")
        vname, mount = item["name"], item["mount_path"]
        if not isinstance(vname, str) or not VOLUME_RE.match(vname):
            raise _bad(f"/volumes/{i}/name", "nom court en minuscules (lettres, chiffres, -)")
        if not isinstance(mount, str) or not MOUNT_RE.match(mount) or ".." in mount:
            raise _bad(f"/volumes/{i}/mount_path", "chemin absolu dans le conteneur")
        mount = mount.rstrip("/") or "/"
        if mount in RESERVED_MOUNTS or mount.startswith(("/proc/", "/sys/", "/dev/", "/run/secrets")):
            raise _bad(f"/volumes/{i}/mount_path", f"{mount} est réservé", "locked_field")
        if any(v["name"] == vname or v["mount_path"] == mount for v in volumes):
            raise _bad(f"/volumes/{i}", "nom ou chemin déjà déclaré")
        volumes.append({"name": vname, "mount_path": mount})
    out["volumes"] = volumes
    return out


def short_image(image: str) -> str:
    m = IMAGE_RE.match(image)
    if m is None:
        return image
    ref = f"{m.group('path')}:{m.group('tag')}" if m.group("tag") else m.group("path")
    return f"{ref} ({m.group('sha')[:12]})"


def display_value(key: str, value: Any) -> str:
    if value in (None, "", []):
        return "—"
    if key == "exposure":
        return EXPOSURES.get(value, value)
    if key == "size":
        return SIZES.get(value, value)
    if key == "env":
        return "; ".join(f"{e['name']}={e['value']}" for e in value)
    if key == "secrets":
        return ", ".join(f"{s} (valeur scellée)" for s in value)
    if key == "volumes":
        return "; ".join(f"{v['name']} → {v['mount_path']}" for v in value)
    return str(value)


def compare(before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    before = before or {}
    rows = []
    for key, spec in FIELDS.items():
        old, new = before.get(key), after.get(key)
        if old == new or (old in (None, "", []) and new in (None, "", [])):
            change = "unchanged"
        elif old in (None, "", []):
            change = "added"
        elif new in (None, "", []):
            change = "removed"
        else:
            change = "modified"
        rows.append(
            {
                "field": key,
                "label": spec["label"],
                "before": display_value(key, old),
                "after": display_value(key, new),
                "change": change,
            }
        )
    return rows


def fields_view() -> dict[str, Any]:
    return {
        "steps": STEPS,
        "fields": [{"field": k, "label": v["label"], "required": v["required"]} for k, v in FIELDS.items()],
        "exposures": [{"value": k, "label": v} for k, v in EXPOSURES.items()],
        "sizes": [{"value": k, "label": v} for k, v in SIZES.items()],
    }


# --- Droits ----------------------------------------------------------------------------------


def can_edit(principal: Principal, project: dict[str, Any]) -> bool:
    if principal.is_service:
        return False
    if principal.is_platform_admin and principal.can_see_project(project["id"]):
        return True
    if project.get("referent_user_id") is not None and project["referent_user_id"] == principal.user_id:
        return True
    return principal.has_role("operator", project["id"]) or principal.has_role("project_admin", project["id"])


def require_editor(principal: Principal, project: dict[str, Any]) -> None:
    require_project(principal, project["id"])
    if principal.is_service:
        raise forbidden("une identité de service ne modifie pas une application")
    if not can_edit(principal, project):
        raise forbidden("seuls le référent, les opérateurs et les administrateurs du projet modifient une application")


# --- Versions --------------------------------------------------------------------------------


def get_app(conn: Conn, project_id: UUID, slug: str) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM project_apps WHERE project_id = %s AND slug = %s", (project_id, slug)).fetchone()


def require_app(conn: Conn, project_id: UUID, slug: str) -> dict[str, Any]:
    app = get_app(conn, project_id, slug)
    if app is None:
        raise not_found("application")
    return app


def current(conn: Conn, app_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM app_versions WHERE app_id = %s ORDER BY version DESC LIMIT 1", (app_id,)
    ).fetchone()


def get_version(conn: Conn, app_id: UUID, version: int) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM app_versions WHERE app_id = %s AND version = %s", (app_id, version)).fetchone()


def list_versions(conn: Conn, app_id: UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM app_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.app_id = %s ORDER BY v.version DESC",
        (app_id,),
    ).fetchall()


def list_apps(conn: Conn, project_id: UUID) -> list[dict[str, Any]]:
    return conn.execute("SELECT * FROM project_apps WHERE project_id = %s ORDER BY slug", (project_id,)).fetchall()


def _slug(raw: Any) -> str:
    if not isinstance(raw, str) or not APP_SLUG_RE.match(raw):
        raise _bad("/slug", "identifiant court en minuscules (lettres, chiffres, -), 2 à 31 caractères")
    return raw


def preview(conn: Conn, principal: Principal, project: dict[str, Any], slug: Any, raw: Any) -> dict[str, Any]:
    """Instantané courant et comparaison, sans rien écrire."""
    require_editor(principal, project)
    slug = _slug(slug)
    definition = validate(raw)
    app = get_app(conn, project["id"], slug)
    cur = current(conn, app["id"]) if app else None
    rows = compare(cur["definition"] if cur else None, definition)
    return {
        "slug": slug,
        "snapshot": version_view(cur),
        "rows": rows,
        "changed": sum(1 for r in rows if r["change"] != "unchanged"),
        "digest": digest(definition),
    }


def publish(
    conn: Conn,
    principal: Principal,
    project: dict[str, Any],
    slug: Any,
    raw: Any,
    *,
    reason: str,
    expected_version: int | None,
    restored_from: int | None = None,
) -> dict[str, Any]:
    # DP13 : une session CI (échange OIDC) ne propose qu'une nouvelle image d'une application définie.
    from_ci = principal.auth_method == "ci_oidc"
    if from_ci:
        require_project(principal, project["id"])
    else:
        require_editor(principal, project)
    slug = _slug(slug)
    reason = (reason or "").strip()
    if not reason or len(reason) > 500:
        raise _bad("/reason", "motif requis (500 caractères au plus)", "invalid_reason")
    definition = validate(raw)
    # Verrou consultatif : le rôle de l'API n'a pas le droit UPDATE exigé par SELECT … FOR UPDATE.
    # Pris avant la lecture de l'application, pour que deux premières publications ne la créent pas deux fois.
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"project_app:{project['id']}:{slug}",))
    app = get_app(conn, project["id"], slug)
    cur = current(conn, app["id"]) if app else None
    cur_no = cur["version"] if cur else 0
    if expected_version is None or expected_version != cur_no:
        raise ApiError(
            409,
            "stale_snapshot",
            f"l'application a changé depuis l'aperçu (version {cur_no}) : relisez la comparaison avant de publier",
            details={"current_version": cur_no},
        )
    if from_ci and (
        cur is None
        or {k: v for k, v in definition.items() if k != "image"}
        != {k: v for k, v in cur["definition"].items() if k != "image"}
    ):
        raise forbidden("la CI ne change que l'image d'une application déjà définie", "ci_scope_refused")
    new_digest = digest(definition)
    if cur is not None and cur["digest"] == new_digest:
        raise ApiError(422, "no_change", "aucune différence avec la version courante")
    if app is None:
        app = conn.execute(
            "INSERT INTO project_apps (id, project_id, slug, created_by) VALUES (%s, %s, %s, %s) RETURNING *",
            (uuid7(), project["id"], slug, principal.user_id),
        ).fetchone()
        assert app is not None
    rows = compare(cur["definition"] if cur else None, definition)
    row = conn.execute(
        "INSERT INTO app_versions (id, app_id, version, digest, definition, reason, previous_version, "
        "previous_digest, snapshot, restored_from, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            app["id"],
            cur_no + 1,
            new_digest,
            Jsonb(definition),
            reason,
            cur_no or None,
            cur["digest"] if cur else None,
            Jsonb(cur["definition"]) if cur else None,
            restored_from,
            principal.user_id,
        ),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="service" if from_ci else "user",
        actor_id=str(principal.user_id),
        action=(
            "app.version.ci_propose"
            if from_ci
            else "app.version.restore"
            if restored_from
            else "app.version.publish"
        ),
        outcome="ok",
        project_id=project["id"],
        targets={
            "app": slug,
            "version": row["version"],
            "digest": new_digest,
            "previous_digest": row["previous_digest"],
        },
        policy_decision={"reason": reason, "changed_fields": [r["field"] for r in rows if r["change"] != "unchanged"]},
    )
    return row


def restore(
    conn: Conn,
    principal: Principal,
    project: dict[str, Any],
    slug: str,
    version: int,
    *,
    reason: str,
    expected_version: int | None,
) -> dict[str, Any]:
    require_editor(principal, project)
    app = require_app(conn, project["id"], slug)
    old = get_version(conn, app["id"], version)
    if old is None:
        raise ApiError(404, "not_found", f"version {version} introuvable")
    return publish(
        conn,
        principal,
        project,
        slug,
        old["definition"],
        reason=reason,
        expected_version=expected_version,
        restored_from=version,
    )


def version_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    definition = row["definition"]
    return {
        "version": row["version"],
        "digest": row["digest"],
        "definition": definition,
        "table": [
            {"field": k, "label": s["label"], "value": display_value(k, definition.get(k))} for k, s in FIELDS.items()
        ],
        "image_short": short_image(definition["image"]),
        "reason": row["reason"],
        "previous_version": row.get("previous_version"),
        "previous_digest": row.get("previous_digest"),
        "restored_from": row.get("restored_from"),
        "created_at": row["created_at"].isoformat(timespec="seconds"),
        "author": row.get("author_name"),
    }
