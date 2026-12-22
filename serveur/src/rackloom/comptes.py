"""Comptes locaux, amorçage, rôles globaux. Aucun secret n'est renvoyé."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, selectinload

from rackloom.catalogue import libelle
from rackloom.droits import (
    ROLE_ADMIN,
    ROLE_AUDITEUR,
    compter_admins_actifs,
    role_global_actif,
    roles_actifs,
)
from rackloom.erreurs import ErreurMetier, objet_inexistant
from rackloom.horloge import Horloge
from rackloom.journal import ajouter
from rackloom.modeles import Personne, RoleGlobal
from rackloom.secrets import (
    enregistrer_valeur_secrete,
    hasher_secret,
    secret_acceptable,
    secret_correspond,
)
from rackloom.sessions import charger_personne, fermer_toutes


# Verrou transactionnel d'appliance : un seul amorçage à la fois.
VERROU_AMORCAGE = 1_010_001


def _options_personne():
    return (selectinload(Personne.roles), selectinload(Personne.roles_projet))


def personnes_toutes(session: Session) -> list[Personne]:
    return list(
        session.scalars(select(Personne).options(*_options_personne()).order_by(Personne.nom_affiche))
    )


def compter_personnes(session: Session) -> int:
    return int(session.scalar(select(func.count()).select_from(Personne)) or 0)


def appliance_amorcee(session: Session) -> bool:
    return compter_personnes(session) > 0


def verrouiller_amorcage(session: Session) -> None:
    """Sérialise l'amorçage côté PostgreSQL. Un simple comptage ne suffit pas."""
    session.execute(text("SELECT pg_advisory_xact_lock(:cle)"), {"cle": VERROU_AMORCAGE})
    ligne = session.execute(text("SELECT id FROM reglage_appliance WHERE id = 1 FOR UPDATE")).first()
    if ligne is None:
        session.execute(
            text("INSERT INTO reglage_appliance (id, demonstration_active) VALUES (1, false)")
        )
        session.execute(text("SELECT id FROM reglage_appliance WHERE id = 1 FOR UPDATE"))


def trouver_par_identifiant(session: Session, identifiant: str) -> Personne | None:
    return session.scalar(
        select(Personne)
        .options(*_options_personne())
        .where(Personne.identifiant == identifiant)
    )


def trouver(session: Session, reference: str) -> Personne | None:
    try:
        identifiant = uuid.UUID(reference)
    except ValueError:
        return None
    return charger_personne(session, identifiant)


def _valider_secret(secret: str, confirmation: str) -> None:
    if secret != confirmation:
        raise ErreurMetier(
            motif=libelle("motif.confirmation_differente"),
            qui_doit_agir=libelle("acteur.personne"),
            action_suivante="Saisir à nouveau le secret et sa confirmation.",
            statut=422,
        )
    if not secret_acceptable(secret):
        raise ErreurMetier(
            motif=libelle("motif.secret_faible"),
            qui_doit_agir=libelle("acteur.personne"),
            action_suivante="Saisir un autre secret.",
            statut=422,
        )


def _exiger_champs(**champs: str) -> None:
    for nom, valeur in champs.items():
        if not (valeur or "").strip():
            raise ErreurMetier(
                motif=f"Le champ « {nom} » est manquant.",
                qui_doit_agir=libelle("acteur.personne"),
                action_suivante="Compléter le champ.",
                statut=422,
            )


def creer_premier_compte(
    session: Session,
    horloge: Horloge,
    *,
    nom_affiche: str,
    identifiant: str,
    secret: str,
    confirmation: str,
) -> Personne:
    _exiger_champs(
        **{
            "Nom affiché": nom_affiche,
            "Identifiant de connexion": identifiant,
            "Secret de connexion": secret,
            "Confirmation du secret": confirmation,
        }
    )
    enregistrer_valeur_secrete(secret)
    enregistrer_valeur_secrete(confirmation)
    _valider_secret(secret, confirmation)
    verrouiller_amorcage(session)
    if appliance_amorcee(session):
        raise ErreurMetier(
            motif=libelle("motif.deja_amorcee"),
            qui_doit_agir=libelle("acteur.personne"),
            action_suivante=libelle("suite.se_connecter"),
            statut=409,
        )
    maintenant = horloge.maintenant()
    personne = Personne(
        id=uuid.uuid4(),
        identifiant=identifiant.strip(),
        nom_affiche=nom_affiche.strip(),
        secret_hash=hasher_secret(secret),
        etat="actif",
        cree_le=maintenant,
    )
    session.add(personne)
    session.flush()
    session.add(
        RoleGlobal(
            id=uuid.uuid4(),
            personne_id=personne.id,
            role=ROLE_ADMIN,
            attribue_le=maintenant,
        )
    )
    session.flush()
    personne = charger_personne(session, personne.id)
    assert personne is not None
    ajouter(
        session,
        horloge,
        action="amorcage",
        objet=personne.nom_affiche,
        personne=personne,
        detail="Le compte administrateur de plateforme a été créé.",
    )
    return personne


def authentifier(
    session: Session,
    horloge: Horloge,
    *,
    identifiant: str,
    secret: str,
) -> Personne:
    enregistrer_valeur_secrete(secret)
    personne = trouver_par_identifiant(session, identifiant.strip())
    if personne is None or not secret_correspond(personne.secret_hash, secret):
        ajouter(
            session,
            horloge,
            action="echec_connexion",
            objet=libelle("objet.connexion"),
            personne=None,
            personne_nom=libelle("personne.non_identifiee"),
            detail="La connexion a échoué.",
        )
        raise ErreurMetier(
            motif=libelle("motif.connexion_echouee"),
            qui_doit_agir=libelle("acteur.personne"),
            action_suivante="Vérifier la saisie, ou s'adresser à un administrateur de plateforme.",
            statut=401,
        )
    if personne.etat != "actif":
        ajouter(
            session,
            horloge,
            action="echec_connexion",
            objet=personne.nom_affiche,
            personne=personne,
            detail="Ce compte ne peut plus se connecter.",
        )
        raise ErreurMetier(
            motif=libelle("motif.compte_retire"),
            qui_doit_agir=libelle("acteur.administrateur"),
            action_suivante=libelle("suite.s_adresser_admin"),
            statut=403,
        )
    ajouter(
        session,
        horloge,
        action="connexion",
        objet=personne.nom_affiche,
        personne=personne,
        detail="La connexion a réussi.",
    )
    return personne


def creer_compte(
    session: Session,
    horloge: Horloge,
    acteur: Personne,
    *,
    nom_affiche: str,
    identifiant: str,
    secret: str,
    confirmation: str,
) -> Personne:
    _exiger_champs(
        **{
            "Nom affiché": nom_affiche,
            "Identifiant de connexion": identifiant,
            "Secret de connexion": secret,
            "Confirmation du secret": confirmation,
        }
    )
    enregistrer_valeur_secrete(secret)
    enregistrer_valeur_secrete(confirmation)
    _valider_secret(secret, confirmation)
    existant = trouver_par_identifiant(session, identifiant.strip())
    if existant is not None:
        raise ErreurMetier(
            motif=libelle("motif.identifiant_utilise"),
            qui_doit_agir=libelle("acteur.administrateur"),
            action_suivante="Choisir un autre identifiant, ou ouvrir le compte existant.",
            statut=409,
        )
    personne = Personne(
        id=uuid.uuid4(),
        identifiant=identifiant.strip(),
        nom_affiche=nom_affiche.strip(),
        secret_hash=hasher_secret(secret),
        etat="actif",
        cree_le=horloge.maintenant(),
    )
    session.add(personne)
    session.flush()
    personne = charger_personne(session, personne.id)
    assert personne is not None
    ajouter(
        session,
        horloge,
        action="creation_compte",
        objet=personne.nom_affiche,
        personne=acteur,
        detail="Un compte local a été créé, sans rôle.",
    )
    return personne


def verifier_preuve(
    session: Session,
    horloge: Horloge,
    acteur: Personne,
    secret: str | None,
) -> None:
    enregistrer_valeur_secrete(secret)
    if not secret:
        raise ErreurMetier(
            motif=libelle("motif.preuve_exigee"),
            qui_doit_agir=acteur.nom_affiche,
            action_suivante=libelle("suite.confirmer_identite"),
            statut=403,
        )
    if not secret_correspond(acteur.secret_hash, secret):
        ajouter(
            session,
            horloge,
            action="preuve_refusee",
            objet=acteur.nom_affiche,
            personne=acteur,
            detail="La preuve d'identité a été refusée. L'état est inchangé.",
        )
        raise ErreurMetier(
            motif=libelle("motif.preuve_refusee"),
            qui_doit_agir=acteur.nom_affiche,
            action_suivante=libelle("suite.confirmer_identite"),
            statut=403,
        )


def _admins_actifs(session: Session) -> int:
    return compter_admins_actifs(personnes_toutes(session))


def retirer_compte(
    session: Session,
    horloge: Horloge,
    acteur: Personne,
    cible: Personne,
    secret: str | None,
) -> Personne:
    if cible.etat != "actif":
        raise ErreurMetier(
            motif=libelle("motif.compte_retire"),
            qui_doit_agir=libelle("acteur.administrateur"),
            action_suivante=libelle("suite.lire_historique"),
            statut=409,
        )
    if ROLE_ADMIN in roles_actifs(cible) and _admins_actifs(session) <= 1:
        ajouter(
            session,
            horloge,
            action="refusee",
            objet=cible.nom_affiche,
            personne=acteur,
            detail=libelle("motif.dernier_admin"),
        )
        raise ErreurMetier(
            motif=libelle("motif.dernier_admin"),
            qui_doit_agir=libelle("acteur.administrateur"),
            action_suivante="Attribuer d'abord le rôle à une autre personne, puis retirer.",
            statut=409,
            journaliser_refus=True,
        )
    verifier_preuve(session, horloge, acteur, secret)
    cible.etat = "retire"
    cible.retire_le = horloge.maintenant()
    fermer_toutes(session, horloge, cible.id)
    session.flush()
    ajouter(
        session,
        horloge,
        action="retrait_compte",
        objet=cible.nom_affiche,
        personne=acteur,
        detail="Le compte a été retiré. L'historique reste lisible.",
    )
    rechargee = charger_personne(session, cible.id)
    assert rechargee is not None
    return rechargee


def _normaliser_role(role: str, portee: str) -> tuple[str, str]:
    role_n = role.strip()
    portee_n = (portee or "globale").strip().lower()
    aliases = {
        "administrateur de plateforme": ROLE_ADMIN,
        "administrateur_plateforme": ROLE_ADMIN,
        "auditeur": ROLE_AUDITEUR,
        "auditeur global": ROLE_AUDITEUR,
        "référent": "referent",
        "referent": "referent",
        "opérateur": "operateur",
        "operateur": "operateur",
        "approbateur": "approbateur",
    }
    cle = aliases.get(role_n.lower(), role_n.lower())
    if portee_n in {"globale", "global", "plateforme"}:
        portee_n = "globale"
    elif portee_n in {"projet", "un projet"}:
        portee_n = "projet"
    return cle, portee_n


def _refuser_role_hors_i01(role: str, portee: str) -> None:
    if role in {"operateur", "approbateur"}:
        raise ErreurMetier(
            motif=libelle("motif.operateur_approbateur"),
            qui_doit_agir="Le référent du projet",
            action_suivante="Lire le motif. Aucune attribution de substitution.",
            statut=403,
            journaliser_refus=True,
        )
    if portee != "globale" or role in {"referent"}:
        raise ErreurMetier(
            motif=libelle("motif.role_projet"),
            qui_doit_agir=libelle("acteur.administrateur"),
            action_suivante="Revenir aux rôles globaux, ou lire « Premiers pas ».",
            statut=409,
            journaliser_refus=True,
        )
    if role not in {ROLE_ADMIN, ROLE_AUDITEUR}:
        raise ErreurMetier(
            motif=libelle("motif.role_projet"),
            qui_doit_agir=libelle("acteur.administrateur"),
            action_suivante="Revenir aux rôles globaux, ou lire « Premiers pas ».",
            statut=409,
            journaliser_refus=True,
        )


def attribuer_role(
    session: Session,
    horloge: Horloge,
    acteur: Personne,
    cible: Personne,
    *,
    role: str,
    portee: str,
    secret: str | None,
) -> Personne:
    cle, portee_n = _normaliser_role(role, portee)
    try:
        _refuser_role_hors_i01(cle, portee_n)
    except ErreurMetier as erreur:
        ajouter(
            session,
            horloge,
            action="refusee",
            objet=cible.nom_affiche,
            personne=acteur,
            detail=erreur.motif,
        )
        raise
    if cible.etat != "actif":
        raise objet_inexistant()
    if role_global_actif(cible, cle) is not None:
        raise ErreurMetier(
            motif=libelle("motif.role_deja"),
            qui_doit_agir=libelle("acteur.administrateur"),
            action_suivante="Revenir à la liste des comptes.",
            statut=409,
        )
    verifier_preuve(session, horloge, acteur, secret)
    session.add(
        RoleGlobal(
            id=uuid.uuid4(),
            personne_id=cible.id,
            role=cle,
            attribue_le=horloge.maintenant(),
        )
    )
    session.flush()
    session.expire(cible, ["roles"])
    libelle_role = (
        libelle("role.administrateur_plateforme") if cle == ROLE_ADMIN else libelle("role.auditeur")
    )
    ajouter(
        session,
        horloge,
        action="attribution_role",
        objet=f"{cible.nom_affiche} — {libelle_role}",
        personne=acteur,
        detail="Un rôle global a été attribué.",
    )
    rechargee = charger_personne(session, cible.id)
    assert rechargee is not None
    return rechargee


def retirer_role(
    session: Session,
    horloge: Horloge,
    acteur: Personne,
    cible: Personne,
    *,
    role: str,
    portee: str,
    secret: str | None,
) -> Personne:
    cle, portee_n = _normaliser_role(role, portee)
    try:
        _refuser_role_hors_i01(cle, portee_n)
    except ErreurMetier as erreur:
        ajouter(
            session,
            horloge,
            action="refusee",
            objet=cible.nom_affiche,
            personne=acteur,
            detail=erreur.motif,
        )
        raise
    lien = role_global_actif(cible, cle)
    if lien is None:
        raise ErreurMetier(
            motif=libelle("motif.role_absent"),
            qui_doit_agir=libelle("acteur.administrateur"),
            action_suivante="Revenir à la liste des comptes.",
            statut=409,
        )
    if cle == ROLE_ADMIN and cible.etat == "actif" and _admins_actifs(session) <= 1:
        ajouter(
            session,
            horloge,
            action="refusee",
            objet=cible.nom_affiche,
            personne=acteur,
            detail=libelle("motif.dernier_admin"),
        )
        raise ErreurMetier(
            motif=libelle("motif.dernier_admin"),
            qui_doit_agir=libelle("acteur.administrateur"),
            action_suivante="Attribuer d'abord le rôle à une autre personne, puis retirer.",
            statut=409,
        )
    verifier_preuve(session, horloge, acteur, secret)
    lien.retire_le = horloge.maintenant()
    session.flush()
    session.expire(cible, ["roles"])
    libelle_role = (
        libelle("role.administrateur_plateforme") if cle == ROLE_ADMIN else libelle("role.auditeur")
    )
    ajouter(
        session,
        horloge,
        action="retrait_role",
        objet=f"{cible.nom_affiche} — {libelle_role}",
        personne=acteur,
        detail="Un rôle global a été retiré.",
    )
    rechargee = charger_personne(session, cible.id)
    assert rechargee is not None
    return rechargee


def lister_comptes(session: Session) -> list[Personne]:
    return personnes_toutes(session)


def dernier_admin(session: Session, personne: Personne) -> bool:
    return (
        personne.etat == "actif"
        and ROLE_ADMIN in roles_actifs(personne)
        and _admins_actifs(session) <= 1
    )
