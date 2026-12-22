from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from rackloom.base import moteur, session_bd
from rackloom.catalogue import libelle
from rackloom.comptes import trouver_par_identifiant
from rackloom.erreurs import AjoutJournalRefuse
from rackloom.horloge import HorlogeFigee
from rackloom.journal import ajouter
from rackloom.modeles import JournalEntree, RoleProjet
from rackloom.secrets import enregistrer_valeur_secrete
from tests.conftest import (
    SECRET_ADMIN,
    SECRET_AUTRE,
    amorcer,
    connecter,
    csrf_accueil,
    entete_csrf,
)

MOTIF_CSRF = "La demande n'a pas pu être acceptée. Recommencez depuis l'écran."
MOTIF_ABSENT = "L'objet n'existe pas."
SECRET_SONDE = "ValeurSecreteSonde-I01b"
IDENTIFIANT_MEMBRE = "membre.projet.socle@rackloom.demo.invalid"
NOM_MEMBRE = "Membre Projet Test Socle"


def _preparer_auditeur(client: TestClient) -> str:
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
    role = client.post(
        f"/api/comptes/{reference}/roles",
        json={"role": "Auditeur", "portee": "globale", "secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    assert role.status_code == 200, role.text
    client.post("/api/deconnexion", headers=entete_csrf(client))
    return reference


def _preparer_sans_role(client: TestClient) -> str:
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
    assert creation.status_code == 200, creation.text
    reference = creation.json()["reference"]
    client.post("/api/deconnexion", headers=entete_csrf(client))
    return reference


def _preparer_membre(client: TestClient) -> str:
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
    reference = creation.json()["reference"]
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
    return reference


def _affirmer_objet_inexistant(reponse) -> None:
    assert reponse.status_code == 404
    corps = reponse.json()
    assert corps["motif"] == MOTIF_ABSENT
    assert "403" not in reponse.text
    assert "administration" not in corps["motif"].lower()
    assert SECRET_ADMIN not in reponse.text
    assert SECRET_AUTRE not in reponse.text


def _actions_refusees(client: TestClient, nom: str) -> list[dict]:
    journal = client.get("/api/journal")
    assert journal.status_code == 200
    return [
        entree
        for entree in journal.json()["entrees"]
        if entree["action"] == "action refusée" and entree["personne"] == nom
    ]


def test_secret_refuse_l_ajout_sans_entree_partielle(client: TestClient, horloge: HorlogeFigee) -> None:
    amorcer(client)
    enregistrer_valeur_secrete(SECRET_SONDE)
    with session_bd() as session:
        avant = session.scalar(select(func.count()).select_from(JournalEntree)) or 0
    with pytest.raises(AjoutJournalRefuse) as erreur:
        with session_bd() as session:
            ajouter(
                session,
                horloge,
                action="refusee",
                objet="Comptes",
                personne=None,
                detail=f"tentative {SECRET_SONDE}",
            )
    assert SECRET_SONDE not in erreur.value.motif
    with pytest.raises(AjoutJournalRefuse):
        with session_bd() as session:
            ajouter(
                session,
                horloge,
                action="refusee",
                objet=SECRET_SONDE,
                personne=None,
                detail="Le détail reste lisible.",
            )
    with pytest.raises(AjoutJournalRefuse):
        with session_bd() as session:
            ajouter(
                session,
                horloge,
                action="refusee",
                objet="Comptes",
                personne=None,
                personne_nom=SECRET_SONDE,
                detail="Le détail reste lisible.",
            )
    with session_bd() as session:
        apres = session.scalar(select(func.count()).select_from(JournalEntree)) or 0
        textes = [
            f"{entree.detail} {entree.objet_libelle} {entree.personne_nom}"
            for entree in session.scalars(select(JournalEntree))
        ]
    assert apres == avant
    assert all(SECRET_SONDE not in texte for texte in textes)

    with session_bd() as session:
        ajoutee = ajouter(
            session,
            horloge,
            action="preuve_refusee",
            objet="Camille Martin",
            personne=None,
            detail="La preuve d'identité a été refusée. Secret de connexion exigé.",
        )
        assert ajoutee.detail.startswith("La preuve")
        assert ajoutee.niveau_preuve == libelle("preuve.reel_non_verifie")


def test_csrf_anonyme_consomme_apres_usage(client: TestClient) -> None:
    jeton = csrf_accueil(client)
    premier = client.post(
        "/api/amorcage",
        json={
            "nom_affiche": "Camille Martin",
            "identifiant": "camille@rackloom.demo.invalid",
            "secret_connexion": SECRET_ADMIN,
            "confirmation_secret": SECRET_ADMIN,
        },
        headers={"X-Jeton-CSRF": jeton},
    )
    assert premier.status_code == 200, premier.text
    rejeu = client.post(
        "/api/connexion",
        json={"identifiant": "camille@rackloom.demo.invalid", "secret_connexion": SECRET_ADMIN},
        headers={"X-Jeton-CSRF": jeton},
    )
    assert rejeu.status_code == 403
    assert rejeu.json()["motif"] == MOTIF_CSRF
    assert jeton not in rejeu.text
    assert SECRET_ADMIN not in rejeu.text

    jeton_connexion = csrf_accueil(client)
    connexion = client.post(
        "/api/connexion",
        json={"identifiant": "camille@rackloom.demo.invalid", "secret_connexion": SECRET_ADMIN},
        headers={"X-Jeton-CSRF": jeton_connexion},
    )
    assert connexion.status_code == 200, connexion.text
    client.post("/api/deconnexion", headers=entete_csrf(client))
    rejeu_connexion = client.post(
        "/api/connexion",
        json={"identifiant": "camille@rackloom.demo.invalid", "secret_connexion": SECRET_ADMIN},
        headers={"X-Jeton-CSRF": jeton_connexion},
    )
    assert rejeu_connexion.status_code == 403
    assert rejeu_connexion.json()["motif"] == MOTIF_CSRF


def test_csrf_anonyme_consomme_meme_si_la_connexion_echoue(client: TestClient) -> None:
    amorcer(client)
    jeton = csrf_accueil(client)
    echec = client.post(
        "/api/connexion",
        json={"identifiant": "camille@rackloom.demo.invalid", "secret_connexion": "mauvais-secret"},
        headers={"X-Jeton-CSRF": jeton},
    )
    assert echec.status_code == 401
    rejeu = client.post(
        "/api/connexion",
        json={"identifiant": "camille@rackloom.demo.invalid", "secret_connexion": SECRET_ADMIN},
        headers={"X-Jeton-CSRF": jeton},
    )
    assert rejeu.status_code == 403
    assert rejeu.json()["motif"] == MOTIF_CSRF
    nouveau = csrf_accueil(client)
    reprise = client.post(
        "/api/connexion",
        json={"identifiant": "camille@rackloom.demo.invalid", "secret_connexion": SECRET_ADMIN},
        headers={"X-Jeton-CSRF": nouveau},
    )
    assert reprise.status_code == 200, reprise.text


def test_csrf_anonyme_expire_apres_quinze_minutes(client: TestClient, horloge: HorlogeFigee) -> None:
    amorcer(client)
    jeton = csrf_accueil(client)
    horloge.avancer(timedelta(minutes=16))
    expire = client.post(
        "/api/connexion",
        json={"identifiant": "camille@rackloom.demo.invalid", "secret_connexion": SECRET_ADMIN},
        headers={"X-Jeton-CSRF": jeton},
    )
    assert expire.status_code == 403
    assert expire.json()["motif"] == MOTIF_CSRF
    assert jeton not in expire.text
    frais = csrf_accueil(client)
    connexion = client.post(
        "/api/connexion",
        json={"identifiant": "camille@rackloom.demo.invalid", "secret_connexion": SECRET_ADMIN},
        headers={"X-Jeton-CSRF": frais},
    )
    assert connexion.status_code == 200, connexion.text


def test_ecriture_hors_perimetre_sans_role_objet_inexistant(client: TestClient) -> None:
    reference = _preparer_sans_role(client)
    connecter(client, "sans@rackloom.demo.invalid", SECRET_AUTRE)
    creation = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Interdit",
            "identifiant": "interdit@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    _affirmer_objet_inexistant(creation)
    attribution = client.post(
        f"/api/comptes/{reference}/roles",
        json={"role": "Auditeur", "portee": "globale", "secret_connexion": SECRET_AUTRE},
        headers=entete_csrf(client),
    )
    _affirmer_objet_inexistant(attribution)
    retrait = client.post(
        f"/api/comptes/{reference}/retrait",
        json={"secret_connexion": SECRET_AUTRE},
        headers=entete_csrf(client),
    )
    _affirmer_objet_inexistant(retrait)
    demonstration = client.post(
        "/api/demonstration/activation",
        json={"secret_connexion": SECRET_AUTRE},
        headers=entete_csrf(client),
    )
    _affirmer_objet_inexistant(demonstration)
    journal_interdit = client.delete("/api/journal", headers=entete_csrf(client))
    _affirmer_objet_inexistant(journal_interdit)
    client.post("/api/deconnexion", headers=entete_csrf(client))
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    refusees = _actions_refusees(client, "Sans Role")
    assert len(refusees) >= 5
    assert SECRET_AUTRE not in client.get("/api/journal").text


def test_ecriture_hors_perimetre_membre_objet_inexistant(client: TestClient) -> None:
    reference = _preparer_membre(client)
    connecter(client, IDENTIFIANT_MEMBRE, SECRET_AUTRE)
    creation = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Interdit",
            "identifiant": "interdit.membre@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    _affirmer_objet_inexistant(creation)
    attribution = client.post(
        f"/api/comptes/{reference}/roles",
        json={"role": "Auditeur", "portee": "globale", "secret_connexion": SECRET_AUTRE},
        headers=entete_csrf(client),
    )
    _affirmer_objet_inexistant(attribution)
    demonstration = client.post(
        "/api/demonstration/activation",
        json={"secret_connexion": SECRET_AUTRE},
        headers=entete_csrf(client),
    )
    _affirmer_objet_inexistant(demonstration)
    client.post("/api/deconnexion", headers=entete_csrf(client))
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    refusees = _actions_refusees(client, NOM_MEMBRE)
    assert len(refusees) >= 3


def test_auditeur_ecriture_comptes_objet_inexistant_journal_et_demo_explicites(
    client: TestClient,
) -> None:
    reference = _preparer_auditeur(client)
    connecter(client, "alex@rackloom.demo.invalid", SECRET_AUTRE)
    creation = client.post(
        "/api/comptes",
        json={
            "nom_affiche": "Interdit",
            "identifiant": "interdit.audit@rackloom.demo.invalid",
            "secret_connexion": SECRET_AUTRE,
            "confirmation_secret": SECRET_AUTRE,
        },
        headers=entete_csrf(client),
    )
    _affirmer_objet_inexistant(creation)
    attribution = client.post(
        f"/api/comptes/{reference}/roles",
        json={"role": "Auditeur", "portee": "globale", "secret_connexion": SECRET_AUTRE},
        headers=entete_csrf(client),
    )
    _affirmer_objet_inexistant(attribution)
    journal = client.get("/api/journal")
    assert journal.status_code == 200
    reference_entree = journal.json()["entrees"][0]["reference"]
    interdit = client.delete(f"/api/journal/{reference_entree}", headers=entete_csrf(client))
    assert interdit.status_code == 403
    assert interdit.json()["motif"] == "Le journal est en ajout seul."
    demonstration = client.post(
        "/api/demonstration/activation",
        json={"secret_connexion": SECRET_AUTRE},
        headers=entete_csrf(client),
    )
    assert demonstration.status_code == 403
    assert "administrateur de plateforme" in demonstration.json()["motif"].lower()
    refusees = _actions_refusees(client, "Alex Martin")
    assert refusees


def test_truncate_journal_bloque_avec_droits_de_production(client: TestClient) -> None:
    amorcer(client)
    with moteur().connect() as connexion:
        avant = int(connexion.execute(text("SELECT count(*) FROM journal_entree")).scalar() or 0)
    assert avant >= 1
    with pytest.raises(Exception):
        with moteur().begin() as connexion:
            connexion.execute(text("TRUNCATE journal_entree"))
    with moteur().connect() as connexion:
        apres = int(connexion.execute(text("SELECT count(*) FROM journal_entree")).scalar() or 0)
        premiere = connexion.execute(
            text("SELECT action_libelle FROM journal_entree ORDER BY horodatage LIMIT 1")
        ).scalar()
    assert apres == avant
    assert premiere == "création du premier compte"


def test_lecture_anonyme_demonstration_sans_action_bandeau_lisible(
    client: TestClient, integrations
) -> None:
    anonyme_inactif = client.get("/api/demonstration")
    assert anonyme_inactif.status_code == 200
    corps = anonyme_inactif.json()
    assert corps["actions_offertes"] == []
    assert "Activer le mode démonstration" not in anonyme_inactif.text
    assert "Désactiver le mode démonstration" not in anonyme_inactif.text

    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    active = client.post(
        "/api/demonstration/activation",
        json={"secret_connexion": SECRET_ADMIN},
        headers=entete_csrf(client),
    )
    assert active.status_code == 200, active.text
    admin = client.get("/api/demonstration").json()
    assert [a["libelle"] for a in admin["actions_offertes"]] == ["Désactiver le mode démonstration"]
    client.post("/api/deconnexion", headers=entete_csrf(client))

    anonyme_actif = client.get("/api/demonstration")
    assert anonyme_actif.status_code == 200
    corps_actif = anonyme_actif.json()
    assert corps_actif["actions_offertes"] == []
    assert corps_actif["bandeau_demonstration"]["libelle"] == "Mode démonstration actif"
    accueil = client.get("/api/accueil").json()
    assert accueil["bandeau_demonstration"]["libelle"] == "Mode démonstration actif"
    assert "Activer le mode démonstration" not in anonyme_actif.text
    assert integrations is not None


def test_journal_qui_doit_agir_est_le_lecteur_et_offre_filtrer(client: TestClient) -> None:
    _preparer_auditeur(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    journal_admin = client.get("/api/journal")
    assert journal_admin.status_code == 200
    corps_admin = journal_admin.json()
    assert corps_admin["qui_doit_agir"] == "Camille Martin"
    assert corps_admin["qui_doit_agir"] != "Auditeur"
    assert corps_admin["action_suivante"] == "Filtrer, ou ouvrir le détail d'une entrée"
    assert corps_admin["action_suivante"] != "Auditeur"
    libelles = [action["libelle"] for action in corps_admin["actions_offertes"]]
    assert libelles == ["Filtrer", "Voir le détail"]
    assert "Journal d'audit" not in [
        action["libelle"] for action in corps_admin["actions_offertes"] if action["cle"] == "filtrer"
    ]
    cles = [action["cle"] for action in corps_admin["actions_offertes"]]
    assert cles.count("filtrer") == 1
    for interdite in (
        "Se déconnecter",
        "Créer un compte",
        "Attribuer un rôle",
        "Retirer un rôle",
        "Premiers pas",
        "Projets",
        "Journal d'audit",
        "Activer le mode démonstration",
        "Désactiver le mode démonstration",
    ):
        assert interdite not in libelles
    for entree in corps_admin["entrees"]:
        assert entree["niveau_preuve"]
        assert entree["qui_doit_agir"] == "Camille Martin"
        assert [action["libelle"] for action in entree["actions_offertes"]] == ["Voir le détail"]
        detail = client.get(f"/api/journal/{entree['reference']}").json()
        assert detail["qui_doit_agir"] == "Camille Martin"
        assert detail["niveau_preuve"] == entree["niveau_preuve"]
        assert detail["objet"]

    client.post("/api/deconnexion", headers=entete_csrf(client))
    connecter(client, "alex@rackloom.demo.invalid", SECRET_AUTRE)
    journal_audit = client.get("/api/journal").json()
    assert journal_audit["qui_doit_agir"] == "Alex Martin"
    assert journal_audit["action_suivante"] == "Filtrer, ou ouvrir le détail d'une entrée"
    libelles_audit = [action["libelle"] for action in journal_audit["actions_offertes"]]
    assert libelles_audit == ["Filtrer", "Voir le détail"]
    assert "Se déconnecter" not in libelles_audit
    for entree in journal_audit["entrees"]:
        assert [action["libelle"] for action in entree["actions_offertes"]] == ["Voir le détail"]


def test_identifiants_operation_interdictions_journal_uniques(client: TestClient) -> None:
    schema = client.app.openapi()
    identifiants: list[str] = []
    for chemin, methodes in schema["paths"].items():
        if not chemin.startswith("/api/journal"):
            continue
        for methode, operation in methodes.items():
            if methode in {"put", "patch", "delete"}:
                identifiants.append(operation["operationId"])
    assert len(identifiants) == 6
    assert len(set(identifiants)) == 6
