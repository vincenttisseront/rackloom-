"""Journal d'audit unique, ajout seul, sans secret."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from rackloom.catalogue import ACTIONS_JOURNAL, action_offerte, libelle, periodes_journal
from rackloom.champs import champs_filtres_journal
from rackloom.erreurs import AjoutJournalRefuse, ErreurMetier
from rackloom.horloge import Horloge, formater_lisible
from rackloom.modeles import JournalEntree, Personne
from rackloom.secrets import texte_porte_secret

PERIODE_DEFAUT = timedelta(days=30)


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
    if texte_porte_secret(detail) or texte_porte_secret(objet) or texte_porte_secret(nom):
        raise AjoutJournalRefuse(
            motif=libelle("motif.secret_journal"),
            qui_doit_agir=libelle("acteur.personne"),
            action_suivante=libelle("suite.lire_journal"),
            statut=409,
        )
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


def _debut_jour(instant: datetime) -> datetime:
    return instant.replace(hour=0, minute=0, second=0, microsecond=0)


def resoudre_periode(
    periode: str | None,
    maintenant: datetime,
) -> tuple[datetime | None, datetime | None]:
    if periode is None:
        return None, None
    demande = periode.strip()
    if not demande:
        return None, None
    acceptees = {valeur.casefold(): valeur for valeur in periodes_journal()}
    if demande.casefold() not in acceptees:
        raise ErreurMetier(
            motif=libelle("motif.periode_inconnue"),
            qui_doit_agir=libelle("acteur.personne"),
            action_suivante=libelle("suite.lire_journal"),
            statut=422,
        )
    canon = acceptees[demande.casefold()]
    debut_aujourdhui = _debut_jour(maintenant)
    if canon == libelle("periode.aujourdhui"):
        return debut_aujourdhui, maintenant
    if canon == libelle("periode.hier"):
        debut_hier = debut_aujourdhui - timedelta(days=1)
        fin_hier = debut_aujourdhui - timedelta(microseconds=1)
        return debut_hier, fin_hier
    if canon == libelle("periode.sept_jours"):
        return maintenant - timedelta(days=7), maintenant
    return maintenant - timedelta(days=30), maintenant


def _borner(
    actuel_depuis: datetime | None,
    actuel_jusqu_a: datetime | None,
    periode_depuis: datetime | None,
    periode_jusqu_a: datetime | None,
) -> tuple[datetime | None, datetime | None]:
    depuis = actuel_depuis
    jusqu_a = actuel_jusqu_a
    if periode_depuis is not None:
        depuis = periode_depuis if depuis is None else max(depuis, periode_depuis)
    if periode_jusqu_a is not None:
        jusqu_a = periode_jusqu_a if jusqu_a is None else min(jusqu_a, periode_jusqu_a)
    return depuis, jusqu_a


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
    periode: str | None = None,
    lecteur: Personne | None = None,
) -> dict[str, Any]:
    maintenant = horloge.maintenant()
    periode_depuis, periode_jusqu_a = resoudre_periode(periode, maintenant)
    depuis, jusqu_a = _borner(depuis, jusqu_a, periode_depuis, periode_jusqu_a)
    filtre_periode = bool(periode and periode.strip())
    if depuis is None and jusqu_a is None and not any([personne, action, projet, filtre_periode]):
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
        if filtre_periode or personne or action or depuis or jusqu_a:
            message = libelle("journal.filtre_vide")
        else:
            message = libelle("journal.vide") if total == 0 else libelle("journal.filtre_vide")
    else:
        message = None
    return {
        "identite_lisible": libelle("journal.ecran"),
        "etat": "ajout_seul",
        "libelle": libelle("journal.ecran"),
        "perimetre": libelle("journal.perimetre.plateforme"),
        "perimetre_libelle": libelle("journal.perimetre.plateforme"),
        "qui_doit_agir": _qui_doit_agir(lecteur),
        "action_suivante": libelle("suite.lire_journal"),
        "niveau_preuve": libelle("preuve.reel_non_verifie"),
        "message": message,
        "aucun_projet": True,
        "filtre_projet_disponible": True,
        "mention_filtre_projet": libelle("journal.aucun_projet"),
        "filtres": champs_filtres_journal(),
        "periodes_acceptees": periodes_journal(),
        "entrees": [serialiser(entree, detail=False, lecteur=lecteur) for entree in entrees],
        "ajout_seul": libelle("journal.ajout_seul"),
        "actions_offertes": actions_journal(),
    }


def _qui_doit_agir(lecteur: Personne | None) -> str:
    if lecteur is not None:
        return lecteur.nom_affiche
    return libelle("acteur.personne")


def actions_journal() -> list[dict[str, str]]:
    return [action_offerte("filtrer"), action_offerte("voir_detail")]


def lire(session: Session, reference: str) -> JournalEntree | None:
    try:
        identifiant = uuid.UUID(reference)
    except ValueError:
        return None
    return session.get(JournalEntree, identifiant)


def serialiser(
    entree: JournalEntree,
    *,
    detail: bool,
    lecteur: Personne | None = None,
) -> dict[str, Any]:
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
        "qui_doit_agir": _qui_doit_agir(lecteur),
        "action_suivante": libelle("suite.lire_journal"),
        "actions_offertes": [action_offerte("voir_detail")],
    }
    if detail:
        corps["detail"] = entree.detail
    return corps
