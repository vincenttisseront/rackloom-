from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from rackloom.base import session_bd
from rackloom.catalogue import libelle
from rackloom.comptes import trouver_par_identifiant
from rackloom.modeles import RoleProjet
from rackloom.projets import construire_liste, lister_projets
from tests.conftest import (
    SECRET_ADMIN,
    SECRET_AUTRE,
    amorcer,
    connecter,
    entete_csrf,
)

INTERDITS_PREMIERS_PAS = (
    "Connecter vCenter",
    "Connecter GitHub",
    "Connecter l'IA (facultatif)",
    "L'appliance fonctionne sans IA",
)


def _creer_compte(client: TestClient, *, nom: str, identifiant: str) -> dict:
    creation = client.post(
        "/api/comptes",
        json={
            "nom_affiche": nom,
            "identifiant": identifiant,
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    assert creation.status_code == 200, creation.text
    return creation.json()


def _affirmer_hors_perimetre(reponse) -> None:
    assert reponse.status_code == 404
    corps = reponse.json()
    assert corps["motif"] == libelle("motif.objet_inexistant")
    assert "projets" not in corps
    assert "Aucun projet n'existe" not in reponse.text
    assert "Finance" not in reponse.text
    assert "Paie" not in reponse.text
    for interdit in INTERDITS_PREMIERS_PAS:
        assert interdit not in reponse.text


def test_liste_projets_i01_reste_vide_sans_finance_ni_paie() -> None:
    assert lister_projets() == []
    corps = construire_liste(demonstration_active=False)
    assert corps["projets"] == []
    assert corps["libelle"] == "Aucun projet n'existe"
    assert corps["creation"]["capacite"] == "non disponible"
    assert corps["creation"]["actions_offertes"] == []
    assert corps["aucun_ecran_ne_dit_prete"] is True
    texte = str(corps)
    assert "prête" not in texte
    assert "Finance" not in texte
    assert "Paie" not in texte
    for interdit in INTERDITS_PREMIERS_PAS:
        assert interdit not in texte


def test_administrateur_voit_etat_vide_des_projets(client: TestClient) -> None:
    amorcer(client)
    connexion = connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    assert connexion.status_code == 200
    reponse = client.get("/api/projets")
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps["identite_lisible"] == libelle("ecran.projets")
    assert corps["identite_lisible"] != libelle("premiers_pas.ecran")
    assert corps["libelle"] == libelle("projets.aucun")
    assert corps["libelle"] != libelle("premiers_pas.incomplet")
    assert corps["libelle"] == "Aucun projet n'existe"
    assert corps["message"] == "Aucun projet n'existe"
    assert corps["etat"] == "vide"
    assert corps["projets"] == []
    assert corps["creation"]["libelle"] == libelle("projets.creation")
    assert corps["creation"]["capacite"] == libelle("capacite.non_disponible")
    assert corps["creation"]["niveau_libelle"] == "non disponible"
    assert corps["creation"]["actions_offertes"] == []
    assert corps["qui_doit_agir"] == libelle("acteur.administrateur")
    assert corps["action_suivante"] == libelle("suite.creation_projet_indisponible")
    assert corps["aucun_ecran_ne_dit_prete"] is True
    assert corps["niveau_preuve"] == libelle("preuve.reel_non_verifie")
    assert "bandeau_demonstration" in corps
    libelles_actions = [action["libelle"] for action in corps["actions_offertes"]]
    assert "Projets" in libelles_actions
    assert "Créer un premier projet" not in libelles_actions
    assert "Se déconnecter" in libelles_actions
    texte = reponse.text
    assert "prête" not in texte
    assert "Finance" not in texte
    assert "Paie" not in texte
    assert "etapes" not in corps
    for interdit in INTERDITS_PREMIERS_PAS:
        assert interdit not in texte
    creation = client.post("/api/projets", json={"nom": "Finance"}, headers=entete_csrf(client))
    assert creation.status_code in {404, 405}
    encore = client.get("/api/projets").json()
    assert encore["projets"] == []
    assert encore["libelle"] == "Aucun projet n'existe"


def test_auditeur_projets_objet_inexistant(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    fiche = _creer_compte(client, nom="Alex Martin", identifiant="alex@rackloom.demo.invalid")
    attribution = client.post(
        f"/api/comptes/{fiche['reference']}/roles",
        json={"role": "Auditeur", "portee": "globale", "secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    assert attribution.status_code == 200, attribution.text
    client.post("/api/deconnexion", headers=entete_csrf(client))
    audit = connecter(client, "alex@rackloom.demo.invalid", SECRET_AUTRE)
    assert audit.status_code == 200
    _affirmer_hors_perimetre(client.get("/api/projets"))


def test_personne_sans_role_projets_objet_inexistant(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    _creer_compte(client, nom="Sans Role", identifiant="sans@rackloom.demo.invalid")
    client.post("/api/deconnexion", headers=entete_csrf(client))
    connexion = connecter(client, "sans@rackloom.demo.invalid", SECRET_AUTRE)
    assert connexion.status_code == 200
    _affirmer_hors_perimetre(client.get("/api/projets"))


def test_role_projet_projets_objet_inexistant(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    _creer_compte(
        client,
        nom="Référent Atelier",
        identifiant="referent.atelier@rackloom.demo.invalid",
    )
    with session_bd() as session:
        personne = trouver_par_identifiant(session, "referent.atelier@rackloom.demo.invalid")
        assert personne is not None
        session.add(
            RoleProjet(
                id=uuid.uuid4(),
                personne_id=personne.id,
                projet_nom="Atelier",
                role="referent",
                attribue_le=datetime.now(UTC),
            )
        )
    client.post("/api/deconnexion", headers=entete_csrf(client))
    connexion = connecter(client, "referent.atelier@rackloom.demo.invalid", SECRET_AUTRE)
    assert connexion.status_code == 200
    _affirmer_hors_perimetre(client.get("/api/projets"))


def test_projets_sans_session_exige_la_connexion(client: TestClient) -> None:
    amorcer(client)
    reponse = client.get("/api/projets")
    assert reponse.status_code == 401
    assert reponse.json()["motif"] == libelle("session.exigee")
