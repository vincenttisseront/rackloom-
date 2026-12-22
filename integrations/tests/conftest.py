from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest


class HorlogeFixe:
    def __init__(self, instant: datetime | None = None) -> None:
        self._instant = instant or datetime(2026, 12, 22, 9, 40, tzinfo=timezone.utc)

    def maintenant(self) -> datetime:
        return self._instant


@pytest.fixture
def horloge() -> HorlogeFixe:
    return HorlogeFixe()


@pytest.fixture
def worktree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    racine = tmp_path / "worktree-a"
    racine.mkdir()
    (racine / "AGENTS.md").write_text("test\n", encoding="utf-8")
    donnees = racine / "donnees"
    monkeypatch.setenv("RACKLOOM_WORKTREE", str(racine))
    monkeypatch.setenv("RACKLOOM_DONNEES", str(donnees))
    monkeypatch.delenv("RACKLOOM_COFFRE", raising=False)
    monkeypatch.delenv("RACKLOOM_CLES", raising=False)
    monkeypatch.delenv("RACKLOOM_ETAT_DEMONSTRATION", raising=False)
    return racine
