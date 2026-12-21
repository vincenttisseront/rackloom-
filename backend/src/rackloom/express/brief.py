"""Étapes 5 et 6 du parcours express, sur la page de la demande : ce que l'approbateur doit comprendre, puis ce
qui a réellement été exécuté et vérifié.

Vaut pour toute demande `app_deploy` (préparée par le parcours express ou depuis la page de l'application) :
une livraison d'application est toujours un déploiement sur une VM existante. Lecture seule, calculée par le
serveur à chaque affichage ; aucune action n'est ajoutée : approuver, refuser ou annuler restent les actions
de `workflow.available_actions`, revérifiées par leur route.

État final, six cas distincts : « Réussi, service vérifié » exige une exécution entièrement réelle et une
lecture réelle, récente et conforme de l'application après la livraison ; une exécution réelle sans cette
lecture est « Terminé, vérification incomplète » ; une étape simulée donne « Terminé, simulé », jamais un
succès ; puis « Échec », « Résultat incertain » et « Bloqué avant exécution ».
"""

from __future__ import annotations

from typing import Any

from .. import apps as apps_mod
from .. import outcome
from ..apps import observe
from ..db import Conn
from ..identity.authz import Principal
from ..resolver import containers
from .checks import EXECUTION_SIMULATED, REASON_PREFIX

FINAL = {
    "verified": ("Réussi, service vérifié", "ok"),
    "incomplete": ("Terminé, vérification incomplète", "warn"),
    "simulated": ("Terminé, simulé", "neutral"),
    "failed": ("Échec", "bad"),
    "uncertain": ("Résultat incertain", "warn"),
    "blocked": ("Bloqué avant exécution", "bad"),
}
STEP_LABELS = {
    "done": "Fait",
    "pending": "À venir",
    "running": "En cours",
    "simulated": "Simulé",
    "failed": "Échec",
    "blocked": "Bloqué",
    "skipped": "Sans objet",
    "not_done": "Non réalisé",
    "refused": "Refusé",
}
BEFORE_APPROVAL = {
    "draft",
    "needs_info",
    "resolution_blocked",
    "validated",
    "planning",
    "plan_ready",
    "plan_failed",
    "plan_expired",
}
FILE_VERBS = {"added": "ajouté", "removed": "retiré", "modified": "modifié"}


def _iso(value: Any) -> str | None:
    return value.isoformat(timespec="seconds") if value is not None else None


def _step(sid: str, label: str, status: str, detail: str) -> dict[str, Any]:
    return {"id": sid, "label": label, "status": status, "status_label": STEP_LABELS[status], "detail": detail}


def _final(state: str, simulated: bool, verified: bool) -> str | None:
    if state == "succeeded":
        return "simulated" if simulated else ("verified" if verified else "incomplete")
    if state == "partially_succeeded":
        return "simulated" if simulated else "incomplete"
    if state == "failed":
        return "failed"
    if state in ("uncertain", "reconciling"):
        return "uncertain"
    if state == "blocked":
        return "blocked"
    return None


def build(conn: Conn, principal: Principal, change: dict[str, Any], release: dict[str, Any]) -> dict[str, Any]:
    """Appelée après le contrôle de périmètre de la demande."""
    rendered = release["rendered"] or {}
    snapshot = release.get("snapshot")
    app = conn.execute("SELECT id, slug FROM project_apps WHERE id = %s", (release["app_id"],)).fetchone()
    env = conn.execute("SELECT * FROM environments WHERE id = %s", (release["environment_id"],)).fetchone()
    author = conn.execute("SELECT display_name FROM users WHERE id = %s", (release["created_by"],)).fetchone()
    assert app is not None and env is not None
    new_row = apps_mod.get_version(conn, app["id"], release["app_version"])
    new_def = new_row["definition"] if new_row else {}
    previous = (
        conn.execute("SELECT * FROM app_releases WHERE id = %s", (release["previous_release_id"],)).fetchone()
        if release.get("previous_release_id")
        else None
    )
    old_row = apps_mod.get_version(conn, app["id"], previous["app_version"]) if previous else None
    is_prod = bool(env["is_production"] or env["kind"] == "prod")
    vm = (rendered.get("host") or {}).get("label") or "la VM choisie"
    title = new_def.get("title") or app["slug"]
    reason = str(release["reason"] or "")
    express = reason.startswith(REASON_PREFIX)

    differences = [
        f"{r['label']} : {r['before'] or '—'} → {r['after'] or '—'}"
        for r in apps_mod.compare(old_row["definition"] if old_row else None, new_def)
        if r["change"] != "unchanged"
    ]
    files = containers.compare_files(snapshot, rendered)
    differences += [f"Fichier {f['path']} : {FILE_VERBS[f['change']]}" for f in files if f["change"] in FILE_VERBS]

    risks = ["Le service de l'application redémarre pendant la livraison : courte interruption à prévoir."]
    if is_prod:
        risks.append("Environnement de production : l'approbateur est une autre personne que le demandeur.")
    volumes = [str(v.get("name")) for v in new_def.get("volumes") or []]
    if volumes:
        risks.append(
            f"Les données des volumes ({', '.join(volumes)}) ne sont pas sauvegardées par Rackloom avant la livraison."
        )
    if previous is None:
        risks.append("Première livraison dans cet environnement : aucune version précédente vers laquelle revenir.")
    if rendered.get("hostname") and previous is None:
        risks.append(f"Nouvelle exposition sous le nom {rendered['hostname']} (enregistrement DNS non disponible).")

    controls = []
    if new_def.get("health_path"):
        controls.append("Réponse du chemin de santé déclaré par l'application.")
    controls.append("Lecture des conteneurs de l'application sur la VM après la livraison.")
    simulated_items = [EXECUTION_SIMULATED]
    if previous is not None and previous["simulated"]:
        simulated_items.append(
            f"La version {previous['app_version']} décrite comme en service vient d'une livraison "
            "simulée : rien de réel ne tourne sur la VM."
        )
    simulated_items.append("Contrôles après déploiement : simulés tant que l'exécution l'est.")
    limitations = [
        "Accès au dépôt GitHub : non vérifié (l'accès de l'appliance à GitHub n'est pas défini).",
        "Notification de fin : envoi réel non vérifié.",
    ]
    if rendered.get("hostname"):
        limitations.append("Enregistrement DNS : non disponible, à créer hors de Rackloom.")
    if volumes:
        limitations.append("Sauvegarde des données des volumes : non disponible.")

    from ..scheduling import start as schedule_start

    sched = schedule_start.view(conn, principal, change)
    window = {
        "not_before": sched["not_before"],
        "effective_start": sched["effective_start"],
        "timezone": sched["timezone"],
        "note": sched["note"],
        "label": (
            "Pas avant l'heure demandée"
            if sched["not_before"]
            else "Dès l'approbation, dans la fenêtre de changement de l'environnement"
        ),
    }

    # Exécution et vérification.
    state = change["state"]
    split = outcome.steps(conn, change["id"])
    simulated = bool(split["simulated"]) or (state in ("succeeded", "partially_succeeded") and release["simulated"])
    job = conn.execute(
        "SELECT state FROM jobs WHERE change_id = %s AND kind = 'app_deploy' ORDER BY created_at DESC LIMIT 1",
        (change["id"],),
    ).fetchone()
    obs = observe.latest(conn, release["app_id"], release["environment_id"])
    after = observe.compare(conn, release, obs) if release["state"] in ("deployed", "superseded") else None
    verified = bool(after and after["status"] == "conform" and not after.get("simulated"))
    steps = [
        _step(
            "snapshot",
            "Instantané avant modification",
            "done" if snapshot else "skipped",
            f"Rendu de la version {previous['app_version'] if previous else '?'} en service figé le "
            f"{_iso(release['created_at'])}."
            if snapshot
            else "Rien n'était en service : sans objet.",
        )
    ]
    if state == "rejected":
        steps.append(_step("approval", "Approbation", "refused", "Le déploiement a été refusé : rien n'est exécuté."))
    elif state in BEFORE_APPROVAL:
        steps.append(_step("approval", "Approbation", "pending", "En attente d'une approbation humaine."))
    elif state == "cancelled" and job is None:
        steps.append(_step("approval", "Approbation", "skipped", "Demande annulée avant l'exécution."))
    else:
        steps.append(_step("approval", "Approbation", "done", "Approuvé par une personne, une seule fois."))
    if state == "blocked":
        steps.append(
            _step(
                "admission",
                "Contrôles au démarrage",
                "blocked",
                "Le démarrage a été refusé (gel, fenêtre, droits ou empreinte) : rien n'est exécuté.",
            )
        )
    elif job is None:
        steps.append(
            _step(
                "admission",
                "Contrôles au démarrage",
                "pending" if state not in ("rejected", "cancelled") else "skipped",
                "Rejoués au démarrage : approbation, empreinte du rendu, droits, gel, fenêtre.",
            )
        )
    else:
        steps.append(_step("admission", "Contrôles au démarrage", "done", "Contrôles du démarrage passés."))
    if job is None or state in ("blocked",):
        steps.append(
            _step(
                "deploy",
                "Déploiement sur la VM",
                "pending" if state not in ("rejected", "cancelled", "blocked") else "skipped",
                f"Dépôt de la version {release['app_version']} sur {vm}, puis démarrage.",
            )
        )
    elif job["state"] in ("queued", "leased", "running"):
        steps.append(_step("deploy", "Déploiement sur la VM", "running", "Exécution en cours."))
    elif state == "failed" or job["state"] == "failed":
        steps.append(
            _step("deploy", "Déploiement sur la VM", "failed", "L'exécution a échoué : voir la cause en tête de page.")
        )
    elif simulated:
        steps.append(
            _step(
                "deploy",
                "Déploiement sur la VM",
                "simulated",
                "Exécution simulée : aucun fichier déposé, aucun conteneur démarré sur la VM.",
            )
        )
    else:
        steps.append(_step("deploy", "Déploiement sur la VM", "done", "Exécuté réellement sur la VM."))
    if after is None:
        steps.append(
            _step(
                "verify",
                "Contrôles après déploiement",
                "pending" if state not in ("rejected", "cancelled", "blocked", "failed") else "skipped",
                " ".join(controls),
            )
        )
    elif after.get("simulated") or simulated:
        steps.append(
            _step(
                "verify",
                "Contrôles après déploiement",
                "simulated",
                "Lecture simulée : ce qu'un service conforme renverrait, sans connexion à la VM."
                if after.get("simulated")
                else "Aucune lecture réelle : l'exécution était simulée.",
            )
        )
    elif verified:
        steps.append(
            _step(
                "verify",
                "Contrôles après déploiement",
                "done",
                f"Lecture réelle conforme du {after.get('observed_at')}.",
            )
        )
    else:
        steps.append(
            _step(
                "verify",
                "Contrôles après déploiement",
                "not_done",
                f"{after['status_label']} : {(after.get('reading') or {}).get('reason') or 'aucune lecture'}.",
            )
        )

    code = _final(state, simulated, verified)
    final = None
    if code is not None:
        label, tone = FINAL[code]
        executed = (
            "Rien de réel n'a été modifié sur la VM."
            if code == "simulated"
            else "Rien n'a été exécuté."
            if code == "blocked"
            else "Consultez l'état réel avant toute relance."
            if code == "uncertain"
            else "La livraison a été exécutée réellement ; le service a été relu et vérifié."
            if code == "verified"
            else "La livraison a été exécutée réellement, mais aucune lecture réelle ne confirme le service."
            if code == "incomplete"
            else "L'exécution n'a pas abouti."
        )
        final = {"code": code, "label": label, "tone": tone, "detail": executed, "simulated": code == "simulated"}

    if (
        state in ("succeeded", "partially_succeeded")
        and previous is not None
        and previous["app_version"] != release["app_version"]
    ):
        rollback = {
            "possible": True,
            "label": f"Revenir à la version {previous['app_version']} : une nouvelle livraison, approuvée elle "
            "aussi, depuis la page de l'application, à partir de l'instantané figé."
            + (" Cet instantané décrit une livraison simulée." if previous["simulated"] else ""),
        }
    elif previous is not None and previous["app_version"] != release["app_version"]:
        rollback = {
            "possible": True,
            "label": f"Après la livraison, revenir à la version {previous['app_version']} restera possible "
            "par une nouvelle livraison approuvée.",
        }
    else:
        rollback = {
            "possible": False,
            "label": "Aucune version précédente dans cet environnement : pas de retour arrière par livraison.",
        }

    return {
        "title": "Déploiement d'une application sur une VM existante",
        "nature": "Livraison d'application sur une VM qui existe déjà : aucune VM n'est créée, redimensionnée ni "
        "reconfigurée.",
        "express": express,
        "need": reason[len(REASON_PREFIX) :] if express else reason,
        "need_label": "Besoin exprimé" if express else "Motif",
        "requester": author["display_name"] if author else None,
        "requested_at": _iso(release["created_at"]),
        "application": title,
        "target": vm,
        "environment": env["name"],
        "is_production": is_prod,
        "version": {
            "new": release["app_version"],
            "image": apps_mod.short_image(new_def["image"]) if new_def.get("image") else None,
            "current": previous["app_version"] if previous else None,
            "current_simulated": bool(previous and previous["simulated"]),
        },
        "current_state": (
            f"Version {previous['app_version']} en service sur {vm}"
            + (" (livraison simulée)" if previous["simulated"] else "")
            if previous
            else f"Rien de cette application n'est en service sur {vm}"
        ),
        "expected_state": f"Version {release['app_version']} en service sur {vm}",
        "differences": differences or ["Aucune différence avec ce qui est en service."],
        "risks": risks,
        "controls": controls,
        "simulated": simulated_items,
        "limitations": limitations,
        "snapshot": (
            {
                "label": f"Rendu de la version {previous['app_version'] if previous else '?'} en service, figé "
                "dans la demande avant toute modification",
                "at": _iso(release["created_at"]),
                "digest": str(previous["rendered_digest"])[:12] if previous else None,
            }
            if snapshot
            else {"label": "Rien n'était en service : aucun instantané nécessaire", "at": None, "digest": None}
        ),
        "window": window,
        "approval_rule": (
            "Une seule approbation humaine, par une autre personne que le demandeur (production)."
            if is_prod or env["requires_distinct_approver"]
            else "Une seule approbation humaine ; hors production, le demandeur peut approuver s'il en a le rôle."
        ),
        "execution": {"steps": steps, "final": final, "rollback": rollback},
    }
