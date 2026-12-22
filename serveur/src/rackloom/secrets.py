"""Hachage des secrets. Un secret n'est jamais relu, ni journalisé."""

from __future__ import annotations

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_HACHEUR = PasswordHasher()
LONGUEUR_MINIMALE = 12


def hasher_secret(secret: str) -> str:
    return _HACHEUR.hash(secret)


def secret_correspond(secret_hash: str, secret: str) -> bool:
    try:
        return _HACHEUR.verify(secret_hash, secret)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def secret_acceptable(secret: str) -> bool:
    return len(secret) >= LONGUEUR_MINIMALE


def nouveau_jeton() -> str:
    return secrets.token_urlsafe(32)


def hasher_jeton(jeton: str) -> str:
    return hashlib.sha256(jeton.encode("utf-8")).hexdigest()


def jetons_egaux(attendu_hash: str, jeton: str) -> bool:
    return hmac.compare_digest(attendu_hash, hasher_jeton(jeton))
