from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from sqlalchemy import select

from rackloom.base import session_bd
from rackloom.catalogue import libelle
from rackloom.comptes import trouver_par_identifiant
from rackloom.modeles import RoleProjet, SituationMembreFixture
from rackloom.situation_membre import (
    CAS_AUTRE_AGIT,
    CAS_MEMBRE_AGIT,
    CAS_RIEN,
    action_suivante_est_un_role,
)
from tests.conftest import SECRET_ADMIN, SECRET_AUTRE, amorcer, connecter, entete_csrf

IDENTIFIANT_MEMBRE = "membre.projet.socle@rackloom.demo.invalid"
NOM_MEMBRE = "Membre Projet Test Socle"
ROLES = (
    "Référent",
    "Opérateur",
    "Approbateur",
    "Auditeur",
    "Administrateur de plateforme",
    "Sans rôle",
)


def _creer_membre(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    creation = client.post(
        "/api/comptes",
        json={
            "nom_affiche": NOM_MEMBRE,
            "identifiant": IDENTIFIANT_MEMBRE,
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    assert creation.status_code == 200, creation.text
    with session_bd() as session:
        personne = trouver_par_identifiant(session, IDENTIFIANT_MEMBRE)
        assert personne is not None
        session.add(
            RoleProjet(
                id=uuid.uuid4(),
                personne_id=personne.id,
                projet_nom="Rôle de projet de test",
                role="referent",
                attribue_le=datetime.now(UTC),
            )
        )
    client.post("/api/deconnexion", headers=entete_csrf(client))


def _poser_fixture(
    *,
    cas: str,
    action_suivante: str | None = None,
    autre_nom: str | None = None,
    autre_role_libelle: str | None = None,
) -> None:
    with session_bd() as session:
        personne = trouver_par_identifiant(session, IDENTIFIANT_MEMBRE)
        assert personne is not None
        existante = session.scalar(
            select(SituationMembreFixture).where(SituationMembreFixture.personne_id == personne.id)
        )
        if existante is not None:
            session.delete(existante)
            session.flush()
        session.add(
            SituationMembreFixture(
                id=uuid.uuid4(),
                personne_id=personne.id,
                cas=cas,
                action_suivante=action_suivante,
                autre_nom=autre_nom,
                autre_role_libelle=autre_role_libelle,
                posee_le=datetime.now(UTC),
            )
        )


def _connecter_membre(client: TestClient) -> dict:
    connexion = connecter(client, IDENTIFIANT_MEMBRE, SECRET_AUTRE)
    assert connexion.status_code == 200, connexion.text
    return connexion.json()


def _affirmer_session_membre(corps: dict) -> None:
    assert corps["destination"] == "role_projet"
    assert corps["destination"] != "Référent"
    assert corps["qui_doit_agir"]
    assert corps["action_suivante"]
    assert corps["qui_doit_agir"] != corps["action_suivante"] or corps["action_suivante"] == libelle(
        "suite.aucune_action"
    )
    assert corps["action_suivante"] not in ROLES
    assert not action_suivante_est_un_role(corps["action_suivante"])
    assert "Finance" not in str(corps)
    assert "Paie" not in str(corps)


def test_sans_fixture_membre_n_a_rien_a_faire(client: TestClient) -> None:
    _creer_membre(client)
    corps = _connecter_membre(client)
    _affirmer_session_membre(corps)
    assert corps["qui_doit_agir"] == NOM_MEMBRE
    assert corps["action_suivante"] == libelle("suite.aucune_action")
    assert corps["texte_attente"] is None
    session = client.get("/api/session").json()
    _affirmer_session_membre(session)
    assert session["action_suivante"] == "Aucune action attendue de votre part"


def test_fixture_membre_a_quelque_chose_a_faire(client: TestClient) -> None:
    _creer_membre(client)
    _poser_fixture(cas=CAS_MEMBRE_AGIT, action_suivante="Compléter le brouillon")
    corps = _connecter_membre(client)
    _affirmer_session_membre(corps)
    assert corps["qui_doit_agir"] == NOM_MEMBRE
    assert corps["action_suivante"] == "Compléter le brouillon"
    assert corps["texte_attente"] is None
    session = client.get("/api/session").json()
    assert session["destination"] == "role_projet"
    assert session["qui_doit_agir"] == NOM_MEMBRE
    assert session["action_suivante"] == "Compléter le brouillon"


def test_fixture_quelqu_un_d_autre_doit_agir(client: TestClient) -> None:
    _creer_membre(client)
    _poser_fixture(
        cas=CAS_AUTRE_AGIT,
        action_suivante="attribuer les ressources",
        autre_nom="Marie Durand",
        autre_role_libelle="référente",
    )
    corps = _connecter_membre(client)
    _affirmer_session_membre(corps)
    assert corps["qui_doit_agir"] == "Marie Durand (référente)"
    assert corps["action_suivante"] == "attribuer les ressources"
    assert corps["texte_attente"] == (
        "En attente de Marie Durand (référente) : attribuer les ressources"
    )
    session = client.get("/api/session").json()
    assert session["qui_doit_agir"] == "Marie Durand (référente)"
    assert session["action_suivante"] == "attribuer les ressources"
    assert session["texte_attente"] == corps["texte_attente"]


def test_fixture_rien_a_faire_explicite(client: TestClient) -> None:
    _creer_membre(client)
    _poser_fixture(cas=CAS_RIEN)
    corps = _connecter_membre(client)
    _affirmer_session_membre(corps)
    assert corps["action_suivante"] == libelle("suite.aucune_action")


def test_un_libelle_de_role_n_est_jamais_action_suivante(client: TestClient) -> None:
    for role in ROLES:
        assert action_suivante_est_un_role(role) is True
    assert action_suivante_est_un_role("Compléter le brouillon") is False
    assert action_suivante_est_un_role("Aucune action attendue de votre part") is False
    _creer_membre(client)
    _poser_fixture(cas=CAS_MEMBRE_AGIT, action_suivante="Référent")
    corps = _connecter_membre(client)
    _affirmer_session_membre(corps)
    assert corps["action_suivante"] != "Référent"
    assert corps["action_suivante"] == libelle("suite.aucune_action")


def test_aucune_api_produit_n_ecrit_la_situation(client: TestClient) -> None:
    _creer_membre(client)
    _connecter_membre(client)
    reponse = client.post(
        "/api/situation-membre",
        json={"cas": CAS_MEMBRE_AGIT, "action_suivante": "Compléter le brouillon"},
        headers=entete_csrf(client),
    )
    assert reponse.status_code in {404, 405}
