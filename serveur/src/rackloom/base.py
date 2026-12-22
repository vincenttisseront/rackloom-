"""Accès PostgreSQL. Aucune transaction n'est un substitut SQLite."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from rackloom.configuration import INTERDIT_SQLITE, Configuration, charger
from rackloom.erreurs import AjoutJournalRefuse, ErreurMetier
from rackloom.modeles import Base

_MOTEUR: Engine | None = None
_FABRIQUE: sessionmaker[Session] | None = None


def moteur(configuration: Configuration | None = None) -> Engine:
    global _MOTEUR, _FABRIQUE
    cfg = configuration or charger()
    if INTERDIT_SQLITE in cfg.base.lower():
        raise RuntimeError("PostgreSQL locale est la seule base autorisée.")
    if _MOTEUR is None:
        _MOTEUR = create_engine(cfg.base, pool_pre_ping=True, future=True)
        _FABRIQUE = sessionmaker(_MOTEUR, expire_on_commit=False, future=True)
    return _MOTEUR


def reinitialiser_moteur() -> None:
    global _MOTEUR, _FABRIQUE
    if _MOTEUR is not None:
        _MOTEUR.dispose()
    _MOTEUR = None
    _FABRIQUE = None


def fabrique() -> sessionmaker[Session]:
    if _FABRIQUE is None:
        moteur()
    assert _FABRIQUE is not None
    return _FABRIQUE


@contextmanager
def session_bd() -> Iterator[Session]:
    session = fabrique()()
    try:
        yield session
        session.commit()
    except AjoutJournalRefuse:
        # Un secret n'entre jamais au journal, même dans une entrée partielle.
        session.rollback()
        raise
    except ErreurMetier:
        # Les refus et échecs journalisés doivent rester même si l'écriture métier est refusée.
        session.commit()
        raise
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def postgres_repond(configuration: Configuration | None = None) -> bool:
    cfg = configuration or charger()
    if INTERDIT_SQLITE in cfg.base.lower():
        return False
    try:
        moteur_local = create_engine(cfg.base, pool_pre_ping=True, future=True)
        with moteur_local.connect() as connexion:
            connexion.execute(text("SELECT 1"))
        moteur_local.dispose()
        return True
    except Exception:
        return False


def creer_schema_pour_tests() -> None:
    Base.metadata.create_all(moteur())
