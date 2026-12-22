"""Sessions locales. Expiration après inactivité, politique serveur."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from rackloom.configuration import Configuration
from rackloom.erreurs import session_absente, session_expiree
from rackloom.horloge import Horloge
from rackloom.modeles import JetonCsrfAnonyme, Personne, SessionAuth
from rackloom.secrets import enregistrer_valeur_secrete, hasher_jeton, jetons_egaux, nouveau_jeton

COOKIE_SESSION = "rackloom_session"
COOKIE_CSRF = "rackloom_csrf"
ENTETE_CSRF = "x-jeton-csrf"


def emettre_csrf_anonyme(session: Session, horloge: Horloge) -> str:
    jeton = nouveau_jeton()
    enregistrer_valeur_secrete(jeton)
    session.add(
        JetonCsrfAnonyme(
            id=uuid.uuid4(),
            jeton_hash=hasher_jeton(jeton),
            cree_le=horloge.maintenant(),
            consomme_le=None,
        )
    )
    session.flush()
    return jeton


def csrf_anonyme_valide(
    session: Session,
    horloge: Horloge,
    configuration: Configuration,
    jeton: str | None,
) -> bool:
    if not jeton:
        return False
    enregistrer_valeur_secrete(jeton)
    ligne = session.scalar(
        select(JetonCsrfAnonyme).where(JetonCsrfAnonyme.jeton_hash == hasher_jeton(jeton))
    )
    if ligne is None or ligne.consomme_le is not None:
        return False
    limite = timedelta(minutes=configuration.csrf_anonyme_minutes)
    return horloge.maintenant() - ligne.cree_le < limite


def consommer_csrf_anonyme(
    session: Session,
    horloge: Horloge,
    configuration: Configuration,
    jeton: str | None,
) -> bool:
    """Accepte le jeton une seule fois, s'il n'est ni inconnu, ni expiré, ni déjà consommé."""
    if not jeton:
        return False
    enregistrer_valeur_secrete(jeton)
    maintenant = horloge.maintenant()
    limite = maintenant - timedelta(minutes=configuration.csrf_anonyme_minutes)
    resultat = session.execute(
        text(
            """
            UPDATE jeton_csrf_anonyme
            SET consomme_le = :maintenant
            WHERE jeton_hash = :empreinte
              AND consomme_le IS NULL
              AND cree_le > :limite
            RETURNING id
            """
        ),
        {
            "maintenant": maintenant,
            "empreinte": hasher_jeton(jeton),
            "limite": limite,
        },
    )
    ligne = resultat.first()
    session.flush()
    return ligne is not None


def ouvrir(
    session: Session,
    horloge: Horloge,
    personne: Personne,
) -> tuple[str, str, SessionAuth]:
    jeton = nouveau_jeton()
    csrf = nouveau_jeton()
    enregistrer_valeur_secrete(jeton)
    enregistrer_valeur_secrete(csrf)
    maintenant = horloge.maintenant()
    ligne = SessionAuth(
        id=uuid.uuid4(),
        jeton_hash=hasher_jeton(jeton),
        csrf_hash=hasher_jeton(csrf),
        personne_id=personne.id,
        cree_le=maintenant,
        derniere_activite=maintenant,
        close_le=None,
    )
    session.add(ligne)
    session.flush()
    return jeton, csrf, ligne


def charger_personne(session: Session, personne_id: uuid.UUID) -> Personne | None:
    return session.scalar(
        select(Personne)
        .options(selectinload(Personne.roles), selectinload(Personne.roles_projet))
        .where(Personne.id == personne_id)
    )


def lire_session(
    session: Session,
    horloge: Horloge,
    configuration: Configuration,
    jeton: str | None,
    *,
    toucher: bool = True,
) -> tuple[SessionAuth, Personne]:
    if not jeton:
        raise session_absente()
    enregistrer_valeur_secrete(jeton)
    ligne = session.scalar(select(SessionAuth).where(SessionAuth.jeton_hash == hasher_jeton(jeton)))
    if ligne is None or ligne.close_le is not None:
        raise session_absente()
    limite = timedelta(minutes=configuration.session_inactivite_minutes)
    if horloge.maintenant() - ligne.derniere_activite > limite:
        ligne.close_le = horloge.maintenant()
        session.flush()
        raise session_expiree()
    personne = charger_personne(session, ligne.personne_id)
    if personne is None or personne.etat != "actif":
        ligne.close_le = horloge.maintenant()
        session.flush()
        raise session_absente()
    if toucher:
        ligne.derniere_activite = horloge.maintenant()
        session.flush()
    return ligne, personne


def csrf_session_valide(ligne: SessionAuth, jeton: str | None) -> bool:
    if not jeton:
        return False
    enregistrer_valeur_secrete(jeton)
    return jetons_egaux(ligne.csrf_hash, jeton)


def fermer(session: Session, horloge: Horloge, ligne: SessionAuth) -> None:
    ligne.close_le = horloge.maintenant()
    session.flush()


def fermer_toutes(session: Session, horloge: Horloge, personne_id: uuid.UUID) -> None:
    lignes = session.scalars(
        select(SessionAuth).where(
            SessionAuth.personne_id == personne_id,
            SessionAuth.close_le.is_(None),
        )
    )
    maintenant = horloge.maintenant()
    for ligne in lignes:
        ligne.close_le = maintenant
    session.flush()
