"""Mise à jour de l'appliance, côté API (ADR-0012).

L'API ne parle ni au moteur de conteneurs ni à l'hôte : elle dépose une demande
JSON à schéma fermé dans `requests/` et lit l'état que `rackloom-update` publie
dans `status/state.json`. C'est l'hôte qui vérifie la signature de l'éditeur,
télécharge, applique et revient en arrière. Aucun job n'est créé.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Literal

from .. import audit
from ..config import get_settings
from ..db import Conn
from ..errors import ApiError, forbidden
from ..identity.authz import Principal, require_admin
from ..ids import uuid7

Action = Literal["check", "download", "apply", "rollback"]
ACTIONS: tuple[str, ...] = ("check", "download", "apply", "rollback")
VERSION_RE = re.compile(r"^(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,5})$")
UPLOAD_NAME = "upload.tar"
UPLOAD_MAX_BYTES = 16 * 1024**3
STATUS_MAX_BYTES = 1024 * 1024
OP_STATES = ("running", "succeeded", "failed", "rolled_back", "refused")


def _base() -> Path | None:
    return get_settings().update_dir


def _unavailable() -> ApiError:
    return ApiError(409, "update_unavailable", "mise à jour de l'appliance non disponible sur cette installation")


def _require_operator(principal: Principal) -> None:
    require_admin(principal)
    if principal.is_service:
        raise forbidden("une mise à jour de l'appliance exige une session d'administrateur")


def _str(value: Any, limit: int = 500) -> str | None:
    return value[:limit] if isinstance(value, str) else None


def _version(value: Any) -> str | None:
    return value if isinstance(value, str) and VERSION_RE.match(value) else None


def _read_state(base: Path) -> dict[str, Any]:
    path = base / "status" / "state.json"
    try:
        with path.open("rb") as fh:
            raw = fh.read(STATUS_MAX_BYTES + 1)
    except OSError:
        return {}
    if len(raw) > STATUS_MAX_BYTES:
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _operation(op: Any) -> dict[str, Any] | None:
    if not isinstance(op, dict):
        return None
    state = op.get("state")
    return {
        "request_id": _str(op.get("request_id"), 64),
        "action": _str(op.get("action"), 20),
        "version": _version(op.get("version")),
        "state": state if state in OP_STATES else "failed",
        "step": _str(op.get("step")),
        "message": _str(op.get("message"), 1000),
        "started_at": _str(op.get("started_at"), 40),
        "finished_at": _str(op.get("finished_at"), 40),
        "log": [line[:500] for line in op.get("log", []) if isinstance(line, str)][-200:]
        if isinstance(op.get("log"), list)
        else [],
    }


def _available(av: Any) -> dict[str, Any] | None:
    if not isinstance(av, dict) or not _version(av.get("version")):
        return None
    url = av.get("url")
    return {
        "version": av["version"],
        "min_from_version": _version(av.get("min_from_version")),
        "newer": bool(av.get("newer")),
        "compatible": bool(av.get("compatible")),
        "size_bytes": av.get("size_bytes") if isinstance(av.get("size_bytes"), int) else None,
        "notes": _str(av.get("notes"), 20000) or "",
        "published_at": _str(av.get("published_at"), 40),
        "url": url if isinstance(url, str) and url.startswith("https://github.com/") else None,
    }


def status(principal: Principal) -> dict[str, Any]:
    """Vue de l'état publié par l'hôte. Données non fiables : bornées, typées, jamais interprétées."""
    require_admin(principal)
    base = _base()
    if base is None or not (base / "requests").is_dir():
        return {"available_feature": False, "reason": "service de mise à jour absent (installation hors ISO)"}
    state = _read_state(base)
    raw_downloaded = state.get("downloaded")
    downloaded = [v for v in raw_downloaded if _version(v)] if isinstance(raw_downloaded, list) else []
    raw_check = state.get("last_check")
    last_check: dict[str, Any] = raw_check if isinstance(raw_check, dict) else {}
    raw_broken = state.get("broken")
    broken: dict[str, Any] | None = raw_broken if isinstance(raw_broken, dict) else None
    raw_history = state.get("history")
    history: list[Any] = raw_history if isinstance(raw_history, list) else []
    pending = sorted(p.name for p in (base / "requests").glob("*.json"))
    operation = _operation(state.get("operation"))
    return {
        "available_feature": True,
        "reason": None,
        "current_version": _version(state.get("current_version")),
        "available": _available(state.get("available")),
        "downloaded": downloaded,
        "rollback_version": _version(state.get("rollback_version")),
        "last_check_at": _str(last_check.get("at"), 40),
        "last_check_result": _str(last_check.get("result")),
        "operation": operation,
        "pending_requests": len(pending),
        "busy": bool(pending) or (operation is not None and operation["state"] == "running"),
        "broken": {"version": _version(broken.get("version")), "message": _str(broken.get("message"))}
        if broken
        else None,
        "history": [h for h in (_operation(x) for x in history[-20:]) if h is not None],
        "updated_at": _str(state.get("updated_at"), 40),
    }


def _active_jobs(conn: Conn) -> int:
    row = conn.execute("SELECT count(*) AS n FROM jobs WHERE state IN ('leased', 'running')").fetchone()
    return int(row["n"]) if row else 0


def submit(
    conn: Conn, principal: Principal, action: str, version: str | None, request_id: str | None = None
) -> dict[str, Any]:
    """Dépose une demande pour l'hôte. Revérifications côté hôte : celles-ci servent l'UI et l'audit."""
    _require_operator(principal)
    base = _base()
    if base is None or not (base / "requests").is_dir():
        raise _unavailable()
    if action not in ACTIONS:
        raise ApiError(422, "invalid_action", "action inconnue", field="/action")
    if action in ("download", "apply"):
        if not _version(version):
            raise ApiError(422, "invalid_version", "version X.Y.Z attendue", field="/version")
    elif version is not None:
        raise ApiError(422, "unexpected_version", "pas de version pour cette action", field="/version")
    current = status(principal)
    if current["busy"]:
        raise ApiError(409, "update_busy", "une opération de mise à jour est déjà en cours")
    if action == "apply" and version not in current["downloaded"]:
        raise ApiError(409, "update_not_downloaded", f"télécharger et vérifier {version} avant de l'appliquer")
    if action == "rollback" and not current["rollback_version"]:
        raise ApiError(409, "rollback_unavailable", "aucune version précédente conservée")
    if action in ("apply", "rollback"):
        active = _active_jobs(conn)
        if active:
            raise ApiError(
                409,
                "jobs_running",
                f"{active} job(s) en cours d'exécution : attendre leur fin avant de redémarrer l'appliance",
            )
    rid = str(uuid7())
    audit_id = audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action=f"appliance.update.{action}",
        outcome="requested",
        targets={"appliance": "self"},
        versions={"from": current["current_version"], "to": version or current.get("rollback_version")},
        request_id=request_id,
    )
    body = {"request_id": rid, "action": action, "requested_by": str(principal.user_id), "audit_id": audit_id}
    if version is not None:
        body["version"] = version
    _write_request(base, rid, body)
    return {"request_id": rid, "action": action, "version": version}


def _write_request(base: Path, rid: str, body: dict[str, Any]) -> None:
    directory = base / "requests"
    tmp = directory / f".{rid}.tmp"
    data = json.dumps(body).encode()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    os.replace(tmp, directory / f"{rid}.json")


def check_upload_allowed(principal: Principal) -> None:
    _require_operator(principal)
    base = _base()
    if base is None or not (base / "incoming").is_dir():
        raise _unavailable()
    if status(principal)["busy"]:
        raise ApiError(409, "update_busy", "une opération de mise à jour est déjà en cours")


async def receive_upload(chunks: AsyncIterator[bytes]) -> int:
    """Écrit l'archive hors ligne sans l'ouvrir (aucune connexion base pendant le transfert)."""
    base = _base()
    if base is None:
        raise _unavailable()
    incoming = base / "incoming"
    tmp = incoming / f".{uuid7()}.part"
    size = 0
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
        with os.fdopen(fd, "wb") as fh:
            async for chunk in chunks:
                size += len(chunk)
                if size > UPLOAD_MAX_BYTES:
                    raise ApiError(413, "upload_too_large", "archive trop volumineuse")
                fh.write(chunk)
        if size == 0:
            raise ApiError(422, "empty_upload", "archive vide")
        os.replace(tmp, incoming / UPLOAD_NAME)
    finally:
        tmp.unlink(missing_ok=True)
    return size


def request_import(conn: Conn, principal: Principal, size: int, request_id: str | None = None) -> dict[str, Any]:
    """Demande à l'hôte de vérifier et d'importer l'archive déposée."""
    _require_operator(principal)
    base = _base()
    if base is None:
        raise _unavailable()
    rid = str(uuid7())
    audit_id = audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="appliance.update.import",
        outcome="requested",
        targets={"appliance": "self"},
        versions={"size_bytes": size},
        request_id=request_id,
    )
    _write_request(
        base, rid, {"request_id": rid, "action": "import", "requested_by": str(principal.user_id), "audit_id": audit_id}
    )
    return {"request_id": rid, "action": "import", "version": None}
