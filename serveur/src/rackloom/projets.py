"""Liste des projets I01. Aucun projet n'est créé. Jamais le contenu de Premiers pas."""

from __future__ import annotations

from typing import Any

from rackloom.catalogue import libelle
from rackloom.premiers_pas import appliance_dite_prete

# I01 ne persiste aucun projet. Finance et Paie appartiennent à I02.
PROJETS_I01: tuple[dict[str, Any], ...] = ()


def lister_projets() -> list[dict[str, Any]]:
    return [dict(projet) for projet in PROJETS_I01]


def construire_liste(*, demonstration_active: bool) -> dict[str, Any]:
    projets = lister_projets()
    aucun = len(projets) == 0
    prete = appliance_dite_prete(
        projets_existants=len(projets),
        etapes_obligatoires_faites=False,
    )
    return {
        "identite_lisible": libelle("ecran.projets"),
        "etat": "vide" if aucun else "liste",
        "libelle": libelle("projets.aucun") if aucun else libelle("ecran.projets"),
        "message": libelle("projets.aucun") if aucun else None,
        "qui_doit_agir": libelle("acteur.administrateur"),
        "action_suivante": libelle("suite.creation_projet_indisponible"),
        "projets": projets,
        "creation": {
            "libelle": libelle("projets.creation"),
            "capacite": libelle("capacite.non_disponible"),
            "niveau": libelle("capacite.non_disponible"),
            "niveau_libelle": libelle("capacite.non_disponible"),
            "actions_offertes": [],
        },
        "niveau_preuve": libelle("preuve.reel_non_verifie"),
        "aucun_ecran_ne_dit_prete": not prete,
        "demonstration_active": demonstration_active,
        "badge_simule": None,
    }
