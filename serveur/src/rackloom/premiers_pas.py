"""Premiers pas : manques réels. Jamais « prête » sans projet."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from rackloom.catalogue import libelle
from rackloom.horloge import (
    Horloge,
    HorlogeSysteme,
    formater_lisible,
    parser_instant,
)
from rackloom.integrations import FaitsBranchements, PortIntegrations
from rackloom.preuve import libelle_date


def appliance_dite_prete(*, projets_existants: int, etapes_obligatoires_faites: bool) -> bool:
    if projets_existants <= 0:
        return False
    return etapes_obligatoires_faites


def niveau_branchement(branche: bool) -> str:
    if not branche:
        return libelle("integration.non_configure")
    return libelle("integration.non_verifie")


def _instant_lecture(valeur: str | None, horloge: Horloge) -> datetime:
    return parser_instant(valeur) or horloge.maintenant()


def _affichage(niveau: str, instant: datetime, *, niveau_preuve: str) -> str:
    return f"{niveau}, {libelle_date(niveau_preuve, instant)}"


def _etape(
    *,
    libelle_etape: str,
    obligatoire: bool,
    niveau: str,
    source: str,
    instant: datetime,
    lecture_reussie: bool,
    mention: str | None = None,
) -> dict[str, Any]:
    # I01 : toute lecture de Premiers pas reste réel non vérifié.
    niveau_preuve = libelle("preuve.reel_non_verifie")
    date_preuve = libelle_date(niveau_preuve, instant)
    etape: dict[str, Any] = {
        "libelle": libelle_etape,
        "obligatoire": obligatoire,
        "niveau": niveau,
        "capacite": libelle("capacite.non_disponible"),
        "faite": False,
        "source": source,
        "date": formater_lisible(instant),
        "date_verification": date_preuve,
        "libelle_affichage": _affichage(niveau, instant, niveau_preuve=niveau_preuve),
        "niveau_preuve": niveau_preuve,
        "fraicheur": libelle("integration.non_verifie")
        if not lecture_reussie
        else libelle("preuve.reel_non_verifie"),
    }
    if mention is not None:
        etape["mention"] = mention
    return etape


def construire(
    integrations: PortIntegrations,
    *,
    demonstration_active: bool,
    projets_existants: int = 0,
    horloge: Horloge | None = None,
) -> dict[str, Any]:
    horloge_locale = horloge or HorlogeSysteme()
    faits: FaitsBranchements = integrations.lire_branchements()
    lecture_ok = faits.lecture_reussie
    source_integration = libelle("source.faits_integration")
    source_projets = libelle("source.projets_appliance")
    niveau_illisible = libelle("honnetete.observation_indisponible")

    def niveau_et_instant(branche: bool, date_fait: str | None) -> tuple[str, datetime, bool]:
        instant = _instant_lecture(date_fait or faits.date, horloge_locale)
        if not lecture_ok:
            return niveau_illisible, instant, False
        return niveau_branchement(branche), instant, True

    niveau_vcenter, instant_vcenter, ok_vcenter = niveau_et_instant(
        faits.vcenter_branche, faits.vcenter_date
    )
    niveau_github, instant_github, ok_github = niveau_et_instant(
        faits.github_branche, faits.github_date
    )
    niveau_ia, instant_ia, ok_ia = niveau_et_instant(faits.ia_branchee, faits.ia_date)
    instant_projets = horloge_locale.maintenant()
    niveau_projet = (
        libelle("premiers_pas.aucun_projet")
        if projets_existants == 0
        else libelle("integration.non_verifie")
    )
    etapes = [
        _etape(
            libelle_etape=libelle("premiers_pas.vcenter"),
            obligatoire=True,
            niveau=niveau_vcenter,
            source=source_integration,
            instant=instant_vcenter,
            lecture_reussie=ok_vcenter,
        ),
        _etape(
            libelle_etape=libelle("premiers_pas.github"),
            obligatoire=True,
            niveau=niveau_github,
            source=source_integration,
            instant=instant_github,
            lecture_reussie=ok_github,
        ),
        _etape(
            libelle_etape=libelle("premiers_pas.ia"),
            obligatoire=False,
            niveau=niveau_ia,
            source=source_integration,
            instant=instant_ia,
            lecture_reussie=ok_ia,
            mention=libelle("premiers_pas.ia_facultative"),
        ),
        _etape(
            libelle_etape=libelle("premiers_pas.projet"),
            obligatoire=True,
            niveau=niveau_projet,
            source=source_projets,
            instant=instant_projets,
            lecture_reussie=True,
        ),
    ]
    prete = appliance_dite_prete(
        projets_existants=projets_existants,
        etapes_obligatoires_faites=False,
    )
    instant_ecran = horloge_locale.maintenant()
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
        "source": source_integration,
        "date": formater_lisible(instant_ecran),
        "fraicheur": libelle("preuve.reel_non_verifie"),
    }
