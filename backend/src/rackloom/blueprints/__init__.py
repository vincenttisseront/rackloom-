"""Modèles de projets prêts à l'emploi (ADR-0023, vague 2, évolution 2).

Un modèle décrit un point de départ courant (site web interne, API avec base, traitement planifié…) :
des valeurs de fiche, des éléments de plan d'assemblage et un squelette d'application, uniquement du
besoin (catégorie A). Il vit dans `catalog/blueprints/<slug>/<version>/blueprint.yaml` ; une version
chargée est immuable. L'utiliser ne crée rien : il préremplit le plan, que la personne relit, compare
avec l'instantané et publie, puis chaque élément s'ouvre dans son assistant habituel. Les espaces
réservés `@nom`, `@titre` et `@environnement` reçoivent les choix de la personne ; la production n'est
jamais choisie par défaut et se confirme.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from .. import assembly, audit, projects
from ..canonical import digest
from ..coach import checks
from ..db import Conn, Jsonb
from ..errors import ApiError, not_found
from ..identity.authz import Principal, require_project, require_role
from ..ids import uuid7

SCHEMA = "rackloom.blueprint/v1"
SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,40}$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
KEYS = {"schema", "slug", "version", "title", "summary", "audience", "context", "elements", "app", "questions"}
# Champs de fiche qu'un modèle peut préremplir, avec le contrôle qui les valide.
CONTEXT = {
    "app_kind": "app_kind",
    "dependencies": "dependencies",
    "exposure": "context_exposure",
    "personal_data": "bool",
    "criticality": "criticality",
    "backup": "backup",
    "maintenance_window": "maintenance_window",
}
APP = {"container_port": "port", "health_path": "health_path", "size": "size", "exposure": "app_exposure"}
PLACEHOLDERS = ("@nom", "@titre", "@environnement")


class BlueprintInvalid(ValueError):
    pass


def _check_value(kind: str, value: Any, where: str) -> Any:
    res = checks.check(kind, value, {"environments": {}, "explicit_production": False})
    if not res["ok"]:
        raise BlueprintInvalid(f"{where} : {res['message']}")
    return res["value"] if res.get("value") is not None else value


def _sample_scope() -> dict[str, Any]:
    from ..intake import FIELDS

    return {
        "environments": {"recette": {"name": "Recette", "kind": "staging"}, "prod": {"name": "Prod", "kind": "prod"}},
        "app_kinds": dict(FIELDS["app_kind"]["values"]),
        "fiche_exposures": dict(FIELDS["exposure"]["values"]),
        "dependencies": dict(FIELDS["dependencies"]["values"]),
    }


def check(raw: Any) -> dict[str, Any]:
    """Valide un modèle : besoin seulement, espaces réservés connus, plan accepté par `assembly`."""
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise BlueprintInvalid(f"schéma {SCHEMA} attendu")
    extra = sorted(set(raw) - KEYS)
    if extra:
        raise BlueprintInvalid(f"clé inconnue : {extra[0]}")
    for key in ("slug", "version", "title", "summary", "elements"):
        if not raw.get(key):
            raise BlueprintInvalid(f"clé « {key} » requise")
    if not SLUG_RE.match(str(raw["slug"])) or not VERSION_RE.match(str(raw["version"])):
        raise BlueprintInvalid("slug ou version invalide")
    for key, limit in (("title", 80), ("summary", 300), ("audience", 200)):
        if key in raw and (not isinstance(raw[key], str) or len(raw[key]) > limit or checks.technical(raw[key])):
            raise BlueprintInvalid(f"{key} : texte de {limit} caractères au plus, sans valeur technique")
    context: dict[str, Any] = {}
    for key, value in (raw.get("context") or {}).items():
        if key not in CONTEXT:
            raise BlueprintInvalid(f"context.{key} : champ de fiche non préremplissable par un modèle")
        context[key] = _check_value(CONTEXT[key], value, f"context.{key}")
    app: dict[str, Any] = {}
    for key, value in (raw.get("app") or {}).items():
        if key not in APP:
            raise BlueprintInvalid(f"app.{key} : seul le besoin de l'application est permis")
        app[key] = _check_value(APP[key], value, f"app.{key}")
    questions = raw.get("questions") or []
    if not isinstance(questions, list) or len(questions) > 6:
        raise BlueprintInvalid("questions : six au plus")
    for q in questions:
        if not isinstance(q, str) or not q.strip() or len(q) > 200 or checks.technical(q):
            raise BlueprintInvalid("questions : texte de 200 caractères au plus, sans valeur technique")
    elements = raw["elements"]
    if not isinstance(elements, list):
        raise BlueprintInvalid("elements : liste attendue")
    for i, e in enumerate(elements):
        if not isinstance(e, dict) or set(e) - {"kind", "need", "why"}:
            raise BlueprintInvalid(f"elements[{i}] : kind, need, why attendus")
        for k, v in (e.get("need") or {}).items():
            if isinstance(v, str) and v.startswith("@") and v not in PLACEHOLDERS:
                raise BlueprintInvalid(f"elements[{i}].need.{k} : espace réservé inconnu {v}")
            if k == "confirm_production":
                raise BlueprintInvalid(f"elements[{i}] : un modèle ne vise jamais la production")
    body = {
        "schema": SCHEMA,
        "slug": raw["slug"],
        "version": raw["version"],
        "title": raw["title"],
        "summary": raw["summary"],
        "audience": raw.get("audience") or "",
        "context": context,
        "app": app,
        "elements": elements,
        "questions": [q.strip() for q in questions],
    }
    try:
        _instantiate(body, _sample_scope(), name="exemple", title="Exemple", environment="recette", production=False)
    except assembly.PlanInvalid as exc:
        raise BlueprintInvalid(f"plan refusé : {exc}") from exc
    return body


def load_catalog(conn: Conn, catalog_dir: Path) -> dict[str, int]:
    """Charge `catalog/blueprints`. Idempotent ; refuse une version déjà chargée dont le contenu a changé."""
    root = catalog_dir / "blueprints"
    counts = {"loaded": 0, "unchanged": 0}
    if not root.is_dir():
        return counts
    for path in sorted(root.glob("*/*/blueprint.yaml")):
        with path.open(encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)
        try:
            body = check(raw)
        except BlueprintInvalid as exc:
            raise BlueprintInvalid(f"{path.parent.parent.name}/{path.parent.name} : {exc}") from exc
        if body["slug"] != path.parent.parent.name or body["version"] != path.parent.name:
            raise BlueprintInvalid(f"{path} : slug ou version incohérents avec le chemin")
        dig = digest(body)
        row = conn.execute(
            "SELECT digest FROM blueprints WHERE slug = %s AND version = %s", (body["slug"], body["version"])
        ).fetchone()
        if row is not None:
            if row["digest"] != dig:
                raise BlueprintInvalid(
                    f"{body['slug']}@{body['version']} : version déjà chargée avec un autre contenu "
                    "(un modèle publié est immuable : créez une nouvelle version)"
                )
            counts["unchanged"] += 1
            continue
        conn.execute(
            "INSERT INTO blueprints (id, slug, version, title, digest, body) VALUES (%s, %s, %s, %s, %s, %s)",
            (uuid7(), body["slug"], body["version"], body["title"], dig, Jsonb(body)),
        )
        counts["loaded"] += 1
    return counts


def _semver(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in version.split("."))


def latest_all(conn: Conn) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM blueprints ORDER BY slug").fetchall()
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        cur = best.get(r["slug"])
        if cur is None or _semver(r["version"]) > _semver(cur["version"]):
            best[r["slug"]] = r
    return [best[k] for k in sorted(best)]


def get(conn: Conn, slug: Any, version: Any = None) -> dict[str, Any]:
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        raise ApiError(422, "invalid_value", "modèle attendu", field="/blueprint")
    if version in (None, ""):
        row = next((r for r in latest_all(conn) if r["slug"] == slug), None)
    else:
        row = conn.execute("SELECT * FROM blueprints WHERE slug = %s AND version = %s", (slug, version)).fetchone()
    if row is None:
        raise not_found("modèle")
    return row


def _fill(value: Any, name: str, title: str, environment: str) -> Any:
    return (
        {"@nom": name, "@titre": title, "@environnement": environment}.get(value, value)
        if isinstance(value, str)
        else value
    )


def _instantiate(
    body: dict[str, Any], scope: dict[str, Any], *, name: str, title: str, environment: str, production: bool
) -> dict[str, Any]:
    elements = []
    for e in body["elements"]:
        need = {k: _fill(v, name, title, environment) for k, v in (e.get("need") or {}).items()}
        if production and "environment" in assembly.KINDS[e["kind"]]["fields"]:
            need["confirm_production"] = True
        elements.append({"kind": e["kind"], "need": need, **({"why": e["why"]} if e.get("why") else {})})
    sentence = f"Modèle « {body['title']} » pour {title}"
    return assembly.validate_plan(
        {"schema": assembly.SCHEMA, "sentence": sentence[:500], "elements": elements},
        scope,
        explicit_production=production,
    )


def view(row: dict[str, Any]) -> dict[str, Any]:
    body = row["body"]
    return {
        "slug": row["slug"],
        "version": row["version"],
        "title": row["title"],
        "digest": row["digest"],
        "summary": body["summary"],
        "audience": body.get("audience") or "",
        "context": body["context"],
        "app": body["app"],
        "questions": body["questions"],
        "elements": [
            {"kind": e["kind"], "kind_label": assembly.KINDS[e["kind"]]["label"], "why": e.get("why") or ""}
            for e in body["elements"]
        ],
    }


def catalog(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    from ..apps import can_edit

    require_project(principal, project["id"])
    envs = projects.environments(conn, project["id"])
    uses = conn.execute(
        "SELECT u.*, b.slug, b.version, b.title AS blueprint_title, us.display_name AS by_name "
        "FROM blueprint_uses u JOIN blueprints b ON b.id = u.blueprint_id LEFT JOIN users us ON us.id = u.created_by "
        "WHERE u.project_id = %s ORDER BY u.created_at DESC LIMIT 20",
        (project["id"],),
    ).fetchall()
    return {
        "project": {"slug": project["slug"], "name": project["name"]},
        "blueprints": [view(r) for r in latest_all(conn)],
        "environments": [
            {"slug": e["slug"], "name": e["name"], "kind": e["kind"], "is_production": bool(e.get("is_production"))}
            for e in envs
        ],
        "uses": [
            {
                "id": str(u["id"]),
                "blueprint": {"slug": u["slug"], "version": u["version"], "title": u["blueprint_title"]},
                "name": u["name"],
                "environment": u["environment"],
                "by": u["by_name"],
                "at": u["created_at"].isoformat(timespec="seconds"),
            }
            for u in uses
        ],
        "can_edit": can_edit(principal, project) and not principal.is_service,
    }


def _choices(conn: Conn, project: dict[str, Any], body: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    if not isinstance(body, dict) or set(body) - {
        "blueprint",
        "version",
        "name",
        "title",
        "environment",
        "confirm_production",
        "skip",
    }:
        raise ApiError(422, "unknown_field", "champs attendus : blueprint, name, title, environment", field="/")
    row = get(conn, body.get("blueprint"), body.get("version"))
    name = body.get("name")
    res = checks.check("app_name", name, {})
    if not res["ok"]:
        raise ApiError(422, "invalid_value", res["message"], field="/name")
    title = str(body.get("title") or name)
    res = checks.check("text80", title, {})
    if not res["ok"]:
        raise ApiError(422, res["code"] or "invalid_value", res["message"], field="/title")
    envs = {e["slug"]: e for e in projects.environments(conn, project["id"])}
    env = envs.get(body.get("environment"))
    if env is None:
        raise ApiError(422, "unknown_environment", "environnement du projet attendu", field="/environment")
    production = env["kind"] == "prod" or bool(env.get("is_production"))
    if production and body.get("confirm_production") is not True:
        raise ApiError(
            422,
            "production_not_confirmed",
            "la production n'est jamais choisie par défaut : confirmez-la explicitement",
            field="/confirm_production",
        )
    skip = body.get("skip") or []
    if not isinstance(skip, list) or any(not isinstance(k, str) for k in skip):
        raise ApiError(422, "invalid_value", "liste des types d'éléments écartés attendue", field="/skip")
    return row, {
        "name": name,
        "title": title.strip(),
        "environment": env["slug"],
        "production": production,
        "skip": set(skip),
    }


def preview(conn: Conn, principal: Principal, project: dict[str, Any], body: Any) -> dict[str, Any]:
    """Ce que le modèle préremplira, revalidé pour ce projet : rien n'est écrit."""
    require_project(principal, project["id"])
    row, choice = _choices(conn, project, body)
    bp = dict(row["body"])
    bp["elements"] = [e for e in bp["elements"] if e["kind"] not in choice["skip"]]
    if not bp["elements"]:
        raise ApiError(422, "empty_plan", "gardez au moins un élément du modèle", field="/skip")
    try:
        plan = _instantiate(
            bp,
            assembly._scope(conn, project),
            name=choice["name"],
            title=choice["title"],
            environment=choice["environment"],
            production=choice["production"],
        )
    except assembly.PlanInvalid as exc:
        raise ApiError(422, exc.code, str(exc), field=exc.field) from exc
    current = assembly.current(conn, project["id"])
    return {
        "blueprint": view(row),
        "name": choice["name"],
        "title": choice["title"],
        "environment": choice["environment"],
        "plan": plan,
        "context": bp["context"],
        "app": {**bp["app"], "name": choice["name"], "title": choice["title"]},
        "compare": assembly.compare(current["plan"] if current else None, plan),
        "snapshot": assembly.version_view(current),
    }


def use(conn: Conn, principal: Principal, project: dict[str, Any], body: Any) -> dict[str, Any]:
    """Consigne l'utilisation du modèle et renvoie le préremplissage du plan ; rien n'est publié."""
    out = preview(conn, principal, project, body)
    require_role(principal, "operator", project["id"])
    row = get(conn, out["blueprint"]["slug"], out["blueprint"]["version"])
    use_id = uuid7()
    conn.execute(
        "INSERT INTO blueprint_uses (id, project_id, blueprint_id, name, environment, context, app, elements, "
        "created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            use_id,
            project["id"],
            row["id"],
            out["name"],
            out["environment"],
            Jsonb(out["context"]),
            Jsonb(out["app"]),
            Jsonb(out["plan"]["elements"]),
            principal.user_id,
        ),
    )
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="blueprint.use",
        outcome="ok",
        project_id=project["id"],
        targets={"use": str(use_id), "blueprint": row["title"],
                 "name": out["name"], "environment": out["environment"]},
        versions={"blueprint_version": out["blueprint"]["version"]},
    )
    return {**out, "use_id": str(use_id)}


def last_use(conn: Conn, project_id: Any) -> dict[str, Any] | None:
    """Dernière utilisation d'un modèle : complète le préremplissage de la fiche et de l'application."""
    return conn.execute(
        "SELECT context, app, name FROM blueprint_uses WHERE project_id = %s ORDER BY created_at DESC LIMIT 1",
        (project_id,),
    ).fetchone()
