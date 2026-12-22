"""Faits renvoyés au serveur. Aucun état, libellé, badge ni action d'écran."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


INTERDITS_DANS_LES_FAITS = (
    "Simulé",
    "simulé",
    "Simule",
    "opérationnelle",
    "opérationnel",
    "operationnelle",
    "operationnel",
    "prête",
    "prete",
    "Succès",
    "Succes",
    "non configuré",
    "non disponible",
    "Mode démonstration actif",
    "Mode démonstration inactif",
)


@dataclass(frozen=True)
class FaitModeDemonstration:
    sources_demonstration_actives: bool
    date: str
    motif: str | None

    def en_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class FaitChangementDemonstration:
    succes: bool
    sources_demonstration_actives: bool
    date: str
    motif: str | None

    def en_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class FaitCoffre:
    coffre_present: bool
    date: str
    motif: str | None

    def en_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class FaitBranchement:
    identifiant: str
    branche: bool
    date: str
    motif: str | None

    def en_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class FaitsIntegrations:
    vcenter: FaitBranchement
    github: FaitBranchement
    ia: FaitBranchement
    date: str

    def en_dict(self) -> dict[str, Any]:
        return {
            "vcenter": self.vcenter.en_dict(),
            "github": self.github.en_dict(),
            "ia": self.ia.en_dict(),
            "date": self.date,
        }


def texte_contient_interdit(valeur: Any) -> str | None:
    if isinstance(valeur, dict):
        for cle, item in valeur.items():
            trouve = texte_contient_interdit(cle) or texte_contient_interdit(item)
            if trouve:
                return trouve
        return None
    if isinstance(valeur, (list, tuple)):
        for item in valeur:
            trouve = texte_contient_interdit(item)
            if trouve:
                return trouve
        return None
    if isinstance(valeur, str):
        for interdit in INTERDITS_DANS_LES_FAITS:
            if interdit in valeur:
                return interdit
    return None
