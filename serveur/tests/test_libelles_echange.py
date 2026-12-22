from fastapi.testclient import TestClient

from tests.conftest import SECRET_ADMIN, SECRET_AUTRE, amorcer, connecter, csrf_accueil, entete_csrf


def test_accueil_amorce_renvoie_les_champs_de_connexion(client: TestClient) -> None:
    amorcer(client)
    accueil = client.get("/api/accueil").json()
    assert [c["libelle"] for c in accueil["champs"]] == [
        "Identifiant de connexion",
        "Secret de connexion",
    ]
    assert accueil["champs"][1]["secret"] is True
    assert accueil["champs"][0]["origine_libelle"] == "manquante"
    assert accueil["sso"]["nom"] == "SSO"
    assert accueil["annuaire"]["nom"] == "Annuaire"


def test_session_et_comptes_portent_preuve_et_roles(client: TestClient) -> None:
    amorcer(client)
    connexion = connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    session = client.get("/api/session").json()
    assert session["champ_preuve"]["libelle"] == "Secret de connexion"
    comptes = client.get("/api/comptes").json()
    assert [c["libelle"] for c in comptes["champs_creation"]] == [
        "Nom affiché",
        "Identifiant de connexion",
        "Secret initial",
        "Confirmation du secret",
    ]
    assert comptes["champ_preuve"]["libelle"] == "Secret de connexion"
    libelles = [r["libelle"] for r in comptes["roles_attribuables"]]
    assert libelles == ["Administrateur de plateforme", "Auditeur"]
    fiche = client.get(f"/api/comptes/{comptes['comptes'][0]['reference']}").json()
    assert fiche["champ_preuve"]["libelle"] == "Secret de connexion"
    assert [r["libelle"] for r in fiche["roles_attribuables"]] == [
        "Administrateur de plateforme",
        "Auditeur",
    ]
    assert connexion.status_code == 200


def test_champ_manquant_est_nomme_en_libelle(client: TestClient) -> None:
    jeton = csrf_accueil(client)
    reponse = client.post(
        "/api/amorcage",
        json={
            "identifiant": "camille@rackloom.demo.invalid",
            "secret_connexion": SECRET_ADMIN,
            "confirmation_secret": SECRET_ADMIN,
        },
        headers={"X-Jeton-CSRF": jeton},
    )
    assert reponse.status_code == 422
    assert "Nom affiché" in reponse.json()["motif"]
    assert "nom_affiche" not in reponse.json()["motif"]


def test_journal_filtres_detail_et_date_lisible(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    journal = client.get("/api/journal").json()
    assert journal["perimetre_libelle"] == "plateforme seule"
    assert journal["ajout_seul"]
    assert journal["mention_filtre_projet"] == "Aucun projet n'existe"
    libelles = [f["libelle"] for f in journal["filtres"]]
    assert "Personne" in libelles
    assert "Action" in libelles
    assert "Projet" in libelles
    assert "Depuis" in libelles
    assert "Jusqu'à" in libelles
    assert "Période" in libelles
    assert journal["periodes_acceptees"] == [
        "Aujourd'hui",
        "Hier",
        "7 derniers jours",
        "30 derniers jours",
    ]
    entree = journal["entrees"][0]
    assert entree["actions_offertes"][0]["libelle"] == "Voir le détail"
    assert entree["identite_lisible"]
    assert entree["reference"] not in entree["identite_lisible"]
    assert "/" in entree["date_heure"]
    detail = client.get(f"/api/journal/{entree['reference']}").json()
    assert detail["identite_lisible"] == entree["identite_lisible"]
    assert SECRET_ADMIN not in str(journal)
    assert SECRET_AUTRE not in str(journal)
