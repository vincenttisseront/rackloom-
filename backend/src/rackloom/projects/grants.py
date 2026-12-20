"""T13 : ressources autorisées d'un environnement, choisies dans l'inventaire disponible.

L'administrateur de plateforme choisit, environnement par environnement, ce que les demandes du projet
pourront utiliser : éléments du dernier relevé d'inventaire réussi (grappes, stockages, réseaux,
dossiers, modèles de machine, machines existantes) et services publiés du catalogue. Il ne saisit
aucune valeur : il coche des éléments que Rackloom a relevés. Chaque publication est une version
immuable de la sélection : motif, état précédent conservé, comparaison, preuve d'identité récente
(vérifiée par la route), audit. Retirer une ressource ne supprime rien : l'autorisation est retirée.

Inventaire jamais collecté : la sélection dans l'inventaire n'est pas disponible (« Inventaire
requis ») ; le projet et ses environnements existent quand même. Un relevé simulé ou ancien est
signalé tel quel. Un élément déjà autorisé mais absent du dernier relevé reste visible et peut être
retiré ; un élément nouveau doit figurer dans le dernier relevé.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from .. import audit, inventory, registry
from ..canonical import digest
from ..config import get_settings
from ..db import Conn, Jsonb
from ..errors import ApiError, not_found
from ..identity.authz import Principal, require_admin
from ..ids import uuid7

INVENTORY_KINDS = {
    "cluster": "Grappes de calcul",
    "datastore": "Stockages",
    "network": "Réseaux",
    "folder": "Dossiers",
    "image": "Modèles de machine",
    "vm": "Machines existantes (adoption)",
}
SERVICE_KIND = "service_template"
KINDS = {**INVENTORY_KINDS, SERVICE_KIND: "Services du catalogue"}
MAX_PER_KIND = 200


def _bad(field: str, message: str, code: str = "invalid_value", status: int = 422) -> ApiError:
    return ApiError(status, code, message, field=field)


def _target(conn: Conn, project_slug: str, env_slug: str) -> tuple[dict[str, Any], dict[str, Any]]:
    project = conn.execute("SELECT * FROM projects WHERE slug = %s", (project_slug,)).fetchone()
    if project is None:
        raise not_found("projet")
    env = conn.execute("SELECT * FROM environments WHERE project_id = %s AND slug = %s",
                       (project["id"], env_slug)).fetchone()
    if env is None:
        raise not_found("environnement")
    return project, env


def current_selection(conn: Conn, env_id: UUID) -> dict[str, list[str]]:
    rows = conn.execute(
        "SELECT kind, stable_id FROM resource_grants WHERE environment_id = %s AND revoked_at IS NULL "
        "ORDER BY kind, stable_id",
        (env_id,),
    ).fetchall()
    out: dict[str, list[str]] = {k: [] for k in KINDS}
    for r in rows:
        out.setdefault(r["kind"], []).append(r["stable_id"])
    return out


def current_version(conn: Conn, env_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM resource_grant_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.environment_id = %s ORDER BY v.version DESC LIMIT 1",
        (env_id,),
    ).fetchone()


def _inventory(conn: Conn) -> dict[str, Any]:
    snap = inventory.latest_snapshot(conn)
    if snap is None:
        return {"status": "required", "label": "Inventaire requis",
                "detail": "aucun relevé d'inventaire réussi : lancez une collecte depuis l'écran vCenter",
                "snapshot_id": None, "observed_at": None, "simulated": None, "stale": None, "items": {}}
    fresh = inventory.freshness(conn, get_settings().inventory_max_age_hours)
    rows = conn.execute(
        "SELECT kind, stable_id, name, parent_stable_id, attributes FROM inventory_items "
        "WHERE snapshot_id = %s AND kind = ANY(%s) ORDER BY kind, name",
        (snap["id"], list(INVENTORY_KINDS)),
    ).fetchall()
    items: dict[str, list[dict[str, Any]]] = {k: [] for k in INVENTORY_KINDS}
    for r in rows:
        items[r["kind"]].append({"stable_id": r["stable_id"], "name": r["name"], "parent": r["parent_stable_id"],
                                 "summary": _summary(r["kind"], r["attributes"] or {})})
    simulated = fresh.get("connector_mode") != "real"
    return {
        "status": "ok",
        "label": "Inventaire simulé" if simulated else "Inventaire relevé",
        "detail": ("relevé simulé : il ne décrit pas une plateforme réelle" if simulated
                   else "dernier relevé réussi de la plateforme"),
        "snapshot_id": str(snap["id"]),
        "observed_at": snap["observed_at"].isoformat(timespec="seconds"),
        "simulated": simulated,
        "stale": bool(fresh["stale"]),
        "items": items,
    }


def _summary(kind: str, attrs: dict[str, Any]) -> str:
    """Repère lisible tiré du relevé (jamais saisi) pour aider à reconnaître un élément."""
    parts: list[str] = []
    if kind in ("image", "vm") and attrs.get("guest_os"):
        parts.append(str(attrs["guest_os"]))
    if kind == "vm" and attrs.get("power"):
        parts.append({"poweredOn": "allumée", "poweredOff": "éteinte"}.get(str(attrs["power"]), "état inconnu"))
    if kind == "datastore" and isinstance(attrs.get("free_gb"), int) and isinstance(attrs.get("capacity_gb"), int):
        parts.append(f"{attrs['free_gb']} Go libres sur {attrs['capacity_gb']}")
    if kind == "cluster" and isinstance(attrs.get("memory_mb_free"), int):
        parts.append(f"{attrs['memory_mb_free'] // 1024} Gio de mémoire libre")
    return " · ".join(parts)[:120]


def _services(conn: Conn) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT DISTINCT slug FROM template_versions WHERE status = 'published' ORDER BY slug"
                        ).fetchall()
    out = []
    for r in rows:
        tpl = registry.latest_published(conn, r["slug"])
        if tpl is not None:
            out.append({"stable_id": r["slug"], "name": tpl["contract"].get("title") or r["slug"],
                        "parent": None, "summary": f"version {tpl['version']}"})
    return out


def view(conn: Conn, principal: Principal, project_slug: str, env_slug: str) -> dict[str, Any]:
    require_admin(principal)
    project, env = _target(conn, project_slug, env_slug)
    cur = current_version(conn, env["id"])
    selection = current_selection(conn, env["id"])
    return {
        "project": {"slug": project["slug"], "name": project["name"], "closed": project.get("closed_at") is not None},
        "environment": {"slug": env["slug"], "name": env["name"], "kind": env["kind"],
                        "production": env["is_production"]},
        "kinds": KINDS,
        "inventory": _inventory(conn),
        "services": _services(conn),
        "selection": selection,
        "version": cur["version"] if cur else 0,
        "versions": [
            {"version": r["version"], "reason": r["reason"], "author": r["author_name"],
             "created_at": r["created_at"].isoformat(timespec="seconds")}
            for r in conn.execute(
                "SELECT v.*, u.display_name AS author_name FROM resource_grant_versions v "
                "LEFT JOIN users u ON u.id = v.created_by WHERE v.environment_id = %s ORDER BY v.version DESC",
                (env["id"],),
            ).fetchall()
        ],
    }


def validate(conn: Conn, raw: Any, before: dict[str, list[str]]) -> dict[str, list[str]]:
    if not isinstance(raw, dict):
        raise _bad("/selection", "objet attendu", "unknown_field")
    extra = set(raw) - set(KINDS)
    if extra:
        key = sorted(extra)[0]
        raise _bad(f"/selection/{key}", f"type de ressource « {key} » inconnu", "unknown_field")
    inv = _inventory(conn)
    known = {k: {i["stable_id"] for i in v} for k, v in inv["items"].items()}
    known[SERVICE_KIND] = {s["stable_id"] for s in _services(conn)}
    out: dict[str, list[str]] = {}
    for kind in KINDS:
        values = raw.get(kind, [])
        field = f"/selection/{kind}"
        if not isinstance(values, list) or not all(isinstance(v, str) and v for v in values):
            raise _bad(field, "liste d'éléments attendue")
        if len(values) > MAX_PER_KIND:
            raise _bad(field, f"{MAX_PER_KIND} éléments au plus")
        chosen = sorted(set(values))
        new = [v for v in chosen if v not in set(before.get(kind, []))]
        if new and kind in INVENTORY_KINDS and inv["status"] != "ok":
            raise _bad(field, "inventaire requis : aucun relevé d'inventaire réussi", "inventory_required", 409)
        unknown = [v for v in new if v not in known.get(kind, set())]
        if unknown:
            where = "dans le dernier relevé d'inventaire" if kind in INVENTORY_KINDS else "parmi les services publiés"
            raise _bad(field, f"« {unknown[0]} » ne figure pas {where}", "resource_unknown")
        out[kind] = chosen
    return out


def _names(conn: Conn) -> dict[tuple[str, str], str]:
    inv = _inventory(conn)
    names = {(k, i["stable_id"]): i["name"] for k, items in inv["items"].items() for i in items}
    names.update({(SERVICE_KIND, s["stable_id"]): s["name"] for s in _services(conn)})
    return names


def compare(conn: Conn, before: dict[str, list[str]], after: dict[str, list[str]]) -> list[dict[str, Any]]:
    names = _names(conn)
    rows = []
    for kind, label in KINDS.items():
        old, new = set(before.get(kind, [])), set(after.get(kind, []))
        for sid in sorted(old | new):
            change = "unchanged" if sid in old and sid in new else "added" if sid in new else "removed"
            name = names.get((kind, sid))
            text = f"{name} ({sid})" if name else f"{sid} (absent du dernier relevé)"
            rows.append({"field": f"{kind}:{sid}", "label": label, "before": text if sid in old else "—",
                         "after": text if sid in new else "—", "change": change})
    return rows


def _norm(sel: dict[str, list[str]]) -> dict[str, list[str]]:
    return {k: sorted(set(sel.get(k, []))) for k in KINDS}


def preview(conn: Conn, principal: Principal, project_slug: str, env_slug: str, raw: Any) -> dict[str, Any]:
    require_admin(principal)
    project, env = _target(conn, project_slug, env_slug)
    before = _norm(current_selection(conn, env["id"]))
    after = validate(conn, raw, before)
    cur = current_version(conn, env["id"])
    rows = compare(conn, before, after)
    return {
        "snapshot": {"version": cur["version"] if cur else 0, "digest": digest(before),
                     "created_at": cur["created_at"].isoformat(timespec="seconds") if cur else None},
        "rows": rows,
        "changed": sum(1 for r in rows if r["change"] != "unchanged"),
        "missing": [KINDS[k] for k in ("cluster", "datastore", "network", "image", SERVICE_KIND) if not after[k]],
        "production": env["is_production"],
    }


def publish(conn: Conn, principal: Principal, project_slug: str, env_slug: str, raw: Any, *, reason: Any,
            expected_version: Any, request_id: str | None = None) -> dict[str, Any]:
    require_admin(principal)
    reason_s = str(reason or "").strip()
    if not reason_s or len(reason_s) > 500:
        raise _bad("/reason", "motif requis (500 caractères au plus)", "invalid_reason")
    project, env = _target(conn, project_slug, env_slug)
    if project.get("closed_at") is not None:
        raise ApiError(409, "project_closed", "projet clos : ses ressources autorisées ne se modifient plus")
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('grants:' || %s))", (str(env["id"]),))
    cur = current_version(conn, env["id"])
    cur_no = cur["version"] if cur else 0
    if expected_version != cur_no:
        raise ApiError(409, "stale_snapshot",
                       f"les ressources autorisées ont changé depuis l'aperçu (version {cur_no}) : "
                       "relisez la comparaison",
                       details={"current_version": cur_no})
    before = _norm(current_selection(conn, env["id"]))
    after = validate(conn, raw, before)
    if digest(after) == digest(before):
        raise ApiError(422, "no_change", "aucune différence avec les ressources autorisées en vigueur")
    for kind in KINDS:
        old, new = set(before[kind]), set(after[kind])
        for sid in sorted(new - old):
            conn.execute(
                "INSERT INTO resource_grants (id, project_id, environment_id, kind, stable_id, granted_by) "
                "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (project_id, environment_id, kind, stable_id) "
                "DO UPDATE SET revoked_at = NULL, granted_at = now(), granted_by = EXCLUDED.granted_by",
                (uuid7(), project["id"], env["id"], kind, sid, principal.user_id),
            )
        for sid in sorted(old - new):
            conn.execute(
                "UPDATE resource_grants SET revoked_at = now() WHERE environment_id = %s AND kind = %s "
                "AND stable_id = %s AND revoked_at IS NULL",
                (env["id"], kind, sid),
            )
    inv = _inventory(conn)
    row = conn.execute(
        "INSERT INTO resource_grant_versions (id, project_id, environment_id, version, digest, selection, reason, "
        "previous_version, previous_digest, snapshot, inventory_snapshot_id, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (uuid7(), project["id"], env["id"], cur_no + 1, digest(after), Jsonb(after), reason_s, cur_no or None,
         digest(before), Jsonb(before), UUID(inv["snapshot_id"]) if inv["snapshot_id"] else None,
         principal.user_id),
    ).fetchone()
    assert row is not None
    rows = compare(conn, before, after)
    audit.record(
        conn, actor_type="user", actor_id=str(principal.user_id), action="grant.publish", outcome="ok",
        project_id=project["id"],
        targets={"environment_id": str(env["id"]), "environment": env["slug"],
                 "added": [r["field"] for r in rows if r["change"] == "added"],
                 "removed": [r["field"] for r in rows if r["change"] == "removed"]},
        versions={"grants": row["version"], "digest": row["digest"], "inventory_snapshot": inv["snapshot_id"]},
        policy_decision={"reason": reason_s, "inventory": inv["label"]},
        request_id=request_id,
    )
    return view(conn, principal, project_slug, env_slug)
