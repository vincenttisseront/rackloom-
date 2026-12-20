"""Livraisons d'applications conteneurisées (ADR-0022, DP09, DP17, DP20).

Une livraison fige le rendu du résolveur (Compose, routes Traefik, nom d'hôte) avec son empreinte
SHA-256 et l'instantané de ce qui tourne avant elle. Elle ouvre une demande `app_deploy` : plan
(simulé) dont l'empreinte est celle du rendu, approbation, admission au démarrage du job, puis
exécution. L'exécution reste simulée tant qu'aucun hôte Docker de laboratoire n'est validé : la
production la refuse. Revenir à la version précédente ouvre une nouvelle livraison, jamais une
réécriture silencieuse.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from uuid import UUID

from .. import audit, events, intake, projects, quality, registry
from .. import projects as projects_mod
from .. import secrets as secrets_mod
from ..canonical import canonical_json
from ..changes import service
from ..changes.transitions import EDITABLE
from ..db import Conn, Jsonb
from ..errors import ApiError, not_found
from ..executions import queue
from ..identity.authz import Principal, require_role
from ..ids import uuid7
from ..resolver import containers
from ..secrets import versions as secret_versions_mod
from . import compare as compare_definition
from . import current, get_version, require_app, require_editor, short_image
from . import exposure as exposure_mod

STATE_LABELS = {
    "planned": "Demande ouverte",
    "approved": "Approuvée",
    "deployed": "Déployée (simulé)",
    "failed": "Échouée",
    "cancelled": "Annulée",
    "superseded": "Remplacée",
}


def secret_ref(project_slug: str, app_slug: str, name: str) -> str:
    return f"secret://projects/{project_slug}/apps/{app_slug}/{name.lower()}"


def secret_versions(
    conn: Conn, project: dict[str, Any], app: dict[str, Any], definition: dict[str, Any]
) -> dict[str, str]:
    """Version courante de chaque secret déclaré qui a une valeur (ADR-0023, vague 6b)."""
    out: dict[str, str] = {}
    for name in definition.get("secrets") or []:
        cur = secret_versions_mod.current(
            conn, project["id"], "app", app["slug"], name, secret_ref(project["slug"], app["slug"], name)
        )
        if cur is not None:
            out[name] = cur[1]
    return out


def _container_capable(contract: dict[str, Any]) -> bool:
    return any(c.get("component") == "docker" for c in contract.get("components") or [])


def hosts(conn: Conn, project_id: UUID, environment_id: UUID) -> list[dict[str, Any]]:
    """Hôtes d'applications du projet dans l'environnement (jamais ceux d'un autre projet)."""
    rows = conn.execute(
        "SELECT d.*, t.contract, t.version AS template_version FROM deployments d "
        "JOIN template_versions t ON t.id = d.template_version_id "
        "WHERE d.project_id = %s AND d.environment_id = %s AND d.status = 'active' ORDER BY d.created_at",
        (project_id, environment_id),
    ).fetchall()
    out = []
    for d in rows:
        if not _container_capable(d["contract"]):
            continue
        names = [i["name"] for i in d.get("instances") or [] if i.get("name")]
        out.append(
            {
                "deployment_id": d["id"],
                "label": ", ".join(names) or f"{d['template_slug']} {str(d['id'])[:8]}",
                "names": names,
                "template": f"{d['template_slug']}@{d['template_version']}",
                "service_status": d["service_status"],
                "container_capable": True,
            }
        )
    return out


def _env(conn: Conn, project: dict[str, Any], slug: Any) -> dict[str, Any]:
    if not isinstance(slug, str) or not slug:
        raise ApiError(422, "missing_field", "environnement requis", field="/environment")
    env = next((e for e in projects.environments(conn, project["id"]) if e["slug"] == slug), None)
    if env is None:
        raise not_found("environnement")
    return env


def deployed(conn: Conn, app_id: UUID, environment_id: UUID) -> dict[str, Any] | None:
    """Dernière livraison déployée de l'application dans l'environnement."""
    return conn.execute(
        "SELECT * FROM app_releases WHERE app_id = %s AND environment_id = %s AND state = 'deployed' "
        "ORDER BY deployed_at DESC NULLS LAST, created_at DESC LIMIT 1",
        (app_id, environment_id),
    ).fetchone()


def _render(
    conn: Conn,
    project: dict[str, Any],
    app: dict[str, Any],
    version_row: dict[str, Any],
    env: dict[str, Any],
    host_id: Any,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any] | None]:
    definition = version_row["definition"]
    candidates = hosts(conn, project["id"], env["id"])
    host = None
    if host_id not in (None, ""):
        try:
            wanted = UUID(str(host_id))
        except ValueError as exc:
            raise ApiError(422, "invalid_value", "hôte invalide", field="/host_deployment_id") from exc
        host = next((h for h in candidates if h["deployment_id"] == wanted), None)
        if host is None:
            # Un déploiement du projet qui n'est pas un hôte de conteneurs : blocage lisible ;
            # un déploiement hors projet : inexistant.
            dep = conn.execute(
                "SELECT id, template_slug FROM deployments WHERE id = %s AND project_id = %s AND environment_id = %s",
                (wanted, project["id"], env["id"]),
            ).fetchone()
            if dep is None:
                raise not_found("hôte")
            host = {"deployment_id": dep["id"], "label": dep["template_slug"], "container_capable": False}
    elif len(candidates) == 1:
        host = candidates[0]
    policy = projects.current_policy(conn, env["id"])
    rules = dict((policy or {}).get("rules") or {})
    profile_row = exposure_mod.for_level(conn, definition["exposure"]) if definition["exposure"] != "none" else None
    ctx = intake.current(conn, project["id"])
    in_use = secret_versions(conn, project, app, definition)
    present = set(in_use)
    result = containers.render(
        app_slug=app["slug"],
        app_version=version_row["version"],
        definition=definition,
        project_slug=project["slug"],
        environment={"slug": env["slug"], "kind": env["kind"]},
        rules=rules,
        profile=profile_row["body"] if profile_row else None,
        host=host,
        declared_exposure=(ctx["context"].get("exposure") if ctx else None),
        secrets_present=present,
        secret_versions=in_use,
    )
    if env["kind"] == "prod" or env.get("is_production"):
        result["blocked"].append(
            {
                "code": "simulated_in_production",
                "message": "Exécution réelle des conteneurs non disponible : la production refuse une étape simulée.",
                "field": "/environment",
            }
        )
    # DP16 : porte de qualité de l'image (revérifiée par R150 au démarrage du job).
    gate = quality.evaluate(conn, rules, definition["image"], production=env["kind"] == "prod")
    if gate["blocking"]:
        result["blocked"].append({"code": gate["code"], "message": gate["label"], "field": "/image"})
    result["quality"] = gate
    return result, candidates, host


def _host_view(h: dict[str, Any]) -> dict[str, Any]:
    return {
        "deployment_id": str(h["deployment_id"]),
        "label": h.get("label"),
        "template": h.get("template"),
        "service_status": h.get("service_status"),
    }


def preview(
    conn: Conn,
    principal: Principal,
    project: dict[str, Any],
    slug: str,
    body: dict[str, Any],
) -> dict[str, Any]:
    """Rendu, blocages, instantané de ce qui tourne et comparaison : rien n'est écrit."""
    app = require_app(conn, project["id"], slug)
    env = _env(conn, project, body.get("environment"))
    version_row = _pick_version(conn, app, body.get("version"))
    result, candidates, host = _render(conn, project, app, version_row, env, body.get("host_deployment_id"))
    running = deployed(conn, app["id"], env["id"])
    snapshot = running["rendered"] if running else None
    before_def = None
    if running:
        old = get_version(conn, app["id"], running["app_version"])
        before_def = old["definition"] if old else None
    return {
        "app": app["slug"],
        "version": version_row["version"],
        "environment": {"slug": env["slug"], "name": env["name"], "kind": env["kind"]},
        "hosts": [_host_view(h) for h in candidates],
        "host": _host_view(host) if host else None,
        "blocked": result["blocked"],
        "rendered": result["rendered"],
        "digest": result["digest"],
        "snapshot": (
            {
                "release_id": str(running["id"]),
                "app_version": running["app_version"],
                "digest": running["rendered_digest"],
                "deployed_at": running["deployed_at"].isoformat(timespec="seconds") if running["deployed_at"] else None,
                "rendered": snapshot,
            }
            if running
            else None
        ),
        "definition_rows": compare_definition(before_def, version_row["definition"]),
        "value_rows": containers.compare_values(snapshot, result["rendered"]),
        "file_rows": containers.compare_files(snapshot, result["rendered"]),
        "quality": result.get("quality"),
        "dns": {
            "status": "unavailable",
            "label": "Enregistrement DNS : non disponible (Ipnoria, ADR-0018 en attente)",
        },
        "execution": {"simulated": True, "label": "Exécution simulée : aucun hôte Docker de laboratoire validé"},
    }


def _pick_version(conn: Conn, app: dict[str, Any], version: Any) -> dict[str, Any]:
    if version in (None, ""):
        row = current(conn, app["id"])
        if row is None:
            raise not_found("version d'application")
        return row
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ApiError(422, "invalid_value", "numéro de version attendu", field="/version")
    row = get_version(conn, app["id"], version)
    if row is None:
        raise not_found("version d'application")
    return row


def create(
    conn: Conn,
    principal: Principal,
    project: dict[str, Any],
    slug: str,
    body: dict[str, Any],
    *,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Ouvre une demande `app_deploy` liée à une livraison figée."""
    app = require_app(conn, project["id"], slug)
    env = _env(conn, project, body.get("environment"))
    require_role(principal, "operator", project["id"], env["id"])
    reason = str(body.get("reason") or "").strip()
    if not reason or len(reason) > 500:
        raise ApiError(422, "invalid_reason", "motif requis (500 caractères au plus)", field="/reason")
    version_row = _pick_version(conn, app, body.get("version"))
    result, _candidates, host = _render(conn, project, app, version_row, env, body.get("host_deployment_id"))
    if result["blocked"]:
        first = result["blocked"][0]
        raise ApiError(
            422,
            first["code"],
            first["message"],
            field=first.get("field"),
            details={"blocked": result["blocked"]},
        )
    assert host is not None
    expected = body.get("expected_digest")
    if expected != result["digest"]:
        raise ApiError(
            409,
            "stale_snapshot",
            "le rendu a changé depuis l'aperçu : relisez la comparaison avant de créer la demande",
            details={"digest": result["digest"]},
        )
    rollback_of = None
    if body.get("rollback_of"):
        try:
            rollback_of = UUID(str(body["rollback_of"]))
        except ValueError as exc:
            raise ApiError(422, "invalid_value", "livraison invalide", field="/rollback_of") from exc
        if (
            conn.execute(
                "SELECT 1 FROM app_releases WHERE id = %s AND app_id = %s", (rollback_of, app["id"])
            ).fetchone()
            is None
        ):
            raise not_found("livraison")

    host_id = host["deployment_id"]
    busy_states = (service.ACTIVE_STATES | EDITABLE) - {"rejected", "plan_failed"}
    busy = conn.execute(
        "SELECT id FROM changes WHERE deployment_id = %s AND state = ANY(%s)", (host_id, list(busy_states))
    ).fetchone()
    if busy:
        raise ApiError(
            409,
            "change_in_progress",
            "une demande est déjà en cours sur cet hôte d'applications",
            details={"change_id": str(busy["id"])},
        )
    dep = service.get_deployment(conn, principal, host_id, for_update=True)
    running = deployed(conn, app["id"], env["id"])
    verb = "Revenir à" if rollback_of else "Déployer"
    title = f"{verb} {app['slug']} v{version_row['version']} sur {host.get('label')}"[:120]
    projects_mod.require_open(conn, project["id"])
    change = conn.execute(
        "INSERT INTO changes (id, kind, deployment_id, project_id, environment_id, title, state, created_by) "
        "VALUES (%s, 'app_deploy', %s, %s, %s, %s, 'draft', %s) RETURNING *",
        (uuid7(), host_id, project["id"], env["id"], title, principal.user_id),
    ).fetchone()
    assert change is not None
    service._created(conn, principal, change, request_id)
    current_tier = next((i.get("size_tier") for i in (dep.get("instances") or []) if i.get("size_tier")), None)
    inputs: dict[str, Any] = {
        "usage": f"Application {app['slug']} v{version_row['version']}"[:80],
        "lifetime_until": (date.today() + timedelta(days=14)).isoformat(),
    }
    if current_tier:
        inputs["size_tier"] = current_tier
    # Valeurs de portage (T09) : elles ne servent qu'au circuit plan / approbation, ne sont saisies par
    # personne et ne sont jamais présentées comme un besoin ; le rendu figé est dans la livraison.
    need = {
        "schema": "rackloom.need/v1",
        "service": {"template": dep["template_slug"]},
        "environment": env["slug"],
        "inputs": inputs,
        "confirm_production": bool(env.get("is_production")),
    }
    service.add_version(
        conn, principal, change["id"], {"need": need, "base_version_no": 0, "source": "api"}, request_id,
        carrier=True,
    )
    release = conn.execute(
        "INSERT INTO app_releases (id, app_id, app_version, project_id, environment_id, host_deployment_id, "
        "change_id, exposure_profile, rendered, rendered_digest, previous_release_id, snapshot, rollback_of, reason, "
        "state, simulated, created_by, secret_versions) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'planned', true, %s, %s) RETURNING *",
        (
            uuid7(),
            app["id"],
            version_row["version"],
            project["id"],
            env["id"],
            host_id,
            change["id"],
            result["rendered"]["exposure"]["profile"],
            Jsonb(result["rendered"]),
            result["digest"],
            running["id"] if running else None,
            Jsonb(running["rendered"]) if running else None,
            rollback_of,
            reason,
            principal.user_id,
            Jsonb(secret_versions(conn, project, app, version_row["definition"])),
        ),
    ).fetchone()
    assert release is not None
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="app.release.rollback" if rollback_of else "app.release.create",
        outcome="ok",
        project_id=project["id"],
        correlation_id=change["id"],
        targets={
            "app": app["slug"],
            "version": version_row["version"],
            "release": str(release["id"]),
            "host": str(host_id),
            "digest": result["digest"],
            "previous_digest": running["rendered_digest"] if running else None,
        },
        policy_decision={"reason": reason},
        request_id=request_id,
    )
    events.emit(
        conn,
        type="app.release_created",
        source="system",
        project_id=project["id"],
        environment_id=env["id"],
        correlation_id=change["id"],
        data={
            "app": app["slug"],
            "version": version_row["version"],
            "message": f"Livraison de {app['slug']} v{version_row['version']} : demande ouverte",
        },
        dedupe_key=f"app.release_created:{release['id']}",
    )
    return view(conn, release)


def for_change(conn: Conn, change_id: UUID) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM app_releases WHERE change_id = %s", (change_id,)).fetchone()


def plan_bytes(release: dict[str, Any]) -> bytes:
    """Le « plan » d'une livraison est son rendu canonique : son SHA-256 est l'empreinte approuvée."""
    return canonical_json(release["rendered"])


def plan_summary(release: dict[str, Any]) -> dict[str, Any]:
    rendered = release["rendered"]
    snapshot = release.get("snapshot")
    files = containers.compare_files(snapshot, rendered)
    return {
        "simulated": True,
        "app_deploy": True,
        "destructive": False,
        "no_changes": all(f["change"] == "unchanged" for f in files),
        "terraform_version": None,
        "vm_counts": {"create": 0, "update": 0, "delete": 0, "replace": 0},
        "message": f"Livraison de {rendered['app']} v{rendered['app_version']} (simulée)",
        "interruption": True,
        "hosts": (rendered.get("host") or {}).get("names") or [],
        "hostname": rendered.get("hostname"),
        "rendered_digest": release["rendered_digest"],
        "files": files,
    }


def enqueue(conn: Conn, change: dict[str, Any], *, approval_id: UUID | None = None) -> dict[str, Any]:
    release = for_change(conn, change["id"])
    if release is None:
        raise ApiError(409, "release_missing", "aucune livraison liée à cette demande")
    conn.execute("UPDATE app_releases SET state = 'approved', updated_at = now() WHERE id = %s", (release["id"],))
    return queue.enqueue(
        conn,
        kind="app_deploy",
        idempotency_key=f"app_deploy:{change['id']}:{change['current_revision_no']}",
        change=change,
        payload={
            "release_id": str(release["id"]),
            "rendered_digest": release["rendered_digest"],
            "approval_id": str(approval_id) if approval_id else None,
            "simulated": True,
        },
        priority=80,
    )


def mark_deployed(conn: Conn, release: dict[str, Any]) -> None:
    conn.execute(
        "UPDATE app_releases SET state = 'superseded', updated_at = now() "
        "WHERE app_id = %s AND environment_id = %s AND state = 'deployed' AND id <> %s",
        (release["app_id"], release["environment_id"], release["id"]),
    )
    conn.execute(
        "UPDATE app_releases SET state = 'deployed', deployed_at = now(), updated_at = now() WHERE id = %s",
        (release["id"],),
    )


def mark_failed(conn: Conn, release_id: UUID) -> None:
    conn.execute(
        "UPDATE app_releases SET state = 'failed', updated_at = now() "
        "WHERE id = %s AND state IN ('planned', 'approved')",
        (release_id,),
    )


def _iso(value: Any) -> str | None:
    return value.isoformat(timespec="seconds") if value is not None else None


def view(conn: Conn, row: dict[str, Any], *, full: bool = True) -> dict[str, Any]:
    app = conn.execute("SELECT slug FROM project_apps WHERE id = %s", (row["app_id"],)).fetchone()
    env = conn.execute("SELECT slug, name, kind FROM environments WHERE id = %s", (row["environment_id"],)).fetchone()
    change = (
        conn.execute("SELECT id, state FROM changes WHERE id = %s", (row["change_id"],)).fetchone()
        if row.get("change_id")
        else None
    )
    author = (
        conn.execute("SELECT display_name FROM users WHERE id = %s", (row["created_by"],)).fetchone()
        if row.get("created_by")
        else None
    )
    rendered = row["rendered"]
    out: dict[str, Any] = {
        "id": str(row["id"]),
        "app": app["slug"] if app else None,
        "app_version": row["app_version"],
        "environment": {"slug": env["slug"], "name": env["name"], "kind": env["kind"]} if env else None,
        "host": rendered.get("host"),
        "hostname": rendered.get("hostname"),
        "exposure": rendered.get("exposure"),
        "rendered_digest": row["rendered_digest"],
        "state": row["state"],
        "state_label": STATE_LABELS.get(row["state"], row["state"]),
        "simulated": row["simulated"],
        "reason": row["reason"],
        "rollback_of": str(row["rollback_of"]) if row.get("rollback_of") else None,
        "previous_release_id": str(row["previous_release_id"]) if row.get("previous_release_id") else None,
        "change_id": str(row["change_id"]) if row.get("change_id") else None,
        "change_state": change["state"] if change else None,
        "author": author["display_name"] if author else None,
        "created_at": _iso(row["created_at"]),
        "deployed_at": _iso(row.get("deployed_at")),
    }
    if full:
        snapshot = row.get("snapshot")
        out["rendered"] = rendered
        out["snapshot"] = snapshot
        out["value_rows"] = containers.compare_values(snapshot, rendered)
        out["file_rows"] = containers.compare_files(snapshot, rendered)
    return out


def list_for_app(conn: Conn, app_id: UUID) -> list[dict[str, Any]]:
    return conn.execute("SELECT * FROM app_releases WHERE app_id = %s ORDER BY created_at DESC", (app_id,)).fetchall()


def get(conn: Conn, principal: Principal, release_id: UUID) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM app_releases WHERE id = %s", (release_id,)).fetchone()
    if row is None or not principal.can_see_project(row["project_id"]):
        raise not_found("livraison")
    return row


def rollback_target(conn: Conn, app_id: UUID, environment_id: UUID) -> dict[str, Any] | None:
    """Livraison N-1 : la dernière déployée puis remplacée, d'une autre version que celle qui tourne."""
    running = deployed(conn, app_id, environment_id)
    if running is None:
        return None
    return conn.execute(
        "SELECT * FROM app_releases WHERE app_id = %s AND environment_id = %s AND state = 'superseded' "
        "AND app_version <> %s ORDER BY deployed_at DESC NULLS LAST LIMIT 1",
        (app_id, environment_id, running["app_version"]),
    ).fetchone()


def app_summary(conn: Conn, project: dict[str, Any], app: dict[str, Any]) -> dict[str, Any]:
    cur = current(conn, app["id"])
    envs = []
    for env in projects.environments(conn, project["id"]):
        running = deployed(conn, app["id"], env["id"])
        pending = conn.execute(
            "SELECT * FROM app_releases WHERE app_id = %s AND environment_id = %s AND state IN ('planned', 'approved') "
            "ORDER BY created_at DESC LIMIT 1",
            (app["id"], env["id"]),
        ).fetchone()
        envs.append(
            {
                "environment": env["slug"],
                "environment_name": env["name"],
                "deployed_version": running["app_version"] if running else None,
                "hostname": running["rendered"].get("hostname") if running else None,
                "pending_version": pending["app_version"] if pending else None,
                "pending_change_id": str(pending["change_id"]) if pending and pending["change_id"] else None,
            }
        )
    definition = cur["definition"] if cur else {}
    return {
        "slug": app["slug"],
        "title": definition.get("title"),
        "version": cur["version"] if cur else None,
        "image": short_image(definition["image"]) if definition.get("image") else None,
        "exposure": definition.get("exposure"),
        "size": definition.get("size"),
        "environments": envs,
        "updated_at": _iso(cur["created_at"]) if cur else None,
    }


def secrets_status(conn: Conn, project: dict[str, Any], app: dict[str, Any]) -> list[dict[str, Any]]:
    cur = current(conn, app["id"])
    names = list((cur["definition"] if cur else {}).get("secrets") or [])
    cur_versions = secret_versions(conn, project, app, cur["definition"] if cur else {})
    return [{"name": n, "present": n in cur_versions} for n in names]


def set_secret(
    conn: Conn,
    principal: Principal,
    project: dict[str, Any],
    slug: str,
    name: str,
    value: Any,
    *,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Scelle la valeur d'un secret déclaré. Elle n'est jamais relue par l'API ni réaffichée."""
    require_editor(principal, project)
    app = require_app(conn, project["id"], slug)
    cur = current(conn, app["id"])
    declared = list((cur["definition"] if cur else {}).get("secrets") or [])
    if name not in declared:
        raise ApiError(404, "not_found", "secret non déclaré par la version courante de l'application")
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise ApiError(422, "invalid_value", "valeur requise (4096 caractères au plus)", field="/value")
    ref = secret_ref(project["slug"], app["slug"], name)
    existed = secret_versions_mod.current(conn, project["id"], "app", app["slug"], name, ref) is not None
    if existed:
        # Une valeur en service n'est jamais écrasée : nouvelle version, livrée par une demande approuvée.
        secret_versions_mod.add(conn, project_id=project["id"], kind="app", owner=app["slug"], name=name,
                                legacy_ref=ref, value=value, reason="Valeur remplacée depuis la fiche",
                                created_by=principal.user_id)
    else:
        secrets_mod.put(conn, ref, value.encode("utf-8"), principal.user_id)
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="app.secret.replace" if existed else "app.secret.set",
        outcome="ok",
        project_id=project["id"],
        targets={"app": app["slug"], "secret": name},
        request_id=request_id,
    )
    return {"name": name, "present": True, "replaced": existed}


def registry_status(conn: Conn, environment_id: UUID) -> dict[str, Any]:
    policy = projects.current_policy(conn, environment_id)
    rules = dict((policy or {}).get("rules") or {})
    exposure = rules.get("exposure") or {}
    return {
        "allowed_registries": list((rules.get("containers") or {}).get("allowed_registries") or []),
        "public_exposure": bool(exposure.get("public_allowed")),
        "partner_ranges": list(exposure.get("partner_ranges") or []),
        "domain": exposure.get("domain"),
        "linux_admin_allowed": bool((rules.get("linux_access") or {}).get("admin_allowed")),
        "quality_gate": quality.gate_rules(rules),
        "policy_version": policy["version"] if policy else None,
    }


def template_hint(conn: Conn) -> dict[str, Any] | None:
    row = registry.latest_published(conn, "docker-host")
    return {"slug": "docker-host", "version": row["version"]} if row else None
