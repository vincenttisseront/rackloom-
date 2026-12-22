"""Qui doit agir et action suivante du membre de projet. I01 : fixture de test seulement."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from rackloom.catalogue import libelle
from rackloom.droits import a_un_role_projet
from rackloom.modeles import Personne, SituationMembreFixture

CAS_MEMBRE_AGIT = "membre_agit"
CAS_AUTRE_AGIT = "autre_agit"
CAS_RIEN = "rien"

LIBELLES_ROLE_INTERDITS_COMME_ACTION = frozenset(
    {
        libelle("role.administrateur_plateforme"),
        libelle("role.auditeur"),
        libelle("role.referent"),
        libelle("role.operateur"),
        libelle("role.approbateur"),
        libelle("role.sans_role"),
        "Référente",
        "référente",
        "référent",
        "Opératrice",
        "opératrice",
        "Approbateure",
        "Administratrice de plateforme",
    }
)


def action_suivante_est_un_role(valeur: str) -> bool:
    texte = valeur.strip()
    if texte in LIBELLES_ROLE_INTERDITS_COMME_ACTION:
        return True
    return texte.casefold() in {item.casefold() for item in LIBELLES_ROLE_INTERDITS_COMME_ACTION}


def _qui_autre(nom: str, role_libelle: str) -> str:
    return f"{nom} ({role_libelle})"


def texte_attente(qui_doit_agir: str, action_suivante: str) -> str:
    return f"{libelle('attente.prefixe')} {qui_doit_agir} : {action_suivante}"


def _rien(personne: Personne) -> dict[str, Any]:
    return {
        "qui_doit_agir": personne.nom_affiche,
        "action_suivante": libelle("suite.aucune_action"),
        "texte_attente": None,
    }


def lire_fixture(session: Session, personne: Personne) -> SituationMembreFixture | None:
    if not personne.identifiant.endswith(".demo.invalid"):
        return None
    return session.scalar(
        select(SituationMembreFixture).where(SituationMembreFixture.personne_id == personne.id)
    )


def calculer(personne: Personne, fixture: SituationMembreFixture | None) -> dict[str, Any]:
    if not a_un_role_projet(personne):
        return _rien(personne)
    if fixture is None or fixture.cas == CAS_RIEN:
        return _rien(personne)
    if fixture.cas == CAS_MEMBRE_AGIT:
        action = (fixture.action_suivante or "").strip()
        if not action or action_suivante_est_un_role(action):
            return _rien(personne)
        return {
            "qui_doit_agir": personne.nom_affiche,
            "action_suivante": action,
            "texte_attente": None,
        }
    if fixture.cas == CAS_AUTRE_AGIT:
        nom = (fixture.autre_nom or "").strip()
        role = (fixture.autre_role_libelle or "").strip()
        action = (fixture.action_suivante or "").strip()
        if not nom or not role or not action or action_suivante_est_un_role(action):
            return _rien(personne)
        qui = _qui_autre(nom, role)
        return {
            "qui_doit_agir": qui,
            "action_suivante": action,
            "texte_attente": texte_attente(qui, action),
        }
    return _rien(personne)


def pour_session(session: Session, personne: Personne) -> dict[str, Any]:
    return calculer(personne, lire_fixture(session, personne))
