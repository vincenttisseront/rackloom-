"""Champs de saisie et capacités, libellés du catalogue uniquement."""

from __future__ import annotations

from typing import Any

from rackloom.catalogue import ROLES_CATALOGUE, libelle, periodes_journal


def champ(
    nom: str,
    cle_libelle: str,
    *,
    secret: bool = False,
    obligatoire: bool = True,
    valeurs: list[str] | None = None,
) -> dict[str, Any]:
    origine_manquante = libelle("origine.manquante")
    origine_saisie = libelle("origine.saisie_par_vous")
    corps: dict[str, Any] = {
        "nom": nom,
        "libelle": libelle(cle_libelle),
        "origine": origine_manquante,
        "origine_libelle": origine_manquante,
        "origine_si_saisie_libelle": origine_saisie,
        "secret": secret,
        "obligatoire": obligatoire,
    }
    if valeurs is not None:
        corps["valeurs"] = valeurs
    return corps


def champs_amorcage() -> list[dict[str, Any]]:
    return [
        champ("nom_affiche", "champ.nom_affiche"),
        champ("identifiant", "champ.identifiant"),
        champ("secret", "champ.secret_connexion", secret=True),
        champ("confirmation", "champ.confirmation_secret", secret=True),
    ]


def champs_connexion() -> list[dict[str, Any]]:
    return [
        champ("identifiant", "champ.identifiant"),
        champ("secret", "champ.secret_connexion", secret=True),
    ]


def champs_creation() -> list[dict[str, Any]]:
    return [
        champ("nom_affiche", "champ.nom_affiche"),
        champ("identifiant", "champ.identifiant"),
        champ("secret", "champ.secret_initial", secret=True),
        champ("confirmation", "champ.confirmation_secret", secret=True),
    ]


def champ_preuve() -> dict[str, Any]:
    return champ("secret", "champ.secret_connexion", secret=True)


def champs_filtres_journal() -> list[dict[str, Any]]:
    return [
        champ("personne", "filtre.personne", obligatoire=False),
        champ("action", "filtre.action", obligatoire=False),
        champ("projet", "filtre.projet", obligatoire=False),
        champ("depuis", "filtre.depuis", obligatoire=False),
        champ("jusqu_a", "filtre.jusqu_a", obligatoire=False),
        champ("periode", "filtre.periode", obligatoire=False, valeurs=periodes_journal()),
    ]


def capacite_indisponible(cle_nom: str) -> dict[str, Any]:
    return {
        "identifiant": "sso" if cle_nom == "capacite.sso" else "annuaire",
        "nom": libelle(cle_nom),
        "libelle": libelle(cle_nom),
        "niveau": libelle("capacite.non_disponible"),
        "niveau_libelle": libelle("capacite.non_disponible"),
        "actions_offertes": [],
    }


def roles_attribuables() -> list[dict[str, str]]:
    return [
        {"identifiant": role["cle"], "libelle": role["libelle"], "portee": role["portee_libelle"]}
        for role in ROLES_CATALOGUE
        if role["attribuable_en_i01"] == "oui" and role["portee"] == "globale"
    ]


LIBELLES_CHAMPS_DEMANDE = {
    "nom_affiche": "champ.nom_affiche",
    "identifiant": "champ.identifiant",
    "secret_connexion": "champ.secret_connexion",
    "confirmation_secret": "champ.confirmation_secret",
    "secret": "champ.secret_connexion",
    "confirmation": "champ.confirmation_secret",
    "role": "action.attribuer_role",
    "portee": "portee.globale",
}


def libelle_champ_demande(nom: str) -> str:
    cle = LIBELLES_CHAMPS_DEMANDE.get(nom)
    if cle is None:
        return libelle("motif.champ_manquant")
    return libelle(cle)
