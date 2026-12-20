"""Observation des conteneurs en lecture seule (ADR-0022, DP10).

Une observation lit l'état d'une application livrée sur son hôte (conteneur en marche, image
qui tourne, redémarrages, santé) et le compare à ce que la livraison en service attend. Elle ne
corrige rien : un écart se règle par une nouvelle livraison approuvée. Une machine déclarée à la
découverte SSH est lue par elle ; sinon la lecture est simulée et reste « Simulé », jamais « Conforme »
ni « Écart » (T04, `rackloom.observation`).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from .. import observation
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..executions import queue
from ..identity.authz import Principal, require_role
from ..ids import uuid7
from . import get_version, releases, require_app, short_image

STATUS_LABELS = {**observation.LABELS, "not_deployed": "Rien de livré"}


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
    """Attendu (livraison en service) contre observé ; les écarts sont nommés, jamais corrigés ici.

    `differences` liste ce que la lecture montre de différent ; `drifts` ne le reprend que si la lecture est réelle
    et récente (verdict « Écart »).
    """
    if running is None:
        return {"status": "not_deployed", "status_label": STATUS_LABELS["not_deployed"], "rows": [], "drifts": [],
                "differences": [], "reading": None}
    exp = expected(conn, running)
    if obs is None:
        reading = observation.verdict(None, read_at=None, simulated=False, source="none")
        return {
            "status": reading["status"],
            "status_label": reading["status_label"],
            "expected": exp,
            "rows": [],
            "drifts": [],
            "differences": [],
            "reading": reading,
        }
    observed = obs["observed"]
    unavailable = observed.get("unavailable")
    differences = []
    if not unavailable:
        if observed.get("state") != "running":
            differences.append("le conteneur n'est pas en marche")
        if observed.get("image") != exp["image"]:
            differences.append("l'image qui tourne n'est pas celle de la livraison en service")
        if (observed.get("hostname") or None) != (exp["hostname"] or None):
            differences.append("le nom d'hôte observé diffère")
    read_at = (None if unavailable else observation.parse_time(observed.get("read_at"))) or (
        None if unavailable else obs["observed_at"])
    reading = observation.verdict(
        "drift" if differences else "conform",
        read_at=read_at,
        simulated=bool(obs["simulated"]),
        source=obs["source"],
        unavailable=unavailable,
        not_observed="la dernière lecture précède la livraison en service" if obs["release_id"] != running["id"]
        else None,
    )
    real = reading["real_drift"]
    rows = [] if unavailable else [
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
    for r in rows:
        differs = (r["label"] == "État du conteneur" and observed.get("state") != "running") or (
            r["label"] == "Image (empreinte)" and observed.get("image") != exp["image"]
        )
        r["differs"] = differs
        r["drift"] = differs and real
    return {
        "status": reading["status"],
        "status_label": reading["status_label"],
        "expected": exp,
        "rows": rows,
        "drifts": differences if real else [],
        "differences": differences,
        "observed_at": obs["observed_at"].isoformat(timespec="seconds"),
        "simulated": obs["simulated"],
        "source": obs["source"],
        "reading": reading,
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
