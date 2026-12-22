"""Chemins isolés du worktree. Aucun secret n'est lu ici."""

from __future__ import annotations

import os
from pathlib import Path


def racine_worktree() -> Path:
    explicite = os.environ.get("RACKLOOM_WORKTREE")
    if explicite:
        return Path(explicite).expanduser().resolve()
    ici = Path(__file__).resolve()
    candidat = ici.parents[3]
    if (candidat / "AGENTS.md").is_file() or (candidat / ".git").exists():
        return candidat
    return Path.cwd().resolve()


def repertoire_donnees() -> Path:
    explicite = os.environ.get("RACKLOOM_DONNEES")
    if explicite:
        return Path(explicite).expanduser().resolve()
    return (racine_worktree() / "integrations" / ".donnees").resolve()


def chemin_coffre() -> Path:
    explicite = os.environ.get("RACKLOOM_COFFRE")
    if explicite:
        return Path(explicite).expanduser().resolve()
    return (repertoire_donnees() / "coffre").resolve()


def chemin_cles() -> Path:
    explicite = os.environ.get("RACKLOOM_CLES")
    if explicite:
        return Path(explicite).expanduser().resolve()
    return (repertoire_donnees() / "cles").resolve()


def chemin_etat_demonstration() -> Path:
    explicite = os.environ.get("RACKLOOM_ETAT_DEMONSTRATION")
    if explicite:
        return Path(explicite).expanduser().resolve()
    return (repertoire_donnees() / "demonstration.json").resolve()


def identite_worktree() -> str:
    return str(racine_worktree())


def chemins_se_chevauchent(premier: Path, second: Path) -> bool:
    a = premier.resolve()
    b = second.resolve()
    if a == b:
        return True
    try:
        a.relative_to(b)
        return True
    except ValueError:
        pass
    try:
        b.relative_to(a)
        return True
    except ValueError:
        return False
