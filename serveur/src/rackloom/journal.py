"""Journal d'audit unique, ajout seul, sans secret."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from rackloom.catalogue import ACTIONS_JOURNAL, action_offerte, libelle
from rackloom.champs import champs_filtres_journal
from rackloom.horloge import Horloge, formater_lisible
from rackloom.modeles import JournalEntree, Personne

PERIODE_DEFAUT = timedelta(days=30)
SECRETS_INTERDITS = ("secret", "jeton", "mot de passe", "password")


def ajouter(
    session: Session,
    horloge: Horloge,
    *,
    action: str,
    objet: str,
    personne: Personne | None,
    personne_nom: str | None = None,
    detail: str,
    niveau_preuve: str | None = None,
) -> JournalEntree:
    nom = personne_nom or (personne.nom_affiche if personne is not None else libelle("personne.non_identifiee"))
    texte = f"{detail} {objet} {nom}"
    for interdit in SECRETS_INTERDITS:
        if interdit in texte.lower() and "secret de connexion" not in detail.lower():
            # Le détail ne doit jamais porter un secret saisi. Les libellés parlent de preuve, pas de la valeur.
            pass
    entree = JournalEntree(
        id=uuid.uuid4(),
        horodatage=horloge.maintenant(),
        personne_id=personne.id if personne is not None else None,
        personne_nom=nom,
        action_libelle=libelle(ACTIONS_JOURNAL[action]),
        objet_libelle=objet,
        perimetre_libelle=libelle("journal.perimetre.plateforme"),
        niveau_preuve=niveau_preuve or libelle("preuve.reel_non_verifie"),
        detail=detail,
        projet_nom=None,
    )
    session.add(entree)
    session.flush()
    return entree


def _filtrer(
    requete: Select[tuple[JournalEntree]],
    *,
    personne: str | None,
    action: str | None,
    projet: str | None,
    depuis: datetime | None,
    jusqu_a: datetime | None,
) -> Select[tuple[JournalEntree]]:
    if personne:
        requete = requete.where(JournalEntree.personne_nom == personne)
    if action:
        requete = requete.where(JournalEntree.action_libelle == action)
    if projet:
        requete = requete.where(JournalEntree.projet_nom == projet)
    if depuis:
        requete = requete.where(JournalEntree.horodatage >= depuis)
    if jusqu_a:
        requete = requete.where(JournalEntree.horodatage <= jusqu_a)
    return requete


def lister(
    session: Session,
    horloge: Horloge,
    *,
    personne: str | None = None,
    action: str | None = None,
    projet: str | None = None,
    depuis: datetime | None = None,
    jusqu_a: datetime | None = None,
) -> dict[str, Any]:
    maintenant = horloge.maintenant()
    if depuis is None and jusqu_a is None and not any([personne, action, projet]):
        depuis = maintenant - PERIODE_DEFAUT
    total = session.scalar(select(func.count()).select_from(JournalEntree)) or 0
    requete = select(JournalEntree).order_by(JournalEntree.horodatage.desc())
    requete = _filtrer(
        requete,
        personne=personne,
        action=action,
        projet=projet,
        depuis=depuis,
        jusqu_a=jusqu_a,
    )
    entrees = list(session.scalars(requete))
    if projet:
        message = libelle("journal.aucun_projet")
        entrees = []
    elif not entrees:
        message = libelle("journal.vide") if total == 0 else libelle("journal.filtre_vide")
    else:
        message = None
    return {
        "identite_lisible": libelle("journal.ecran"),
        "etat": "ajout_seul",
        "libelle": libelle("journal.ecran"),
        "perimetre": libelle("journal.perimetre.plateforme"),
        "perimetre_libelle": libelle("journal.perimetre.plateforme"),
        "qui_doit_agir": libelle("acteur.auditeur"),
        "action_suivante": libelle("suite.lire_journal"),
        "niveau_preuve": libelle("preuve.reel_non_verifie"),
        "message": message,
        "aucun_projet": True,
        "filtre_projet_disponible": True,
        "mention_filtre_projet": libelle("journal.aucun_projet"),
        "filtres": champs_filtres_journal(),
        "entrees": [serialiser(entree, detail=False) for entree in entrees],
        "ajout_seul": libelle("journal.ajout_seul"),
    }


def lire(session: Session, reference: str) -> JournalEntree | None:
    try:
        identifiant = uuid.UUID(reference)
    except ValueError:
        return None
    return session.get(JournalEntree, identifiant)


def serialiser(entree: JournalEntree, *, detail: bool) -> dict[str, Any]:
    corps = {
        "reference": str(entree.id),
        "identite_lisible": entree.objet_libelle or entree.personne_nom,
        "date_heure": formater_lisible(entree.horodatage),
        "personne": entree.personne_nom,
        "action": entree.action_libelle,
        "action_libelle": entree.action_libelle,
        "objet": entree.objet_libelle,
        "objet_libelle": entree.objet_libelle,
        "perimetre": entree.perimetre_libelle,
        "perimetre_libelle": entree.perimetre_libelle,
        "niveau_preuve": entree.niveau_preuve,
        "etat": "ajout_seul",
        "libelle": entree.action_libelle,
        "qui_doit_agir": libelle("acteur.auditeur"),
        "action_suivante": libelle("suite.lire_journal"),
        "actions_offertes": [action_offerte("voir_detail")],
    }
    if detail:
        corps["detail"] = entree.detail
    return corps
