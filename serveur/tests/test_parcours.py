from datetime import timedelta

from fastapi.testclient import TestClient

from tests.conftest import (
    SECRET_ADMIN,
    SECRET_AUTRE,
    amorcer,
    connecter,
    csrf_accueil,
    entete_csrf,
)


def test_amorcage_connexion_compte_role_journal(client: TestClient) -> None:
    accueil = client.get("/api/accueil").json()
    assert accueil["libelle"] == "Créer le premier compte"
    assert accueil["sso"]["libelle"] == "SSO"
    assert accueil["sso"]["niveau_libelle"] == "non disponible"
    assert accueil["annuaire"]["libelle"] == "Annuaire"
    assert accueil["annuaire"]["niveau_libelle"] == "non disponible"
    assert [c["libelle"] for c in accueil["champs"]] == [
        "Nom affiché",
        "Identifiant de connexion",
        "Secret de connexion",
        "Confirmation du secret",
    ]
    assert [a["libelle"] for a in accueil["actions_offertes"]] == ["Créer le compte administrateur"]

    cree = amorcer(client)
    assert "secret" not in str(cree).lower() or "SecretAdmin" not in str(cree)
    assert SECRET_ADMIN not in str(cree)
    assert cree["action_suivante"] == "Se connecter"

    second = client.post(
        "/api/amorcage",
        json={
            "nom_affiche": "Autre",
            "identifiant": "autre@rackloom.demo.invalid",
            "secret_connexion": SECRET_ADMIN,
            "confirmation_secret": SECRET_ADMIN,
        },
        headers={"X-Jeton-CSRF": csrf_accueil(client)},
    )
    assert second.status_code == 409
    assert "existe déjà" in second.json()["motif"]

    connexion = connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    assert connexion.status_code == 200
    corps = connexion.json()
    assert corps["destination"] == "Premiers pas"
    assert SECRET_ADMIN not in connexion.text

    premiers = client.get("/api/premiers-pas")
    assert premiers.status_code == 200
    assert premiers.json()["aucun_ecran_ne_dit_prete"] is True
    assert "prête" not in premiers.text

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
    assert creation.status_code == 200, creation.text
    fiche = creation.json()
    assert fiche["nom_affiche"] == "Alex Martin"
    assert fiche["libelle"] == "Sans rôle"
    assert fiche["roles"] == []
    assert SECRET_AUTRE not in creation.text

    sans_preuve = client.post(
        f"/api/comptes/{fiche['reference']}/roles",
        json={"role": "Auditeur", "portee": "globale"},
        headers=entete_csrf(client),
    )
    assert sans_preuve.status_code == 403
    assert "preuve" in sans_preuve.json()["motif"].lower()

    mauvaise = client.post(
        f"/api/comptes/{fiche['reference']}/roles",
        json={"role": "Auditeur", "portee": "globale", "secret_connexion": "mauvais-secret"},
        headers=entete_csrf(client),
    )
    assert mauvaise.status_code == 403
    assert "mauvais-secret" not in mauvaise.text

    role = client.post(
        f"/api/comptes/{fiche['reference']}/roles",
        json={"role": "Auditeur", "portee": "globale", "secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    assert role.status_code == 200, role.text
    assert role.json()["roles"][0]["libelle"] == "Auditeur"

    client.post("/api/deconnexion", headers=entete_csrf(client))
    audit = connecter(client, "alex@rackloom.demo.invalid", SECRET_AUTRE)
    assert audit.status_code == 200
    assert audit.json()["destination"] == "Journal d'audit"

    journal = client.get("/api/journal")
    assert journal.status_code == 200
    corps_journal = journal.json()
    assert corps_journal["perimetre"] == "plateforme seule"
    actions = [entree["action"] for entree in corps_journal["entrees"]]
    assert "création du premier compte" in actions
    assert "connexion" in actions
    assert "création de compte" in actions
    assert "attribution de rôle" in actions
    assert "preuve d'identité refusée" in actions
    texte = journal.text
    assert SECRET_ADMIN not in texte
    assert SECRET_AUTRE not in texte
    for entree in corps_journal["entrees"]:
        assert entree["personne"]
        assert entree["objet"]
        assert "job" not in entree["action"]


def test_echec_connexion_ne_revele_pas_l_identifiant(client: TestClient) -> None:
    amorcer(client)
    reponse = connecter(client, "inconnu@rackloom.demo.invalid", "n-importe-quoi")
    assert reponse.status_code == 401
    assert reponse.json()["motif"] == "La connexion a échoué."
    assert "inconnu" not in reponse.json()["motif"]
    connexion_admin = connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    assert connexion_admin.status_code == 200
    journal = client.get("/api/journal")
    assert journal.status_code == 200
    actions = [entree["action"] for entree in journal.json()["entrees"]]
    assert "échec de connexion" in actions
    echecs = [entree for entree in journal.json()["entrees"] if entree["action"] == "échec de connexion"]
    assert echecs
    assert echecs[0]["objet"]
    assert "n-importe-quoi" not in journal.text
    assert SECRET_ADMIN not in journal.text


def test_personne_sans_role(client: TestClient) -> None:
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
    assert "aucun rôle" in connexion.json()["message_sans_role"]
    assert client.get("/api/premiers-pas").status_code == 404
    assert client.get("/api/comptes").status_code == 404
    assert client.get("/api/journal").status_code == 404
    ecran = client.get("/api/sans-role")
    assert ecran.status_code == 200
    assert "administrateur de plateforme" in ecran.json()["message"]


def test_session_expire_apres_inactivite(client: TestClient, horloge) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    assert client.get("/api/session").status_code == 200
    horloge.avancer(timedelta(minutes=31))
    expiree = client.get("/api/session")
    assert expiree.status_code == 401
    assert expiree.json()["motif"] == "La session a expiré."


def test_dernier_administrateur_protege(client: TestClient) -> None:
    amorcer(client)
    connexion = connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    reference = connexion.json()["personne"]["reference"]
    refus = client.post(
        f"/api/comptes/{reference}/retrait",
        json={"secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    assert refus.status_code == 409
    assert "au moins un administrateur" in refus.json()["motif"]


def test_role_projet_et_operateur_refuses(client: TestClient) -> None:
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
    operateur = client.post(
        f"/api/comptes/{reference}/roles",
        json={"role": "Opérateur", "portee": "projet", "secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    assert operateur.status_code == 403
    projet = client.post(
        f"/api/comptes/{reference}/roles",
        json={"role": "Auditeur", "portee": "projet", "secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    assert projet.status_code == 409
    assert "non disponible" in projet.json()["motif"]


def test_auditeur_lecture_comptes_objet_inexistant_sans_journal(client: TestClient) -> None:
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
    assert creation.status_code == 200, creation.text
    reference = creation.json()["reference"]
    client.post(
        f"/api/comptes/{reference}/roles",
        json={"role": "Auditeur", "portee": "globale", "secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    client.post("/api/deconnexion", headers=entete_csrf(client))
    audit = connecter(client, "alex@rackloom.demo.invalid", SECRET_AUTRE)
    assert audit.status_code == 200

    refus = client.get("/api/comptes")
    assert refus.status_code == 404
    assert refus.json()["motif"] == "L'objet n'existe pas."
    assert "comptes" not in refus.json()
    assert SECRET_ADMIN not in refus.text
    assert SECRET_AUTRE not in refus.text
    fiche = client.get(f"/api/comptes/{reference}")
    assert fiche.status_code == 404
    assert fiche.json()["motif"] == "L'objet n'existe pas."
    assert "Alex Martin" not in fiche.text

    journal_auditeur = client.get("/api/journal")
    assert journal_auditeur.status_code == 200
    entrees_apres_lecture = journal_auditeur.json()["entrees"]
    journal_relu = client.get("/api/journal")
    assert journal_relu.status_code == 200
    assert journal_relu.json()["entrees"] == entrees_apres_lecture

    client.post("/api/deconnexion", headers=entete_csrf(client))
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    journal = client.get("/api/journal")
    assert journal.status_code == 200
    refusees = [
        entree
        for entree in journal.json()["entrees"]
        if entree["action"] == "action refusée" and entree["personne"] == "Alex Martin"
    ]
    assert refusees == []
    texte = journal.text
    assert SECRET_ADMIN not in texte
    assert SECRET_AUTRE not in texte


def test_personne_sans_role_ne_voit_pas_les_comptes(client: TestClient) -> None:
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
    assert refus.status_code == 404
    assert refus.json()["motif"] == "L'objet n'existe pas."
    assert "comptes" not in refus.json()
    fiche = client.get(f"/api/comptes/{reference}")
    assert fiche.status_code == 404
    assert fiche.json()["motif"] == "L'objet n'existe pas."
    assert "Sans Role" not in fiche.text
    client.post("/api/deconnexion", headers=entete_csrf(client))
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    entrees = client.get("/api/journal").json()["entrees"]
    refusees_sans_role = [
        entree
        for entree in entrees
        if entree["personne"] == "Sans Role" and entree["action"] == "action refusée"
    ]
    assert refusees_sans_role == []


def test_auditeur_ne_cree_pas_de_compte(client: TestClient) -> None:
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
    connecter(client, "alex@rackloom.demo.invalid", SECRET_AUTRE)
    refus = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Interdit",
            "identifiant": "interdit@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    assert refus.status_code == 404
    assert refus.json()["motif"] == "L'objet n'existe pas."
    assert "administration" not in refus.json()["motif"].lower()
    journal = client.get("/api/journal")
    assert journal.status_code == 200
    refusees = [
        entree
        for entree in journal.json()["entrees"]
        if entree["action"] == "action refusée" and entree["personne"] == "Alex Martin"
    ]
    assert refusees
    assert refusees[0]["objet"] == "Comptes"

    attribution = client.post(
        f"/api/comptes/{creation.json()['reference']}/roles",
        json={"role": "Auditeur", "portee": "globale", "secret_connexion": SECRET_AUTRE},
        headers=entete_csrf(client),
    )
    assert attribution.status_code == 404
    assert attribution.json()["motif"] == "L'objet n'existe pas."
    journal_apres = client.get("/api/journal")
    refusees_roles = [
        entree
        for entree in journal_apres.json()["entrees"]
        if entree["action"] == "action refusée"
        and entree["personne"] == "Alex Martin"
        and entree["objet"] == "Rôles"
    ]
    assert refusees_roles


def test_demonstration_bandeau_et_preuve(client: TestClient, integrations) -> None:
    amorcer(client)
    avant = client.get("/api/accueil").json()
    assert avant["bandeau_demonstration"] is None
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    sans_preuve = client.post(
        "/api/demonstration/activation",
        json={},
        headers=entete_csrf(client),
    )
    assert sans_preuve.status_code == 403
    integrations.confirmer = False
    refuse = client.post(
        "/api/demonstration/activation",
        json={"secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    assert refuse.status_code == 409
    integrations.confirmer = True
    active = client.post(
        "/api/demonstration/activation",
        json={"secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    assert active.status_code == 200, active.text
    assert active.json()["bandeau_demonstration"]["libelle"] == "Mode démonstration actif"
    accueil = client.get("/api/accueil").json()
    assert accueil["bandeau_demonstration"]["libelle"] == "Mode démonstration actif"
    premiers = client.get("/api/premiers-pas").json()
    assert premiers["aucun_ecran_ne_dit_prete"] is True
    assert premiers["badge_simule"] is None
    comptes = client.get("/api/comptes").json()
    assert comptes["comptes"][0]["badge_simule"] is None


def test_journal_ajout_seul_et_filtre_projet(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    journal = client.get("/api/journal").json()
    reference = journal["entrees"][0]["reference"]
    interdit = client.delete(f"/api/journal/{reference}", headers=entete_csrf(client))
    assert interdit.status_code == 403
    filtre = client.get("/api/journal", params={"projet": "Finance"})
    assert filtre.status_code == 200
    assert filtre.json()["entrees"] == []
    assert filtre.json()["perimetre"] == "plateforme seule"
    assert "Aucun projet" in (filtre.json()["message"] or "")


def test_journal_enregistre_retrait_role_compte_et_demonstration(client: TestClient) -> None:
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
    retrait_role = client.post(
        f"/api/comptes/{reference}/roles/retrait",
        json={"role": "Auditeur", "portee": "globale", "secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    assert retrait_role.status_code == 200
    retrait_compte = client.post(
        f"/api/comptes/{reference}/retrait",
        json={"secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    assert retrait_compte.status_code == 200
    assert retrait_compte.json()["libelle"] == "Retiré"
    client.post(
        "/api/demonstration/activation",
        json={"secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    client.post(
        "/api/demonstration/desactivation",
        json={"secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    client.post("/api/deconnexion", headers=entete_csrf(client))
    echec = connecter(client, "camille@rackloom.demo.invalid", "secret-incorrect-12")
    assert echec.status_code == 401
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    journal = client.get("/api/journal")
    assert journal.status_code == 200
    actions = [e["action"] for e in journal.json()["entrees"]]
    for attendu in [
        "retrait de rôle",
        "retrait de compte",
        "activation du mode démonstration",
        "désactivation du mode démonstration",
        "déconnexion",
        "échec de connexion",
    ]:
        assert attendu in actions
    assert "secret-incorrect-12" not in journal.text


def test_accueil_pendant_session_conserve_le_csrf_de_session(client: TestClient) -> None:
    amorcer(client)
    connexion = connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    assert connexion.status_code == 200
    csrf_session = client.cookies.get("rackloom_csrf")
    assert csrf_session

    accueil = client.get("/api/accueil")
    assert accueil.status_code == 200
    assert client.cookies.get("rackloom_csrf") == csrf_session
    assert accueil.json()["jeton_csrf"] == csrf_session

    creation = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Alex Martin",
            "identifiant": "alex@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers={"X-Jeton-CSRF": csrf_session},
    )
    assert creation.status_code == 200, creation.text
    assert SECRET_AUTRE not in creation.text

    deconnexion = client.post("/api/deconnexion", headers={"X-Jeton-CSRF": csrf_session})
    assert deconnexion.status_code == 200, deconnexion.text


def test_accueil_sans_session_emet_toujours_un_csrf_anonyme(client: TestClient) -> None:
    amorcer(client)
    accueil = client.get("/api/accueil")
    assert accueil.status_code == 200
    csrf_anonyme = accueil.json()["jeton_csrf"]
    assert csrf_anonyme
    assert client.cookies.get("rackloom_csrf") == csrf_anonyme
    connexion = client.post(
        "/api/connexion",
        json={"identifiant": "camille@rackloom.demo.invalid", "secret_connexion": SECRET_ADMIN},
        headers={"X-Jeton-CSRF": csrf_anonyme},
    )
    assert connexion.status_code == 200, connexion.text


def test_sqlite_refuse() -> None:
    from rackloom.configuration import INTERDIT_SQLITE

    assert INTERDIT_SQLITE == "sqlite"
