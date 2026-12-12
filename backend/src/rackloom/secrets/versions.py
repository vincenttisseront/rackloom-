"""Versions des secrets de projet (ADR-0023, vague 6b, évolution 20).

La première valeur d'un secret d'application ou de compte de service vit à sa référence d'origine
(« initial ») ; chaque nouvelle valeur reçoit sa propre référence. La dernière version sert aux nouvelles
livraisons ; une livraison fige la version qu'elle emporte, si bien qu'un environnement en service garde
sa valeur jusqu'à ce qu'une demande approuvée la remplace. Aucune valeur n'est relue ici.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from ..db import Conn
from ..ids import uuid7
from . import exists, put

INITIAL = "initial"
RETIRED_KEY = "retired"


def latest(conn: Conn, project_id: UUID, kind: str, owner: str, name: str) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM project_secret_versions WHERE project_id = %s AND kind = %s AND owner = %s AND name = %s "
        "ORDER BY created_at DESC, id DESC LIMIT 1",
        (project_id, kind, owner, name),
    ).fetchone()


def history(conn: Conn, project_id: UUID, kind: str, owner: str, name: str) -> list[dict[str, Any]]:
    return list(
        conn.execute(
            "SELECT v.*, u.display_name AS by_name, r.retired_at FROM project_secret_versions v "
            "LEFT JOIN users u ON u.id = v.created_by LEFT JOIN secret_retirements r ON r.ref = v.ref "
            "WHERE v.project_id = %s AND v.kind = %s AND v.owner = %s AND v.name = %s "
            "ORDER BY v.created_at DESC, v.id DESC",
            (project_id, kind, owner, name),
        ).fetchall()
    )


def retired(conn: Conn, ref: str) -> bool:
    return conn.execute("SELECT 1 FROM secret_retirements WHERE ref = %s", (ref,)).fetchone() is not None


def current(conn: Conn, project_id: UUID, kind: str, owner: str, name: str, legacy_ref: str) -> tuple[str, str] | None:
    """(référence, version) servant aux nouvelles livraisons, ou None si aucune valeur n'est scellée."""
    row = latest(conn, project_id, kind, owner, name)
    if row is not None:
        return str(row["ref"]), str(row["id"])
    if exists(conn, legacy_ref) and not retired(conn, legacy_ref):
        return legacy_ref, INITIAL
    return None


def ref_of(conn: Conn, legacy_ref: str, version: str | None) -> str | None:
    if version in (None, ""):
        return None
    if version == INITIAL:
        return legacy_ref
    row = conn.execute("SELECT ref FROM project_secret_versions WHERE id = %s", (UUID(str(version)),)).fetchone()
    return str(row["ref"]) if row else None


def sealed_at(conn: Conn, ref: str) -> Any:
    row = conn.execute("SELECT created_at FROM secrets WHERE ref = %s", (ref,)).fetchone()
    return row["created_at"] if row else None


def add(
    conn: Conn,
    *,
    project_id: UUID,
    kind: str,
    owner: str,
    name: str,
    legacy_ref: str,
    value: str,
    reason: str,
    created_by: UUID,
) -> dict[str, Any]:
    """Scelle une nouvelle valeur à sa propre référence ; rien de ce qui est en service ne change."""
    vid = uuid7()
    ref = f"{legacy_ref}/v/{vid}"
    put(conn, ref, value.encode("utf-8"), created_by)
    row = conn.execute(
        "INSERT INTO project_secret_versions (id, project_id, kind, owner, name, ref, reason, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (vid, project_id, kind, owner, name, ref, reason, created_by),
    ).fetchone()
    assert row is not None
    return dict(row)


def erase(conn: Conn, ref: str, *, project_id: UUID | None, by: UUID) -> None:
    """Retire une ancienne valeur : le chiffré est écrasé (l'API ne peut pas supprimer), la trace reste."""
    conn.execute("UPDATE secrets SET ciphertext = %s, key_id = %s WHERE ref = %s", (b"", RETIRED_KEY, ref))
    conn.execute(
        "INSERT INTO secret_retirements (id, ref, project_id, retired_by) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT (ref) DO NOTHING",
        (uuid7(), ref, project_id, by),
    )
