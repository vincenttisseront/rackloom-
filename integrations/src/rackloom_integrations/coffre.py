"""Coffre de test isolé du worktree. Aucun secret n'est renvoyé."""

from __future__ import annotations

import os
import stat
from pathlib import Path

from rackloom_integrations.chemins import (
    chemin_cles,
    chemin_coffre,
    chemins_se_chevauchent,
    identite_worktree,
)
from rackloom_integrations.faits import FaitCoffre
from rackloom_integrations.horloge import Horloge, HorlogeSysteme, formater
from rackloom_integrations.verrou import verrou_exclusif


MARQUEUR = "present"
IDENTITE = "identite-worktree"
NOM_CLE = "protection"
MOTIF_ABSENT = "Le coffre de test de ce worktree est absent."
MOTIF_ISOLEMENT = "Le coffre de test n'est pas isolé pour ce worktree."
MOTIF_CLES = "Les clés de protection doivent vivre hors du coffre."
MOTIF_INIT = "Le coffre de test n'a pas pu être initialisé."
MOTIF_LECTURE = "Le coffre de test n'a pas pu être lu."


class CoffreTest:
    def __init__(
        self,
        coffre: Path | None = None,
        cles: Path | None = None,
        horloge: Horloge | None = None,
        identite: str | None = None,
    ) -> None:
        self._coffre = coffre if coffre is not None else chemin_coffre()
        self._cles = cles if cles is not None else chemin_cles()
        self._horloge = horloge if horloge is not None else HorlogeSysteme()
        self._identite = identite if identite is not None else identite_worktree()

    def initialiser(self) -> FaitCoffre:
        date = formater(self._horloge.maintenant())
        motif_chemins = self._motif_chemins()
        if motif_chemins:
            return FaitCoffre(coffre_present=False, date=date, motif=motif_chemins)
        try:
            with verrou_exclusif(self._chemin_verrou()):
                identite_existante = self._lire_identite()
                if identite_existante is not None and identite_existante != self._identite:
                    raise IdentiteRefusee(MOTIF_ISOLEMENT)
                self._preparer_repertoires()
                self._ecrire_identite()
                self._assurer_cle()
                self._assurer_magasin_vide()
                self._ecrire_marqueur()
        except IdentiteRefusee:
            return FaitCoffre(coffre_present=False, date=date, motif=MOTIF_ISOLEMENT)
        except OSError:
            return FaitCoffre(coffre_present=False, date=date, motif=MOTIF_INIT)
        return self.lire()

    def lire(self) -> FaitCoffre:
        date = formater(self._horloge.maintenant())
        motif_chemins = self._motif_chemins()
        if motif_chemins:
            return FaitCoffre(coffre_present=False, date=date, motif=motif_chemins)
        try:
            with verrou_exclusif(self._chemin_verrou()):
                if not self._coffre.is_dir():
                    return FaitCoffre(coffre_present=False, date=date, motif=MOTIF_ABSENT)
                identite = self._lire_identite()
                if identite is None:
                    return FaitCoffre(coffre_present=False, date=date, motif=MOTIF_ABSENT)
                if identite != self._identite:
                    return FaitCoffre(coffre_present=False, date=date, motif=MOTIF_ISOLEMENT)
                marqueur = self._coffre / MARQUEUR
                if not marqueur.is_file():
                    return FaitCoffre(coffre_present=False, date=date, motif=MOTIF_ABSENT)
                if not (self._cles / NOM_CLE).is_file():
                    return FaitCoffre(coffre_present=False, date=date, motif=MOTIF_ABSENT)
        except OSError:
            return FaitCoffre(coffre_present=False, date=date, motif=MOTIF_LECTURE)
        return FaitCoffre(coffre_present=True, date=date, motif=None)

    def _motif_chemins(self) -> str | None:
        if chemins_se_chevauchent(self._coffre, self._cles):
            return MOTIF_CLES
        return None

    def _chemin_verrou(self) -> Path:
        return self._coffre.parent / "coffre.verrou"

    def _preparer_repertoires(self) -> None:
        self._coffre.mkdir(parents=True, exist_ok=True)
        self._cles.mkdir(parents=True, exist_ok=True)
        os.chmod(self._coffre, stat.S_IRWXU)
        os.chmod(self._cles, stat.S_IRWXU)

    def _ecrire_identite(self) -> None:
        cible = self._coffre / IDENTITE
        if cible.exists():
            actuel = cible.read_text(encoding="utf-8").strip()
            if actuel != self._identite:
                raise IdentiteRefusee(MOTIF_ISOLEMENT)
            return
        cible.write_text(self._identite + "\n", encoding="utf-8")
        os.chmod(cible, stat.S_IRUSR | stat.S_IWUSR)

    def _lire_identite(self) -> str | None:
        cible = self._coffre / IDENTITE
        if not cible.is_file():
            return None
        return cible.read_text(encoding="utf-8").strip()

    def _assurer_cle(self) -> None:
        cible = self._cles / NOM_CLE
        if cible.is_file():
            return
        # Clé de test locale, hors coffre, jamais journalisée ni renvoyée.
        cible.write_bytes(os.urandom(32))
        os.chmod(cible, stat.S_IRUSR | stat.S_IWUSR)

    def _assurer_magasin_vide(self) -> None:
        magasin = self._coffre / "magasin"
        magasin.mkdir(exist_ok=True)
        os.chmod(magasin, stat.S_IRWXU)

    def _ecrire_marqueur(self) -> None:
        cible = self._coffre / MARQUEUR
        cible.write_text("1\n", encoding="utf-8")
        os.chmod(cible, stat.S_IRUSR | stat.S_IWUSR)


class IdentiteRefusee(Exception):
    def __init__(self, motif: str) -> None:
        super().__init__(motif)
        self.motif = motif
