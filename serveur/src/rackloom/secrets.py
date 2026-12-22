"""Hachage des secrets. Un secret n'est jamais relu, ni journalisé."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_HACHEUR = PasswordHasher()
LONGUEUR_MINIMALE = 12
_VALEURS_SECRETES: set[str] = set()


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


def enregistrer_valeur_secrete(valeur: str | None) -> None:
    """Retient une valeur secrète déjà vue, pour refuser son entrée au journal."""
    if valeur:
        _VALEURS_SECRETES.add(valeur)


def _secrets_demonstration() -> set[str]:
    chemins: list[Path] = []
    explicite = os.environ.get("RACKLOOM_FICHIER_SECRETS_DEMONSTRATION")
    if explicite:
        chemins.append(Path(explicite).expanduser())
    donnees = os.environ.get("RACKLOOM_DONNEES")
    if donnees:
        chemins.append(Path(donnees).expanduser() / "secrets-demonstration.json")
    valeurs: set[str] = set()
    for chemin in chemins:
        if not chemin.is_file():
            continue
        try:
            contenu = json.loads(chemin.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(contenu, dict):
            for valeur in contenu.values():
                if isinstance(valeur, str) and valeur:
                    valeurs.add(valeur)
        elif isinstance(contenu, list):
            for valeur in contenu:
                if isinstance(valeur, str) and valeur:
                    valeurs.add(valeur)
    return valeurs


def valeurs_secretes_connues() -> set[str]:
    return set(_VALEURS_SECRETES) | _secrets_demonstration()


def texte_porte_secret(texte: str | None) -> bool:
    if not texte:
        return False
    for secret in valeurs_secretes_connues():
        if secret and secret in texte:
            return True
    return False
