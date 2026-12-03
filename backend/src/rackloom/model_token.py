"""Jeton d'accès de l'Ollama externe placé derrière un proxy (ADR-0015).

Exception assumée à la boîte scellée de l'ADR-0007 : c'est l'API qui appelle le modèle (chat, test, liste
des modèles), elle doit donc pouvoir relire ce jeton-là, et lui seul. Il est chiffré en AES-256-GCM avec la
clé `model-token`, détenue par l'API et le worker, hors base. Il n'est jamais renvoyé, journalisé ni audité
en clair, et ne voyage que dans l'en-tête `Authorization` vers l'endpoint approuvé, en https.
"""

from __future__ import annotations

import os
from typing import Any
from uuid import UUID

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import get_settings
from .db import Conn
from .errors import ApiError
from .security import load_key

MAGIC = b"RLM1"
MAX_LENGTH = 4096


def _aad(connector_id: UUID) -> bytes:
    # Lié au connecteur : un chiffré recopié sur une autre ligne ne se déchiffre pas.
    return b"rackloom-model-token-v1:" + str(connector_id).encode()


def _key() -> bytes:
    try:
        return load_key(get_settings().keys_dir, "model-token")
    except FileNotFoundError:
        raise ApiError(
            503, "key_missing", "clé « model-token » absente : relancez l'initialisation des clés (rackloom keys init)"
        ) from None


def encrypt(connector_id: UUID, token: str) -> bytes:
    nonce = os.urandom(12)
    return MAGIC + nonce + AESGCM(_key()).encrypt(nonce, token.encode(), _aad(connector_id))


def decrypt(connector_id: UUID, blob: bytes) -> str:
    if not blob.startswith(MAGIC):
        raise ValueError("jeton du modèle non reconnu")
    nonce, ct = blob[4:16], blob[16:]
    return AESGCM(_key()).decrypt(nonce, ct, _aad(connector_id)).decode()


def configured(conn: Conn, connector_id: UUID) -> dict[str, Any] | None:
    """Métadonnées seulement (date, auteur) : jamais le chiffré."""
    row = conn.execute("SELECT set_at, set_by FROM model_tokens WHERE connector_id = %s", (connector_id,)).fetchone()
    return dict(row) if row else None


def store(conn: Conn, connector_id: UUID, token: str, user_id: UUID | None) -> None:
    conn.execute(
        "INSERT INTO model_tokens (connector_id, token_enc, set_by) VALUES (%s, %s, %s) "
        "ON CONFLICT (connector_id) DO UPDATE SET token_enc = EXCLUDED.token_enc, set_by = EXCLUDED.set_by, "
        "set_at = now()",
        (connector_id, encrypt(connector_id, token), user_id),
    )


def clear(conn: Conn, connector_id: UUID) -> bool:
    return conn.execute("DELETE FROM model_tokens WHERE connector_id = %s", (connector_id,)).rowcount > 0


def reveal(conn: Conn, connector_id: UUID) -> str | None:
    row = conn.execute("SELECT token_enc FROM model_tokens WHERE connector_id = %s", (connector_id,)).fetchone()
    if row is None:
        return None
    return decrypt(connector_id, bytes(row["token_enc"]))


def auth_headers(token: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"} if token else {}
