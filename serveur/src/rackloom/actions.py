"""Calcul des actions offertes. Déjà filtrées par droits, état et mode."""

from __future__ import annotations

from typing import Any

from rackloom.catalogue import action_offerte, libelle
from rackloom.droits import (
    ROLE_ADMIN,
    destination_apres_connexion,
    est_admin,
    est_auditeur_global,
    roles_actifs,
    roles_projet_actifs,
    sans_role,
)
from rackloom.modeles import Personne

LIBELLE_ROLE = {
    "administrateur_plateforme": "role.administrateur_plateforme",
    "auditeur": "role.auditeur",
    "referent": "role.referent",
    "operateur": "role.operateur",
    "approbateur": "role.approbateur",
}


def _libelle_role(role: str) -> str:
    cle = LIBELLE_ROLE.get(role)
    if cle is None:
        return libelle("libelle.absent")
    return libelle(cle)


def actions_accueil(*, amorcee: bool) -> list[dict[str, str]]:
    if not amorcee:
        return [action_offerte("creer_premier_compte")]
    return [action_offerte("se_connecter")]


def actions_session(personne: Personne, *, demonstration_active: bool) -> list[dict[str, str]]:
    offertes = [action_offerte("se_deconnecter")]
    if est_admin(personne):
        offertes.extend(
            [
                action_offerte("ouvrir_premiers_pas"),
                action_offerte("ouvrir_projets"),
                action_offerte("creer_compte"),
                action_offerte("attribuer_role"),
                action_offerte("retirer_role"),
                action_offerte("consulter_journal"),
            ]
        )
        if demonstration_active:
            offertes.append(action_offerte("desactiver_demonstration"))
        else:
            offertes.append(action_offerte("activer_demonstration"))
    elif est_auditeur_global(personne):
        offertes.append(action_offerte("consulter_journal"))
        offertes.append(action_offerte("voir_detail"))
    return offertes


def actions_compte(
    acteur: Personne,
    cible: Personne,
    *,
    dernier_admin: bool,
) -> list[dict[str, str]]:
    if not est_admin(acteur):
        return []
    offertes: list[dict[str, str]] = []
    if cible.etat == "actif":
        if not (dernier_admin and ROLE_ADMIN in roles_actifs(cible)):
            offertes.append(action_offerte("retirer_compte"))
        offertes.append(action_offerte("attribuer_role"))
        if roles_actifs(cible):
            offertes.append(action_offerte("retirer_role"))
    return offertes


def enveloppe_personne(personne: Personne) -> dict[str, Any]:
    roles = []
    for lien in personne.roles:
        if lien.retire_le is not None:
            continue
        roles.append(
            {
                "libelle": _libelle_role(lien.role),
                "portee": libelle("portee.globale"),
            }
        )
    for lien in roles_projet_actifs(personne):
        roles.append(
            {
                "libelle": _libelle_role(lien.role),
                "portee": libelle("portee.projet"),
            }
        )
    etat_compte = "retire" if personne.etat != "actif" else "actif"
    libelle_etat = libelle("compte.retire") if etat_compte == "retire" else libelle("compte.actif")
    if etat_compte == "actif" and not roles:
        libelle_etat = libelle("compte.sans_role")
    if personne.etat != "actif":
        qui = libelle("acteur.administrateur")
        suite = libelle("suite.lire_historique")
    elif not roles:
        qui = libelle("acteur.administrateur")
        suite = libelle("suite.attribuer_role")
    elif est_admin(personne):
        qui = libelle("acteur.administrateur")
        suite = libelle("suite.attribuer_role")
    else:
        qui = personne.nom_affiche
        suite = libelle("suite.se_connecter")
    return {
        "reference": str(personne.id),
        "identite_lisible": personne.nom_affiche,
        "nom_affiche": personne.nom_affiche,
        "identifiant": personne.identifiant,
        "etat": etat_compte if roles or personne.etat != "actif" else "sans_role",
        "libelle": libelle_etat,
        "roles": roles,
        "qui_doit_agir": qui,
        "action_suivante": suite,
        "niveau_preuve": libelle("preuve.reel_non_verifie"),
        "badge_simule": None,
    }


def destination_libelle(personne: Personne) -> str:
    dest = destination_apres_connexion(personne)
    if dest == "premiers_pas":
        return libelle("destination.premiers_pas")
    if dest == "journal":
        return libelle("destination.journal")
    if dest == "role_projet":
        liens = roles_projet_actifs(personne)
        if liens:
            return _libelle_role(liens[0].role)
        return libelle("portee.projet")
    return libelle("destination.sans_role")


def message_sans_role(personne: Personne) -> str | None:
    if sans_role(personne):
        return libelle("sans_role.message")
    return None
