"""Horloge injectable. Les faits portent toujours une date."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol


class Horloge(Protocol):
    def maintenant(self) -> datetime: ...


class HorlogeSysteme:
    def maintenant(self) -> datetime:
        return datetime.now(timezone.utc)


def formater(instant: datetime) -> str:
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return instant.astimezone(timezone.utc).isoformat()
