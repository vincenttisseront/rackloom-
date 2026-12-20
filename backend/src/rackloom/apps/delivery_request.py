"""T09 : ce qu'une demande de livraison contient vraiment, origine par origine.

Une livraison n'a pas de « besoin » au sens d'une demande de machines : la personne choisit une application,
une version, un environnement, un hôte et donne un motif ; tout le reste est observé ou calculé. Ce module
range chaque information sous son origine réelle. Lecture seule ; rien n'est présenté comme saisi par une
personne s'il a été produit automatiquement.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..db import Conn
from . import observe

HUMAN = "Saisi par une personne"
OBSERVED = "Observé"
COMPUTED = "Calculé par Rackloom"
ASSISTANT = "Proposé par l'assistant"

# Valeurs de portage : produites par Rackloom pour faire passer la livraison par le plan et l'approbation.
CARRIER_LABELS = {
    "usage": "Libellé d'usage",
    "lifetime_until": "Échéance technique du dossier",
    "size_tier": "Taille de l'hôte",
}
CARRIER_NOTE = (
    "Ces valeurs de portage sont produites par Rackloom pour faire passer la livraison par le plan et "
    "l'approbation. Personne ne les a saisies ; elles ne modifient ni l'hôte ni sa durée de vie."
)
NOT_EDITABLE = (
    "Une livraison n'a pas de besoin modifiable : pour la changer, préparez une nouvelle livraison depuis la "
    "page de l'application."
)


def _iso(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat(timespec="seconds") if value else None


def _item(label: str, value: Any, origin: str, note: str | None = None,
          at: datetime | None = None) -> dict[str, Any]:
    """`at` : date à laquelle la note se rapporte (« Vérifié le », « Relevée le »), mise en forme par l'écran."""
    return {"label": label, "value": None if value in (None, "") else str(value), "origin": origin, "note": note,
            "at": _iso(at)}


def _human(conn: Conn, release: dict[str, Any], app_slug: str, env: dict[str, Any] | None) -> dict[str, Any]:
    author = conn.execute("SELECT display_name FROM users WHERE id = %s", (release["created_by"],)).fetchone()
    rendered = release["rendered"] or {}
    items = [
        _item("Application", app_slug, HUMAN),
        _item("Version à livrer", f"version {release['app_version']}", HUMAN),
        _item("Environnement", env["name"] if env else None, HUMAN),
        _item("Hôte d'applications", (rendered.get("host") or {}).get("label"), HUMAN),
        _item("Motif", release["reason"], HUMAN),
    ]
    if release.get("rollback_of"):
        back = conn.execute("SELECT app_version FROM app_releases WHERE id = %s", (release["rollback_of"],)).fetchone()
        items.append(_item("Retour arrière", f"vers la livraison de la version {back['app_version']}" if back
                           else "vers une livraison précédente", HUMAN))
    return {"by": author["display_name"] if author else None, "at": _iso(release["created_at"]), "items": items}


def _observed(conn: Conn, release: dict[str, Any], host: dict[str, Any] | None) -> dict[str, Any]:
    items = []
    previous = (conn.execute("SELECT app_version, deployed_at FROM app_releases WHERE id = %s",
                             (release["previous_release_id"],)).fetchone()
                if release.get("previous_release_id") else None)
    if previous:
        items.append(_item("En service avant cette livraison", f"version {previous['app_version']}", OBSERVED,
                           "D'après la dernière livraison enregistrée ; son rendu est conservé comme instantané."))
    else:
        items.append(_item("En service avant cette livraison", "Rien : première livraison dans cet environnement",
                           OBSERVED))
    obs = observe.latest(conn, release["app_id"], release["environment_id"])
    if obs is None:
        items.append(_item("Dernière lecture de l'application", "Jamais observée", OBSERVED))
    else:
        items.append(_item("Dernière lecture de l'application", "Lecture simulée" if obs["simulated"]
                           else "Lecture réelle sur l'hôte", OBSERVED, "Relevée le", obs["observed_at"]))
    if host is not None:
        items.append(_item("État de l'hôte", host["label"], OBSERVED,
                           "Vérifié le" if host["checked_at"] else "Jamais vérifié.", host["checked_at"]))
    simulated = bool(obs and obs["simulated"])
    return {"items": items, "simulated": simulated,
            "note": "Lecture simulée : aucun hôte n'a été interrogé." if simulated else None}


def _assistant(conn: Conn, change: dict[str, Any]) -> dict[str, Any]:
    turns = conn.execute(
        "SELECT m.data, m.created_at FROM chat_messages m JOIN chat_conversations c ON c.id = m.conversation_id "
        "WHERE c.change_id = %s AND m.role = 'assistant' ORDER BY m.id",
        (change["id"],),
    ).fetchall()
    items = []
    for turn in turns:
        for patch in (turn["data"] or {}).get("need_patch") or []:
            items.append(_item("Proposition", str(patch.get("value")), ASSISTANT,
                               "Brouillon non appliqué (une proposition ne modifie jamais une livraison), "
                               "proposé le", turn["created_at"]))
    return {"items": items,
            "empty": None if items else "Aucune proposition de l'assistant n'est rattachée à cette livraison."}


def _required(release: dict[str, Any], carrier: dict[str, Any] | None) -> dict[str, Any]:
    rendered = release["rendered"] or {}
    items = [_item(str(v.get("label")), v.get("value"), COMPUTED, str(v.get("source")) if v.get("source") else None)
             for v in rendered.get("values") or [] if isinstance(v, dict) and v.get("label")]
    if rendered.get("hostname"):
        items.append(_item("Enregistrement DNS", "Non disponible", COMPUTED,
                           "Le nom d'hôte doit être enregistré hors de Rackloom."))
    secrets = release.get("secret_versions") or {}
    items.append(_item("Secrets référencés", f"{len(secrets)} (valeurs jamais affichées)", COMPUTED))
    items.append(_item("Empreinte du rendu figé", str(release["rendered_digest"])[:16], COMPUTED,
                       "Couverte par l'approbation : un rendu différent demanderait une nouvelle livraison."))
    carried = []
    for key, value in ((carrier or {}).get("need") or {}).get("inputs", {}).items():
        if key in CARRIER_LABELS:
            # La taille reprend celle de l'hôte : son code interne n'apporte rien à l'écran.
            carried.append(_item(CARRIER_LABELS[key], "Inchangée" if key == "size_tier" else value, COMPUTED))
    return {"items": items, "carrier": carried, "carrier_note": CARRIER_NOTE if carried else None}


def sections(conn: Conn, change: dict[str, Any], release: dict[str, Any], carrier: dict[str, Any] | None,
             host: dict[str, Any] | None) -> dict[str, Any]:
    """Les informations d'une livraison, rangées par origine. Appelée après le contrôle de périmètre.

    `host` : état observé de l'hôte, déjà libellé (`label`, `checked_at`), ou None."""
    app = conn.execute("SELECT slug FROM project_apps WHERE id = %s", (release["app_id"],)).fetchone()
    env = conn.execute("SELECT name FROM environments WHERE id = %s", (release["environment_id"],)).fetchone()
    return {
        "human": _human(conn, release, app["slug"] if app else "", env),
        "observed": _observed(conn, release, host),
        "assistant": _assistant(conn, change),
        "required": _required(release, carrier),
        "editable": False,
        "editable_note": NOT_EDITABLE,
    }
