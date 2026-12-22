"""Faits de branchement I01. Aucune sortie réseau, aucun connecteur réel."""

from __future__ import annotations

from rackloom_integrations.faits import FaitBranchement, FaitsIntegrations
from rackloom_integrations.horloge import Horloge, HorlogeSysteme, formater


MOTIF_VCENTER = "vCenter n'est pas branché."
MOTIF_GITHUB = "GitHub n'est pas branché."
MOTIF_IA = "L'IA n'est pas branchée."


class BranchementsI01:
    def __init__(self, horloge: Horloge | None = None) -> None:
        self._horloge = horloge if horloge is not None else HorlogeSysteme()

    def lire(self) -> FaitsIntegrations:
        date = formater(self._horloge.maintenant())
        return FaitsIntegrations(
            vcenter=FaitBranchement(
                identifiant="vcenter",
                branche=False,
                date=date,
                motif=MOTIF_VCENTER,
            ),
            github=FaitBranchement(
                identifiant="github",
                branche=False,
                date=date,
                motif=MOTIF_GITHUB,
            ),
            ia=FaitBranchement(
                identifiant="ia",
                branche=False,
                date=date,
                motif=MOTIF_IA,
            ),
            date=date,
        )
