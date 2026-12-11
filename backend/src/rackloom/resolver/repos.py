"""Rendu d'un dépôt standardisé (ADR-0022, DP14) : fonction pure et déterministe.

Entrées : gabarit chargé (immuable), entrée du dossier de dépôts (besoin), fiche du projet,
politique de l'environnement (registre), émetteur OIDC de la CI et origine de l'appliance.
Sortie : réglages du dépôt et fichiers rendus, chacun avec sa provenance, blocages lisibles et
empreinte SHA-256 du tout. Aucun accès réseau, aucune lecture de secret.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

PLACEHOLDER = re.compile(r"\[\[([a-z_]+)\]\]")
PLACEHOLDERS = {
    "template": "gabarit",
    "template_version": "gabarit",
    "project": "projet",
    "app": "dossier de dépôts",
    "environment": "dossier de dépôts",
    "registry": "politique de l'environnement",
    "registry_host": "politique de l'environnement",
    "origin": "réglages de l'appliance",
    "audience": "émetteur OIDC de la CI",
    "purpose_json": "fiche projet",
    "app_kind": "fiche projet",
    "owner_email": "fiche projet",
    "context_version": "fiche projet",
}
SETTING_LABELS = {
    "visibility": ("Visibilité", {"private": "Privé", "internal": "Interne à l'organisation"}),
    "default_branch": ("Branche par défaut", None),
    "merge_methods": ("Modes de fusion", {"squash": "Fusion écrasée", "merge": "Commit de fusion", "rebase": "Rebase"}),
    "delete_branch_on_merge": ("Supprimer la branche après fusion", None),
}
PROTECTION_LABELS = {
    "required_reviews": "Approbations requises",
    "dismiss_stale_reviews": "Approbations annulées par un nouveau commit",
    "required_checks": "Contrôles requis",
    "enforce_admins": "Règles appliquées aux administrateurs",
    "allow_force_pushes": "Poussée forcée",
    "allow_deletions": "Suppression de la branche protégée",
}


def placeholders_in(text: str) -> set[str]:
    return set(PLACEHOLDER.findall(text))


def _show(value: Any, names: dict[str, str] | None = None) -> str:
    if isinstance(value, bool):
        return "Oui" if value else "Non"
    if isinstance(value, list):
        return ", ".join(names.get(v, v) if names else str(v) for v in value) or "—"
    if names and value in names:
        return names[value]
    return str(value)


def settings_rows(template: dict[str, Any]) -> list[dict[str, Any]]:
    ref = f"gabarit {template['slug']}@{template['version']}"
    settings = template["settings"]
    rows = []
    for key, (label, names) in SETTING_LABELS.items():
        if key in settings:
            rows.append({"key": key, "label": label, "value": _show(settings[key], names), "provenance": ref})
    for key, label in PROTECTION_LABELS.items():
        value = settings.get("protection", {}).get(key)
        if value is None:
            continue
        if key in ("allow_force_pushes", "allow_deletions"):
            shown = "Autorisée" if value else "Interdite"
        else:
            shown = _show(value)
        rows.append(
            {
                "key": f"protection.{key}",
                "label": f"Protection de {settings.get('default_branch', 'main')} : {label.lower()}",
                "value": shown,
                "provenance": ref,
            }
        )
    return rows


def render(
    *,
    template: dict[str, Any],
    entry: dict[str, Any],
    project: dict[str, Any],
    context: dict[str, Any] | None,
    context_version: int | None,
    registries: list[str],
    issuer: dict[str, Any] | None,
    origin: str,
    organizations: list[str],
) -> dict[str, Any]:
    """Dossier rendu d'un dépôt. `blocked` non vide : rien ne doit en sortir."""
    blocked: list[dict[str, str]] = []
    notices: list[str] = []
    repository = f"{entry['organization']}/{entry['name']}"
    if entry["organization"] not in organizations:
        blocked.append(
            {
                "code": "organization_not_allowed",
                "message": f"Organisation « {entry['organization']} » retirée des organisations GitHub autorisées.",
            }
        )
    if context is None:
        blocked.append(
            {"code": "context_missing", "message": "Fiche projet non publiée : le dépôt en reprend la finalité."}
        )
    if not registries:
        blocked.append(
            {
                "code": "registry_missing",
                "message": f"Aucun registre approuvé par la politique de « {entry['environment']} ».",
            }
        )
    if issuer is None:
        blocked.append(
            {
                "code": "ci_issuer_missing",
                "message": "Aucun émetteur OIDC GitHub Actions déclaré (Administration, Intégration continue).",
            }
        )
    registry = registries[0] if registries else "registre-non-approuve.invalid"
    values = {
        "template": template["slug"],
        "template_version": template["version"],
        "project": project["slug"],
        "app": entry["app"],
        "environment": entry["environment"],
        "registry": registry,
        "registry_host": registry.split("/", 1)[0],
        "origin": origin.rstrip("/"),
        "audience": (issuer or {}).get("audience") or "audience-non-declaree",
        "purpose_json": json.dumps((context or {}).get("purpose") or "", ensure_ascii=False),
        "app_kind": (context or {}).get("app_kind") or "non-renseigne",
        "owner_email": (context or {}).get("owner_email") or "responsable-non-renseigne@demo.invalid",
        "context_version": str(context_version or 0),
    }
    files = []
    for spec in template["files"]:
        used = sorted(placeholders_in(spec["content"]))
        content = PLACEHOLDER.sub(lambda m: values[m.group(1)], spec["content"])
        raw = content.encode("utf-8")
        files.append(
            {
                "path": spec["path"],
                "title": spec.get("title") or spec["path"],
                "content": content,
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "provenance": sorted({PLACEHOLDERS[p] for p in used} | {"gabarit"}),
            }
        )
    if len(registries) > 1:
        notices.append(f"Plusieurs registres approuvés : le premier ({registry}) est retenu.")
    notices.append(
        "Actions GitHub référencées par étiquette de version : à épingler par empreinte avant la production "
        "(non vérifié)."
    )
    notices.append("Analyse de l'image : étape à brancher, adaptateur Scanoria non vérifié.")
    notices.append("Connexion au registre : identifiants propres à la CI, jamais transmis à Rackloom.")
    values_rows = [
        {"key": k, "value": values[k], "provenance": PLACEHOLDERS[k]}
        for k in ("project", "app", "environment", "registry", "origin", "audience", "app_kind", "owner_email")
    ]
    body = {
        "repository": repository,
        "template": f"{template['slug']}@{template['version']}",
        "settings": settings_rows(template),
        "files": [{k: f[k] for k in ("path", "sha256", "bytes")} for f in files],
    }
    digest = hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return {
        "repository": repository,
        "template": body["template"],
        "settings": body["settings"],
        "files": files,
        "values": values_rows,
        "notices": notices,
        "blocked": blocked,
        "digest": digest,
    }
