"""Configuration serveur. Aucun secret n'est journalisé."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


INTERDIT_SQLITE = "sqlite"


@dataclass(frozen=True)
class Configuration:
    hote: str
    port: int
    origine_interface: str
    base: str
    session_inactivite_minutes: int
    csrf_anonyme_minutes: int
    racine: Path
    fichier_secrets_demonstration: Path | None


def racine_worktree() -> Path:
    explicite = os.environ.get("RACKLOOM_WORKTREE")
    if explicite:
        return Path(explicite).expanduser().resolve()
    ici = Path(__file__).resolve()
    candidat = ici.parents[3]
    if (candidat / "AGENTS.md").is_file() or (candidat / ".git").exists():
        return candidat
    return Path.cwd().resolve()


def charger() -> Configuration:
    base = os.environ.get(
        "RACKLOOM_BASE",
        "postgresql+psycopg://rackloom@127.0.0.1:5432/rackloom_i01",
    )
    if INTERDIT_SQLITE in base.lower():
        raise RuntimeError(libelle_base_sqlite())
    secrets = os.environ.get("RACKLOOM_FICHIER_SECRETS_DEMONSTRATION") or None
    return Configuration(
        hote=os.environ.get("RACKLOOM_HOTE", "127.0.0.1"),
        port=int(os.environ.get("RACKLOOM_PORT", "8000")),
        origine_interface=os.environ.get(
            "RACKLOOM_ORIGINE_INTERFACE", "http://127.0.0.1:5173"
        ),
        base=base,
        session_inactivite_minutes=int(
            os.environ.get("RACKLOOM_SESSION_INACTIVITE_MINUTES", "30")
        ),
        csrf_anonyme_minutes=int(os.environ.get("RACKLOOM_CSRF_ANONYME_MINUTES", "15")),
        racine=racine_worktree(),
        fichier_secrets_demonstration=Path(secrets).expanduser() if secrets else None,
    )


def libelle_base_sqlite() -> str:
    return "PostgreSQL locale est la seule base autorisée."
