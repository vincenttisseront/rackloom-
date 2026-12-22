"""Interrupteur des sources de démonstration. Renvoie uniquement des faits."""

from __future__ import annotations

import json
from pathlib import Path

from rackloom_integrations.chemins import chemin_etat_demonstration, identite_worktree
from rackloom_integrations.faits import FaitChangementDemonstration, FaitModeDemonstration
from rackloom_integrations.horloge import Horloge, HorlogeSysteme, formater
from rackloom_integrations.verrou import verrou_exclusif


MOTIF_ILLISIBLE = "L'état des sources de démonstration est illisible."
MOTIF_IDENTITE = "L'état des sources de démonstration n'appartient pas à ce worktree."
MOTIF_ECRITURE = "Le changement des sources de démonstration n'a pas pu être enregistré."
MOTIF_NON_CONFIRME = "Le changement des sources de démonstration n'a pas été confirmé."


class SourcesDemonstration:
    def __init__(
        self,
        chemin: Path | None = None,
        horloge: Horloge | None = None,
        identite: str | None = None,
    ) -> None:
        self._chemin = chemin if chemin is not None else chemin_etat_demonstration()
        self._horloge = horloge if horloge is not None else HorlogeSysteme()
        self._identite = identite if identite is not None else identite_worktree()

    def lire(self) -> FaitModeDemonstration:
        date = formater(self._horloge.maintenant())
        try:
            with verrou_exclusif(self._chemin_verrou()):
                etat = self._charger()
        except FichierIllisible as erreur:
            return FaitModeDemonstration(
                sources_demonstration_actives=False,
                date=date,
                motif=erreur.motif,
            )
        except OSError:
            return FaitModeDemonstration(
                sources_demonstration_actives=False,
                date=date,
                motif=MOTIF_ILLISIBLE,
            )
        if etat is None:
            return FaitModeDemonstration(
                sources_demonstration_actives=False,
                date=date,
                motif=None,
            )
        return FaitModeDemonstration(
            sources_demonstration_actives=bool(etat["sources_demonstration_actives"]),
            date=str(etat["date"]),
            motif=None,
        )

    def activer(self) -> FaitChangementDemonstration:
        return self._changer(True)

    def desactiver(self) -> FaitChangementDemonstration:
        return self._changer(False)

    def _changer(self, actives: bool) -> FaitChangementDemonstration:
        date = formater(self._horloge.maintenant())
        try:
            with verrou_exclusif(self._chemin_verrou()):
                actuel = self._charger()
                if actuel is not None and bool(actuel["sources_demonstration_actives"]) is actives:
                    return FaitChangementDemonstration(
                        succes=True,
                        sources_demonstration_actives=actives,
                        date=str(actuel["date"]),
                        motif=None,
                    )
                self._enregistrer(actives, date)
                confirme = self._charger()
        except FichierIllisible as erreur:
            return FaitChangementDemonstration(
                succes=False,
                sources_demonstration_actives=False,
                date=date,
                motif=erreur.motif,
            )
        except OSError:
            return FaitChangementDemonstration(
                succes=False,
                sources_demonstration_actives=False,
                date=date,
                motif=MOTIF_ECRITURE,
            )
        if confirme is None or bool(confirme["sources_demonstration_actives"]) is not actives:
            relu = False if confirme is None else bool(confirme["sources_demonstration_actives"])
            return FaitChangementDemonstration(
                succes=False,
                sources_demonstration_actives=relu,
                date=date,
                motif=MOTIF_NON_CONFIRME,
            )
        return FaitChangementDemonstration(
            succes=True,
            sources_demonstration_actives=actives,
            date=str(confirme["date"]),
            motif=None,
        )

    def _chemin_verrou(self) -> Path:
        return self._chemin.with_name(self._chemin.name + ".verrou")

    def _charger(self) -> dict[str, object] | None:
        if not self._chemin.exists():
            return None
        try:
            brut = self._chemin.read_text(encoding="utf-8")
            donnees = json.loads(brut)
        except (OSError, UnicodeError, json.JSONDecodeError) as erreur:
            raise FichierIllisible(MOTIF_ILLISIBLE) from erreur
        if not isinstance(donnees, dict):
            raise FichierIllisible(MOTIF_ILLISIBLE)
        if donnees.get("identite_worktree") != self._identite:
            raise FichierIllisible(MOTIF_IDENTITE)
        if "sources_demonstration_actives" not in donnees or "date" not in donnees:
            raise FichierIllisible(MOTIF_ILLISIBLE)
        if not isinstance(donnees["sources_demonstration_actives"], bool):
            raise FichierIllisible(MOTIF_ILLISIBLE)
        if not isinstance(donnees["date"], str) or not donnees["date"]:
            raise FichierIllisible(MOTIF_ILLISIBLE)
        return donnees

    def _enregistrer(self, actives: bool, date: str) -> None:
        self._chemin.parent.mkdir(parents=True, exist_ok=True)
        contenu = {
            "identite_worktree": self._identite,
            "sources_demonstration_actives": actives,
            "date": date,
        }
        temporaire = self._chemin.with_name(self._chemin.name + ".tmp")
        temporaire.write_text(json.dumps(contenu, ensure_ascii=True) + "\n", encoding="utf-8")
        temporaire.replace(self._chemin)


class FichierIllisible(Exception):
    def __init__(self, motif: str) -> None:
        super().__init__(motif)
        self.motif = motif
