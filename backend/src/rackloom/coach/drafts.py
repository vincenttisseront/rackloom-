"""Brouillons d'assistant repris sur n'importe quel appareil (évolution n° 1).

Un brouillon appartient à une seule personne : il garde l'étape atteinte et la saisie en cours d'un
assistant, pour un projet (ou pour l'administration). Il n'a aucune valeur : il ne passe par aucune
validation de domaine, n'est vu par personne d'autre et ne crée rien. Publier l'assistant le supprime.

Un brouillon ne contient jamais de secret : une clé qui en a le nom (mot de passe, jeton, clé privée,
valeur de secret) ou un contenu qui en a la forme (clé PEM, chiffré Vault) est refusé (422
`secret_in_draft`). Les contenus de fichiers collés ne sont pas conservés par la WebUI.
Durée de vie : 30 jours sans modification.
"""

from __future__ import annotations

import json
import re
from typing import Any

from ..db import Conn, Jsonb
from ..errors import ApiError
from ..identity.authz import Principal
from ..ids import uuid7
from . import _require

MAX_BYTES = 64 * 1024
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9:_.-]{0,79}$")
SECRET_KEY_RE = re.compile(r"(passw|secret_value|secret_values|private_key|token|credential_value|sealed_value)", re.I)
SECRET_TEXT_RE = re.compile(r"(-----BEGIN [A-Z ]*PRIVATE KEY-----|\$ANSIBLE_VAULT|\bgh[pousr]_[A-Za-z0-9]{20,})")
TTL_DAYS = 30


def _scan(value: Any, path: str = "") -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            if SECRET_KEY_RE.search(str(k)):
                raise ApiError(422, "secret_in_draft", "un brouillon ne garde jamais de secret", field=f"{path}/{k}")
            _scan(v, f"{path}/{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _scan(v, f"{path}/{i}")
    elif isinstance(value, str) and SECRET_TEXT_RE.search(value):
        raise ApiError(422, "secret_in_draft", "un brouillon ne garde jamais de secret", field=path or "/")


def _key(key: Any) -> str:
    k = "main" if key in (None, "") else str(key)
    if not KEY_RE.match(k):
        raise ApiError(422, "invalid_key", "clé de brouillon : minuscules, chiffres, : _ . -", field="/key")
    return k


def _view(row: dict[str, Any] | None, project_slug: str | None = None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "wizard": row["wizard"],
        "key": row["key"],
        "project": project_slug,
        "step": row["step"],
        "title": row["title"],
        "data": row["data"],
        "revision": row["revision"],
        "updated_at": row["updated_at"].isoformat(timespec="seconds"),
        "device": row["device"],
    }


def _purge(conn: Conn, principal: Principal) -> None:
    conn.execute(
        "DELETE FROM wizard_drafts WHERE user_id = %s AND updated_at < now() - make_interval(days => %s)",
        (principal.user_id, TTL_DAYS),
    )


def get(conn: Conn, principal: Principal, wizard: str, project_ref: str | None, key: Any) -> dict[str, Any]:
    project = _require(conn, principal, wizard, project_ref)
    _purge(conn, principal)
    row = conn.execute(
        "SELECT * FROM wizard_drafts WHERE user_id = %s AND wizard = %s AND project_id IS NOT DISTINCT FROM %s "
        "AND key = %s",
        (principal.user_id, wizard, project["id"] if project else None, _key(key)),
    ).fetchone()
    return {"draft": _view(row, project["slug"] if project else None)}


def put(conn: Conn, principal: Principal, wizard: str, project_ref: str | None, key: Any, body: Any) -> dict[str, Any]:
    project = _require(conn, principal, wizard, project_ref)
    if not isinstance(body, dict) or set(body) - {"step", "data", "title", "device", "revision"}:
        raise ApiError(422, "unknown_field", "champs attendus : step, data, title, device, revision", field="/")
    step, data = body.get("step", 0), body.get("data")
    if not isinstance(step, int) or isinstance(step, bool) or not 0 <= step <= 20:
        raise ApiError(422, "invalid_step", "numéro d'étape attendu", field="/step")
    if not isinstance(data, dict):
        raise ApiError(422, "invalid_data", "objet attendu", field="/data")
    if len(json.dumps(data, ensure_ascii=False).encode()) > MAX_BYTES:
        raise ApiError(413, "draft_too_large", "brouillon trop volumineux (64 Kio au plus)", field="/data")
    _scan(data, "/data")
    title = body.get("title")
    if title is not None and (not isinstance(title, str) or len(title) > 120):
        raise ApiError(422, "invalid_title", "titre de 120 caractères au plus", field="/title")
    device = body.get("device")
    if device is not None and (not isinstance(device, str) or len(device) > 60):
        raise ApiError(422, "invalid_device", "appareil : 60 caractères au plus", field="/device")
    k = _key(key)
    pid = project["id"] if project else None
    current = conn.execute(
        "SELECT revision FROM wizard_drafts WHERE user_id = %s AND wizard = %s AND project_id IS NOT DISTINCT FROM %s "
        "AND key = %s",
        (principal.user_id, wizard, pid, k),
    ).fetchone()
    expected = body.get("revision")
    if current is not None and expected is not None and expected != current["revision"]:
        raise ApiError(
            409,
            "draft_conflict",
            "ce brouillon a été modifié sur un autre appareil : rechargez-le avant de continuer",
            details={"revision": current["revision"]},
        )
    if current is None:
        row = conn.execute(
            "INSERT INTO wizard_drafts (id, user_id, wizard, project_id, key, step, title, data, device) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
            (uuid7(), principal.user_id, wizard, pid, k, step, title, Jsonb(data), device),
        ).fetchone()
    else:
        row = conn.execute(
            "UPDATE wizard_drafts SET step = %s, title = %s, data = %s, device = %s, revision = revision + 1, "
            "updated_at = now() WHERE user_id = %s AND wizard = %s AND project_id IS NOT DISTINCT FROM %s AND key = %s "
            "RETURNING *",
            (step, title, Jsonb(data), device, principal.user_id, wizard, pid, k),
        ).fetchone()
    return {"draft": _view(row, project["slug"] if project else None)}


def delete(conn: Conn, principal: Principal, wizard: str, project_ref: str | None, key: Any) -> None:
    project = _require(conn, principal, wizard, project_ref)
    conn.execute(
        "DELETE FROM wizard_drafts WHERE user_id = %s AND wizard = %s AND project_id IS NOT DISTINCT FROM %s AND key "
        "= %s",
        (principal.user_id, wizard, project["id"] if project else None, _key(key)),
    )


def mine(conn: Conn, principal: Principal) -> list[dict[str, Any]]:
    """Brouillons de la personne, pour la carte « Reprendre » de l'accueil (projets encore visibles seulement)."""
    from .registry import WIZARDS

    _purge(conn, principal)
    rows = conn.execute(
        "SELECT d.*, p.slug AS project_slug, p.name AS project_name FROM wizard_drafts d "
        "LEFT JOIN projects p ON p.id = d.project_id WHERE d.user_id = %s ORDER BY d.updated_at DESC LIMIT 20",
        (principal.user_id,),
    ).fetchall()
    out = []
    for r in rows:
        if r["project_id"] is not None and not principal.can_see_project(r["project_id"]):
            continue
        view = _view(r, r["project_slug"])
        assert view is not None
        view.pop("data")
        view["wizard_label"] = WIZARDS.get(r["wizard"], {}).get("label", r["wizard"])
        view["project_name"] = r["project_name"]
        out.append(view)
    return out
