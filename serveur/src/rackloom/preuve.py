"""Libellé de date selon le niveau de preuve. « Vérifié le » est réservé au réel vérifié."""

from __future__ import annotations

from datetime import datetime

from rackloom.catalogue import libelle
from rackloom.horloge import formater_verification

NIVEAU_REEL_VERIFIE = "reel_verifie"
NIVEAU_REEL_NON_VERIFIE = "reel_non_verifie"
NIVEAU_SIMULE = "simule"


def normaliser_niveau(niveau_preuve: str) -> str:
    valeur = niveau_preuve.strip().casefold()
    if valeur in {NIVEAU_REEL_VERIFIE, libelle("preuve.reel_verifie").casefold()}:
        return NIVEAU_REEL_VERIFIE
    if valeur in {NIVEAU_SIMULE, libelle("preuve.simule").casefold(), "simulé"}:
        return NIVEAU_SIMULE
    return NIVEAU_REEL_NON_VERIFIE


def libelle_date(niveau_preuve: str, instant: datetime) -> str:
    date = formater_verification(instant)
    niveau = normaliser_niveau(niveau_preuve)
    if niveau == NIVEAU_REEL_VERIFIE:
        return f"{libelle('date.verifie_le')} {date}"
    if niveau == NIVEAU_SIMULE:
        return f"{libelle('date.simule_le')} {date}"
    return f"{libelle('date.releve_le')} {date} {libelle('date.non_verifie')}"
