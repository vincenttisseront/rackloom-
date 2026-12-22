"""Horloge injectable. Les tests avancent le temps ; ils n'inventent pas un second seuil."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Protocol


class Horloge(Protocol):
    def maintenant(self) -> datetime: ...


class HorlogeSysteme:
    def maintenant(self) -> datetime:
        return datetime.now(UTC)


class HorlogeFigee:
    def __init__(self, instant: datetime) -> None:
        self._instant = instant

    def maintenant(self) -> datetime:
        return self._instant

    def avancer(self, delta: timedelta) -> None:
        self._instant = self._instant + delta


def formater(instant: datetime) -> str:
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=UTC)
    return instant.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def formater_lisible(instant: datetime) -> str:
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=UTC)
    return instant.astimezone(UTC).strftime("%d/%m/%Y %H:%M")


def formater_verification(instant: datetime) -> str:
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=UTC)
    return instant.astimezone(UTC).strftime("%d/%m à %H:%M")


def parser_instant(valeur: str | None) -> datetime | None:
    if not valeur:
        return None
    try:
        instant = datetime.fromisoformat(valeur)
    except ValueError:
        return None
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=UTC)
    return instant.astimezone(UTC)
