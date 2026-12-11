"""Observation des conteneurs en lecture seule (ADR-0022, DP10).

Une observation lit l'état d'une application livrée sur son hôte (conteneur en marche, image
qui tourne, redémarrages, santé) et le compare à ce que la livraison en service attend. Elle ne
corrige rien : un écart se règle par une nouvelle livraison approuvée. Tant qu'aucun hôte Docker
de laboratoire n'est validé, la lecture est simulée (badge « Simulé »).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from ..db import Conn, Jsonb
from ..errors import ApiError
from ..executions import queue
from ..identity.authz import Principal, require_role
from ..ids import uuid7
from . import get_version, releases, require_app, short_image

STATUS_LABELS = {
    "conform": "Conforme",
    "drift": "Écart",
    "stale": "Observation antérieure à la livraison en service",
    "never": "Jamais observé",
    "not_deployed": "Rien de livré",
}


def request(conn: Conn, principal: Principal, project: dict[str, Any], slug: str, environment: Any) -> dict[str, Any]:
    """Met en file une lecture de l'état (job `app_observe`, classe lecture). Rien n'est modifié."""
    app = require_app(conn, project["id"], slug)
    env = releases._env(conn, project, environment)
    require_role(principal, "operator", project["id"], env["id"])
    running = releases.deployed(conn, app["id"], env["id"])
    if running is None:
        raise ApiError(409, "not_deployed", "aucune livraison en service dans cet environnement : rien à observer")
    job = queue.enqueue(
        conn,
        kind="app_observe",
        idempotency_key=f"app_observe:{running['id']}:{uuid7()}",
        project_id=project["id"],
        payload={"app_id": str(app["id"]), "environment_id": str(env["id"]), "release_id": str(running["id"])},
    )
    return {"job_id": str(job["id"]), "state": job["state"], "release_id": str(running["id"])}


def expected(conn: Conn, release: dict[str, Any]) -> dict[str, Any]:
    """Ce que la livraison en service attend : conteneur, image épinglée, nom d'hôte."""
    rendered = release["rendered"]
    version = get_version(conn, release["app_id"], release["app_version"])
    values = {v["key"]: v["value"] for v in rendered.get("values") or []}
    return {
        "container": values.get("container_name"),
        "state": "running",
        "image": (version["definition"] if version else {}).get("image"),
        "hostname": rendered.get("hostname"),
    }


def simulate(conn: Conn, release: dict[str, Any]) -> dict[str, Any]:
    """Lecture simulée : ce qu'un hôte conforme renverrait. Aucune connexion."""
    exp = expected(conn, release)
    return {
        "container": exp["container"],
        "state": "running",
        "image": exp["image"],
        "restarts": 0,
        "health": "non vérifiée (lecture simulée)",
        "hostname": exp["hostname"],
    }


def record(
    conn: Conn,
    *,
    release: dict[str, Any],
    observed: dict[str, Any],
    simulated: bool,
    source: str,
    job_id: UUID | None = None,
) -> dict[str, Any]:
    row = conn.execute(
        "INSERT INTO app_observations (id, app_id, environment_id, release_id, host_deployment_id, observed, "
        "simulated, source, job_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            release["app_id"],
            release["environment_id"],
            release["id"],
            release["host_deployment_id"],
            Jsonb(observed),
            simulated,
            source,
            job_id,
        ),
    ).fetchone()
    assert row is not None
    return row


def latest(conn: Conn, app_id: UUID, environment_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM app_observations WHERE app_id = %s AND environment_id = %s ORDER BY observed_at DESC, id DESC "
        "LIMIT 1",
        (app_id, environment_id),
    ).fetchone()


def compare(conn: Conn, running: dict[str, Any] | None, obs: dict[str, Any] | None) -> dict[str, Any]:
    """Attendu (livraison en service) contre observé ; les écarts sont nommés, jamais corrigés ici."""
    if running is None:
        return {"status": "not_deployed", "status_label": STATUS_LABELS["not_deployed"], "rows": [], "drifts": []}
    exp = expected(conn, running)
    if obs is None:
        return {
            "status": "never",
            "status_label": STATUS_LABELS["never"],
            "expected": exp,
            "rows": [],
            "drifts": [],
        }
    observed = obs["observed"]
    rows = [
        {"label": "État du conteneur", "expected": "En marche", "observed": _state(observed.get("state"))},
        {
            "label": "Image (empreinte)",
            "expected": short_image(exp["image"]),
            "observed": short_image(observed["image"]) if observed.get("image") else "—",
        },
        {"label": "Nom d'hôte", "expected": exp["hostname"] or "—", "observed": observed.get("hostname") or "—"},
        {"label": "Redémarrages", "expected": "—", "observed": str(observed.get("restarts", "—"))},
        {"label": "Santé", "expected": "réussie", "observed": observed.get("health") or "—"},
    ]
    drifts = []
    if observed.get("state") != "running":
        drifts.append("le conteneur n'est pas en marche")
    if observed.get("image") != exp["image"]:
        drifts.append("l'image qui tourne n'est pas celle de la livraison en service")
    if (observed.get("hostname") or None) != (exp["hostname"] or None):
        drifts.append("le nom d'hôte observé diffère")
    for r in rows:
        r["drift"] = (r["label"] == "État du conteneur" and observed.get("state") != "running") or (
            r["label"] == "Image (empreinte)" and observed.get("image") != exp["image"]
        )
    if obs["release_id"] != running["id"]:
        status = "stale"
    else:
        status = "drift" if drifts else "conform"
    return {
        "status": status,
        "status_label": STATUS_LABELS[status],
        "expected": exp,
        "rows": rows,
        "drifts": drifts,
        "observed_at": obs["observed_at"].isoformat(timespec="seconds"),
        "simulated": obs["simulated"],
        "source": obs["source"],
    }


def _state(value: Any) -> str:
    return {"running": "En marche", "exited": "Arrêté", "restarting": "Redémarre en boucle"}.get(
        str(value), str(value or "—")
    )


def for_app(conn: Conn, project: dict[str, Any], app: dict[str, Any]) -> list[dict[str, Any]]:
    from .. import projects

    out = []
    for env in projects.environments(conn, project["id"]):
        running = releases.deployed(conn, app["id"], env["id"])
        result = compare(conn, running, latest(conn, app["id"], env["id"]))
        pending = conn.execute(
            "SELECT id, state FROM jobs WHERE kind = 'app_observe' AND project_id = %s AND state IN ('queued', "
            "'running') AND payload->>'app_id' = %s AND payload->>'environment_id' = %s LIMIT 1",
            (project["id"], str(app["id"]), str(env["id"])),
        ).fetchone()
        out.append(
            {
                "environment": env["slug"],
                "environment_name": env["name"],
                "deployed_version": running["app_version"] if running else None,
                "observing": pending is not None,
                **result,
            }
        )
    return out
