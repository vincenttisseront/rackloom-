"""Premiers pas : manques réels. Jamais « prête » sans projet."""

from __future__ import annotations

from typing import Any

from rackloom.catalogue import libelle
from rackloom.integrations import FaitsBranchements, PortIntegrations


def appliance_dite_prete(*, projets_existants: int, etapes_obligatoires_faites: bool) -> bool:
    if projets_existants <= 0:
        return False
    return etapes_obligatoires_faites


def niveau_branchement(branche: bool) -> str:
    if not branche:
        return libelle("integration.non_configure")
    return libelle("integration.non_verifie")


def construire(
    integrations: PortIntegrations,
    *,
    demonstration_active: bool,
    projets_existants: int = 0,
) -> dict[str, Any]:
    faits: FaitsBranchements = integrations.lire_branchements()
    etapes = [
        {
            "libelle": libelle("premiers_pas.vcenter"),
            "obligatoire": True,
            "niveau": niveau_branchement(faits.vcenter_branche),
            "capacite": libelle("capacite.non_disponible"),
            "faite": False,
        },
        {
            "libelle": libelle("premiers_pas.github"),
            "obligatoire": True,
            "niveau": niveau_branchement(faits.github_branche),
            "capacite": libelle("capacite.non_disponible"),
            "faite": False,
        },
        {
            "libelle": libelle("premiers_pas.ia"),
            "obligatoire": False,
            "niveau": niveau_branchement(faits.ia_branchee),
            "capacite": libelle("capacite.non_disponible"),
            "mention": libelle("premiers_pas.ia_facultative"),
            "faite": False,
        },
        {
            "libelle": libelle("premiers_pas.projet"),
            "obligatoire": True,
            "niveau": libelle("premiers_pas.aucun_projet")
            if projets_existants == 0
            else libelle("integration.non_verifie"),
            "capacite": libelle("capacite.non_disponible"),
            "faite": False,
        },
    ]
    prete = appliance_dite_prete(
        projets_existants=projets_existants,
        etapes_obligatoires_faites=False,
    )
    return {
        "identite_lisible": libelle("premiers_pas.ecran"),
        "etat": "incomplet",
        "libelle": libelle("premiers_pas.incomplet"),
        "qui_doit_agir": libelle("acteur.administrateur"),
        "action_suivante": libelle("suite.lire_premiers_pas"),
        "niveau_preuve": libelle("preuve.reel_non_verifie"),
        "etapes": etapes,
        "aucun_ecran_ne_dit_prete": not prete,
        "demonstration_active": demonstration_active,
        "badge_simule": None,
        "source": None,
        "date": faits.date,
        "fraicheur": None,
    }
