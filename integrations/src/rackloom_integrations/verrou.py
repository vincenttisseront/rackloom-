"""Verrou de fichier local. Aucun secret."""

from __future__ import annotations

import fcntl
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def verrou_exclusif(chemin: Path) -> Iterator[None]:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("a+", encoding="utf-8") as fichier:
        fcntl.flock(fichier.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fichier.fileno(), fcntl.LOCK_UN)
