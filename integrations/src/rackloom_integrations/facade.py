"""Point d'appel unique pour le serveur. Faits seulement."""

from __future__ import annotations

from typing import Any

from rackloom_integrations.branchements import BranchementsI01
from rackloom_integrations.coffre import CoffreTest
from rackloom_integrations.demonstration import SourcesDemonstration
from rackloom_integrations.horloge import Horloge


def lire_mode_demonstration(horloge: Horloge | None = None) -> dict[str, Any]:
    return SourcesDemonstration(horloge=horloge).lire().en_dict()


def activer_sources_demonstration(horloge: Horloge | None = None) -> dict[str, Any]:
    return SourcesDemonstration(horloge=horloge).activer().en_dict()


def desactiver_sources_demonstration(horloge: Horloge | None = None) -> dict[str, Any]:
    return SourcesDemonstration(horloge=horloge).desactiver().en_dict()


def initialiser_coffre(horloge: Horloge | None = None) -> dict[str, Any]:
    return CoffreTest(horloge=horloge).initialiser().en_dict()


def lire_coffre(horloge: Horloge | None = None) -> dict[str, Any]:
    return CoffreTest(horloge=horloge).lire().en_dict()


def lire_faits_integrations(horloge: Horloge | None = None) -> dict[str, Any]:
    return BranchementsI01(horloge=horloge).lire().en_dict()
