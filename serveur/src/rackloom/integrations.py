"""Lecture des faits d'intégration. Le serveur calcule libellés, badge et bandeau."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from rackloom.configuration import racine_worktree
from rackloom.horloge import Horloge, HorlogeSysteme, formater


@dataclass(frozen=True)
class FaitsDemonstration:
    sources_demonstration_actives: bool
    date: str
    motif: str | None


@dataclass(frozen=True)
class FaitsChangementDemonstration:
    succes: bool
    sources_demonstration_actives: bool
    date: str
    motif: str | None


@dataclass(frozen=True)
class FaitsBranchements:
    vcenter_branche: bool
    github_branche: bool
    ia_branchee: bool
    date: str
    lecture_reussie: bool = True
    vcenter_date: str | None = None
    github_date: str | None = None
    ia_date: str | None = None


class PortIntegrations(Protocol):
    def lire_demonstration(self) -> FaitsDemonstration: ...
    def activer_demonstration(self) -> FaitsChangementDemonstration: ...
    def desactiver_demonstration(self) -> FaitsChangementDemonstration: ...
    def lire_branchements(self) -> FaitsBranchements: ...


def _assurer_chemin_integrations() -> None:
    racine = racine_worktree()
    chemin = str((racine / "integrations" / "src").resolve())
    if chemin not in sys.path:
        sys.path.insert(0, chemin)


class IntegrationsLocales:
    """Appel local de la façade d'intégrations. Aucune sortie réseau externe."""

    def lire_demonstration(self) -> FaitsDemonstration:
        try:
            _assurer_chemin_integrations()
            from rackloom_integrations.facade import lire_mode_demonstration

            brut = lire_mode_demonstration()
            return FaitsDemonstration(
                sources_demonstration_actives=bool(brut.get("sources_demonstration_actives")),
                date=str(brut.get("date") or formater(datetime.now(UTC))),
                motif=brut.get("motif"),
            )
        except Exception:
            return FaitsDemonstration(
                sources_demonstration_actives=False,
                date=formater(datetime.now(UTC)),
                motif="Les sources de démonstration n'ont pas pu être lues.",
            )

    def activer_demonstration(self) -> FaitsChangementDemonstration:
        return self._changer(True)

    def desactiver_demonstration(self) -> FaitsChangementDemonstration:
        return self._changer(False)

    def _changer(self, actives: bool) -> FaitsChangementDemonstration:
        try:
            _assurer_chemin_integrations()
            if actives:
                from rackloom_integrations.facade import activer_sources_demonstration

                brut = activer_sources_demonstration()
            else:
                from rackloom_integrations.facade import desactiver_sources_demonstration

                brut = desactiver_sources_demonstration()
            return FaitsChangementDemonstration(
                succes=bool(brut.get("succes")),
                sources_demonstration_actives=bool(brut.get("sources_demonstration_actives")),
                date=str(brut.get("date") or formater(datetime.now(UTC))),
                motif=brut.get("motif"),
            )
        except Exception:
            return FaitsChangementDemonstration(
                succes=False,
                sources_demonstration_actives=False,
                date=formater(datetime.now(UTC)),
                motif="Les sources de démonstration n'ont pas confirmé le changement.",
            )

    def lire_branchements(self) -> FaitsBranchements:
        try:
            _assurer_chemin_integrations()
            from rackloom_integrations.facade import lire_faits_integrations

            brut: dict[str, Any] = lire_faits_integrations()
            date = str(brut.get("date") or formater(datetime.now(UTC)))
            vcenter = brut.get("vcenter") or {}
            github = brut.get("github") or {}
            ia = brut.get("ia") or {}
            return FaitsBranchements(
                vcenter_branche=bool(vcenter.get("branche")),
                github_branche=bool(github.get("branche")),
                ia_branchee=bool(ia.get("branche")),
                date=date,
                lecture_reussie=True,
                vcenter_date=str(vcenter.get("date") or date),
                github_date=str(github.get("date") or date),
                ia_date=str(ia.get("date") or date),
            )
        except Exception:
            maintenant = formater(datetime.now(UTC))
            return FaitsBranchements(
                vcenter_branche=False,
                github_branche=False,
                ia_branchee=False,
                date=maintenant,
                lecture_reussie=False,
                vcenter_date=maintenant,
                github_date=maintenant,
                ia_date=maintenant,
            )


class IntegrationsMemoire:
    """Double de test : faits seulement."""

    def __init__(self, horloge: Horloge | None = None) -> None:
        self.actives = False
        self.confirmer = True
        self.lecture_branchements_reussie = True
        self._horloge = horloge or HorlogeSysteme()

    def _maintenant(self) -> str:
        return formater(self._horloge.maintenant())

    def lire_demonstration(self) -> FaitsDemonstration:
        return FaitsDemonstration(
            sources_demonstration_actives=self.actives,
            date=self._maintenant(),
            motif=None,
        )

    def activer_demonstration(self) -> FaitsChangementDemonstration:
        if not self.confirmer:
            return FaitsChangementDemonstration(
                succes=False,
                sources_demonstration_actives=self.actives,
                date=self._maintenant(),
                motif="Les sources de démonstration n'ont pas confirmé le changement.",
            )
        self.actives = True
        return FaitsChangementDemonstration(
            succes=True,
            sources_demonstration_actives=True,
            date=self._maintenant(),
            motif=None,
        )

    def desactiver_demonstration(self) -> FaitsChangementDemonstration:
        if not self.confirmer:
            return FaitsChangementDemonstration(
                succes=False,
                sources_demonstration_actives=self.actives,
                date=self._maintenant(),
                motif="Les sources de démonstration n'ont pas confirmé le changement.",
            )
        self.actives = False
        return FaitsChangementDemonstration(
            succes=True,
            sources_demonstration_actives=False,
            date=self._maintenant(),
            motif=None,
        )

    def lire_branchements(self) -> FaitsBranchements:
        date = self._maintenant()
        return FaitsBranchements(
            vcenter_branche=False,
            github_branche=False,
            ia_branchee=False,
            date=date,
            lecture_reussie=self.lecture_branchements_reussie,
            vcenter_date=date,
            github_date=date,
            ia_date=date,
        )


def chemin_integrations_present() -> bool:
    return (racine_worktree() / "integrations" / "src" / "rackloom_integrations").is_dir()
