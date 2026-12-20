"""Résultat final honnête d'une demande (tranche T02 de l'audit fonctionnel).

« Succès » : toutes les étapes ont été exécutées réellement. « Terminé (simulé) » : au moins une étape de la
demande a été simulée, rien de réel n'a été modifié pour ces étapes. Une demande mixte (une étape réelle, une
étape simulée) reste simulée. La règle vaut pour toutes les natures, création de machines comprise.

Le classement n'est pas un état stocké : il est relu à chaque affichage depuis les étapes enregistrées par le
worker (`job_steps.simulated`). Les demandes anciennes suivent donc la même règle, sans reprise de données, et
la page de détail, les listes, le tableau de bord, les délais, le rapport et les notifications ne peuvent pas
diverger. Module sans dépendance interne : chaque lecteur (vues, indicateurs, rapports, canaux, recherche)
l'importe directement.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from .db import Conn

SIMULATED_LABEL = "Terminé (simulé)"
# Catégories de fin d'exécution, communes à la page de détail et au pilotage.
LABELS = {
    "real": "Succès",
    "simulated": SIMULATED_LABEL,
    "partial": "Succès partiel",
    "failed": "Échec",
}
# Formulation pour une phrase (« CHG-0004 terminée en simulation : … »).
WORDS = {
    "real": "réussie",
    "simulated": "terminée en simulation",
    "partial": "partiellement réussie",
    "failed": "en échec",
}
SIMULATED_NOTE = "Au moins une étape a été simulée : rien de réel n'a été modifié pour ces étapes."


def simulated_sql(change_id_sql: str) -> str:
    """Expression SQL booléenne : la demande désignée a-t-elle au moins une étape simulée ?"""
    return (
        "EXISTS (SELECT 1 FROM job_steps _js JOIN jobs _jj ON _jj.id = _js.job_id "
        f"WHERE _jj.change_id = {change_id_sql} AND _js.simulated)"
    )


def is_simulated(conn: Conn, change_id: UUID) -> bool:
    row = conn.execute(f"SELECT {simulated_sql('%s')} AS simulated", (change_id,)).fetchone()
    return bool(row and row["simulated"])


def simulated_ids(conn: Conn, change_ids: Iterable[UUID]) -> set[UUID]:
    ids = list(change_ids)
    if not ids:
        return set()
    rows = conn.execute(
        "SELECT DISTINCT j.change_id FROM job_steps s JOIN jobs j ON j.id = s.job_id "
        "WHERE j.change_id = ANY(%s) AND s.simulated",
        (ids,),
    ).fetchall()
    return {r["change_id"] for r in rows}


def classify(state: str, simulated: bool) -> str | None:
    """Catégorie de fin : `real`, `simulated`, `partial`, `failed` ; None tant que l'exécution n'est pas finie."""
    if state == "succeeded":
        return "simulated" if simulated else "real"
    if state == "partially_succeeded":
        return "partial"
    if state == "failed":
        return "failed"
    return None


def state_label(state: str, default: str, simulated: bool) -> str:
    """Libellé d'état à afficher : jamais « Succès » pour une demande dont une étape a été simulée."""
    return SIMULATED_LABEL if state == "succeeded" and simulated else default


def change_label(conn: Conn, change: dict[str, Any], default: str) -> str:
    """Libellé d'état d'une demande à citer dans un message, relu avec la règle."""
    return state_label(change["state"], default, change["state"] == "succeeded" and is_simulated(conn, change["id"]))


def steps(conn: Conn, change_id: UUID) -> dict[str, list[dict[str, Any]]]:
    """Étapes enregistrées de la demande, réelles et simulées séparées, dans l'ordre d'exécution."""
    rows = conn.execute(
        "SELECT s.name, s.state, s.simulated, s.finished_at, j.kind AS job_kind, j.id AS job_id "
        "FROM job_steps s JOIN jobs j ON j.id = s.job_id WHERE j.change_id = %s "
        "ORDER BY j.created_at, j.id, s.seq",
        (change_id,),
    ).fetchall()
    out: dict[str, list[dict[str, Any]]] = {"real": [], "simulated": []}
    for r in rows:
        out["simulated" if r["simulated"] else "real"].append(
            {
                "name": r["name"],
                "state": r["state"],
                "job_id": str(r["job_id"]),
                "job_kind": r["job_kind"],
                "finished_at": r["finished_at"].isoformat() if r["finished_at"] else None,
            }
        )
    return out


def success_rate(real: int, failed: int) -> int | None:
    """Taux de réussite réelle, en pourcentage : réussites réelles sur réussites réelles plus échecs.

    Les demandes terminées en simulation n'entrent ni au numérateur ni au dénominateur ; None quand rien de
    réel ne s'est terminé (aucun taux n'est affiché plutôt qu'un 0 % ou un 100 % trompeur)."""
    return round(100 * real / (real + failed)) if real + failed else None
