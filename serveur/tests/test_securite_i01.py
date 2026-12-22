from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import text

from rackloom.base import moteur, session_bd
from rackloom.catalogue import catalogue_export, libelle
from rackloom.comptes import trouver_par_identifiant
from rackloom.modeles import RoleProjet
from tests.conftest import (
    SECRET_ADMIN,
    SECRET_AUTRE,
    amorcer,
    connecter,
    csrf_accueil,
    entete_csrf,
)

MOTIF_DEJA_AMORCEE = "Le premier compte existe déjà. L'amorçage n'est plus proposé."
MOTIF_CSRF = "La demande n'a pas pu être acceptée. Recommencez depuis l'écran."
MOTIF_SANS_ROLE = (
    "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. "
    "Adressez-vous à un administrateur de plateforme."
)


def _corps_amorcage(indice: int) -> dict[str, str]:
    return {
        "nom_affiche": f"Admin Concurrent {indice}",
        "identifiant": f"admin.concurrent.{indice}@rackloom.demo.invalid",
        "secret_connexion": SECRET_ADMIN,
        "confirmation_secret": SECRET_ADMIN,
    }


def _tenter_amorcage(application, indice: int) -> tuple[int, dict]:
    with TestClient(application) as client_local:
        jeton = csrf_accueil(client_local)
        reponse = client_local.post(
            "/api/amorcage",
            json=_corps_amorcage(indice),
            headers={"X-Jeton-CSRF": jeton},
        )
        return reponse.status_code, reponse.json()


def _compter_etat_amorcage() -> dict[str, int]:
    with moteur().connect() as connexion:
        personnes = int(connexion.execute(text("SELECT count(*) FROM personne")).scalar() or 0)
        admins = int(
            connexion.execute(
                text(
                    "SELECT count(*) FROM role_global "
                    "WHERE role = 'administrateur_plateforme' AND retire_le IS NULL"
                )
            ).scalar()
            or 0
        )
        personnes_sans_admin = int(
            connexion.execute(
                text(
                    "SELECT count(*) FROM personne p "
                    "WHERE NOT EXISTS ("
                    "  SELECT 1 FROM role_global r "
                    "  WHERE r.personne_id = p.id "
                    "    AND r.role = 'administrateur_plateforme' "
                    "    AND r.retire_le IS NULL"
                    ")"
                )
            ).scalar()
            or 0
        )
        roles_orphelins = int(
            connexion.execute(
                text(
                    "SELECT count(*) FROM role_global r "
                    "WHERE NOT EXISTS (SELECT 1 FROM personne p WHERE p.id = r.personne_id)"
                )
            ).scalar()
            or 0
        )
        journaux_amorcage = int(
            connexion.execute(
                text(
                    "SELECT count(*) FROM journal_entree "
                    "WHERE action_libelle = 'création du premier compte'"
                )
            ).scalar()
            or 0
        )
    return {
        "personnes": personnes,
        "admins": admins,
        "personnes_sans_admin": personnes_sans_admin,
        "roles_orphelins": roles_orphelins,
        "journaux_amorcage": journaux_amorcage,
    }


def _affirmer_amorcage_unique(resultats: list[tuple[int, dict]], tentatives: int) -> None:
    succes = [item for item in resultats if item[0] == 200]
    refus = [item for item in resultats if item[0] != 200]
    assert len(resultats) == tentatives
    assert len(succes) == 1
    assert len(refus) == tentatives - 1
    for statut, corps in refus:
        assert statut == 409
        assert corps["motif"] == MOTIF_DEJA_AMORCEE
        assert "administrateur_plateforme" not in corps["motif"]
        assert SECRET_ADMIN not in str(corps)
    etat = _compter_etat_amorcage()
    assert etat["personnes"] == 1
    assert etat["admins"] == 1
    assert etat["personnes_sans_admin"] == 0
    assert etat["roles_orphelins"] == 0
    assert etat["journaux_amorcage"] == 1


def test_amorcage_concurrent_deux_tentatives(client: TestClient) -> None:
    with ThreadPoolExecutor(max_workers=2) as pool:
        futurs = [pool.submit(_tenter_amorcage, client.app, i) for i in range(2)]
        resultats = [futur.result() for futur in as_completed(futurs)]
    _affirmer_amorcage_unique(resultats, 2)


def test_amorcage_concurrent_huit_tentatives(client: TestClient) -> None:
    with ThreadPoolExecutor(max_workers=8) as pool:
        futurs = [pool.submit(_tenter_amorcage, client.app, i) for i in range(8)]
        resultats = [futur.result() for futur in as_completed(futurs)]
    _affirmer_amorcage_unique(resultats, 8)

    second = client.post(
        "/api/amorcage",
        json=_corps_amorcage(99),
        headers={"X-Jeton-CSRF": csrf_accueil(client)},
    )
    assert second.status_code == 409
    assert second.json()["motif"] == MOTIF_DEJA_AMORCEE
    assert _compter_etat_amorcage()["admins"] == 1


def test_sans_role_administrateur_objet_inexistant(client: TestClient) -> None:
    amorcer(client)
    connexion = connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    assert connexion.status_code == 200
    corps = connexion.json()
    assert corps["message_sans_role"] is None
    assert corps["destination"] == "Premiers pas"
    session = client.get("/api/session")
    assert session.status_code == 200
    assert session.json()["message_sans_role"] is None
    refus = client.get("/api/sans-role")
    assert refus.status_code == 404
    assert refus.json()["motif"] == "L'objet n'existe pas."
    assert MOTIF_SANS_ROLE not in refus.text
    assert client.get("/api/premiers-pas").status_code == 200
    assert client.get("/api/comptes").status_code == 200


def test_sans_role_auditeur_objet_inexistant(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    creation = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Alex Martin",
            "identifiant": "alex@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    client.post(
        f"/api/comptes/{creation.json()['reference']}/roles",
        json={"role": "Auditeur", "portee": "globale", "secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    client.post("/api/deconnexion", headers=entete_csrf(client))
    audit = connecter(client, "alex@rackloom.demo.invalid", SECRET_AUTRE)
    assert audit.status_code == 200
    assert audit.json()["message_sans_role"] is None
    refus = client.get("/api/sans-role")
    assert refus.status_code == 404
    assert refus.json()["motif"] == "L'objet n'existe pas."
    assert MOTIF_SANS_ROLE not in refus.text


def test_sans_role_utilisateur_projet_n_est_pas_sans_role(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    creation = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Référent Atelier",
            "identifiant": "referent.atelier@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    assert creation.status_code == 200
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
    corps = connexion.json()
    assert corps["message_sans_role"] is None
    assert corps["destination"] == "role_projet"
    assert corps["action_suivante"] != "Référent"
    assert corps["qui_doit_agir"] != corps["action_suivante"]
    assert "aucun rôle" not in (corps["destination"] or "")
    session = client.get("/api/session")
    assert session.json()["message_sans_role"] is None
    assert session.json()["destination"] == "role_projet"
    assert session.json()["action_suivante"] != "Référent"
    refus = client.get("/api/sans-role")
    assert refus.status_code == 404
    assert refus.json()["motif"] == "L'objet n'existe pas."
    assert MOTIF_SANS_ROLE not in refus.text
    roles = session.json()["personne"]["roles"]
    assert {"libelle": "Référent", "portee": "Un projet"} in roles


def test_sans_role_personne_sans_role_message_catalogue(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    creation = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Sans Role",
            "identifiant": "sans@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    assert creation.status_code == 200
    client.post("/api/deconnexion", headers=entete_csrf(client))
    connexion = connecter(client, "sans@rackloom.demo.invalid", SECRET_AUTRE)
    assert connexion.status_code == 200
    assert connexion.json()["message_sans_role"] == MOTIF_SANS_ROLE
    ecran = client.get("/api/sans-role")
    assert ecran.status_code == 200
    assert ecran.json()["message"] == MOTIF_SANS_ROLE
    assert ecran.json()["message"] == libelle("sans_role.message")


def test_csrf_anonyme_cookie_seul_refuse_amorcage_et_connexion(client: TestClient) -> None:
    jeton = csrf_accueil(client)
    assert client.cookies.get("rackloom_csrf") == jeton
    amorcage = client.post("/api/amorcage", json=_corps_amorcage(1))
    assert amorcage.status_code == 403
    assert amorcage.json()["motif"] == MOTIF_CSRF
    assert _compter_etat_amorcage()["personnes"] == 0

    amorcer(client)
    client.cookies.clear()
    csrf_accueil(client)
    connexion = client.post(
        "/api/connexion",
        json={"identifiant": "camille@rackloom.demo.invalid", "secret_connexion": SECRET_ADMIN},
    )
    assert connexion.status_code == 403
    assert connexion.json()["motif"] == MOTIF_CSRF
    assert client.get("/api/session").status_code == 401


def test_csrf_anonyme_jeton_invalide_refuse(client: TestClient) -> None:
    csrf_accueil(client)
    amorcage = client.post(
        "/api/amorcage",
        json=_corps_amorcage(1),
        headers={"X-Jeton-CSRF": "jeton-invalide"},
    )
    assert amorcage.status_code == 403
    assert amorcage.json()["motif"] == MOTIF_CSRF
    amorcer(client)
    connexion = client.post(
        "/api/connexion",
        json={"identifiant": "camille@rackloom.demo.invalid", "secret_connexion": SECRET_ADMIN},
        headers={"X-Jeton-CSRF": "jeton-invalide"},
    )
    assert connexion.status_code == 403
    assert connexion.json()["motif"] == MOTIF_CSRF


def test_csrf_authentifie_jeton_absent_invalide_puis_valide(client: TestClient) -> None:
    amorcer(client)
    connexion = connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    assert connexion.status_code == 200

    absent = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Alex Martin",
            "identifiant": "alex@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
    )
    assert absent.status_code == 403
    assert absent.json()["motif"] == MOTIF_CSRF

    invalide = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Alex Martin",
            "identifiant": "alex@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers={"X-Jeton-CSRF": "jeton-invalide"},
    )
    assert invalide.status_code == 403
    assert invalide.json()["motif"] == MOTIF_CSRF

    valide = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Alex Martin",
            "identifiant": "alex@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    assert valide.status_code == 200, valide.text
    assert SECRET_AUTRE not in valide.text


def _libelles_catalogue() -> set[str]:
    return set(catalogue_export()["libelles"].values())


def _affirmer_404_hors_perimetre_catalogue(reponse) -> None:
    assert reponse.status_code == 404
    corps = reponse.json()
    catalogue = _libelles_catalogue()
    assert corps["motif"] == libelle("motif.objet_inexistant")
    assert corps["qui_doit_agir"] == libelle("acteur.personne")
    assert corps["action_suivante"] == libelle("suite.revenir_perimetre")
    assert corps["motif"] in catalogue
    assert corps["qui_doit_agir"] in catalogue
    assert corps["action_suivante"] in catalogue
    assert corps["motif"] == "L'objet n'existe pas."
    assert corps["qui_doit_agir"] == "La personne"
    assert corps["action_suivante"] == "Revenir à un écran de son périmètre."


def _affirmer_comptes_hors_perimetre(reponse) -> None:
    _affirmer_404_hors_perimetre_catalogue(reponse)
    corps = reponse.json()
    assert "comptes" not in corps
    assert "Alex Martin" not in reponse.text
    assert "Camille Martin" not in reponse.text


def test_ca3_auditeur_comptes_objet_inexistant_sans_journal(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    creation = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Alex Martin",
            "identifiant": "alex@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    reference = creation.json()["reference"]
    client.post(
        f"/api/comptes/{reference}/roles",
        json={"role": "Auditeur", "portee": "globale", "secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    client.post("/api/deconnexion", headers=entete_csrf(client))
    connecter(client, "alex@rackloom.demo.invalid", SECRET_AUTRE)
    _affirmer_comptes_hors_perimetre(client.get("/api/comptes"))
    _affirmer_comptes_hors_perimetre(client.get(f"/api/comptes/{reference}"))
    journal = client.get("/api/journal")
    assert journal.status_code == 200
    entrees_apres_lecture = journal.json()["entrees"]
    journal_relu = client.get("/api/journal")
    assert journal_relu.json()["entrees"] == entrees_apres_lecture
    refusees = [
        entree
        for entree in entrees_apres_lecture
        if entree["action"] == "action refusée" and entree["personne"] == "Alex Martin"
    ]
    assert refusees == []


def test_ca3_personne_sans_role_comptes_objet_inexistant(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    creation = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Sans Role",
            "identifiant": "sans@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    assert creation.status_code == 200
    client.post("/api/deconnexion", headers=entete_csrf(client))
    connecter(client, "sans@rackloom.demo.invalid", SECRET_AUTRE)
    reference = creation.json()["reference"]
    refus = client.get("/api/comptes")
    _affirmer_404_hors_perimetre_catalogue(refus)
    assert "comptes" not in refus.json()
    fiche = client.get(f"/api/comptes/{reference}")
    _affirmer_404_hors_perimetre_catalogue(fiche)
    assert "Sans Role" not in fiche.text
    assert "Camille Martin" not in fiche.text


def test_404_hors_perimetre_renvoie_motif_acteur_et_suite_du_catalogue(
    client: TestClient,
) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    creation = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Sans Role",
            "identifiant": "sans@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    assert creation.status_code == 200
    client.post("/api/deconnexion", headers=entete_csrf(client))
    connecter(client, "sans@rackloom.demo.invalid", SECRET_AUTRE)
    _affirmer_404_hors_perimetre_catalogue(client.get("/api/premiers-pas"))
    _affirmer_404_hors_perimetre_catalogue(client.get("/api/comptes"))
    _affirmer_404_hors_perimetre_catalogue(client.get("/api/journal"))
