"""Bandeau de démonstration et badge Simulé, calculés par le serveur."""

from __future__ import annotations

from typing import Any

from rackloom.catalogue import libelle
from rackloom.integrations import PortIntegrations
from rackloom.modeles import ReglageAppliance
from sqlalchemy.orm import Session


def demonstration_active(session: Session, integrations: PortIntegrations) -> bool:
    faits = integrations.lire_demonstration()
    reglage = session.get(ReglageAppliance, 1)
    if reglage is None:
        return bool(faits.sources_demonstration_actives)
    # Le bandeau ne s'affiche que si le fait d'intégration confirme l'activation.
    return bool(faits.sources_demonstration_actives) and bool(reglage.demonstration_active)


def bandeau(actif: bool) -> dict[str, Any] | None:
    if not actif:
        return None
    return {
        "visible": True,
        "libelle": libelle("demonstration.actif"),
    }


def badge_simule(*, produit_par_demonstration: bool) -> dict[str, Any] | None:
    if not produit_par_demonstration:
        return None
    return {"visible": True, "libelle": libelle("badge.simule")}
