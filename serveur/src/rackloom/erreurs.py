"""Enveloppe d'erreur lisible. Aucun secret, aucun code interne à l'écran."""

from __future__ import annotations

from dataclasses import dataclass

from rackloom.catalogue import libelle


@dataclass
class ErreurMetier(Exception):
    motif: str
    qui_doit_agir: str
    action_suivante: str
    statut: int
    journaliser_refus: bool = False

    def enveloppe(self) -> dict[str, str]:
        return {
            "motif": self.motif,
            "qui_doit_agir": self.qui_doit_agir,
            "action_suivante": self.action_suivante,
        }


def objet_inexistant() -> ErreurMetier:
    return ErreurMetier(
        motif=libelle("motif.objet_inexistant"),
        qui_doit_agir=libelle("acteur.personne"),
        action_suivante=libelle("suite.revenir_perimetre"),
        statut=404,
    )


def session_absente() -> ErreurMetier:
    return ErreurMetier(
        motif=libelle("session.exigee"),
        qui_doit_agir=libelle("acteur.personne"),
        action_suivante=libelle("suite.se_connecter"),
        statut=401,
    )


def session_expiree() -> ErreurMetier:
    return ErreurMetier(
        motif=libelle("motif.session_expiree"),
        qui_doit_agir=libelle("acteur.personne"),
        action_suivante=libelle("suite.se_reconnecter"),
        statut=401,
    )


def droit_insuffisant(*, auditeur: bool = False) -> ErreurMetier:
    return ErreurMetier(
        motif=libelle("motif.auditeur_lecture") if auditeur else libelle("motif.droit_insuffisant"),
        qui_doit_agir=libelle("acteur.administrateur"),
        action_suivante=libelle("suite.s_adresser_admin"),
        statut=403,
        journaliser_refus=True,
    )


class AjoutJournalRefuse(ErreurMetier):
    """L'ajout est refusé avant écriture. La transaction ne doit rien conserver."""
