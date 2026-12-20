"""Application des accès Linux sur une machine du projet (ADR-0022, DP11, DP12).

Une application fige le rendu du résolveur (comptes, groupes, sudo, principaux SSH) avec son
empreinte SHA-256 et l'instantané de ce qui est appliqué avant elle. Elle ouvre une demande
`access_apply` : plan (le rendu canonique), approbation, admission au démarrage du job, puis
exécution. La pose par le rôle Ansible reste simulée tant qu'aucun nœud de laboratoire ne l'a
validée : la production la refuse.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from uuid import UUID

from .. import audit, events, projects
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
from ..resolver import accounts as resolver
from ..resolver.containers import compare_files
from ..secrets import versions as secret_versions_mod
from . import compare as compare_declaration
from . import current, get_version, members_for

STATE_LABELS = {
    "planned": "Demande ouverte",
    "approved": "Approuvée",
    "applied": "Appliquée (simulée)",
    "failed": "Échec",
    "cancelled": "Annulée",
    "superseded": "Remplacée",
}


def credential_ref(project_slug: str, name: str) -> str:
    return f"secret://projects/{project_slug}/service-accounts/{name}"


CREDENTIAL = "credential"


def credential_versions(conn: Conn, project: dict[str, Any], declaration: dict[str, Any]) -> dict[str, str]:
    """Version courante de l'identifiant de chaque compte de service qui en a un (ADR-0023, vague 6b)."""
    out: dict[str, str] = {}
    for sa in declaration.get("service_accounts") or []:
        if not sa.get("credential"):
            continue
        cur = secret_versions_mod.current(
            conn, project["id"], "service_account", sa["name"], CREDENTIAL, credential_ref(project["slug"], sa["name"])
        )
        if cur is not None:
            out[sa["name"]] = cur[1]
    return out


def _services(conn: Conn, contract: dict[str, Any]) -> list[str]:
    units = []
    for c in contract.get("components") or []:
        row = conn.execute(
            "SELECT contract FROM component_versions WHERE slug = %s AND version = %s",
            (c.get("component"), c.get("version")),
        ).fetchone()
        for s in ((row or {}).get("contract") or {}).get("effects", {}).get("services") or []:
            if isinstance(s, dict) and s.get("unit"):
                units.append(str(s["unit"]))
    return sorted(set(units))


def hosts(conn: Conn, project_id: UUID, environment_id: UUID) -> list[dict[str, Any]]:
    """Machines actives du projet dans l'environnement (jamais celles d'un autre projet)."""
    rows = conn.execute(
        "SELECT d.*, t.contract, t.version AS template_version FROM deployments d "
        "JOIN template_versions t ON t.id = d.template_version_id "
        "WHERE d.project_id = %s AND d.environment_id = %s AND d.status = 'active' ORDER BY d.created_at",
        (project_id, environment_id),
    ).fetchall()
    out = []
    for d in rows:
        names = [i["name"] for i in d.get("instances") or [] if i.get("name")]
        out.append(
            {
                "deployment_id": d["id"],
                "label": ", ".join(names) or f"{d['template_slug']} {str(d['id'])[:8]}",
                "names": names,
                "template": f"{d['template_slug']}@{d['template_version']}",
                "service_status": d["service_status"],
                "services": _services(conn, d["contract"]),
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


def applied(conn: Conn, host_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM access_applies WHERE host_deployment_id = %s AND state = 'applied' "
        "ORDER BY applied_at DESC NULLS LAST, created_at DESC LIMIT 1",
        (host_id,),
    ).fetchone()


def _render(
    conn: Conn, project: dict[str, Any], env: dict[str, Any], host_id: Any
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any] | None, dict[str, Any], dict[str, Any] | None]:
    version_row = current(conn, project["id"])
    if version_row is None:
        raise ApiError(409, "access_not_declared", "aucune déclaration d'accès publiée pour ce projet")
    candidates = hosts(conn, project["id"], env["id"])
    host = None
    if host_id not in (None, ""):
        try:
            wanted = UUID(str(host_id))
        except ValueError as exc:
            raise ApiError(422, "invalid_value", "machine invalide", field="/host_deployment_id") from exc
        host = next((h for h in candidates if h["deployment_id"] == wanted), None)
        if host is None:
            raise not_found("machine")
    elif len(candidates) == 1:
        host = candidates[0]
    running = applied(conn, host["deployment_id"]) if host else None
    policy = projects.current_policy(conn, env["id"])
    rules = dict((policy or {}).get("rules") or {})
    declaration = version_row["declaration"]
    in_use = credential_versions(conn, project, declaration)
    present = set(in_use)
    result = resolver.render(
        declaration=declaration,
        access_version=version_row["version"],
        members=members_for(conn, project["id"], env["id"]),
        project={"slug": project["slug"], "code": project["code"]},
        environment={"slug": env["slug"], "kind": env["kind"]},
        rules=rules,
        host=host,
        previous=running["rendered"] if running else None,
        credentials_present=present,
        credential_versions=in_use,
    )
    if env["kind"] == "prod" or env.get("is_production"):
        result["blocked"].append(
            {
                "code": "simulated_in_production",
                "message": "Pose réelle des comptes non disponible : la production refuse une étape simulée.",
                "field": "/environment",
            }
        )
    return result, candidates, host, version_row, running


def _host_view(h: dict[str, Any]) -> dict[str, Any]:
    return {
        "deployment_id": str(h["deployment_id"]),
        "label": h.get("label"),
        "template": h.get("template"),
        "services": h.get("services") or [],
    }


def preview(conn: Conn, principal: Principal, project: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """Rendu, blocages, instantané de ce qui est appliqué et comparaison : rien n'est écrit."""
    env = _env(conn, project, body.get("environment"))
    result, candidates, host, version_row, running = _render(conn, project, env, body.get("host_deployment_id"))
    snapshot = running["rendered"] if running else None
    before_decl = None
    if running:
        old = get_version(conn, project["id"], running["access_version"])
        before_decl = old["declaration"] if old else None
    return {
        "access_version": version_row["version"],
        "environment": {"slug": env["slug"], "name": env["name"], "kind": env["kind"]},
        "hosts": [_host_view(h) for h in candidates],
        "host": _host_view(host) if host else None,
        "blocked": result["blocked"],
        "notices": result["rendered"]["notices"],
        "rendered": result["rendered"],
        "digest": result["digest"],
        "snapshot": (
            {
                "apply_id": str(running["id"]),
                "access_version": running["access_version"],
                "digest": running["rendered_digest"],
                "applied_at": running["applied_at"].isoformat(timespec="seconds") if running["applied_at"] else None,
                "rendered": snapshot,
            }
            if running
            else None
        ),
        "declaration_rows": compare_declaration(before_decl, version_row["declaration"]),
        "account_rows": resolver.compare_accounts(snapshot, result["rendered"]),
        "file_rows": compare_files(snapshot, result["rendered"]),
        "certificates": {
            "status": "unavailable",
            "label": "Émission des certificats SSH aux personnes : non disponible (autorité d'entreprise à choisir)",
        },
        "execution": {"simulated": True, "label": "Pose simulée : rôle Ansible non validé en laboratoire"},
    }


def create(
    conn: Conn,
    principal: Principal,
    project: dict[str, Any],
    body: dict[str, Any],
    *,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Ouvre une demande `access_apply` liée à un rendu figé."""
    env = _env(conn, project, body.get("environment"))
    require_role(principal, "operator", project["id"], env["id"])
    reason = str(body.get("reason") or "").strip()
    if not reason or len(reason) > 500:
        raise ApiError(422, "invalid_reason", "motif requis (500 caractères au plus)", field="/reason")
    result, _candidates, host, version_row, running = _render(conn, project, env, body.get("host_deployment_id"))
    if result["blocked"]:
        first = result["blocked"][0]
        raise ApiError(
            422, first["code"], first["message"], field=first.get("field"), details={"blocked": result["blocked"]}
        )
    assert host is not None
    if body.get("expected_digest") != result["digest"]:
        raise ApiError(
            409,
            "stale_snapshot",
            "le rendu a changé depuis l'aperçu : relisez la comparaison avant de créer la demande",
            details={"digest": result["digest"]},
        )
    host_id = host["deployment_id"]
    busy_states = (service.ACTIVE_STATES | EDITABLE) - {"rejected", "plan_failed"}
    busy = conn.execute(
        "SELECT id FROM changes WHERE deployment_id = %s AND state = ANY(%s)", (host_id, list(busy_states))
    ).fetchone()
    if busy:
        raise ApiError(
            409,
            "change_in_progress",
            "une demande est déjà en cours sur cette machine",
            details={"change_id": str(busy["id"])},
        )
    dep = service.get_deployment(conn, principal, host_id, for_update=True)
    title = f"Accès Linux v{version_row['version']} sur {host.get('label')}"[:120]
    projects_mod.require_open(conn, project["id"])
    change = conn.execute(
        "INSERT INTO changes (id, kind, deployment_id, project_id, environment_id, title, state, created_by) "
        "VALUES (%s, 'access_apply', %s, %s, %s, %s, 'draft', %s) RETURNING *",
        (uuid7(), host_id, project["id"], env["id"], title, principal.user_id),
    ).fetchone()
    assert change is not None
    service._created(conn, principal, change, request_id)
    current_tier = next((i.get("size_tier") for i in (dep.get("instances") or []) if i.get("size_tier")), None)
    inputs: dict[str, Any] = {
        "usage": f"Accès Linux v{version_row['version']}"[:80],
        "lifetime_until": (date.today() + timedelta(days=14)).isoformat(),
    }
    if current_tier:
        inputs["size_tier"] = current_tier
    need = {
        "schema": "rackloom.need/v1",
        "service": {"template": dep["template_slug"]},
        "environment": env["slug"],
        "inputs": inputs,
        "confirm_production": bool(env.get("is_production")),
    }
    service.add_version(
        conn, principal, change["id"], {"need": need, "base_version_no": 0, "source": "api"}, request_id
    )
    row = conn.execute(
        "INSERT INTO access_applies (id, project_id, environment_id, host_deployment_id, change_id, access_version, "
        "rendered, rendered_digest, previous_apply_id, snapshot, reason, state, simulated, created_by, "
        "secret_versions) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'planned', true, %s, %s) RETURNING *",
        (
            uuid7(),
            project["id"],
            env["id"],
            host_id,
            change["id"],
            version_row["version"],
            Jsonb(result["rendered"]),
            result["digest"],
            running["id"] if running else None,
            Jsonb(running["rendered"]) if running else None,
            reason,
            principal.user_id,
            Jsonb(credential_versions(conn, project, version_row["declaration"])),
        ),
    ).fetchone()
    assert row is not None
    rows = resolver.compare_accounts(running["rendered"] if running else None, result["rendered"])
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="access.apply.create",
        outcome="ok",
        project_id=project["id"],
        correlation_id=change["id"],
        targets={
            "access_version": version_row["version"],
            "apply": str(row["id"]),
            "host": str(host_id),
            "digest": result["digest"],
            "previous_digest": running["rendered_digest"] if running else None,
        },
        policy_decision={
            "reason": reason,
            "accounts": {c: sum(1 for r in rows if r["change"] == c) for c in ("added", "modified", "locked")},
        },
        request_id=request_id,
    )
    events.emit(
        conn,
        type="access.apply_created",
        source="system",
        project_id=project["id"],
        environment_id=env["id"],
        correlation_id=change["id"],
        data={"version": version_row["version"], "message": f"Accès Linux v{version_row['version']} : demande ouverte"},
        dedupe_key=f"access.apply_created:{row['id']}",
    )
    return view(conn, row)


def for_change(conn: Conn, change_id: UUID) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM access_applies WHERE change_id = %s", (change_id,)).fetchone()


def plan_bytes(row: dict[str, Any]) -> bytes:
    """Le « plan » est le rendu canonique : son SHA-256 est l'empreinte que l'approbation engage."""
    return canonical_json(row["rendered"])


def plan_summary(row: dict[str, Any]) -> dict[str, Any]:
    rendered = row["rendered"]
    accounts = resolver.compare_accounts(row.get("snapshot"), rendered)
    files = compare_files(row.get("snapshot"), rendered)
    return {
        "simulated": True,
        "access_apply": True,
        "destructive": False,
        "no_changes": all(a["change"] == "unchanged" for a in accounts)
        and all(f["change"] == "unchanged" for f in files),
        "terraform_version": None,
        "vm_counts": {"create": 0, "update": 0, "delete": 0, "replace": 0},
        "message": f"Accès Linux v{rendered['access_version']} (pose simulée, aucun compte supprimé)",
        "interruption": False,
        "hosts": (rendered.get("host") or {}).get("names") or [],
        "rendered_digest": row["rendered_digest"],
        "accounts": accounts,
        "files": files,
    }


def enqueue(conn: Conn, change: dict[str, Any], *, approval_id: UUID | None = None) -> dict[str, Any]:
    row = for_change(conn, change["id"])
    if row is None:
        raise ApiError(409, "access_apply_missing", "aucune application d'accès liée à cette demande")
    conn.execute("UPDATE access_applies SET state = 'approved', updated_at = now() WHERE id = %s", (row["id"],))
    return queue.enqueue(
        conn,
        kind="access_apply",
        idempotency_key=f"access_apply:{change['id']}:{change['current_revision_no']}",
        change=change,
        payload={
            "apply_id": str(row["id"]),
            "rendered_digest": row["rendered_digest"],
            "approval_id": str(approval_id) if approval_id else None,
            "simulated": True,
        },
        priority=80,
    )


def mark_applied(conn: Conn, row: dict[str, Any]) -> None:
    conn.execute(
        "UPDATE access_applies SET state = 'superseded', updated_at = now() "
        "WHERE host_deployment_id = %s AND state = 'applied' AND id <> %s",
        (row["host_deployment_id"], row["id"]),
    )
    conn.execute(
        "UPDATE access_applies SET state = 'applied', applied_at = now(), updated_at = now() WHERE id = %s",
        (row["id"],),
    )


def mark_failed(conn: Conn, apply_id: UUID) -> None:
    conn.execute(
        "UPDATE access_applies SET state = 'failed', updated_at = now() "
        "WHERE id = %s AND state IN ('planned', 'approved')",
        (apply_id,),
    )


def _iso(value: Any) -> str | None:
    return value.isoformat(timespec="seconds") if value is not None else None


def view(conn: Conn, row: dict[str, Any], *, full: bool = True) -> dict[str, Any]:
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
    accounts = rendered.get("accounts") or []
    out: dict[str, Any] = {
        "id": str(row["id"]),
        "access_version": row["access_version"],
        "environment": {"slug": env["slug"], "name": env["name"], "kind": env["kind"]} if env else None,
        "host": rendered.get("host"),
        "accounts_active": sum(1 for a in accounts if not a["locked"]),
        "accounts_locked": sum(1 for a in accounts if a["locked"]),
        "rendered_digest": row["rendered_digest"],
        "state": row["state"],
        "state_label": STATE_LABELS.get(row["state"], row["state"]),
        "simulated": row["simulated"],
        "reason": row["reason"],
        "change_id": str(row["change_id"]) if row.get("change_id") else None,
        "change_state": change["state"] if change else None,
        "author": author["display_name"] if author else None,
        "created_at": _iso(row["created_at"]),
        "applied_at": _iso(row.get("applied_at")),
    }
    if full:
        snapshot = row.get("snapshot")
        out["rendered"] = rendered
        out["snapshot"] = snapshot
        out["account_rows"] = resolver.compare_accounts(snapshot, rendered)
        out["file_rows"] = compare_files(snapshot, rendered)
    return out


def list_for_project(conn: Conn, project_id: UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT * FROM access_applies WHERE project_id = %s ORDER BY created_at DESC LIMIT 100", (project_id,)
    ).fetchall()


def get(conn: Conn, principal: Principal, apply_id: UUID) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM access_applies WHERE id = %s", (apply_id,)).fetchone()
    if row is None or not principal.can_see_project(row["project_id"]):
        raise not_found("application d'accès")
    return row


def credentials_status(conn: Conn, project: dict[str, Any]) -> list[dict[str, Any]]:
    cur = current(conn, project["id"])
    names = [
        sa["name"] for sa in ((cur or {}).get("declaration") or {}).get("service_accounts") or [] if sa["credential"]
    ]
    in_use = credential_versions(conn, project, (cur or {}).get("declaration") or {})
    return [{"name": n, "present": n in in_use} for n in names]


def set_credential(
    conn: Conn,
    principal: Principal,
    project: dict[str, Any],
    name: str,
    value: Any,
    *,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Scelle le secret d'un compte de service déclaré. Il n'est jamais relu par l'API ni réaffiché."""
    from ..apps import require_editor

    require_editor(principal, project)
    if name not in {c["name"] for c in credentials_status(conn, project)}:
        raise ApiError(404, "not_found", "compte de service sans secret déclaré dans la version courante")
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise ApiError(422, "invalid_value", "valeur requise (4096 caractères au plus)", field="/value")
    ref = credential_ref(project["slug"], name)
    existed = secret_versions_mod.current(conn, project["id"], "service_account", name, CREDENTIAL, ref) is not None
    if existed:
        # Jamais d'écrasement de ce qui est en service : nouvelle version, posée par une demande approuvée.
        secret_versions_mod.add(conn, project_id=project["id"], kind="service_account", owner=name,
                                name=CREDENTIAL, legacy_ref=ref, value=value,
                                reason="Valeur remplacée depuis la page des accès", created_by=principal.user_id)
    else:
        secrets_mod.put(conn, ref, value.encode("utf-8"), principal.user_id)
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="access.credential.replace" if existed else "access.credential.set",
        outcome="ok",
        project_id=project["id"],
        targets={"service_account": name},
        request_id=request_id,
    )
    return {"name": name, "present": True, "replaced": existed}


def hosts_overview(conn: Conn, project: dict[str, Any]) -> list[dict[str, Any]]:
    """Par machine : version d'accès appliquée, comptes actifs et verrouillés, demande en cours."""
    out = []
    for env in projects.environments(conn, project["id"]):
        for h in hosts(conn, project["id"], env["id"]):
            running = applied(conn, h["deployment_id"])
            pending = conn.execute(
                "SELECT * FROM access_applies WHERE host_deployment_id = %s AND state IN ('planned', 'approved') "
                "ORDER BY created_at DESC LIMIT 1",
                (h["deployment_id"],),
            ).fetchone()
            accounts = (running["rendered"].get("accounts") if running else None) or []
            out.append(
                {
                    **_host_view(h),
                    "environment": env["slug"],
                    "environment_name": env["name"],
                    "applied_version": running["access_version"] if running else None,
                    "applied_at": _iso(running["applied_at"]) if running else None,
                    "accounts_active": sum(1 for a in accounts if not a["locked"]),
                    "accounts_locked": sum(1 for a in accounts if a["locked"]),
                    "pending_change_id": str(pending["change_id"]) if pending and pending["change_id"] else None,
                }
            )
    return out
