"""État du parc, dérive continue et mises à jour des conteneurs (ADR-0023, vague 4b, évolutions 11, 21, 22).

Une seule vue par projet : les serveurs (santé de l'hôte, état du service, dernière lecture de dérive), les
conteneurs d'infrastructure des hôtes d'applications (moteur Docker, Traefik : version épinglée par le
catalogue contre état observé) et les applications conteneurisées (version livrée, dernière version publiée,
observation). Tout ce qui est lu est en lecture seule ; un écart ou une mise à jour se règle par une
**demande ordinaire** (remise en conformité, mise à jour), approuvée comme les autres. « Automatique »
signifie que Rackloom ouvre et dépose seul cette demande ; l'approbation reste humaine (invariants 9, 12).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID

import yaml

from .. import clock, drift, observation, outcome, projects, registry
from ..apps import observe as app_observe
from ..apps import releases, short_image
from ..changes import service
from ..config import get_settings
from ..db import Conn, Jsonb
from ..errors import ApiError, not_found
from ..executions import queue
from ..hosts import health as host_health
from ..identity.authz import Principal, require_project, require_role
from ..ids import uuid7

# Composants dont on suit l'état comme des conteneurs ou des services d'infrastructure de l'hôte.
INFRA = {
    "docker": {"label": "Moteur Docker", "kind": "service", "unit": "docker"},
    "traefik": {"label": "Traefik (point d'entrée)", "kind": "container", "unit": "rackloom-traefik"},
}
STATUS_LABELS = {**observation.LABELS, "not_deployed": "Rien de livré"}
CHECK_INTERVALS = (0, 60, 360, 1440)
PENDING_RELEASE = ("planned", "approved")


def _iso(value: Any) -> str | None:
    return value.isoformat(timespec="seconds") if value else None


def _semver(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in v.split("."))
    except ValueError:
        return (0,)


# --- Conteneurs d'infrastructure -----------------------------------------------------------------


def role_images(role: str, version: str) -> list[str]:
    """Images épinglées par le rôle du catalogue (variables `*_image` de ses défauts), lues sur disque."""
    path = Path(get_settings().catalog_dir) / "ansible" / "roles" / role / version / "defaults" / "main.yml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return []
    return [str(v) for k, v in data.items() if isinstance(k, str) and k.endswith("_image") and v]


def _first_image(component: dict[str, Any] | None) -> str | None:
    if not component:
        return None
    images = role_images(component["role"]["name"], component["role"]["version"])
    return images[0] if images else None


def expected_infra(conn: Conn, dep: dict[str, Any]) -> list[dict[str, Any]]:
    tpl = registry.template_by_id(conn, dep["template_version_id"])
    if tpl is None:
        return []
    out = []
    for comp in registry.template_components(conn, tpl["contract"]):
        meta = INFRA.get(comp["slug"])
        if meta is None:
            continue
        images = role_images(comp["role"]["name"], comp["role"]["version"])
        out.append(
            {
                "slug": comp["slug"],
                "label": meta["label"],
                "kind": meta["kind"],
                "unit": meta["unit"],
                "version": comp["version"],
                "image": images[0] if images else None,
            }
        )
    return out


def is_app_host(conn: Conn, dep: dict[str, Any]) -> bool:
    return any(c["slug"] == "traefik" for c in expected_infra(conn, dep))


def latest_infra_observation(conn: Conn, deployment_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM infra_observations WHERE deployment_id = %s ORDER BY observed_at DESC, id DESC LIMIT 1",
        (deployment_id,),
    ).fetchone()


def simulate_infra(conn: Conn, dep: dict[str, Any]) -> dict[str, Any]:
    """Lecture simulée : ce qu'un hôte conforme renverrait. Aucune connexion."""
    return {
        "template_version_id": str(dep["template_version_id"]),
        "components": [
            {"slug": c["slug"], "state": "running", "image": c["image"], "restarts": 0}
            for c in expected_infra(conn, dep)
        ],
    }


def discovered_infra(conn: Conn, dep: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    """ADR-0024 : lecture réelle par la dernière découverte SSH de la machine (moteur Docker, conteneur Traefik)."""
    from .. import discovery

    docker = target["docker"] or {}
    components = []
    for c in expected_infra(conn, dep):
        if c["kind"] == "service":
            state = "running" if docker.get("present") and not docker.get("error") else "exited"
            components.append(
                {
                    "slug": c["slug"],
                    "state": state,
                    "image": c["image"],
                    "restarts": 0,
                    "version": docker.get("version"),
                }
            )
            continue
        w = discovery.container(conn, target, INFRA.get(c["slug"], {}).get("unit"))
        components.append(
            {
                "slug": c["slug"],
                "state": w["state"] if w else "absent",
                "image": (w["image_digest"] or w["image"]) if w else None,
                "restarts": w["restarts"] if w else None,
            }
        )
    return {
        "template_version_id": str(dep["template_version_id"]),
        "components": components,
        "machine": target["address"],
        "observed_at": discovery._iso(target["last_ok_at"]),
        "read_at": discovery._iso(target["last_ok_at"]),
    }


def record_infra(conn: Conn, dep: dict[str, Any], observed: dict[str, Any], *, simulated: bool, source: str,
                 job_id: UUID | None = None) -> dict[str, Any]:
    row = conn.execute(
        "INSERT INTO infra_observations (id, project_id, deployment_id, observed, simulated, source, job_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (uuid7(), dep["project_id"], dep["id"], Jsonb(observed), simulated, source, job_id),
    ).fetchone()
    assert row is not None
    return row


def compare_infra(conn: Conn, dep: dict[str, Any]) -> list[dict[str, Any]]:
    """Composant par composant : attendu (catalogue) contre observé, avec le verdict de la lecture (T04)."""
    expected = expected_infra(conn, dep)
    obs = latest_infra_observation(conn, dep["id"])
    observed_doc = (obs or {}).get("observed") or {}
    unavailable = observed_doc.get("unavailable")
    seen = {c["slug"]: c for c in observed_doc.get("components", [])}
    earlier = obs is not None and observed_doc.get("template_version_id") != str(dep["template_version_id"])
    read_at = None
    if obs is not None and not unavailable:
        read_at = observation.parse_time(observed_doc.get("read_at")) or obs["observed_at"]
    rows = []
    for c in expected:
        o = seen.get(c["slug"])
        differences = []
        if o and o.get("state") != "running":
            differences.append("n'est pas en marche")
        if o and c["image"] and o.get("image") != c["image"]:
            differences.append("l'image qui tourne n'est pas celle du catalogue")
        not_observed = None
        if obs is not None and not unavailable:
            if earlier:
                not_observed = "la dernière lecture précède la configuration en service"
            elif o is None:
                not_observed = "composant absent de la dernière lecture"
        reading = observation.verdict(
            "drift" if differences else "conform",
            read_at=read_at,
            simulated=bool(obs["simulated"]) if obs else False,
            source=obs["source"] if obs else "none",
            unavailable=unavailable,
            not_observed=not_observed,
        )
        rows.append(
            {
                **c,
                "image_short": short_image(c["image"]) if c["image"]
                else ("service du système" if c["kind"] == "service" else "non déclarée"),
                "observed_state": {"running": "En marche", "exited": "Arrêté", "restarting": "Redémarre en boucle",
                                   "absent": "Absent"}.get(str((o or {}).get("state")), (o or {}).get("state") or "—"),
                "observed_image": short_image(o["image"]) if o and o.get("image") else "—",
                "status": reading["status"],
                "status_label": reading["status_label"],
                "drifts": differences if reading["real_drift"] else [],
                "differences": differences,
                "observed_at": _iso(obs["observed_at"]) if obs else None,
                "simulated": bool(obs["simulated"]) if obs else None,
                "reading": reading,
            }
        )
    return rows


def server_reading(conn: Conn, scan: dict[str, Any] | None) -> dict[str, Any]:
    """Verdict de la dernière lecture de dérive d'un serveur (fichiers de la ressource de labo, inventaire)."""
    if scan is None:
        return observation.verdict(None, read_at=None, simulated=False, source="lab", proof="lab")
    read_at = observation.parse_time(scan.get("finished_at") or scan.get("started_at"))
    if scan["status"] == "observation_unavailable":
        unav = next((f for f in scan.get("findings", []) if f["kind"] == "observation_unavailable"), None)
        why = ("inventaire vCenter indisponible" if unav and unav["source"] == "vcenter"
               else "fichier de la ressource de labo illisible")
        return observation.verdict(None, read_at=read_at, simulated=False,
                                   source="vcenter" if unav and unav["source"] == "vcenter" else "lab",
                                   proof="lab", unavailable=why)
    compared = (scan.get("summary") or {}).get("compared")
    if compared is None:  # lecture antérieure au décompte : seul un écart prouve qu'une machine a été comparée
        compared = 1 if scan["status"] == "drift" else 0
    return observation.verdict(
        "drift" if scan["status"] == "drift" else "conform",
        read_at=read_at,
        simulated=False,
        source="lab",
        proof="lab",
        not_observed=None if compared else "aucune machine comparée (aucun fichier de ressource de labo lu)",
    )


def request_infra_observe(conn: Conn, dep: dict[str, Any], *, source: str = "user") -> dict[str, Any] | None:
    pending = conn.execute(
        "SELECT id FROM jobs WHERE kind = 'infra_observe' AND state IN ('queued', 'leased', 'running') "
        "AND payload->>'deployment_id' = %s LIMIT 1",
        (str(dep["id"]),),
    ).fetchone()
    if pending is not None:
        return None
    return queue.enqueue(
        conn,
        kind="infra_observe",
        idempotency_key=f"infra_observe:{dep['id']}:{uuid7()}",
        project_id=dep["project_id"],
        payload={"deployment_id": str(dep["id"]), "source": source},
    )


def upgrade_available(conn: Conn, dep: dict[str, Any]) -> dict[str, Any] | None:
    """Version plus récente du même service, promue pour l'environnement : composants qui changent."""
    env = projects.get_environment(conn, dep["environment_id"])
    current = registry.template_by_id(conn, dep["template_version_id"])
    if env is None or current is None:
        return None
    latest = registry.latest_promoted(conn, dep["template_slug"], env["kind"])
    if latest is None or latest["id"] == current["id"] or _semver(latest["version"]) <= _semver(current["version"]):
        return None
    before = {c["slug"]: c for c in registry.template_components(conn, current["contract"])}
    after = {c["slug"]: c for c in registry.template_components(conn, latest["contract"])}
    changes = []
    for slug in sorted(set(before) | set(after)):
        b, a = before.get(slug), after.get(slug)
        if b and a and b["version"] == a["version"] and b["config"] == a["config"]:
            continue
        changes.append(
            {
                "slug": slug,
                "title": (a or b or {}).get("title"),
                "from": b["version"] if b else None,
                "to": a["version"] if a else None,
                "image_from": _first_image(b),
                "image_to": _first_image(a),
            }
        )
    return {
        "target_id": str(latest["id"]),
        "from_version": current["version"],
        "to_version": latest["version"],
        "components": changes,
        "label": f"{dep['template_slug']} {current['version']} → {latest['version']}",
    }


# --- Politiques de mise à jour --------------------------------------------------------------------


def policy(conn: Conn, subject: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT p.*, u.display_name FROM update_policies p JOIN users u ON u.id = p.set_by "
        "WHERE p.subject = %s ORDER BY p.created_at DESC, p.id DESC LIMIT 1",
        (subject,),
    ).fetchone()
    if row is None:
        return {"mode": "manual", "mode_label": "Manuelle", "set_by": None, "reason": None, "at": None}
    return {
        "mode": row["mode"],
        "mode_label": "Automatique (demande ouverte seule)" if row["mode"] == "auto" else "Manuelle",
        "set_by": row["display_name"],
        "set_by_id": str(row["set_by"]),
        "reason": row["reason"],
        "at": _iso(row["created_at"]),
    }


def _reason(raw: Any) -> str:
    text = str(raw or "").strip()
    if not 3 <= len(text) <= 500:
        raise ApiError(422, "reason_required", "motif obligatoire (3 à 500 caractères)", field="/reason")
    return text


# --- Éléments du parc -----------------------------------------------------------------------------


def _deployments(conn: Conn, project_id: UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT d.*, e.slug AS env_slug, e.name AS env_name, e.is_production FROM deployments d "
        "JOIN environments e ON e.id = d.environment_id WHERE d.project_id = %s AND d.status = 'active' "
        "ORDER BY e.is_production, e.slug, d.created_at",
        (project_id,),
    ).fetchall()


def _busy(conn: Conn, deployment_id: UUID) -> dict[str, Any] | None:
    states = list((service.ACTIVE_STATES | service.EDITABLE) - {"rejected", "plan_failed"})
    return conn.execute(
        "SELECT id, seq, state FROM changes WHERE deployment_id = %s AND state = ANY(%s) ORDER BY created_at DESC "
        "LIMIT 1",
        (deployment_id, states),
    ).fetchone()


def _app_items(conn: Conn, project: dict[str, Any]) -> list[dict[str, Any]]:
    """Applications livrées, une ligne par environnement ; `reconcilable` exige un écart réel et récent."""
    from .. import apps

    out = []
    envs = projects.environments(conn, project["id"])
    for app in apps.list_apps(conn, project["id"]):
        latest = apps.current(conn, app["id"])
        for env in envs:
            running = releases.deployed(conn, app["id"], env["id"])
            if running is None:
                continue
            pending = conn.execute(
                "SELECT r.id, r.app_version, c.seq, c.id AS change_id FROM app_releases r JOIN changes c "
                "ON c.id = r.change_id WHERE r.app_id = %s AND r.environment_id = %s AND r.state = ANY(%s) "
                "ORDER BY r.created_at DESC LIMIT 1",
                (app["id"], env["id"], list(PENDING_RELEASE)),
            ).fetchone()
            obs = app_observe.compare(conn, running, app_observe.latest(conn, app["id"], env["id"]))
            subject = f"app:{app['id']}:{env['id']}"
            available = bool(latest and latest["version"] > running["app_version"])
            out.append(
                {
                    "id": f"app:{app['slug']}:{env['slug']}",
                    "subject": subject,
                    "app": app["slug"],
                    "title": (latest or {}).get("definition", {}).get("title") or app["slug"],
                    "environment": env["slug"],
                    "environment_name": env["name"],
                    "environment_id": str(env["id"]),
                    "is_production": bool(env["is_production"]),
                    "deployed_version": running["app_version"],
                    "latest_version": latest["version"] if latest else None,
                    "image": short_image(((apps.get_version(conn, app["id"], running["app_version"]) or {})
                                          .get("definition") or {}).get("image") or "") or "—",
                    "update": {
                        "available": available,
                        "label": f"v{running['app_version']} → v{latest['version']}" if available and latest else None,
                    },
                    "pending": {"change_id": str(pending["change_id"]), "ref": f"CHG-{pending['seq']:04d}",
                                "version": pending["app_version"]} if pending else None,
                    "observation": {k: obs.get(k) for k in ("status", "status_label", "drifts", "differences",
                                                            "observed_at", "simulated", "reading")},
                    "reconcilable": obs["status"] == "drift" and pending is None,
                    "policy": policy(conn, subject),
                    # T02 : la remise en conformité relivre la version en service ; dire si elle était simulée.
                    "starting_point": {
                        "ref": f"version {running['app_version']}",
                        "simulated": bool(running["simulated"]),
                        "note": SIMULATED_START.format(ref=f"la livraison de la version {running['app_version']}")
                        if running["simulated"] else None,
                    },
                }
            )
    return out


def _host_need(conn: Conn, deployment_id: UUID) -> dict[str, Any] | None:
    """Besoin de la dernière demande réussie du déploiement (création ou modification)."""
    row = conn.execute(
        "SELECT v.need FROM changes c JOIN request_versions v ON v.change_id = c.id AND v.version_no = "
        "c.current_version_no WHERE c.deployment_id = %s AND c.kind IN ('create', 'modify') "
        "AND c.state = 'succeeded' ORDER BY c.created_at DESC LIMIT 1",
        (deployment_id,),
    ).fetchone()
    return row["need"] if row else None


SIMULATED_START = ("Point de départ simulé : {ref} s'est terminée en simulation, rien de réel n'avait été modifié "
                   "pour ses étapes simulées.")


def _host_start(conn: Conn, deployment_id: UUID) -> dict[str, Any] | None:
    """T02 : demande dont une remise en conformité rejouerait le besoin, et si elle était simulée."""
    row = conn.execute(
        f"SELECT c.id, c.seq, {outcome.simulated_sql('c.id')} AS simulated FROM changes c "
        "WHERE c.deployment_id = %s AND c.kind IN ('create', 'modify') AND c.state = 'succeeded' "
        "ORDER BY c.created_at DESC LIMIT 1",
        (deployment_id,),
    ).fetchone()
    if row is None:
        return None
    ref = f"CHG-{row['seq']:04d}"
    return {"ref": ref, "change_id": str(row["id"]), "simulated": bool(row["simulated"]),
            "note": SIMULATED_START.format(ref=ref) if row["simulated"] else None}


def _items(conn: Conn, principal: Principal | None, project: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Serveurs, hôtes d'applications et applications du projet, avec le verdict de chaque lecture."""
    servers, infra = [], []
    for dep in _deployments(conn, project["id"]):
        tpl = registry.template_by_id(conn, dep["template_version_id"])
        scan = drift.latest_for_deployment(conn, dep["id"])
        busy = _busy(conn, dep["id"])
        hosts = conn.execute("SELECT * FROM hosts WHERE deployment_id = %s ORDER BY name", (dep["id"],)).fetchall()
        machines = [{"name": h["name"], "health": host_health(conn, h)} for h in hosts] or [
            {"name": i.get("name"), "health": None} for i in (dep["instances"] or [])
        ]
        can_operate = principal is not None and principal.has_role("operator", project["id"], dep["environment_id"])
        base = {
            "deployment_id": str(dep["id"]),
            "service": f"{tpl['contract']['title']} {tpl['version']}" if tpl else dep["template_slug"],
            "environment": dep["env_slug"],
            "environment_name": dep["env_name"],
            "is_production": bool(dep["is_production"]),
            "busy": {"change_id": str(busy["id"]), "ref": f"CHG-{busy['seq']:04d}"} if busy else None,
            "can_operate": can_operate,
        }
        reading = server_reading(conn, scan)
        has_need = _host_need(conn, dep["id"]) is not None
        servers.append(
            {
                **base,
                "id": f"vm:{dep['id']}",
                "machines": machines,
                "service_status": dep["service_status"],
                "service_reason": dep["service_reason"],
                "drift": {
                    "status": reading["status"],
                    "status_label": reading["status_label"],
                    "at": scan["finished_at"] if scan else None,
                    "findings": [f for f in (scan or {}).get("findings", []) if f["kind"] == "drift"],
                    "reading": reading,
                },
                "reconcilable": reading["real_drift"] and has_need,
                "starting_point": _host_start(conn, dep["id"]),
            }
        )
        if is_app_host(conn, dep):
            subject = f"host:{dep['id']}"
            upgrade = upgrade_available(conn, dep)
            components = compare_infra(conn, dep)
            pending_obs = conn.execute(
                "SELECT 1 FROM jobs WHERE kind = 'infra_observe' AND state IN ('queued', 'leased', 'running') "
                "AND payload->>'deployment_id' = %s LIMIT 1",
                (str(dep["id"]),),
            ).fetchone()
            real_drift = any(c["reading"]["real_drift"] for c in components)
            infra.append(
                {
                    **base,
                    "id": subject,
                    "subject": subject,
                    "host": ", ".join(m["name"] or "" for m in machines),
                    "components": components,
                    "observing": pending_obs is not None,
                    "drift": real_drift,
                    "update": upgrade,
                    "policy": policy(conn, subject),
                    "reconcilable": real_drift and has_need,
                    "starting_point": _host_start(conn, dep["id"]),
                }
            )
    return {"servers": servers, "infra": infra, "apps": _app_items(conn, project)}


def summary(items: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    """Compteurs de l'écran d'état, repris tels quels par le tableau de bord et le rapport (T04).

    `drift` ne compte que des écarts réels et récents : un serveur, un hôte d'applications ou une application
    par écart ; une lecture simulée, périmée ou indisponible est comptée à part, jamais comme écart.
    """
    readings = [s["drift"]["reading"] for s in items["servers"]]
    readings += [c["reading"] for h in items["infra"] for c in h["components"]]
    readings += [a["observation"]["reading"] for a in items["apps"] if a["observation"].get("reading")]
    by = {k: sum(1 for r in readings if r["status"] == k) for k in observation.LABELS}
    return {
        "drift": sum(1 for s in items["servers"] if s["drift"]["reading"]["real_drift"])
        + sum(1 for h in items["infra"] if h["drift"])
        + sum(1 for a in items["apps"] if a["observation"]["status"] == "drift"),
        "simulated": by["simulated"],
        "stale_read": by["stale_read"],
        "unavailable": by["unavailable"],
        "not_observed": by["not_observed"],
        "updates": sum(1 for h in items["infra"] if h["update"]) + sum(1 for a in items["apps"]
                                                                       if a["update"]["available"]),
        "auto": sum(1 for x in [*items["infra"], *items["apps"]] if x["policy"]["mode"] == "auto"),
    }


def drift_count(conn: Conn, project: dict[str, Any]) -> int:
    """Nombre d'écarts réels du projet, calculé exactement comme sur l'écran « État et mises à jour »."""
    return summary(_items(conn, None, project))["drift"]


def status(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    require_project(principal, project["id"])
    items = _items(conn, principal, project)
    servers, infra = items["servers"], items["infra"]
    checks = check_settings(conn, project["id"])
    runs = conn.execute(
        "SELECT r.*, c.seq FROM update_runs r LEFT JOIN changes c ON c.id = r.change_id WHERE r.project_id = %s "
        "ORDER BY r.created_at DESC LIMIT 15",
        (project["id"],),
    ).fetchall()
    return {
        "project": {"slug": project["slug"], "name": project["name"]},
        "servers": servers,
        "infra": infra,
        "apps": items["apps"],
        "summary": summary(items),
        "fresh_hours": int(observation.FRESH_FOR.total_seconds() // 3600),
        "checks": checks,
        "auto_runs": [
            {
                "at": _iso(r["created_at"]),
                "subject_label": r["subject_label"],
                "outcome": r["outcome"],
                "outcome_label": {"submitted": "Demande déposée", "opened": "Demande ouverte",
                                  "skipped": "Ignorée"}[r["outcome"]],
                "reason": r["reason"],
                "change_id": str(r["change_id"]) if r["change_id"] else None,
                "change_ref": f"CHG-{r['seq']:04d}" if r["seq"] else None,
            }
            for r in runs
        ],
        "can_operate": any(principal.has_role("operator", project["id"], e["id"])
                           for e in projects.environments(conn, project["id"])),
        "note": (
            "Lecture seule : un écart ou une mise à jour se règle par une demande ordinaire, approuvée comme les "
            "autres. « Automatique » : Rackloom ouvre et dépose la demande ; l'approbation reste humaine. Seule "
            "une lecture réelle et récente vaut « Conforme » ou « Écart »."
        ),
    }


# --- Vérification continue -----------------------------------------------------------------------


def check_settings(conn: Conn, project_id: UUID) -> dict[str, Any]:
    row = conn.execute(
        "SELECT s.*, u.display_name FROM fleet_check_settings s JOIN users u ON u.id = s.set_by "
        "WHERE s.project_id = %s ORDER BY s.created_at DESC, s.id DESC LIMIT 1",
        (project_id,),
    ).fetchone()
    last = conn.execute(
        "SELECT * FROM fleet_check_runs WHERE project_id = %s ORDER BY created_at DESC LIMIT 1", (project_id,)
    ).fetchone()
    return {
        "interval_minutes": row["interval_minutes"] if row else 0,
        "set_by": row["display_name"] if row else None,
        "reason": row["reason"] if row else None,
        "last_run": _iso(last["created_at"]) if last else None,
        "last_summary": last["summary"] if last else None,
        "choices": list(CHECK_INTERVALS),
    }


def set_checks(conn: Conn, principal: Principal, project: dict[str, Any], body: Any,
               request_id: str | None = None) -> dict[str, Any]:
    from .. import audit

    if not isinstance(body, dict):
        raise ApiError(422, "field_not_allowed", "objet attendu", field="/")
    for key in body:
        if key not in ("interval_minutes", "reason"):
            raise ApiError(422, "field_not_allowed", f"champ « {key} » refusé", field=f"/{key}")
    require_role(principal, "operator", project["id"])
    minutes = body.get("interval_minutes")
    if not isinstance(minutes, int) or isinstance(minutes, bool) or minutes not in CHECK_INTERVALS:
        raise ApiError(422, "invalid_interval", "intervalle attendu : 0, 60, 360 ou 1440 minutes",
                       field="/interval_minutes")
    reason = _reason(body.get("reason"))
    conn.execute(
        "INSERT INTO fleet_check_settings (id, project_id, interval_minutes, reason, set_by) "
        "VALUES (%s, %s, %s, %s, %s)",
        (uuid7(), project["id"], minutes, reason, principal.user_id),
    )
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="fleet.checks", outcome="ok",
                 project_id=project["id"], targets={"project": project["slug"]},
                 policy_decision={"interval_minutes": minutes, "reason": reason}, request_id=request_id)
    return check_settings(conn, project["id"])


def run_checks(conn: Conn, project: dict[str, Any], *, actor_type: str, actor_id: str) -> dict[str, int]:
    """Lectures de tout le projet : dérive des machines (synchrone), observations des conteneurs (jobs)."""
    scans = observes = infra_obs = 0
    for dep in _deployments(conn, project["id"]):
        drift.scan_deployment(conn, deployment_id=dep["id"], workspaces_parent=get_settings().data_dir,
                              actor_type=actor_type, actor_id=actor_id)
        scans += 1
        if is_app_host(conn, dep) and request_infra_observe(conn, dep, source=actor_type):
            infra_obs += 1
    from .. import apps

    for app in apps.list_apps(conn, project["id"]):
        for env in projects.environments(conn, project["id"]):
            running = releases.deployed(conn, app["id"], env["id"])
            if running is None:
                continue
            pending = conn.execute(
                "SELECT 1 FROM jobs WHERE kind = 'app_observe' AND state IN ('queued', 'leased', 'running') "
                "AND payload->>'app_id' = %s AND payload->>'environment_id' = %s LIMIT 1",
                (str(app["id"]), str(env["id"])),
            ).fetchone()
            if pending:
                continue
            queue.enqueue(
                conn,
                kind="app_observe",
                idempotency_key=f"app_observe:{running['id']}:{uuid7()}",
                project_id=project["id"],
                payload={"app_id": str(app["id"]), "environment_id": str(env["id"]),
                         "release_id": str(running["id"])},
            )
            observes += 1
    summary = {"drift_scans": scans, "app_observations": observes, "infra_observations": infra_obs}
    conn.execute(
        "INSERT INTO fleet_check_runs (id, project_id, source, summary, created_at) VALUES (%s, %s, %s, %s, %s)",
        (uuid7(), project["id"], actor_type, Jsonb(summary), clock.now()),
    )
    return summary


def check_now(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    require_role(principal, "operator", project["id"])
    return run_checks(conn, project, actor_type="user", actor_id=str(principal.user_id))


def observe_host(conn: Conn, principal: Principal, project: dict[str, Any], deployment_id: UUID) -> dict[str, Any]:
    dep = conn.execute(
        "SELECT * FROM deployments WHERE id = %s AND project_id = %s", (deployment_id, project["id"])
    ).fetchone()
    if dep is None:
        raise not_found("déploiement")
    require_role(principal, "operator", project["id"], dep["environment_id"])
    if not is_app_host(conn, dep):
        raise ApiError(409, "not_app_host", "ce déploiement n'est pas un hôte d'applications")
    job = request_infra_observe(conn, dep)
    return {"queued": job is not None, "job_id": str(job["id"]) if job else None}


def due_projects(conn: Conn) -> list[dict[str, Any]]:
    now = clock.now()
    return conn.execute(
        """
        SELECT p.* FROM projects p
        JOIN LATERAL (SELECT interval_minutes FROM fleet_check_settings s WHERE s.project_id = p.id
                      ORDER BY s.created_at DESC, s.id DESC LIMIT 1) s ON s.interval_minutes > 0
        LEFT JOIN LATERAL (SELECT created_at FROM fleet_check_runs r WHERE r.project_id = p.id
                           ORDER BY r.created_at DESC LIMIT 1) r ON true
        WHERE r.created_at IS NULL OR r.created_at <= %s - make_interval(mins => s.interval_minutes)
        """,
        (now,),
    ).fetchall()
