"""Initialisation locale appelée par appliance/demarrage-integrations.*."""

from __future__ import annotations

from typing import Any

from rackloom_integrations.facade import (
    initialiser_coffre,
    lire_faits_integrations,
    lire_mode_demonstration,
)


def preparer() -> tuple[int, dict[str, Any], str | None]:
    coffre = initialiser_coffre()
    mode = lire_mode_demonstration()
    integrations = lire_faits_integrations()
    faits = {
        "coffre": coffre,
        "mode_demonstration": mode,
        "integrations": integrations,
    }
    if not coffre["coffre_present"]:
        return 1, faits, coffre.get("motif") or "Le coffre de test n'a pas pu être initialisé."
    if mode.get("motif"):
        return 1, faits, str(mode["motif"])
    return 0, faits, None
