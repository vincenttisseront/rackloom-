"""Suites de prompts versionnées et évaluées (ADR-0022, idée n° 2).

Une suite décrit, étape par étape, les questions posées à l'humain (assistant de cadrage, WebUI ou
chat) et le texte d'accompagnement de chacune. Elle vit dans `catalog/prompts/<slug>/<version>/`,
comme les templates : une version chargée est immuable (même slug et version, autre contenu : refus).

Chaque suite porte ses scénarios d'évaluation (réponses types et résultat attendu). Le chargement
les rejoue contre le validateur du serveur : une suite dont un scénario ne donne pas le résultat
attendu n'est pas chargée. Une suite ne donne aucun droit et ne crée aucun job.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ..canonical import digest
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..ids import uuid7
from . import FIELDS
from . import validate as validate_context

SCHEMA = "rackloom.prompt-suite/v1"
TARGETS = ("project_context", "need", "wizard_coach")
# Chemins du besoin que la suite `need` peut accompagner : ceux du chat (invariant 13).
NEED_POINTERS = (
    "/service/template",
    "/environment",
    "/inputs/quantity",
    "/inputs/size_tier",
    "/inputs/usage",
    "/inputs/lifetime_until",
)


class SuiteInvalid(Exception):
    pass


def _field_of(target: str, field: str) -> str:
    if target == "project_context":
        if field not in FIELDS:
            raise SuiteInvalid(f"champ « {field} » absent de la fiche projet")
        return field
    if field not in NEED_POINTERS:
        raise SuiteInvalid(f"chemin « {field} » hors du besoin (catégorie A)")
    return field


def check(raw: Any, *, strict: bool = True) -> dict[str, Any]:
    """Valide la structure, la couverture des champs requis et rejoue les scénarios.

    `strict=False` (versions antérieures à la dernière d'une suite d'accompagnement) n'exige pas la
    couverture des assistants ajoutés depuis.
    """
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise SuiteInvalid(f"schéma {SCHEMA} attendu")
    for key in ("slug", "version", "title", "target", "steps"):
        if not raw.get(key):
            raise SuiteInvalid(f"clé « {key} » requise")
    target = raw["target"]
    if target not in TARGETS:
        raise SuiteInvalid(f"cible inconnue : {target}")
    if target == "wizard_coach":
        from ..coach import check_suite

        coached = check_suite(raw, strict=strict)
        body = {
            "title": raw["title"],
            "description": raw.get("description", ""),
            "target": target,
            "steps": coached["steps"],
            "evaluation": coached["evaluation"],
        }
        return {"slug": str(raw["slug"]), "version": str(raw["version"]), "body": body}
    seen: list[str] = []
    steps = []
    for step in raw["steps"]:
        if not isinstance(step, dict) or not step.get("id") or not step.get("title"):
            raise SuiteInvalid("chaque étape porte un identifiant et un titre")
        questions = []
        for q in step.get("questions") or []:
            if not isinstance(q, dict) or not q.get("text") or not q.get("help"):
                raise SuiteInvalid(f"étape {step['id']} : chaque question porte un texte et un accompagnement")
            field = _field_of(target, str(q.get("field", "")))
            if field in seen:
                raise SuiteInvalid(f"champ « {field} » posé deux fois")
            seen.append(field)
            if len(q["text"]) > 300 or len(q["help"]) > 600:
                raise SuiteInvalid(f"question {field} : texte ou accompagnement trop long")
            questions.append({"field": field, "text": q["text"], "help": q["help"], "example": q.get("example")})
        if not questions:
            raise SuiteInvalid(f"étape {step['id']} sans question")
        steps.append({"id": step["id"], "title": step["title"], "intro": step.get("intro", ""), "questions": questions})
    if target == "project_context":
        missing = [k for k, s in FIELDS.items() if s["required"] and k not in seen]
        if missing:
            raise SuiteInvalid(f"champ requis non couvert par la suite : {missing[0]}")
        scenarios = raw.get("scenarios") or []
        if not scenarios:
            raise SuiteInvalid("au moins un scénario d'évaluation est requis")
        results = []
        for sc in scenarios:
            got = "valid"
            try:
                validate_context(sc.get("answers"))
            except ApiError as exc:
                got = exc.code
            if got != sc.get("expect"):
                raise SuiteInvalid(f"scénario « {sc.get('name')} » : attendu {sc.get('expect')}, obtenu {got}")
            results.append({"name": sc.get("name"), "expect": sc.get("expect"), "result": got})
    else:
        results = []
    body = {
        "title": raw["title"],
        "description": raw.get("description", ""),
        "target": target,
        "steps": steps,
        "evaluation": results,
    }
    return {"slug": str(raw["slug"]), "version": str(raw["version"]), "body": body}


def load_catalog(conn: Conn, catalog_dir: Path) -> dict[str, int]:
    """Charge `catalog/prompts`. Idempotent ; refuse une version déjà chargée dont le contenu a changé."""
    root = catalog_dir / "prompts"
    counts = {"loaded": 0, "unchanged": 0}
    if not root.is_dir():
        return counts
    paths = sorted(root.glob("*/*/suite.yaml"))
    newest: dict[str, str] = {}
    for path in paths:
        slug, version = path.parent.parent.name, path.parent.name
        if slug not in newest or _semver_key(version) > _semver_key(newest[slug]):
            newest[slug] = version
    for path in paths:
        with path.open(encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)
        try:
            suite = check(raw, strict=newest.get(path.parent.parent.name) == path.parent.name)
        except SuiteInvalid as exc:
            raise SuiteInvalid(f"{path.parent.parent.name}/{path.parent.name} : {exc}") from exc
        dig = digest({"slug": suite["slug"], "version": suite["version"], "body": suite["body"]})
        row = conn.execute(
            "SELECT digest FROM prompt_suites WHERE slug = %s AND version = %s", (suite["slug"], suite["version"])
        ).fetchone()
        if row is not None:
            if row["digest"] != dig:
                raise SuiteInvalid(
                    f"{suite['slug']}@{suite['version']} : version déjà chargée avec un autre contenu "
                    "(une suite publiée est immuable : créez une nouvelle version)"
                )
            counts["unchanged"] += 1
            continue
        conn.execute(
            "INSERT INTO prompt_suites (id, slug, version, target, title, digest, body) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                uuid7(),
                suite["slug"],
                suite["version"],
                suite["body"]["target"],
                suite["body"]["title"],
                dig,
                Jsonb(suite["body"]),
            ),
        )
        counts["loaded"] += 1
    return counts


def _semver_key(version: str) -> tuple[int, ...]:
    try:
        return tuple(int(p) for p in version.split("."))
    except ValueError:
        return (0,)


def latest(conn: Conn, target: str) -> dict[str, Any] | None:
    rows = conn.execute("SELECT * FROM prompt_suites WHERE target = %s", (target,)).fetchall()
    if not rows:
        return None
    return max(rows, key=lambda r: (r["slug"], _semver_key(r["version"])))


def get(conn: Conn, slug: str, version: str) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM prompt_suites WHERE slug = %s AND version = %s", (slug, version)).fetchone()


def list_all(conn: Conn) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM prompt_suites ORDER BY slug, loaded_at").fetchall()
    return sorted(rows, key=lambda r: (r["slug"], _semver_key(r["version"])), reverse=False)


def view(row: dict[str, Any] | None, *, full: bool = True) -> dict[str, Any] | None:
    if row is None:
        return None
    body = row["body"]
    out: dict[str, Any] = {
        "slug": row["slug"],
        "version": row["version"],
        "target": row["target"],
        "title": row["title"],
        "digest": row["digest"],
        "steps_count": len(body["steps"]),
        "questions_count": sum(len(s["questions"]) for s in body["steps"]),
        "evaluation": body.get("evaluation", []),
        "loaded_at": row["loaded_at"].isoformat(timespec="seconds"),
    }
    if full:
        out["description"] = body.get("description", "")
        out["steps"] = body["steps"]
    return out


def ref(row: dict[str, Any] | None) -> dict[str, Any] | None:
    return {"slug": row["slug"], "version": row["version"], "digest": row["digest"]} if row else None
