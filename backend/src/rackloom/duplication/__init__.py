"""Duplication d'un environnement vers un autre (ADR-0023, vague 2, évolution 6).

On reprend le **besoin** de ce qui tourne dans l'environnement source (machines créées par une demande,
applications livrées) et on ouvre, pour l'environnement cible, des demandes ordinaires : nouvelle
résolution des machines par le résolveur, nouveau rendu des applications pour la cible, approbation et
admission habituelles. Rien n'est copié de la technique de la source et rien ne s'exécute à la création.
La production n'est jamais implicite. Chaque duplication est consignée élément par élément.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import psycopg

from .. import audit, projects, registry, resolver
from ..apps import list_apps, releases
from ..changes import service
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..identity.authz import Principal, require_project, require_role
from ..ids import uuid7
from ..resolver import containers

MAX_ITEMS = 30
STATE_LABELS = {
    "absent": "Absent de la cible",
    "present": "Déjà présent dans la cible",
    "same": "Même version dans la cible",
    "other": "Autre version dans la cible",
}


def _envs(conn: Conn, project: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {e["slug"]: e for e in projects.environments(conn, project["id"])}


def _is_prod(env: dict[str, Any]) -> bool:
    return env["kind"] == "prod" or bool(env.get("is_production"))


def _pair(conn: Conn, project: dict[str, Any], body: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    envs = _envs(conn, project)
    source = envs.get(str(body.get("source") or ""))
    target = envs.get(str(body.get("target") or ""))
    if source is None:
        raise ApiError(422, "unknown_environment", "environnement source du projet attendu", field="/source")
    if target is None:
        raise ApiError(422, "unknown_environment", "environnement cible du projet attendu", field="/target")
    if source["id"] == target["id"]:
        raise ApiError(422, "same_environment", "choisissez une cible différente de la source", field="/target")
    return source, target


def _env_view(env: dict[str, Any]) -> dict[str, Any]:
    return {"slug": env["slug"], "name": env["name"], "kind": env["kind"], "is_production": _is_prod(env)}


def _vm_items(conn: Conn, project: dict[str, Any], source: dict[str, Any], target: dict[str, Any]) -> list[dict]:
    rows = conn.execute(
        "SELECT d.*, c.seq, c.kind AS change_kind, c.title AS change_title, "
        "EXISTS (SELECT 1 FROM request_versions v WHERE v.change_id = c.id) AS has_need FROM deployments d "
        "JOIN changes c ON c.id = d.created_by_change_id "
        "WHERE d.project_id = %s AND d.environment_id = %s AND d.status = 'active' ORDER BY d.created_at",
        (project["id"], source["id"]),
    ).fetchall()
    items = []
    for d in rows:
        present = conn.execute(
            "SELECT count(*) AS n FROM deployments WHERE project_id = %s AND environment_id = %s "
            "AND template_slug = %s AND status IN ('active', 'pending')",
            (project["id"], target["id"], d["template_slug"]),
        ).fetchone()
        names = ", ".join(i.get("name", "?") for i in d["instances"] or []) or d["template_slug"]
        eligible = d["change_kind"] == "create" and bool(d["has_need"])
        items.append(
            {
                "id": f"vm:{d['id']}",
                "kind": "vm",
                "kind_label": "Machines",
                "label": f"{d['template_slug']} · {names}",
                "source": {
                    "ref": f"CHG-{d['seq']:04d}",
                    "change_id": str(d["created_by_change_id"]),
                    "detail": d["change_title"],
                },
                "target_state": "present" if present and present["n"] else "absent",
                "eligible": eligible,
                "reason": None
                if eligible
                else (
                    "aucun besoin enregistré à reprendre"
                    if d["change_kind"] == "create"
                    else "seule une demande de création peut être reprise"
                ),
            }
        )
    return items


def _app_items(conn: Conn, project: dict[str, Any], source: dict[str, Any], target: dict[str, Any]) -> list[dict]:
    items = []
    for app in list_apps(conn, project["id"]):
        running = releases.deployed(conn, app["id"], source["id"])
        if running is None:
            continue
        there = releases.deployed(conn, app["id"], target["id"])
        state = "absent" if there is None else ("same" if there["app_version"] == running["app_version"] else "other")
        items.append(
            {
                "id": f"app:{app['slug']}",
                "kind": "app",
                "kind_label": "Application",
                "label": f"{app['slug']} · version {running['app_version']}",
                "source": {
                    "release_id": str(running["id"]),
                    "version": running["app_version"],
                    "hostname": (running["rendered"] or {}).get("hostname"),
                },
                "target_state": state,
                "target_version": there["app_version"] if there else None,
                "eligible": state != "same",
                "reason": "déjà livrée dans la même version" if state == "same" else None,
            }
        )
    return items


def inventory(conn: Conn, principal: Principal, project: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """Ce qui tourne dans la source et ce qu'il en est dans la cible : rien n'est écrit."""
    require_project(principal, project["id"])
    source, target = _pair(conn, project, body)
    items = _vm_items(conn, project, source, target) + _app_items(conn, project, source, target)
    for it in items:
        it["target_state_label"] = STATE_LABELS[it["target_state"]]
    return {"source": _env_view(source), "target": _env_view(target), "items": items}


def _selected(conn: Conn, project: dict[str, Any], body: dict[str, Any]) -> tuple[dict, dict, list[dict]]:
    source, target = _pair(conn, project, body)
    wanted = body.get("items")
    if not isinstance(wanted, list) or not 1 <= len(wanted) <= MAX_ITEMS or any(not isinstance(w, str) for w in wanted):
        raise ApiError(422, "invalid_value", f"choisissez 1 à {MAX_ITEMS} éléments", field="/items")
    known = {
        it["id"]: it for it in _vm_items(conn, project, source, target) + _app_items(conn, project, source, target)
    }
    out = []
    for w in wanted:
        it = known.get(w)
        if it is None:
            raise ApiError(422, "unknown_item", f"élément inconnu dans la source : {w}", field="/items")
        if not it["eligible"]:
            raise ApiError(422, "not_duplicable", f"{it['label']} : {it['reason']}", field="/items")
        out.append(it)
    if _is_prod(target) and body.get("confirm_production") is not True:
        raise ApiError(
            422,
            "production_not_confirmed",
            "la production n'est jamais choisie par défaut : confirmez-la explicitement",
            field="/confirm_production",
        )
    return source, target, out


def _vm_need(conn: Conn, principal: Principal, item: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    change = service.get_change(conn, principal, UUID(item["source"]["change_id"]))
    version = service.current_version(conn, change)
    if version is None:
        raise ApiError(409, "no_version", "aucun besoin à reprendre")
    need = dict(version["need"])
    need["environment"] = target["slug"]
    need["confirm_production"] = _is_prod(target)
    return need


def _input_rows(conn: Conn, need: dict[str, Any]) -> list[dict[str, str]]:
    """Entrées reprises telles quelles, avec les libellés du contrat du template."""
    slug = (need.get("service") or {}).get("template")
    tpl = registry.latest_published(conn, slug) if isinstance(slug, str) else None
    spec = ((tpl or {}).get("contract") or {}).get("inputs") or {}
    rows = []
    for key, value in (need.get("inputs") or {}).items():
        field = spec.get(key) or {}
        shown = (field.get("value_labels") or {}).get(value, value)
        rows.append({"field": key, "label": field.get("label") or key, "value": str(shown)})
    return rows


def preview(conn: Conn, principal: Principal, project: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """Pour chaque élément : ce que la cible recevra, recalculé pour elle, et ce qui la bloque."""
    require_project(principal, project["id"])
    source, target, items = _selected(conn, project, body)
    out = []
    for it in items:
        if it["kind"] == "vm":
            need = resolver.validate_need(_vm_need(conn, principal, it, target))
            provenance = resolver.validate_provenance({}, need)
            res = resolver.resolve(conn, principal=principal, project=project, need=need, provenance=provenance)
            out.append(
                {
                    **it,
                    "outcome": res["outcome"],
                    "blocked": [{"code": b["code"], "message": b["message"]} for b in res["blocks"]],
                    "inputs": _input_rows(conn, need),
                    "note": f"Même besoin, nouvelle résolution pour {target['name']} à la création de la demande.",
                }
            )
            continue
        slug = it["id"].split(":", 1)[1]
        version = it["source"]["version"]
        running = releases.deployed(conn, list_apps_by_slug(conn, project)[slug]["id"], source["id"])
        pv = releases.preview(conn, principal, project, slug, {"environment": target["slug"], "version": version})
        rows = containers.compare_values((running or {}).get("rendered"), pv["rendered"])
        out.append(
            {
                **it,
                "outcome": "blocked" if pv["blocked"] else "resolved",
                "blocked": [{"code": b["code"], "message": b["message"]} for b in pv["blocked"]],
                "digest": pv["digest"],
                "hostname": pv["rendered"].get("hostname"),
                "rows": [r for r in rows if r["change"] != "unchanged"],
                "snapshot": pv["snapshot"],
                "note": (
                    f"Version {version} rendue pour {target['name']} ; comparée à ce qui tourne en {source['name']}."
                ),
            }
        )
    return {"source": _env_view(source), "target": _env_view(target), "items": out}


def list_apps_by_slug(conn: Conn, project: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {a["slug"]: a for a in list_apps(conn, project["id"])}


def create(
    conn: Conn, principal: Principal, project: dict[str, Any], body: dict[str, Any], request_id: str | None = None
) -> dict[str, Any]:
    """Ouvre une demande ordinaire par élément ; un refus n'empêche pas les autres et reste consigné."""
    if set(body) - {"source", "target", "items", "reason", "confirm_production", "digests"}:
        raise ApiError(422, "unknown_field", "champ refusé", field="/")
    require_project(principal, project["id"])
    source, target, items = _selected(conn, project, body)
    require_role(principal, "operator", project["id"], target["id"])
    reason = str(body.get("reason") or "").strip()
    if not reason or len(reason) > 500:
        raise ApiError(422, "invalid_reason", "motif requis (500 caractères au plus)", field="/reason")
    digests = body.get("digests") or {}
    if not isinstance(digests, dict):
        raise ApiError(422, "invalid_value", "empreintes attendues par élément", field="/digests")
    confirm = body.get("confirm_production") is True
    results = []
    for it in items:
        try:
            with conn.transaction():
                if it["kind"] == "vm":
                    res = service.duplicate(
                        conn,
                        principal,
                        UUID(it["source"]["change_id"]),
                        request_id,
                        environment=target["slug"],
                        confirm_production=confirm,
                    )
                    ch = res["change"]
                    results.append(
                        {
                            "id": it["id"],
                            "label": it["label"],
                            "outcome": "created",
                            "kind": "change",
                            "change_id": str(ch["id"]),
                            "ref": service.change_ref(ch),
                            "state": ch["state"],
                        }
                    )
                else:
                    slug = it["id"].split(":", 1)[1]
                    rel = releases.create(
                        conn,
                        principal,
                        project,
                        slug,
                        {
                            "environment": target["slug"],
                            "version": it["source"]["version"],
                            "reason": reason,
                            **({"expected_digest": digests[it["id"]]} if digests.get(it["id"]) else {}),
                        },
                        request_id=request_id,
                    )
                    results.append(
                        {
                            "id": it["id"],
                            "label": it["label"],
                            "outcome": "created",
                            "kind": "release",
                            "release_id": rel["id"],
                            "change_id": rel["change_id"],
                            "state": rel["state"],
                        }
                    )
        except ApiError as exc:
            results.append(
                {"id": it["id"], "label": it["label"], "outcome": "refused", "code": exc.code, "message": exc.message}
            )
        except psycopg.Error:
            results.append(
                {
                    "id": it["id"],
                    "label": it["label"],
                    "outcome": "refused",
                    "code": "conflict",
                    "message": "conflit d'écriture : réessayez",
                }
            )
    row_id = uuid7()
    conn.execute(
        "INSERT INTO env_duplications (id, project_id, source_environment_id, target_environment_id, reason, items, "
        "results, created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (
            row_id,
            project["id"],
            source["id"],
            target["id"],
            reason,
            Jsonb([it["id"] for it in items]),
            Jsonb(results),
            principal.user_id,
        ),
    )
    created = sum(1 for r in results if r["outcome"] == "created")
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="environment.duplicate",
        outcome="ok" if created == len(results) else ("partial" if created else "refused"),
        project_id=project["id"],
        targets={"source": source["slug"], "target": target["slug"], "items": len(items), "created": created},
        request_id=request_id,
    )
    return {
        "id": str(row_id),
        "source": _env_view(source),
        "target": _env_view(target),
        "results": results,
        "created": created,
    }


def history(conn: Conn, principal: Principal, project: dict[str, Any]) -> list[dict[str, Any]]:
    require_project(principal, project["id"])
    rows = conn.execute(
        "SELECT d.*, s.name AS source_name, t.name AS target_name, u.display_name AS by_name "
        "FROM env_duplications d JOIN environments s ON s.id = d.source_environment_id "
        "JOIN environments t ON t.id = d.target_environment_id LEFT JOIN users u ON u.id = d.created_by "
        "WHERE d.project_id = %s ORDER BY d.created_at DESC LIMIT 20",
        (project["id"],),
    ).fetchall()
    return [
        {
            "id": str(r["id"]),
            "source": r["source_name"],
            "target": r["target_name"],
            "reason": r["reason"],
            "results": r["results"],
            "by": r["by_name"],
            "at": r["created_at"].isoformat(timespec="seconds"),
        }
        for r in rows
    ]
