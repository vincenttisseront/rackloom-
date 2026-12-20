"""Retour arrière en un clic (ADR-0023, évolution n° 9).

Un clic prépare une **demande ordinaire** de retour à l'état précédent ; elle suit le dépôt, le plan et
l'approbation habituels (invariants 9, 11 et 17 : aucun retour automatique, aucune suppression). Sont
couverts : la livraison précédente d'une application (N-1 dans le même environnement) et la configuration
précédente d'une machine (besoin de la demande réussie d'avant, recalculé par le résolveur). Les documents
du projet (fiche, plan, accès, définitions d'application) gardent leur « Revenir à cette version ».
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from .. import audit, outcome, projects, resolver
from ..apps import list_apps, releases
from ..changes import service
from ..db import Conn
from ..errors import ApiError, not_found
from ..identity.authz import Principal, require_project, require_role
from ..ids import uuid7
from ..resolver import containers

BUSY = ("draft", "validated", "planning", "plan_ready", "approved", "executing", "verifying", "uncertain",
        "reconciling", "blocked", "needs_info")
DOCUMENTS = (
    ("fiche", "Fiche projet", "project_context_versions", "cadrage"),
    ("plan", "Plan d'assemblage", "project_assembly_versions", "assemblage"),
    ("access", "Déclaration d'accès", "project_access_versions", "acces"),
)


def _deployment(conn: Conn, item_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM deployments WHERE id = %s", (UUID(item_id.split(":", 1)[1]),)).fetchone()
    if row is None:
        raise not_found("déploiement")
    return row


def _envs(conn: Conn, project: dict[str, Any]) -> dict[UUID, dict[str, Any]]:
    return {e["id"]: e for e in projects.environments(conn, project["id"])}


def _simulated_start(current: bool, target: bool | None) -> dict[str, Any]:
    """T02 : dit si l'état en place (point de départ) et l'état visé viennent d'exécutions simulées."""
    note = None
    if current and target:
        note = ("Point de départ simulé : l'état en place et l'état visé viennent tous deux d'exécutions "
                "simulées, rien de réel n'avait été modifié.")
    elif current:
        note = ("Point de départ simulé : l'état en place vient d'une exécution simulée, rien de réel n'avait "
                "été modifié.")
    elif target:
        note = "L'état visé vient d'une exécution simulée : il n'a jamais été réellement en place."
    return {"current_simulated": current, "target_simulated": target, "simulated_note": note}


def _app_items(conn: Conn, project: dict[str, Any]) -> list[dict[str, Any]]:
    items = []
    envs = _envs(conn, project)
    for app in list_apps(conn, project["id"]):
        for env in envs.values():
            running = releases.deployed(conn, app["id"], env["id"])
            if running is None:
                continue
            target = releases.rollback_target(conn, app["id"], env["id"])
            pending = conn.execute(
                "SELECT app_version FROM app_releases WHERE app_id = %s AND environment_id = %s "
                "AND state IN ('planned', 'approved') LIMIT 1",
                (app["id"], env["id"]),
            ).fetchone()
            reason = None
            if target is None:
                reason = "aucune version précédente livrée dans cet environnement"
            elif pending is not None:
                reason = f"une livraison (version {pending['app_version']}) est déjà en attente"
            items.append({
                "id": f"app:{app['slug']}:{env['slug']}",
                "kind": "app",
                "kind_label": "Application",
                "label": app["slug"],
                "environment": env["slug"],
                "environment_name": env["name"],
                "is_production": env["is_production"],
                "current": f"version {running['app_version']}",
                "target": f"version {target['app_version']}" if target else None,
                "eligible": reason is None,
                "reason": reason,
                **_simulated_start(bool(running["simulated"]), bool(target["simulated"]) if target else None),
            })
    return items


def _deployment_changes(conn: Conn, dep: dict[str, Any]) -> list[dict[str, Any]]:
    """Demandes réussies de création ou de modification du déploiement, de la plus ancienne à la plus récente."""
    return list(conn.execute(
        "SELECT * FROM changes WHERE (id = %s OR deployment_id = %s) AND kind IN ('create', 'modify') "
        "AND state = 'succeeded' ORDER BY updated_at, created_at",
        (dep["created_by_change_id"], dep["id"]),
    ).fetchall())


def _vm_versions(conn: Conn, dep: dict[str, Any]) -> tuple[dict | None, dict | None]:
    """(besoin en place, besoin précédent différent) avec leurs demandes."""
    done = []
    for c in _deployment_changes(conn, dep):
        v = service.current_version(conn, c)
        if v is not None:
            done.append({"change": c, "need": v["need"]})
    if not done:
        return None, None
    current = done[-1]
    for earlier in reversed(done[:-1]):
        if (earlier["need"].get("inputs") or {}) != (current["need"].get("inputs") or {}):
            return current, earlier
    return current, None


def _vm_items(conn: Conn, project: dict[str, Any]) -> list[dict[str, Any]]:
    items = []
    envs = _envs(conn, project)
    rows = conn.execute(
        "SELECT * FROM deployments WHERE project_id = %s AND status = 'active' ORDER BY created_at",
        (project["id"],),
    ).fetchall()
    for dep in rows:
        env = envs.get(dep["environment_id"])
        if env is None:
            continue
        current, previous = _vm_versions(conn, dep)
        busy = conn.execute(
            "SELECT id FROM changes WHERE deployment_id = %s AND state = ANY(%s) LIMIT 1", (dep["id"], list(BUSY))
        ).fetchone()
        reason = None
        if current is None or previous is None:
            reason = "aucune configuration précédente à reprendre"
        elif busy is not None:
            reason = "une demande est déjà en cours sur ces machines"
        names = ", ".join(i.get("name", "?") for i in dep["instances"] or []) or dep["template_slug"]
        items.append({
            "id": f"vm:{dep['id']}",
            "kind": "vm",
            "kind_label": "Machines",
            "label": f"{dep['template_slug']} · {names}",
            "environment": env["slug"],
            "environment_name": env["name"],
            "is_production": env["is_production"],
            "current": service.change_ref(current["change"]) if current else None,
            "target": service.change_ref(previous["change"]) if previous else None,
            "eligible": reason is None,
            "reason": reason,
            **_simulated_start(
                bool(current) and outcome.is_simulated(conn, current["change"]["id"]),
                outcome.is_simulated(conn, previous["change"]["id"]) if previous else None,
            ),
        })
    return items


def _documents(conn: Conn, project: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for key, label, table, page in DOCUMENTS:
        row = conn.execute(f"SELECT count(*) AS n FROM {table} WHERE project_id = %s", (project["id"],)).fetchone()
        n = int(row["n"]) if row else 0
        out.append({"id": key, "label": label, "versions": n, "page": page, "available": n > 1})
    apps = conn.execute(
        "SELECT a.slug, count(v.*) AS n FROM project_apps a JOIN app_versions v ON v.app_id = a.id "
        "WHERE a.project_id = %s GROUP BY a.slug ORDER BY a.slug",
        (project["id"],),
    ).fetchall()
    for a in apps:
        out.append({"id": f"app-def:{a['slug']}", "label": f"Définition de {a['slug']}", "versions": int(a["n"]),
                    "page": f"applications/{a['slug']}", "available": int(a["n"]) > 1})
    return out


def history(conn: Conn, project_id: UUID, limit: int = 20) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT r.*, u.display_name AS by_name, e.slug AS env_slug, c.seq, c.state AS change_state, "
        f"(c.state = 'succeeded' AND {outcome.simulated_sql('c.id')}) AS change_simulated "
        "FROM rollbacks r JOIN users u ON u.id = r.created_by JOIN environments e ON e.id = r.environment_id "
        "JOIN changes c ON c.id = r.change_id WHERE r.project_id = %s ORDER BY r.created_at DESC LIMIT %s",
        (project_id, limit),
    ).fetchall()
    return [{"id": str(r["id"]), "at": r["created_at"].isoformat(), "kind": r["kind"], "subject": r["subject"],
             "from": r["from_ref"], "to": r["to_ref"], "environment": r["env_slug"], "reason": r["reason"],
             "by": r["by_name"], "change_id": str(r["change_id"]), "change_ref": f"CHG-{r['seq']:04d}",
             "change_state": r["change_state"], "change_simulated": bool(r["change_simulated"])} for r in rows]


def candidates(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    require_project(principal, project["id"])
    return {
        "items": _app_items(conn, project) + _vm_items(conn, project),
        "documents": _documents(conn, project),
        "history": history(conn, project["id"]),
        "can_edit": principal.is_platform_admin or principal.has_role("operator", project["id"]),
    }


def _find(conn: Conn, project: dict[str, Any], item_id: Any) -> dict[str, Any]:
    if not isinstance(item_id, str) or not item_id:
        raise ApiError(422, "invalid_value", "élément attendu", field="/item")
    for it in _app_items(conn, project) + _vm_items(conn, project):
        if it["id"] == item_id:
            if not it["eligible"]:
                raise ApiError(409, "not_rollbackable", it["reason"] or "retour arrière impossible", field="/item")
            return it
    raise ApiError(422, "unknown_item", "élément inconnu dans ce projet", field="/item")


def _input_rows(conn: Conn, dep: dict[str, Any], before: dict[str, Any], after: dict[str, Any]) -> list[dict]:
    tpl = conn.execute("SELECT contract FROM template_versions WHERE id = %s", (dep["template_version_id"],)).fetchone()
    spec = ((tpl or {}).get("contract") or {}).get("inputs") or {}
    rows = []
    for key in sorted(set(before) | set(after)):
        if before.get(key) == after.get(key):
            continue
        field = spec.get(key) or {}
        labels = field.get("value_labels") or {}

        def show(v: Any, labels: dict[str, str] = labels) -> str:
            return "—" if v is None else str(labels.get(v, v))

        change = "added" if before.get(key) is None else "removed" if after.get(key) is None else "modified"
        rows.append({"field": key, "label": field.get("label") or key, "before": show(before.get(key)),
                     "after": show(after.get(key)), "change": change})
    return rows


def _app_preview(conn: Conn, principal: Principal, project: dict[str, Any], item: dict[str, Any]) -> dict:
    _, slug, env_slug = item["id"].split(":", 2)
    app = next(a for a in list_apps(conn, project["id"]) if a["slug"] == slug)
    env = next(e for e in _envs(conn, project).values() if e["slug"] == env_slug)
    target = releases.rollback_target(conn, app["id"], env["id"])
    assert target is not None
    pv = releases.preview(conn, principal, project, slug, {
        "environment": env_slug, "version": target["app_version"],
        "host_deployment_id": str(target["host_deployment_id"]),
    })
    running = releases.deployed(conn, app["id"], env["id"])
    rows = [r for r in containers.compare_values((running or {}).get("rendered"), pv["rendered"])
            if r["change"] != "unchanged"]
    return {
        **item,
        "outcome": "blocked" if pv["blocked"] else "ready",
        "blocked": [{"code": b["code"], "message": b["message"]} for b in pv["blocked"]],
        "rows": [{"field": r["field"], "label": r["label"], "before": r["before"], "after": r["after"],
                  "change": r["change"]} for r in rows],
        "digest": pv["digest"],
        "target_release_id": str(target["id"]),
        "target_version": target["app_version"],
        "host_deployment_id": str(target["host_deployment_id"]),
        "note": f"Retour à la version {target['app_version']} : même rendu qu'à sa livraison, recalculé pour "
                f"{env['name']} ; la demande suit l'approbation habituelle.",
    }


def _vm_preview(conn: Conn, principal: Principal, project: dict[str, Any], item: dict[str, Any]) -> dict:
    dep = _deployment(conn, item["id"])
    current, previous = _vm_versions(conn, dep)
    assert current is not None and previous is not None
    env = _envs(conn, project)[dep["environment_id"]]
    need = dict(previous["need"])
    need["environment"] = env["slug"]
    need["confirm_production"] = bool(env["is_production"])
    need = resolver.validate_need(need)
    res = resolver.resolve(conn, principal=principal, project=project, need=need,
                           provenance=resolver.validate_provenance({}, need), deployment=dep, change_kind="modify")
    blocked = [{"code": b["code"], "message": b["message"]} for b in res["blocks"]]
    mod = res.get("modification") or {}
    if mod.get("removes") or mod.get("replaces"):
        blocked.append({"code": "deletion_blocked",
                        "message": "ce retour supprimerait ou remplacerait une machine : bloqué en v1 "
                                   "(aucune destruction automatique)"})
    return {
        **item,
        "outcome": "blocked" if blocked or res["outcome"] != "resolved" else "ready",
        "blocked": blocked,
        "rows": _input_rows(conn, dep, current["need"].get("inputs") or {}, need.get("inputs") or {}),
        "digest": res.get("resolution_digest"),
        "note": f"Reprend le besoin de {service.change_ref(previous['change'])} ; Rackloom recalcule la technique "
                "et le plan reste revu avant approbation.",
    }


def preview(conn: Conn, principal: Principal, project: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    require_project(principal, project["id"])
    item = _find(conn, project, body.get("item"))
    return _app_preview(conn, principal, project, item) if item["kind"] == "app" else \
        _vm_preview(conn, principal, project, item)


def prepare(conn: Conn, principal: Principal, project: dict[str, Any], body: dict[str, Any],
            request_id: str | None = None) -> dict[str, Any]:
    """Ouvre la demande de retour arrière (non soumise, non approuvée) et la consigne."""
    require_project(principal, project["id"])
    reason = str(body.get("reason") or "").strip()
    if not reason or len(reason) > 500:
        raise ApiError(422, "invalid_reason", "motif requis (500 caractères au plus)", field="/reason")
    pv = preview(conn, principal, project, body)
    env = next(e for e in _envs(conn, project).values() if e["slug"] == pv["environment"])
    require_role(principal, "operator", project["id"], env["id"])
    if pv["outcome"] != "ready":
        first = pv["blocked"][0] if pv["blocked"] else {"code": "not_resolved", "message": "retour impossible"}
        raise ApiError(422, first["code"], first["message"], details={"blocked": pv["blocked"]})
    if body.get("digest") != pv["digest"]:
        raise ApiError(409, "stale_preview", "la situation a changé depuis l'aperçu : relisez-le avant de préparer "
                       "le retour", details={"digest": pv["digest"]})
    if pv["kind"] == "app":
        release = releases.create(conn, principal, project, pv["label"], {
            "version": pv["target_version"], "environment": pv["environment"],
            "host_deployment_id": pv["host_deployment_id"], "reason": reason, "expected_digest": pv["digest"],
            "rollback_of": pv["target_release_id"],
        }, request_id=request_id)
        change_id = UUID(release["change_id"])
    else:
        dep = _deployment(conn, pv["id"])
        _, previous = _vm_versions(conn, dep)
        assert previous is not None
        change = service.create_modify_change(conn, principal, dep["id"], request_id)
        need = dict(previous["need"])
        need["environment"] = env["slug"]
        need["confirm_production"] = bool(env["is_production"])
        service.add_version(conn, principal, change["id"],
                            {"need": need, "base_version_no": 0, "source": "rollback"}, request_id)
        conn.execute("UPDATE changes SET title = %s WHERE id = %s",
                     (f"Retour arrière vers {pv['target']} : {pv['label']}"[:120], change["id"]))
        change_id = change["id"]
    row = conn.execute(
        "INSERT INTO rollbacks (id, project_id, environment_id, kind, subject, from_ref, to_ref, change_id, reason, "
        "created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (uuid7(), project["id"], env["id"], pv["kind"], pv["label"][:200], pv["current"] or "?", pv["target"] or "?",
         change_id, reason, principal.user_id),
    ).fetchone()
    audit.record(
        conn, actor_type="user", actor_id=str(principal.user_id), action="rollback.prepare", outcome="ok",
        project_id=project["id"], correlation_id=change_id,
        targets={"item": pv["id"], "from": pv["current"], "to": pv["target"], "environment": env["slug"]},
        policy_decision={"reason": reason}, request_id=request_id,
    )
    created = conn.execute("SELECT seq, state FROM changes WHERE id = %s", (change_id,)).fetchone()
    assert row is not None and created is not None
    return {"id": str(row["id"]), "change_id": str(change_id), "change_ref": service.change_ref(created),
            "kind": pv["kind"], "state": created["state"]}

