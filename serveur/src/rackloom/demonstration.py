"""Mode démonstration : le serveur demande le fait, puis calcule l'état."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from rackloom.bandeau import bandeau, demonstration_active
from rackloom.catalogue import action_offerte, libelle
from rackloom.droits import est_admin
from rackloom.erreurs import ErreurMetier
from rackloom.horloge import Horloge
from rackloom.integrations import PortIntegrations
from rackloom.journal import ajouter
from rackloom.modeles import Personne, ReglageAppliance
from rackloom.comptes import verifier_preuve


def etat(
    session: Session,
    integrations: PortIntegrations,
    *,
    lecteur: Personne | None = None,
) -> dict[str, Any]:
    actif = demonstration_active(session, integrations)
    admin = lecteur is not None and est_admin(lecteur)
    if admin:
        qui = libelle("acteur.administrateur")
        suite = (
            libelle("suite.lire_marquage")
            if actif
            else "Activer le mode démonstration, après preuve d'identité récente."
        )
        actions = [
            action_offerte("desactiver_demonstration")
            if actif
            else action_offerte("activer_demonstration")
        ]
    elif lecteur is None:
        qui = libelle("acteur.personne")
        suite = libelle("suite.lire_marquage") if actif else libelle("suite.se_connecter")
        actions = []
    else:
        qui = libelle("acteur.administrateur")
        suite = libelle("suite.s_adresser_admin")
        actions = []
    return {
        "identite_lisible": libelle("demonstration.actif")
        if actif
        else libelle("demonstration.inactif"),
        "etat": "actif" if actif else "inactif",
        "libelle": libelle("demonstration.actif") if actif else libelle("demonstration.inactif"),
        "qui_doit_agir": qui,
        "action_suivante": suite,
        "niveau_preuve": libelle("preuve.reel_non_verifie"),
        "bandeau_demonstration": bandeau(actif),
        "badge_simule": None,
        "actions_offertes": actions,
    }


def _reglage(session: Session) -> ReglageAppliance:
    ligne = session.get(ReglageAppliance, 1)
    if ligne is None:
        ligne = ReglageAppliance(id=1, demonstration_active=False)
        session.add(ligne)
        session.flush()
    return ligne


def changer(
    session: Session,
    horloge: Horloge,
    integrations: PortIntegrations,
    acteur: Personne,
    *,
    activer: bool,
    secret: str | None,
) -> dict[str, Any]:
    verifier_preuve(session, horloge, acteur, secret)
    fait = (
        integrations.activer_demonstration()
        if activer
        else integrations.desactiver_demonstration()
    )
    relu = integrations.lire_demonstration()
    confirme = bool(fait.succes) and bool(relu.sources_demonstration_actives) is activer
    if not confirme:
        ajouter(
            session,
            horloge,
            action="refusee",
            objet=libelle("objet.appliance"),
            personne=acteur,
            detail=libelle("motif.demonstration_non_confirmee"),
        )
        raise ErreurMetier(
            motif=fait.motif or libelle("motif.demonstration_non_confirmee"),
            qui_doit_agir=libelle("acteur.administrateur"),
            action_suivante="Lire le motif. L'état reste inchangé.",
            statut=409,
        )
    reglage = _reglage(session)
    reglage.demonstration_active = activer
    session.flush()
    ajouter(
        session,
        horloge,
        action="demonstration_activee" if activer else "demonstration_desactivee",
        objet=libelle("objet.appliance"),
        personne=acteur,
        detail=libelle("demonstration.actif") if activer else libelle("demonstration.inactif"),
    )
    return etat(session, integrations, lecteur=acteur)
