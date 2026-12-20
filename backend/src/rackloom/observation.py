"""Verdict d'une lecture du parc : seule une lecture réelle et récente vaut « Conforme » ou « Écart » (T04).

Une comparaison attendu / observé ne devient un état de conformité qu'à trois conditions : la lecture existe,
elle est réelle (pas simulée) et elle date de moins de `FRESH_FOR`. Sinon l'élément dit ce qu'il en est :
« Non observé », « Simulé », « Lecture périmée » ou « Observation indisponible ». Les compteurs d'écarts et la
remise en conformité ne s'appuient que sur le verdict « Écart ».
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from . import clock

# Au-delà, une lecture réelle ne décrit plus l'état du parc (même seuil que la découverte SSH, ADR-0024).
FRESH_FOR = timedelta(hours=26)

LABELS = {
    "conform": "Conforme",
    "drift": "Écart",
    "not_observed": "Non observé",
    "stale_read": "Lecture périmée",
    "simulated": "Simulé",
    "unavailable": "Observation indisponible",
}
PROOF_LABELS = {
    "real": "Lecture réelle",
    "lab": "Lecture réelle d'une ressource de labo",
    "simulated": "Simulé : aucune connexion",
    "none": "Aucune lecture",
}
SOURCE_LABELS = {
    "ssh-discovery": "Découverte SSH",
    "simulated": "Lecture simulée",
    "lab": "Fichier de la ressource de labo",
    "vcenter": "Inventaire vCenter",
    "none": "—",
}


def _iso(value: datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value else None


def parse_time(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def verdict(
    compared: str | None,
    *,
    read_at: datetime | None,
    simulated: bool,
    source: str,
    proof: str = "real",
    unavailable: str | None = None,
    not_observed: str | None = None,
) -> dict[str, Any]:
    """État visible d'un élément. `compared` est le résultat brut de la comparaison (« conform » ou « drift »)."""
    now = clock.now()
    hours = int(FRESH_FOR.total_seconds() // 3600)
    if unavailable:
        status, reason, proof, freshness = "unavailable", unavailable, "none", "none"
    elif read_at is None or not_observed:
        status, reason = "not_observed", not_observed or "aucune lecture enregistrée"
        proof, freshness = "none", "none"
    elif simulated:
        status, proof, freshness = "simulated", "simulated", "simulated"
        reason = "lecture simulée : ce qu'un élément conforme renverrait, sans connexion ; ne vaut ni conforme ni écart"
    elif now - read_at > FRESH_FOR:
        status, freshness = "stale_read", "stale"
        reason = (f"dernière lecture réelle de plus de {hours} h : "
                  "ni conforme ni écart tant qu'elle n'est pas relue")
    else:
        status = compared if compared in ("conform", "drift") else "not_observed"
        freshness, reason = "recent", None
        if status == "not_observed":
            reason, proof, freshness = "rien n'a pu être comparé", "none", "none"
    shown = source if (read_at or unavailable) else "none"
    return {
        "status": status,
        "status_label": LABELS[status],
        "reason": reason,
        "read_at": _iso(read_at),
        "stale_since": _iso(read_at + FRESH_FOR) if read_at and freshness == "stale" else None,
        "source": shown,
        "source_label": SOURCE_LABELS.get(shown, shown),
        "proof": proof,
        "proof_label": PROOF_LABELS[proof],
        "freshness": freshness,
        "freshness_label": {
            "recent": f"Récente (moins de {hours} h)",
            "stale": f"Périmée (plus de {hours} h)",
            "simulated": "Sans objet : lecture simulée",
            "none": "Aucune lecture exploitable",
        }[freshness],
        "real_drift": status == "drift",
    }
