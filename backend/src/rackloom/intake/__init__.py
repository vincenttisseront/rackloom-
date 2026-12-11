"""Cadrage d'un projet : fiche de contexte versionnée (ADR-0022, idée n° 1).

La fiche ne contient que du besoin (catégorie A) : finalité, type d'application, personnes,
exposition souhaitée, données personnelles, exploitation attendue. Aucun réseau, aucune taille,
aucun nom de machine : une valeur technique est refusée (422 `locked_field`), comme dans une demande.

Chaque publication crée une version immuable. Avant toute modification, l'état courant est figé
(« instantané avant modification ») et la comparaison avant / après est montrée ; revenir à une
version antérieure crée une nouvelle version au contenu de l'ancienne, jamais une réécriture.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any
from uuid import UUID

from .. import audit
from ..canonical import digest
from ..db import Conn, Jsonb
from ..errors import ApiError, forbidden
from ..identity.authz import Principal, require_project
from ..ids import uuid7

SCHEMA = "rackloom.project-context/v1"

# Ordre d'affichage : celui des tableaux et de la comparaison avant / après.
FIELDS: dict[str, dict[str, Any]] = {
    "purpose": {"type": "text", "max": 500, "required": True, "label": "Finalité du projet"},
    "app_kind": {
        "type": "enum",
        "required": True,
        "label": "Type d'application",
        "values": {
            "web": "Application web",
            "api": "API",
            "worker": "Traitement en tâche de fond",
            "batch": "Traitement planifié",
            "static": "Site statique",
        },
    },
    "owner_email": {"type": "email", "required": True, "label": "Responsable"},
    "backup_owner_email": {"type": "email", "required": False, "label": "Suppléant"},
    "repository": {"type": "repository", "required": False, "label": "Dépôt de code"},
    "dependencies": {
        "type": "multi",
        "required": False,
        "label": "Dépendances",
        "values": {
            "postgresql": "Base PostgreSQL",
            "mysql": "Base MySQL / MariaDB",
            "redis": "Cache Redis",
            "rabbitmq": "File de messages",
            "object_storage": "Stockage d'objets",
            "smtp": "Envoi de courriels",
            "directory": "Annuaire d'entreprise",
        },
    },
    "exposure": {
        "type": "enum",
        "required": True,
        "label": "Exposition souhaitée",
        "values": {"internal": "Interne", "partner": "Partenaires", "public": "Internet"},
    },
    "personal_data": {"type": "bool", "required": True, "label": "Données personnelles"},
    "criticality": {
        "type": "enum",
        "required": True,
        "label": "Criticité",
        "values": {"low": "Faible", "medium": "Moyenne", "high": "Élevée"},
    },
    "backup": {
        "type": "enum",
        "required": True,
        "label": "Sauvegarde attendue",
        "values": {"none": "Aucune", "daily": "Quotidienne", "hourly": "Toutes les heures"},
    },
    "maintenance_window": {
        "type": "enum",
        "required": False,
        "label": "Fenêtre d'intervention",
        "values": {
            "business_hours": "Heures ouvrées",
            "night": "La nuit",
            "weekend": "Le week-end",
            "any": "À tout moment",
        },
    },
    "end_of_life": {"type": "date", "required": False, "label": "Date de fin prévue"},
    "notes": {"type": "text", "max": 500, "required": False, "label": "Remarques"},
}

# Une valeur technique n'a rien à faire dans la fiche : adresse IP, réseau CIDR, VLAN, taille machine.
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b")
_IPV6 = re.compile(r"\b(?:[0-9a-f]{1,4}:){2,7}[0-9a-f]{0,4}\b", re.IGNORECASE)
_TECH_WORDS = re.compile(r"\b(vlan|vcpu|datastore|cluster vsphere|portgroup)\b", re.IGNORECASE)
_EMAIL = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$")
_REPOSITORY = re.compile(r"^https://(?P<host>[A-Za-z0-9.-]+)/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?$")


def _technical(text: str) -> str | None:
    if _IPV4.search(text) or _IPV6.search(text):
        return "adresse IP"
    m = _TECH_WORDS.search(text)
    return m.group(1) if m else None


def validate(raw: Any) -> dict[str, Any]:
    """Valide une fiche complète. Retourne la fiche normalisée (clés connues, valeurs bornées)."""
    if not isinstance(raw, dict):
        raise ApiError(422, "invalid_context", "objet de fiche attendu", field="/context")
    extra = sorted(set(raw) - set(FIELDS))
    if extra:
        raise ApiError(
            422, "unknown_field", f"champ « {extra[0]} » absent de la fiche projet", field=f"/context/{extra[0]}"
        )
    out: dict[str, Any] = {}
    for key, spec in FIELDS.items():
        value = raw.get(key)
        pointer = f"/context/{key}"
        if value in (None, "", []):
            if spec["required"]:
                raise ApiError(422, "missing_field", f"« {spec['label']} » est requis", field=pointer)
            continue
        kind = spec["type"]
        if kind == "text":
            if not isinstance(value, str) or len(value.strip()) > spec["max"]:
                raise ApiError(
                    422, "invalid_value", f"{spec['label']} : {spec['max']} caractères au plus", field=pointer
                )
            found = _technical(value)
            if found:
                raise ApiError(
                    422,
                    "locked_field",
                    f"{spec['label']} : valeur technique refusée ({found}) ; Rackloom choisit la technique",
                    field=pointer,
                )
            out[key] = value.strip()
        elif kind == "enum":
            if value not in spec["values"]:
                raise ApiError(422, "invalid_value", f"{spec['label']} : valeur non proposée", field=pointer)
            out[key] = value
        elif kind == "multi":
            if not isinstance(value, list) or any(v not in spec["values"] for v in value):
                raise ApiError(422, "invalid_value", f"{spec['label']} : valeur non proposée", field=pointer)
            out[key] = sorted(set(value), key=list(spec["values"]).index)
        elif kind == "bool":
            if not isinstance(value, bool):
                raise ApiError(422, "invalid_value", f"{spec['label']} : oui ou non", field=pointer)
            out[key] = value
        elif kind == "email":
            if not isinstance(value, str) or not _EMAIL.match(value.strip()):
                raise ApiError(422, "invalid_value", f"{spec['label']} : adresse de courriel attendue", field=pointer)
            out[key] = value.strip().lower()
        elif kind == "repository":
            m = _REPOSITORY.match(value) if isinstance(value, str) else None
            if m is None or len(value) > 200 or _IPV4.fullmatch(m.group("host")):
                raise ApiError(
                    422,
                    "invalid_value",
                    "Dépôt de code : adresse https://hôte/organisation/dépôt attendue, sans identifiant",
                    field=pointer,
                )
            out[key] = value.rstrip("/")
        elif kind == "date":
            try:
                day = date.fromisoformat(value)
            except (TypeError, ValueError) as exc:
                raise ApiError(
                    422, "invalid_value", f"{spec['label']} : date AAAA-MM-JJ attendue", field=pointer
                ) from exc
            out[key] = day.isoformat()
    if out.get("backup_owner_email") and out["backup_owner_email"] == out.get("owner_email"):
        raise ApiError(
            422,
            "invalid_value",
            "le suppléant doit être une autre personne que le responsable",
            field="/context/backup_owner_email",
        )
    return out


def display_value(key: str, value: Any) -> str:
    spec = FIELDS[key]
    if value in (None, "", []):
        return "—"
    if spec["type"] == "enum":
        return str(spec["values"].get(value, value))
    if spec["type"] == "multi":
        return ", ".join(spec["values"].get(v, v) for v in value)
    if spec["type"] == "bool":
        return "Oui" if value else "Non"
    return str(value)


def compare(before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    """Tableau avant / après, une ligne par champ de la fiche."""
    before = before or {}
    rows = []
    for key, spec in FIELDS.items():
        old, new = before.get(key), after.get(key)
        if old == new:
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


def current(conn: Conn, project_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM project_context_versions WHERE project_id = %s ORDER BY version DESC LIMIT 1", (project_id,)
    ).fetchone()


def get_version(conn: Conn, project_id: UUID, version: int) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM project_context_versions WHERE project_id = %s AND version = %s", (project_id, version)
    ).fetchone()


def list_versions(conn: Conn, project_id: UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_context_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.project_id = %s ORDER BY v.version DESC",
        (project_id,),
    ).fetchall()


def can_edit(principal: Principal, project: dict[str, Any]) -> bool:
    if principal.is_platform_admin and principal.can_see_project(project["id"]):
        return True
    if project.get("referent_user_id") is not None and project["referent_user_id"] == principal.user_id:
        return True
    return principal.has_role("operator", project["id"]) or principal.has_role("project_admin", project["id"])


def require_editor(principal: Principal, project: dict[str, Any]) -> None:
    require_project(principal, project["id"])
    if principal.is_service:
        raise forbidden("une identité de service ne modifie pas la fiche projet")
    if not can_edit(principal, project):
        raise forbidden("seuls le référent, les opérateurs et les administrateurs du projet modifient la fiche")


def preview(conn: Conn, principal: Principal, project: dict[str, Any], raw: Any) -> dict[str, Any]:
    """Montre l'instantané courant et la comparaison, sans rien écrire."""
    require_editor(principal, project)
    ctx = validate(raw)
    cur = current(conn, project["id"])
    rows = compare(cur["context"] if cur else None, ctx)
    return {
        "snapshot": version_view(cur),
        "rows": rows,
        "changed": sum(1 for r in rows if r["change"] != "unchanged"),
        "digest": digest(ctx),
    }


def publish(
    conn: Conn,
    principal: Principal,
    project: dict[str, Any],
    raw: Any,
    *,
    reason: str,
    expected_version: int | None,
    suite: dict[str, Any] | None = None,
    restored_from: int | None = None,
) -> dict[str, Any]:
    require_editor(principal, project)
    reason = (reason or "").strip()
    if not reason or len(reason) > 500:
        raise ApiError(422, "invalid_reason", "motif requis (500 caractères au plus)", field="/reason")
    ctx = validate(raw)
    cur = current(conn, project["id"])
    cur_no = cur["version"] if cur else 0
    # L'instantané montré avant modification doit être celui qu'on remplace : sinon, quelqu'un a publié
    # entre-temps et la comparaison affichée était fausse.
    if expected_version is None or expected_version != cur_no:
        raise ApiError(
            409,
            "stale_snapshot",
            f"la fiche a changé depuis l'aperçu (version {cur_no}) : relisez la comparaison avant de publier",
            details={"current_version": cur_no},
        )
    new_digest = digest(ctx)
    if cur is not None and cur["digest"] == new_digest:
        raise ApiError(422, "no_change", "aucune différence avec la version courante")
    rows = compare(cur["context"] if cur else None, ctx)
    row = conn.execute(
        "INSERT INTO project_context_versions (id, project_id, version, digest, context, reason, "
        "previous_version, previous_digest, snapshot, suite_slug, suite_version, suite_digest, restored_from, "
        "created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            project["id"],
            cur_no + 1,
            new_digest,
            Jsonb(ctx),
            reason,
            cur_no or None,
            cur["digest"] if cur else None,
            Jsonb(cur["context"]) if cur else None,
            suite["slug"] if suite else None,
            suite["version"] if suite else None,
            suite["digest"] if suite else None,
            restored_from,
            principal.user_id,
        ),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="project.context.restore" if restored_from else "project.context.publish",
        outcome="ok",
        project_id=project["id"],
        targets={"version": row["version"], "digest": new_digest, "previous_digest": row["previous_digest"]},
        versions={"suite": f"{suite['slug']}@{suite['version']}" if suite else None},
        policy_decision={"reason": reason, "changed_fields": [r["field"] for r in rows if r["change"] != "unchanged"]},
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
    require_editor(principal, project)
    old = get_version(conn, project["id"], version)
    if old is None:
        raise ApiError(404, "not_found", f"version {version} introuvable")
    return publish(
        conn,
        principal,
        project,
        old["context"],
        reason=reason,
        expected_version=expected_version,
        restored_from=version,
    )


def version_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    ctx = row["context"]
    return {
        "version": row["version"],
        "digest": row["digest"],
        "context": ctx,
        "table": [{"field": k, "label": s["label"], "value": display_value(k, ctx.get(k))} for k, s in FIELDS.items()],
        "reason": row["reason"],
        "previous_version": row.get("previous_version"),
        "previous_digest": row.get("previous_digest"),
        "restored_from": row.get("restored_from"),
        "suite": (
            {"slug": row["suite_slug"], "version": row["suite_version"], "digest": row["suite_digest"]}
            if row.get("suite_slug")
            else None
        ),
        "created_at": row["created_at"].isoformat(timespec="seconds"),
        "author": row.get("author_name"),
    }


def fields_view() -> list[dict[str, Any]]:
    out = []
    for key, spec in FIELDS.items():
        item: dict[str, Any] = {
            "field": key,
            "label": spec["label"],
            "type": spec["type"],
            "required": spec["required"],
        }
        if "values" in spec:
            item["options"] = [{"value": v, "label": label} for v, label in spec["values"].items()]
        if "max" in spec:
            item["max_length"] = spec["max"]
        out.append(item)
    return out


def chat_summary(conn: Conn, project_id: UUID) -> dict[str, Any] | None:
    """Ce que l'assistant reçoit de la fiche : du besoin, sans adresses de courriel ni dépôt."""
    cur = current(conn, project_id)
    if cur is None:
        return None
    ctx = cur["context"]
    return {
        "version": cur["version"],
        "purpose": ctx.get("purpose"),
        "app_kind": display_value("app_kind", ctx.get("app_kind")),
        "exposure": display_value("exposure", ctx.get("exposure")),
        "personal_data": ctx.get("personal_data"),
        "criticality": display_value("criticality", ctx.get("criticality")),
        "end_of_life": ctx.get("end_of_life"),
    }
