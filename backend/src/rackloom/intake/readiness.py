"""Grille « prêt à déployer » et questionnaire dérivé du template (ADR-0022, idées n° 4 et 5).

La grille est calculée côté serveur pour un projet et un environnement, à partir de la fiche
projet et de la politique d'environnement. Elle ne bloque une soumission que si la politique de
l'environnement l'exige (`rules.readiness.required`), et alors seulement pour les lignes bloquantes.

Le questionnaire liste les questions qu'un template rend nécessaires (contrat `inputs`), avec leur
accompagnement (suite `need`), la réponse déjà donnée et une suggestion tirée de la fiche, que
l'humain doit confirmer. Aucune valeur technique : seulement les entrées fonctionnelles.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .. import projects, registry
from ..db import Conn
from ..errors import ApiError
from . import current as current_context
from . import display_value
from . import suites as suites_mod

# Libellés de statut : affichés tels quels dans les tableaux.
STATUS = {"ok": "Fait", "missing": "Manquant", "warning": "À vérifier", "na": "Sans objet"}


def _line(code: str, label: str, status: str, help_text: str, *, blocking: bool, step: str | None) -> dict[str, Any]:
    return {
        "code": code,
        "label": label,
        "status": status,
        "status_label": STATUS[status],
        "blocking": blocking and status == "missing",
        "help": help_text,
        "step": step,
    }


def readiness_required(conn: Conn, environment: dict[str, Any]) -> bool:
    pol = projects.current_policy(conn, environment["id"]) or {}
    return bool(((pol.get("rules") or {}).get("readiness") or {}).get("required"))


def grid(conn: Conn, project: dict[str, Any], environment: dict[str, Any]) -> dict[str, Any]:
    cur = current_context(conn, project["id"])
    ctx = cur["context"] if cur else {}
    prod = bool(environment["is_production"])
    rules = (projects.current_policy(conn, environment["id"]) or {}).get("rules") or {}
    lifetime_required = bool((rules.get("lifetime") or {}).get("required"))
    lines = [
        _line(
            "context_published",
            "Fiche projet publiée",
            "ok" if cur else "missing",
            "La fiche dit à quoi sert le projet et qui en répond ; l'assistant s'en sert au lieu de redemander.",
            blocking=True,
            step="projet",
        ),
        _line(
            "purpose",
            "Finalité décrite",
            "ok" if ctx.get("purpose") else "missing",
            "Une ou deux phrases suffisent ; elles apparaissent sur chaque demande du projet.",
            blocking=True,
            step="projet",
        ),
        _line(
            "owner",
            "Responsable désigné",
            "ok" if ctx.get("owner_email") else "missing",
            "Le responsable est prévenu des fins de bail, des alertes et des demandes d'accès.",
            blocking=True,
            step="personnes",
        ),
        _line(
            "backup_owner",
            "Suppléant désigné",
            "ok" if ctx.get("backup_owner_email") else ("missing" if prod else "warning"),
            "En production, une seconde personne doit pouvoir répondre en l'absence du responsable.",
            blocking=prod,
            step="personnes",
        ),
        _line(
            "exposure",
            "Exposition décidée",
            "ok" if ctx.get("exposure") else "missing",
            "Interne, partenaires ou Internet : la réponse choisit le profil d'exposition et ses protections.",
            blocking=True,
            step="exposition",
        ),
        _line(
            "personal_data",
            "Données personnelles qualifiées",
            "ok" if "personal_data" in ctx else "missing",
            "La présence de données personnelles impose sauvegarde, journalisation et durée de conservation.",
            blocking=True,
            step="exposition",
        ),
        _line(
            "backup",
            "Sauvegarde cohérente avec l'environnement",
            ("missing" if not ctx.get("backup") else ("missing" if prod and ctx.get("backup") == "none" else "ok")),
            "Une application de production sans sauvegarde n'est pas acceptée ; en test, « aucune » suffit.",
            blocking=True,
            step="exploitation",
        ),
        _line(
            "maintenance_window",
            "Fenêtre d'intervention connue",
            "ok" if ctx.get("maintenance_window") else ("missing" if prod else "na"),
            "Les mises à jour et redémarrages de production sont planifiés dans cette fenêtre.",
            blocking=prod,
            step="exploitation",
        ),
        _line(
            "end_of_life",
            "Date de fin prévue",
            "ok" if ctx.get("end_of_life") else ("warning" if lifetime_required else "na"),
            "L'environnement impose une date de fin à chaque demande ; la fiche la propose par défaut.",
            blocking=False,
            step="exploitation",
        ),
    ]
    if ctx.get("exposure") == "public" and ctx.get("personal_data"):
        lines.append(
            _line(
                "public_personal_data",
                "Données personnelles exposées sur Internet",
                "warning",
                "Combinaison sensible : une revue de sécurité est recommandée avant la mise en production.",
                blocking=False,
                step="exposition",
            )
        )
    required = readiness_required(conn, environment)
    blocking = [ln for ln in lines if ln["blocking"]]
    return {
        "environment": {"slug": environment["slug"], "name": environment["name"], "is_production": prod},
        "context_version": cur["version"] if cur else None,
        "required_by_policy": required,
        "ready": not blocking,
        "blocking_count": len(blocking),
        "lines": lines,
    }


def enforce(conn: Conn, project: dict[str, Any], environment: dict[str, Any]) -> dict[str, Any]:
    """Appelé à la soumission : refuse si la politique l'exige et qu'une ligne bloquante manque."""
    result = grid(conn, project, environment)
    if result["required_by_policy"] and not result["ready"]:
        first = next(ln for ln in result["lines"] if ln["blocking"])
        raise ApiError(
            422,
            "readiness_incomplete",
            f"grille « prêt à déployer » incomplète : {first['label']}. Complétez la fiche projet.",
            field="/project/context",
            details={"missing": [ln["code"] for ln in result["lines"] if ln["blocking"]]},
        )
    return result


def _help_for(suite: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if suite is None:
        return out
    for step in suite["body"]["steps"]:
        for q in step["questions"]:
            out[q["field"]] = {"text": q["text"], "help": q["help"], "example": q.get("example")}
    return out


def questionnaire(
    conn: Conn,
    project: dict[str, Any],
    template_slug: str,
    environment: dict[str, Any] | None,
    need: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if template_slug not in registry.granted_services(conn, project["id"]):
        raise ApiError(404, "not_found", "service non octroyé à ce projet")
    tpl = registry.latest_published(conn, template_slug)
    if tpl is None:
        raise ApiError(404, "not_found", "aucune version publiée de ce service")
    contract = tpl["contract"]
    suite = suites_mod.latest(conn, "need")
    helps = _help_for(suite)
    need = need or {}
    answered = dict(need.get("inputs") or {})
    cur = current_context(conn, project["id"])
    ctx = cur["context"] if cur else {}
    rules = (projects.current_policy(conn, environment["id"]) or {}).get("rules") if environment else {}
    rules = rules or {}
    lifetime = rules.get("lifetime") or {}
    env_contract = contract["environments"].get(environment["kind"], {}) if environment else {}
    questions = []
    for key, spec in contract["inputs"].items():
        pointer = f"/inputs/{key}"
        required = bool(spec.get("required", spec.get("default") is None))
        if spec.get("required_by") == "environment_policy":
            required = bool(lifetime.get("required")) if key == "lifetime_until" else False
        if spec.get("default") is not None or (key == "size_tier" and env_contract.get("default_size_tier")):
            required = False
        constraint: dict[str, Any] = {"type": spec.get("type")}
        if spec.get("type") == "integer":
            constraint.update({"min": spec.get("min"), "max": spec.get("max"), "default": spec.get("default")})
        elif spec.get("type") == "enum":
            values = list(env_contract.get("size_tiers", {})) if key == "size_tier" and env_contract else spec["values"]
            labels = spec.get("value_labels", {})
            constraint["options"] = [{"value": v, "label": labels.get(v, v)} for v in values]
            if key == "size_tier" and env_contract.get("default_size_tier"):
                constraint["default"] = env_contract["default_size_tier"]
        elif spec.get("type") == "string":
            constraint["max_length"] = spec.get("max_length")
        elif spec.get("type") == "date" and lifetime.get("max_days"):
            constraint["max"] = (date.today() + timedelta(days=int(lifetime["max_days"]))).isoformat()
        suggestion = None
        if key == "usage" and ctx.get("purpose"):
            suggestion = {"value": ctx["purpose"][: int(spec.get("max_length") or 80)], "source": "fiche projet"}
        elif key == "lifetime_until" and ctx.get("end_of_life"):
            eol = date.fromisoformat(ctx["end_of_life"])
            limit = date.today() + timedelta(days=int(lifetime.get("max_days") or 365))
            if date.today() < eol <= limit:
                suggestion = {"value": eol.isoformat(), "source": "fiche projet"}
        value = answered.get(key)
        h = helps.get(pointer, {})
        questions.append(
            {
                "field": pointer,
                "label": spec.get("label", key),
                "question": h.get("text") or f"{spec.get('label', key)} ?",
                "help": h.get("help") or "Entrée fonctionnelle déclarée par le template.",
                "example": h.get("example"),
                "required": required,
                "constraint": constraint,
                "answer": value,
                "answer_label": (
                    next((o["label"] for o in constraint.get("options", []) if o["value"] == value), value)
                    if value is not None
                    else None
                ),
                "status": "answered" if value not in (None, "") else ("missing" if required else "optional"),
                "suggestion": suggestion,
            }
        )
    remaining = [q for q in questions if q["status"] == "missing"]
    return {
        "template": {"slug": template_slug, "version": tpl["version"], "title": contract["title"]},
        "environment": environment["slug"] if environment else None,
        "suite": suites_mod.ref(suite),
        "context_version": cur["version"] if cur else None,
        "context_summary": (
            [
                {"label": "Finalité", "value": ctx.get("purpose")},
                {"label": "Exposition", "value": display_value("exposure", ctx.get("exposure"))},
            ]
            if cur
            else []
        ),
        "questions": questions,
        "remaining": len(remaining),
        "next_question": remaining[0]["field"] if remaining else None,
    }
