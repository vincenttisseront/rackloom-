"""Mises à jour et remises en conformité : toujours une demande ordinaire (ADR-0023, vague 4b).

- Application : livraison de la dernière version publiée (mise à jour) ou de la version en service
  (remise en conformité), rendu recalculé, empreinte de l'aperçu vérifiée.
- Hôte d'applications (Traefik, Docker) : « mise à jour du socle » vers la dernière version promue du même
  service, choisie par Rackloom et fixée sur la demande ; ou réapplication de la configuration en service.
- Machine : remise en conformité = même besoin, recalculé ; le plan montre ce qui revient à l'attendu.

Une remise en conformité exige un écart réel et récent (T04) : une lecture simulée, périmée ou indisponible
est refusée par le serveur, quel que soit l'écran qui l'a proposée.

En mode automatique, la faucheuse ouvre et dépose la demande au nom de la personne qui a choisi ce mode,
si elle a toujours le droit ; l'approbation reste humaine. Rien n'est supprimé ni remplacé (invariant 17).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from .. import audit, clock, notifications, projects, registry
from ..apps import releases
from ..changes import service
from ..db import Conn
from ..errors import ApiError, not_found
from ..identity.authz import Principal, load_bindings, require_project, require_role
from ..ids import uuid7
from . import _busy, _host_need, _reason, compare_infra, is_app_host, policy, server_reading, upgrade_available

NO_REAL_DRIFT = (
    "aucun écart réel et récent : une lecture simulée, périmée, indisponible ou absente ne se remet pas en "
    "conformité ; relisez d'abord l'élément"
)


def _require_real_drift_host(conn: Conn, dep: dict[str, Any]) -> None:
    from .. import drift

    if server_reading(conn, drift.latest_for_deployment(conn, dep["id"]))["real_drift"]:
        return
    if is_app_host(conn, dep) and any(c["reading"]["real_drift"] for c in compare_infra(conn, dep)):
        return
    raise ApiError(409, "no_real_drift", NO_REAL_DRIFT)

# Valeurs techniques que Rackloom choisit seul : les fournir est refusé (invariant 2), même égales.
TECHNICAL_KEYS = {"version", "target", "target_version", "template_version", "template_version_id", "image",
                  "digest", "tag", "host", "host_deployment_id", "components"}


def _fields(body: Any, allowed: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise ApiError(422, "field_not_allowed", "objet attendu", field="/")
    for key in body:
        if key in TECHNICAL_KEYS:
            raise ApiError(422, "locked_field", f"« {key} » est choisi par Rackloom", field=f"/{key}")
        if key not in allowed:
            raise ApiError(422, "field_not_allowed", f"champ « {key} » refusé", field=f"/{key}")
    return body


def _deployment(conn: Conn, project: dict[str, Any], raw: str) -> dict[str, Any]:
    try:
        dep_id = UUID(raw)
    except ValueError as exc:
        raise ApiError(422, "unknown_item", "élément inconnu", field="/item") from exc
    dep = conn.execute(
        "SELECT * FROM deployments WHERE id = %s AND project_id = %s AND status = 'active'", (dep_id, project["id"])
    ).fetchone()
    if dep is None:
        raise not_found("déploiement")
    return dep


def _app_env(conn: Conn, project: dict[str, Any], app_slug: str, env_slug: str) -> tuple[dict, dict]:
    from .. import apps

    app = apps.require_app(conn, project["id"], app_slug)
    env = next((e for e in projects.environments(conn, project["id"]) if e["slug"] == env_slug), None)
    if env is None:
        raise ApiError(422, "unknown_item", "environnement inconnu", field="/item")
    return app, env


def _parse(item: Any) -> tuple[str, list[str]]:
    if not isinstance(item, str) or ":" not in item:
        raise ApiError(422, "unknown_item", "élément inconnu", field="/item")
    kind, _, rest = item.partition(":")
    if kind not in ("app", "host", "vm"):
        raise ApiError(422, "unknown_item", "élément inconnu", field="/item")
    return kind, rest.split(":")


def subject_of(conn: Conn, project: dict[str, Any], item: Any) -> tuple[str, UUID, str]:
    """(sujet de politique, environnement, libellé) d'un élément `app:<slug>:<env>` ou `host:<déploiement>`."""
    kind, parts = _parse(item)
    if kind == "app" and len(parts) == 2:
        app, env = _app_env(conn, project, parts[0], parts[1])
        return f"app:{app['id']}:{env['id']}", env["id"], f"{app['slug']} ({env['slug']})"
    if kind == "host" and len(parts) == 1:
        dep = _deployment(conn, project, parts[0])
        if not is_app_host(conn, dep):
            raise ApiError(409, "not_app_host", "ce déploiement n'est pas un hôte d'applications")
        names = ", ".join(i.get("name", "") for i in (dep["instances"] or []))
        return f"host:{dep['id']}", dep["environment_id"], f"socle de {names}"
    raise ApiError(422, "unknown_item", "élément inconnu", field="/item")


def set_policy(conn: Conn, principal: Principal, project: dict[str, Any], body: Any,
               request_id: str | None = None) -> dict[str, Any]:
    body = _fields(body, ("item", "mode", "reason"))
    require_project(principal, project["id"])
    subject, env_id, label = subject_of(conn, project, body.get("item"))
    require_role(principal, "operator", project["id"], env_id)
    mode = body.get("mode")
    if mode not in ("manual", "auto"):
        raise ApiError(422, "invalid_mode", "mode attendu : manual ou auto", field="/mode")
    reason = _reason(body.get("reason"))
    conn.execute(
        "INSERT INTO update_policies (id, project_id, environment_id, subject, subject_label, mode, reason, set_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (uuid7(), project["id"], env_id, subject, label[:200], mode, reason, principal.user_id),
    )
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="update.policy", outcome="ok",
                 project_id=project["id"], targets={"subject": subject, "label": label},
                 policy_decision={"mode": mode, "reason": reason}, request_id=request_id)
    return policy(conn, subject)


def _release(conn: Conn, principal: Principal, project: dict[str, Any], app: dict, env: dict, version: int,
             reason: str, request_id: str | None) -> dict[str, Any]:
    body = {"environment": env["slug"], "version": version}
    pv = releases.preview(conn, principal, project, app["slug"], body)
    if pv["blocked"]:
        first = pv["blocked"][0]
        raise ApiError(422, first["code"], first["message"], field=first.get("field"),
                       details={"blocked": pv["blocked"]})
    view = releases.create(conn, principal, project, app["slug"],
                           {**body, "reason": reason, "expected_digest": pv["digest"]}, request_id=request_id)
    return {"change_id": view["change_id"], "kind": "app"}


def _pending_release(conn: Conn, app_id: UUID, env_id: UUID) -> bool:
    return conn.execute(
        "SELECT 1 FROM app_releases WHERE app_id = %s AND environment_id = %s AND state IN ('planned', 'approved')",
        (app_id, env_id),
    ).fetchone() is not None


def _host_change(conn: Conn, principal: Principal, dep: dict[str, Any], *, upgrade: bool,
                 request_id: str | None) -> dict[str, Any]:
    need = _host_need(conn, dep["id"])
    if need is None:
        raise ApiError(409, "no_need", "besoin d'origine introuvable pour ce déploiement : rien à rejouer")
    busy = _busy(conn, dep["id"])
    if busy:
        raise ApiError(409, "change_in_progress", f"une demande est déjà en cours : CHG-{busy['seq']:04d}",
                       details={"change_id": str(busy["id"])})
    if upgrade:
        info = upgrade_available(conn, dep)
        if info is None:
            raise ApiError(409, "no_upgrade", "aucune version plus récente promue pour cet environnement")
        target = registry.template_by_id(conn, UUID(info["target_id"]))
        assert target is not None
        change = service.create_upgrade_change(conn, principal, dep["id"], target, request_id)
    else:
        change = service.create_modify_change(conn, principal, dep["id"], request_id)
        conn.execute("UPDATE changes SET title = %s WHERE id = %s",
                     (f"Remettre en conformité {change['title'].removeprefix('Modifier ')}"[:120], change["id"]))
    service.add_version(conn, principal, change["id"], {"need": need, "base_version_no": 0, "source": "api"},
                        request_id)
    return {"change_id": str(change["id"]), "kind": "host"}


def prepare(conn: Conn, principal: Principal, project: dict[str, Any], body: Any, *, action: str,
            request_id: str | None = None) -> dict[str, Any]:
    """`update` : dernière version (application) ou socle plus récent (hôte). `reconcile` : remise en conformité."""
    body = _fields(body, ("item", "reason"))
    require_project(principal, project["id"])
    reason = _reason(body.get("reason"))
    kind, parts = _parse(body.get("item"))
    if kind == "app" and len(parts) == 2:
        from .. import apps

        app, env = _app_env(conn, project, parts[0], parts[1])
        require_role(principal, "operator", project["id"], env["id"])
        running = releases.deployed(conn, app["id"], env["id"])
        if running is None:
            raise ApiError(409, "not_deployed", "rien de livré dans cet environnement")
        if _pending_release(conn, app["id"], env["id"]):
            raise ApiError(409, "change_in_progress", "une livraison est déjà en attente pour cette application")
        if action == "update":
            latest = apps.current(conn, app["id"])
            if latest is None or latest["version"] <= running["app_version"]:
                raise ApiError(409, "no_upgrade", "aucune version publiée plus récente que celle en service")
            out = _release(conn, principal, project, app, env, latest["version"], reason, request_id)
        else:
            from ..apps import observe as app_observe

            seen = app_observe.compare(conn, running, app_observe.latest(conn, app["id"], env["id"]))
            if seen["status"] != "drift":
                raise ApiError(409, "no_real_drift", NO_REAL_DRIFT, details={"reading": seen["status"]})
            out = _release(conn, principal, project, app, env, running["app_version"], reason, request_id)
    elif kind in ("host", "vm") and len(parts) == 1:
        dep = _deployment(conn, project, parts[0])
        require_role(principal, "operator", project["id"], dep["environment_id"])
        if action == "update" and (kind != "host" or not is_app_host(conn, dep)):
            raise ApiError(422, "unknown_item", "seul le socle d'un hôte d'applications se met à jour ici",
                           field="/item")
        if action == "reconcile":
            _require_real_drift_host(conn, dep)
        out = _host_change(conn, principal, dep, upgrade=action == "update", request_id=request_id)
    else:
        raise ApiError(422, "unknown_item", "élément inconnu", field="/item")
    change = conn.execute("SELECT * FROM changes WHERE id = %s", (UUID(out["change_id"]),)).fetchone()
    assert change is not None
    audit.record(conn, actor_type="user" if principal.auth_method != "update_policy" else "system",
                 actor_id=str(principal.user_id), action=f"fleet.{action}", outcome="ok",
                 project_id=project["id"], correlation_id=change["id"],
                 targets={"item": body.get("item"), "change": service.change_ref(change)},
                 policy_decision={"reason": reason}, request_id=request_id)
    return {"change_id": out["change_id"], "change_ref": service.change_ref(change), "state": change["state"],
            "title": change["title"]}


# --- Mises à jour automatiques -------------------------------------------------------------------


def _delegate(conn: Conn, user_id: UUID, project_id: UUID, env_id: UUID) -> Principal | None:
    user = conn.execute("SELECT id, email, display_name, status FROM users WHERE id = %s", (user_id,)).fetchone()
    if user is None or user["status"] != "active":
        return None
    p = Principal(user_id=user["id"], email=user["email"], display_name=user["display_name"], session_id=uuid7(),
                  auth_method="update_policy", auth_time=clock.now(), bindings=load_bindings(conn, user["id"]))
    return p if p.has_role("operator", project_id, env_id) else None


def _record(conn: Conn, row: dict[str, Any], outcome: str, reason: str, change_id: UUID | None = None) -> None:
    conn.execute(
        "INSERT INTO update_runs (id, project_id, subject, subject_label, outcome, reason, change_id, created_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (uuid7(), row["project_id"], row["subject"], row["subject_label"], outcome, reason[:500], change_id,
         clock.now()),
    )


def _already(conn: Conn, subject: str, key: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM update_runs WHERE subject = %s AND reason LIKE %s LIMIT 1", (subject, f"%[{key}]%")
    ).fetchone() is not None


def auto_updates(conn: Conn) -> dict[str, int]:
    """Pour chaque sujet en mode automatique avec une mise à jour disponible : ouvrir et déposer la demande."""
    rows = conn.execute(
        "SELECT DISTINCT ON (subject) * FROM update_policies ORDER BY subject, created_at DESC, id DESC"
    ).fetchall()
    opened = 0
    for row in rows:
        if row["mode"] != "auto":
            continue
        project = conn.execute("SELECT * FROM projects WHERE id = %s", (row["project_id"],)).fetchone()
        if project is None:
            continue
        kind, _, rest = row["subject"].partition(":")
        if kind == "app":
            app_id, env_id = (UUID(x) for x in rest.split(":"))
            app = conn.execute("SELECT * FROM project_apps WHERE id = %s", (app_id,)).fetchone()
            env = projects.get_environment(conn, env_id)
            if app is None or env is None:
                continue
            from .. import apps

            running = releases.deployed(conn, app_id, env_id)
            latest = apps.current(conn, app_id)
            if running is None or latest is None or latest["version"] <= running["app_version"]:
                continue
            if _pending_release(conn, app_id, env_id):
                continue
            key = f"app-v{latest['version']}"
            item = f"app:{app['slug']}:{env['slug']}"
            label = f"v{running['app_version']} → v{latest['version']}"
        else:
            dep = conn.execute("SELECT * FROM deployments WHERE id = %s AND status = 'active'",
                               (UUID(rest),)).fetchone()
            if dep is None:
                continue
            info = upgrade_available(conn, dep)
            if info is None or _busy(conn, dep["id"]):
                continue
            env_id = dep["environment_id"]
            key = f"tpl-{info['target_id']}"
            item = f"host:{dep['id']}"
            label = info["label"]
        if _already(conn, row["subject"], key):
            continue
        delegate = _delegate(conn, row["set_by"], row["project_id"], env_id)
        if delegate is None:
            _record(conn, row, "skipped", f"droit d'opérateur retiré à la personne qui a choisi l'automatique [{key}]")
            continue
        try:
            with conn.transaction():
                out = prepare(conn, delegate, project, {"item": item, "reason": f"Mise à jour automatique : {label}"},
                              action="update")
        except ApiError as exc:
            _record(conn, row, "skipped", f"{exc.message} [{key}]")
            continue
        change_id = UUID(out["change_id"])
        outcome, note = "opened", "demande ouverte"
        try:
            with conn.transaction():
                change = conn.execute("SELECT * FROM changes WHERE id = %s", (change_id,)).fetchone()
                assert change is not None
                service.submit(conn, delegate, change_id, change["current_revision_no"])
                outcome, note = "submitted", "demande ouverte et déposée, à approuver"
        except ApiError as exc:
            note = f"demande ouverte, dépôt refusé : {exc.message}"
        _record(conn, row, outcome, f"{label} : {note} [{key}]", change_id)
        notifications.notify_user(
            conn,
            user_id=delegate.user_id,
            title=f"Mise à jour automatique : {out['change_ref']}",
            body=f"{row['subject_label']} {label} : {note}. L'approbation reste humaine.",
            href=f"/demandes/{change_id}",
            dedupe_key=f"update.auto:{row['subject']}:{key}",
            project_id=row["project_id"],
            change_id=change_id,
        )
        opened += 1
    return {"auto_updates": opened}


def sweep(conn: Conn) -> dict[str, int]:
    """Tour de la faucheuse : vérifications continues échues, puis mises à jour automatiques."""
    from . import due_projects, run_checks

    checked = 0
    for project in due_projects(conn):
        run_checks(conn, project, actor_type="system", actor_id="fleet")
        checked += 1
    out = auto_updates(conn)
    out["checks"] = checked
    return out
