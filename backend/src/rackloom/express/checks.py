"""Étapes 2 à 5 du parcours express : prérequis, questions, plan de déploiement et envoi en approbation.

Tout est recalculé par le serveur à chaque appel, à partir de la phrase et des choix de la personne ; la
page n'affiche que ce qu'il renvoie. Le plan de déploiement est la livraison d'application existante
(`apps.releases.preview`) : aucun plan de création de VM n'est produit pour une VM qui existe. L'envoi
ouvre une demande `app_deploy` par le même chemin que la page de l'application, puis la soumet au plan :
aucune demande parallèle, aucune approbation automatique.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .. import apps as apps_mod
from .. import audit, clock, drift, fleet, projects, workflow
from ..apps import releases
from ..changes import service
from ..changes.transitions import EDITABLE
from ..db import Conn
from ..errors import ApiError
from ..identity.authz import Principal
from ..intake import readiness as intake_readiness
from ..projects import calendars, freezes
from ..repos import CREATION as GITHUB_CREATION
from ..repos import current as repos_current
from . import reading

WIZARD = "deployer"
STATUS_LABELS = {
    "validated": "Validé",
    "to_confirm": "À confirmer",
    "to_complete": "À compléter",
    "blocking": "Bloquant",
    "unavailable": "Non disponible",
    "unverified": "Non vérifié",
    "simulated": "Simulé",
}
# Une limitation est affichée telle quelle et n'empêche pas l'envoi ; un blocage, une question ou une
# confirmation requise l'empêchent.
LIMITATIONS = {"unavailable", "unverified", "simulated"}
SERVICE_STATUS = {
    "unknown": "Non vérifié",
    "ready": "Prêt",
    "created_not_ready": "Créé, pas prêt",
    "failed": "Échec",
    "verification_unavailable": "Vérification indisponible",
    "unavailable": "Indisponible",
}
SELECTION_KEYS = {
    "project",
    "application",
    "environment",
    "host",
    "version",
    "moment",
    "not_before",
    "confirm_replace",
    "confirm_controls",
}
EXECUTION_SIMULATED = (
    "Exécution simulée : aucun hôte Docker de laboratoire n'est validé. La demande se terminera "
    "en « Terminé (simulé) » et rien de réel ne sera modifié sur la VM."
)
REASON_PREFIX = "Déployer une application : "


def _check(
    cid: str,
    label: str,
    status: str,
    detail: str,
    *,
    next_label: str | None = None,
    to: str | None = None,
    step: str | None = None,
    required: bool = True,
) -> dict[str, Any]:
    nxt = {"label": next_label, "to": to, "step": step} if next_label else None
    return {
        "id": cid,
        "label": label,
        "status": status,
        "status_label": STATUS_LABELS[status],
        "detail": detail,
        "next": nxt,
        "required": required,
    }


def _iso(value: datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value else None


def local_time(value: datetime | str | None, tz: str | None) -> str:
    """Date et heure lisibles, dans le fuseau de l'environnement."""
    if value is None:
        return "—"
    at = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value
    try:
        zone = ZoneInfo(tz or "Europe/Paris")
    except (ZoneInfoNotFoundError, ValueError):
        zone = ZoneInfo("Europe/Paris")
    return at.astimezone(zone).strftime("%d/%m/%Y à %H:%M") + f" ({zone.key})"


def approval_rule(distinct: bool, production: bool) -> str:
    """Règle d'approbation en vigueur, telle que le serveur l'applique : une seule approbation humaine."""
    if production:
        return "Une seule approbation humaine, par une autre personne que le demandeur (production)."
    if distinct:
        return (
            "Une seule approbation humaine, par une autre personne que le demandeur : la politique de cet "
            "environnement l'exige."
        )
    return (
        "Une seule approbation humaine ; hors production, le demandeur peut approuver lui-même s'il a le rôle "
        "approbateur."
    )


def catalog(conn: Conn, principal: Principal) -> dict[str, Any]:
    """Ce que la personne peut voir, sous la forme lue par `reading.read` : aucun inventaire technique."""
    out = []
    for p in projects.list_projects(conn, principal):
        envs = projects.environments(conn, p["id"])
        apps = []
        for a in apps_mod.list_apps(conn, p["id"]):
            versions = apps_mod.list_versions(conn, a["id"])
            deployed: dict[str, int] = {}
            hosting: dict[str, str] = {}
            for e in envs:
                running = releases.deployed(conn, a["id"], e["id"])
                if running:
                    deployed[e["slug"]] = running["app_version"]
                    hosting[e["slug"]] = str(running["host_deployment_id"])
            apps.append(
                {
                    "slug": a["slug"],
                    "title": (versions[0]["definition"].get("title") if versions else None),
                    "versions": [v["version"] for v in versions],
                    "deployed": deployed,
                    "hosting": hosting,
                }
            )
        hosts = {
            e["slug"]: [
                {"id": str(h["deployment_id"]), "label": h["label"], "names": h["names"]}
                for h in releases.hosts(conn, p["id"], e["id"])
            ]
            for e in envs
        }
        repo_decl = repos_current(conn, p["id"])
        repos = [
            {
                "full_name": f"{r['organization']}/{r['name']}",
                "name": r["name"],
                "app": r["app"],
                "environment": r["environment"],
            }
            for r in ((repo_decl or {}).get("declaration") or {}).get("repositories") or []
        ]
        out.append(
            {
                "slug": p["slug"],
                "name": p["name"],
                "code": p.get("code"),
                "id": p["id"],
                "closed": p.get("closed_at") is not None,
                "environments": [
                    {
                        "slug": e["slug"],
                        "name": e["name"],
                        "kind": e["kind"],
                        "id": e["id"],
                        "is_production": bool(e["is_production"] or e["kind"] == "prod"),
                    }
                    for e in envs
                ],
                "apps": apps,
                "hosts": hosts,
                "repos": repos,
            }
        )
    return {"projects": out, "requester": principal.display_name}


def _clean(body: Any) -> tuple[str, dict[str, Any]]:
    if not isinstance(body, dict):
        raise ApiError(422, "invalid_value", "objet attendu", field="/")
    extra = sorted(set(body) - {"text", "selection", "expected_digest"})
    if extra:
        raise ApiError(422, "unknown_field", f"champ « {extra[0]} » refusé", field=f"/{extra[0]}")
    text = body.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ApiError(422, "missing_field", "décrivez le déploiement en une phrase", field="/text")
    if len(text) > reading.MAX_TEXT:
        raise ApiError(422, "invalid_value", f"{reading.MAX_TEXT} caractères au plus", field="/text")
    sel = body.get("selection") or {}
    if not isinstance(sel, dict):
        raise ApiError(422, "invalid_value", "choix attendus", field="/selection")
    extra = sorted(set(sel) - SELECTION_KEYS)
    if extra:
        # Aucune valeur technique n'est acceptée en choix : seulement les objets que le serveur a proposés.
        raise ApiError(
            422, "locked_field", f"« {extra[0]} » n'est pas un choix de ce parcours", field=f"/selection/{extra[0]}"
        )
    for key in ("confirm_replace", "confirm_controls"):
        if key in sel and not isinstance(sel[key], bool):
            raise ApiError(422, "invalid_value", "vrai ou faux attendu", field=f"/selection/{key}")
    if sel.get("not_before") not in (None, ""):
        raw = str(sel["not_before"]).strip().replace("Z", "+00:00")
        try:
            at = datetime.fromisoformat(raw)
        except ValueError as exc:
            raise ApiError(
                422, "invalid_datetime", "horodatage ISO 8601 attendu", field="/selection/not_before"
            ) from exc
        if at.tzinfo is None:
            raise ApiError(
                422, "invalid_datetime", "indiquez le fuseau de l'heure demandée", field="/selection/not_before"
            )
    return text.strip(), sel


def _approvers(conn: Conn, project_id: UUID, env: dict[str, Any], requester: UUID) -> tuple[list[str], bool]:
    """Personnes pouvant approuver aujourd'hui, et si l'approbateur doit être distinct du demandeur."""
    distinct = bool(env["requires_distinct_approver"] or env["is_production"] or env["kind"] == "prod")
    rows = conn.execute(
        "SELECT DISTINCT u.display_name FROM role_bindings b JOIN users u ON u.id = b.user_id "
        "WHERE b.role = 'approver' AND b.revoked_at IS NULL AND u.status = 'active' "
        "AND (b.project_id = %s OR b.project_id IS NULL) AND (b.environment_id IS NULL OR b.environment_id = %s) "
        "AND (%s = false OR b.user_id <> %s) ORDER BY u.display_name",
        (project_id, env["id"], distinct, requester),
    ).fetchall()
    return [r["display_name"] for r in rows], distinct


def _vm_reading(conn: Conn, deployment_id: UUID) -> dict[str, Any]:
    return fleet.server_reading(conn, drift.latest_for_deployment(conn, deployment_id))


def evaluate(conn: Conn, principal: Principal, body: Any) -> dict[str, Any]:
    """Lecture, questions, prérequis et plan de déploiement. Rien n'est écrit."""
    text, sel = _clean(body)
    cat = catalog(conn, principal)
    read = reading.read(text, cat, sel)
    eff = read["effective"]
    p_cat = next((p for p in cat["projects"] if p["slug"] == eff.get("project")), None)
    project = projects.get_project(conn, principal, p_cat["slug"]) if p_cat else None
    env = (
        next((e for e in projects.environments(conn, project["id"]) if e["slug"] == eff.get("environment")), None)
        if project
        else None
    )
    app = apps_mod.get_app(conn, project["id"], eff["application"]) if project and eff.get("application") else None
    version_row = apps_mod.get_version(conn, app["id"], int(eff["version"])) if app and eff.get("version") else None
    host = (
        next((h for h in (p_cat["hosts"].get(env["slug"]) or []) if h["id"] == eff.get("host")), None)
        if p_cat and env
        else None
    )
    definition = version_row["definition"] if version_row else {}
    running = releases.deployed(conn, app["id"], env["id"]) if app and env else None
    is_prod = bool(env and (env["is_production"] or env["kind"] == "prod"))
    base = f"/projets/{project['slug']}" if project else None
    checks: list[dict[str, Any]] = []

    # Projet.
    if project is None:
        checks.append(
            _check(
                "project",
                "Projet",
                "to_complete",
                "Le projet n'est pas encore établi.",
                next_label="Choisir le projet",
                step="complements",
            )
        )
    elif project.get("closed_at") is not None:
        checks.append(
            _check(
                "project",
                "Projet",
                "blocking",
                f"Le projet « {project['name']} » est clos : aucune demande ne peut y être ouverte.",
            )
        )
    else:
        checks.append(_check("project", "Projet", "validated", f"Projet « {project['name']} », ouvert."))

    # Environnement.
    if env is None:
        checks.append(
            _check(
                "environment",
                "Environnement",
                "to_complete",
                "L'environnement n'est pas encore établi." if project else "Choisissez d'abord le projet.",
                next_label="Choisir l'environnement",
                step="complements",
            )
        )
    else:
        checks.append(
            _check(
                "environment",
                "Environnement",
                "validated",
                f"Environnement « {env['name']} »"
                + (", production demandée explicitement." if is_prod else ", hors production."),
            )
        )

    # VM existante, autorisée pour cet environnement.
    hosts = (p_cat["hosts"].get(env["slug"]) or []) if p_cat and env else []
    if env is None:
        checks.append(
            _check(
                "vm",
                "VM existante",
                "to_complete",
                "Choisissez d'abord l'environnement.",
                next_label="Choisir l'environnement",
                step="complements",
            )
        )
    elif not hosts:
        checks.append(
            _check(
                "vm",
                "VM existante",
                "blocking",
                f"Aucune VM d'applications n'existe dans « {env['name']} ». Ce parcours déploie sur une "
                "VM existante et n'en crée aucune.",
                next_label="Préparer une demande de création de machine",
                to=f"{base}/nouvelle",
            )
        )
    elif host is None:
        checks.append(
            _check(
                "vm",
                "VM existante",
                "to_complete",
                f"{len(hosts)} VM d'applications dans cet environnement : choisissez la cible.",
                next_label="Choisir la VM",
                step="complements",
            )
        )
    else:
        dep = conn.execute("SELECT service_status FROM deployments WHERE id = %s", (UUID(host["id"]),)).fetchone()
        checks.append(
            _check(
                "vm",
                "VM existante",
                "validated",
                f"{host['label']} existe (état du service : "
                f"{SERVICE_STATUS.get(dep['service_status'], 'Non vérifié') if dep else 'Non vérifié'}).",
            )
        )
    if host is not None and env is not None:
        busy_states = list((service.ACTIVE_STATES | EDITABLE) - {"rejected", "plan_failed"})
        busy = conn.execute(
            "SELECT id, seq FROM changes WHERE deployment_id = %s AND state = ANY(%s) LIMIT 1",
            (UUID(host["id"]), busy_states),
        ).fetchone()
        if busy:
            checks.append(
                _check(
                    "vm_allowed",
                    "VM autorisée pour l'environnement",
                    "blocking",
                    f"Une demande est déjà en cours sur cette VM (CHG-{busy['seq']:04d}).",
                    next_label="Ouvrir la demande en cours",
                    to=f"/demandes/{busy['id']}",
                )
            )
        else:
            checks.append(
                _check(
                    "vm_allowed",
                    "VM autorisée pour l'environnement",
                    "validated",
                    f"La VM appartient au projet et à l'environnement « {env['name']} » ; aucune autre "
                    "demande n'est en cours sur elle.",
                )
            )
        vm_read = _vm_reading(conn, UUID(host["id"]))
        status = {"conform": "validated", "drift": "to_confirm", "simulated": "simulated"}.get(
            vm_read["status"], "unverified"
        )
        detail = (
            f"Lecture réelle du {local_time(vm_read['read_at'], None)} : conforme."
            if status == "validated"
            else f"Écart observé sur la VM le {local_time(vm_read['read_at'], None)}."
            if status == "to_confirm"
            else f"{vm_read['status_label']} : {vm_read['reason']}."
        )
        checks.append(
            _check(
                "vm_observed",
                "État observé de la VM",
                status,
                detail,
                next_label="Voir l'état du parc" if status != "validated" else None,
                to=f"{base}/etat",
                required=status == "to_confirm",
            )
        )
    else:
        checks.append(
            _check(
                "vm_allowed",
                "VM autorisée pour l'environnement",
                "to_complete",
                "Choisissez d'abord la VM.",
                next_label="Choisir la VM",
                step="complements",
            )
        )

    # Dépôt.
    repos = [r for r in (p_cat["repos"] if p_cat else []) if app and r["app"] == app["slug"]]
    if repos:
        checks.append(
            _check(
                "repository",
                "Dépôt accessible",
                "unverified",
                f"Dépôt {repos[0]['full_name']} déclaré pour l'application ; son accès n'est pas vérifié. "
                f"{GITHUB_CREATION['reason']}",
                required=False,
            )
        )
    else:
        checks.append(
            _check(
                "repository",
                "Dépôt accessible",
                "unavailable",
                "Aucun dépôt déclaré pour cette application : Rackloom ne peut pas relier la version "
                "déployée à un dépôt GitHub."
                if app
                else "Choisissez d'abord l'application.",
                next_label="Déclarer le dépôt" if base else None,
                to=f"{base}/depots",
                required=False,
            )
        )

    # Version identifiée.
    if version_row is None:
        checks.append(
            _check(
                "version",
                "Version identifiée",
                "to_complete",
                "La version à mettre en service n'est pas encore établie.",
                next_label="Choisir la version",
                step="complements",
            )
        )
    else:
        checks.append(
            _check(
                "version",
                "Version identifiée",
                "validated",
                f"Version {version_row['version']} publiée le "
                f"{version_row['created_at'].date().isoformat()}, image "
                f"{apps_mod.short_image(definition['image'])} épinglée par empreinte.",
            )
        )
        if running is not None:
            same = running["app_version"] == version_row["version"]
            ok = bool(sel.get("confirm_replace"))
            checks.append(
                _check(
                    "replace",
                    "Remplacement de la version en service",
                    "validated" if ok else "to_confirm",
                    (
                        f"La version {running['app_version']} en service sera remplacée par la version "
                        f"{version_row['version']}."
                        if not same
                        else f"La version {running['app_version']} est déjà en service : "
                        "la livraison ne changerait rien."
                    )
                    + (" Confirmé." if ok else ""),
                    next_label=None if ok else "Confirmer le remplacement",
                    step="complements",
                )
            )

    # Capacité de déploiement.
    if env is not None:
        if is_prod:
            checks.append(
                _check(
                    "capability",
                    "Capacité de déploiement",
                    "blocking",
                    "Déploiement réel non disponible : la production refuse une exécution simulée.",
                )
            )
        else:
            checks.append(
                _check("capability", "Capacité de déploiement", "simulated", EXECUTION_SIMULATED, required=False)
            )

    # Accès nécessaires : le rôle de la personne, puis les secrets de l'application (jamais demandés ici).
    if project is not None:
        allowed = principal.has_role("operator", project["id"], env["id"] if env else None)
        checks.append(
            _check(
                "access",
                "Accès nécessaires",
                "validated" if allowed else "blocking",
                "Vous avez le rôle opérateur sur cet environnement."
                if allowed
                else "Vous n'avez pas le rôle opérateur sur cet environnement : demandez-le à "
                "l'administrateur du projet.",
            )
        )
    if project is not None and app is not None and version_row is not None:
        names = list(definition.get("secrets") or [])
        present = set(releases.secret_versions(conn, project, app, definition)) if names else set()
        missing = [n for n in names if n not in present]
        if missing:
            checks.append(
                _check(
                    "secrets",
                    "Secrets de l'application",
                    "to_complete",
                    f"{len(missing)} secret(s) déclaré(s) sans valeur ({', '.join(missing)}). Une valeur "
                    "se scelle sur la page de l'application, jamais dans ce parcours.",
                    next_label="Ouvrir la page de l'application",
                    to=f"{base}/applications/{app['slug']}",
                )
            )
        else:
            checks.append(
                _check(
                    "secrets",
                    "Secrets de l'application",
                    "validated",
                    f"{len(names)} secret(s) déclaré(s), tous scellés (valeurs jamais affichées)."
                    if names
                    else "Aucun secret déclaré.",
                )
            )

    # Grille « prêt à déployer » du cadrage.
    if project is not None and env is not None:
        grid = intake_readiness.grid(conn, project, env)
        if grid["ready"]:
            checks.append(_check("readiness", "Cadrage du projet", "validated", "Grille « prêt à déployer » complète."))
        else:
            first = next((ln for ln in grid["lines"] if ln["status"] in ("missing", "warning")), None)
            checks.append(
                _check(
                    "readiness",
                    "Cadrage du projet",
                    "blocking" if grid["required_by_policy"] else "to_complete",
                    f"Grille « prêt à déployer » incomplète{' : ' + first['label'] if first else ''}.",
                    next_label="Compléter la fiche projet",
                    to=f"{base}/cadrage",
                    required=bool(grid["required_by_policy"]),
                )
            )

    # Fenêtre de changement et gel.
    if env is not None:
        moment = eff.get("moment")
        not_before = None
        if eff.get("not_before"):
            not_before = datetime.fromisoformat(str(eff["not_before"]).replace("Z", "+00:00"))
        start = calendars.schedule_run_after(conn, env["id"], max(not_before, clock.now()) if not_before else None)
        tz = calendars.timezone_of(conn, env["id"])
        if moment is None:
            checks.append(
                _check(
                    "window",
                    "Fenêtre de changement",
                    "to_complete",
                    "Le moment souhaité n'est pas encore établi.",
                    next_label="Choisir le moment",
                    step="complements",
                )
            )
        else:
            cal = calendars.writable(conn, env["id"], not_before or clock.now())
            detail = (
                "Fenêtre ouverte" if cal["ok"] else cal["reason"]
            ) + f" ; démarrage au plus tôt le {local_time(start, tz)}, après l'approbation."
            checks.append(_check("window", "Fenêtre de changement", "validated", detail))
        frozen = freezes.active(conn, env["id"])
        checks.append(
            _check(
                "freeze",
                "Absence de gel bloquant",
                "blocking" if frozen else "validated",
                freezes.refusal(env, frozen) if frozen else "Aucun gel en cours sur cet environnement.",
                next_label="Voir le calendrier" if frozen else None,
                to=f"{base}/calendrier",
            )
        )

    # Approbateur.
    approvers: list[str] = []
    distinct = True
    if project is not None and env is not None:
        approvers, distinct = _approvers(conn, project["id"], env, principal.user_id)
        rule = approval_rule(distinct, is_prod)
        checks.append(
            _check(
                "approver",
                "Approbateur disponible",
                "validated" if approvers else "blocking",
                (
                    f"Peuvent approuver : {', '.join(approvers)}. Une seule approbation humaine suffit. "
                    if approvers
                    else "Personne ne peut approuver ce déploiement aujourd'hui. "
                )
                + rule,
            )
        )

    # Instantané avant modification et données.
    if app is not None and env is not None:
        if running is None:
            checks.append(
                _check(
                    "snapshot",
                    "Instantané avant modification",
                    "validated",
                    "Rien n'est en service dans cet environnement : aucun instantané n'est nécessaire.",
                )
            )
        elif running["simulated"]:
            checks.append(
                _check(
                    "snapshot",
                    "Instantané avant modification",
                    "simulated",
                    f"La version {running['app_version']} « en service » vient d'une livraison simulée : "
                    "son rendu sera figé dans la demande, mais rien de réel ne tourne sur la VM.",
                    required=False,
                )
            )
        else:
            checks.append(
                _check(
                    "snapshot",
                    "Instantané avant modification",
                    "validated",
                    f"Le rendu de la version {running['app_version']} en service sera figé dans la "
                    "demande avant toute modification.",
                )
            )
        volumes = [v.get("name") for v in definition.get("volumes") or []]
        if volumes:
            checks.append(
                _check(
                    "data",
                    "Sauvegarde des données",
                    "unavailable",
                    f"Les données des volumes ({', '.join(str(v) for v in volumes)}) ne sont pas "
                    "sauvegardées par Rackloom avant la livraison : elles restent sur la VM.",
                    required=False,
                )
            )

    # Contrôles après déploiement.
    if version_row is not None:
        health = definition.get("health_path")
        if not health:
            checks.append(
                _check(
                    "post_checks",
                    "Contrôles après déploiement",
                    "to_complete",
                    "Aucun chemin de santé n'est déclaré dans la définition de l'application.",
                    next_label="Compléter la définition de l'application",
                    to=f"{base}/applications/{app['slug']}" if app else None,
                )
            )
        elif sel.get("confirm_controls"):
            checks.append(
                _check(
                    "post_checks",
                    "Contrôles après déploiement",
                    "simulated",
                    "Contrôles confirmés : réponse du chemin de santé déclaré et lecture des conteneurs. "
                    "Tant que l'exécution est simulée, ils sont simulés eux aussi.",
                    required=False,
                )
            )
        else:
            checks.append(
                _check(
                    "post_checks",
                    "Contrôles après déploiement",
                    "to_confirm",
                    "Contrôles prévus : réponse du chemin de santé déclaré et lecture des conteneurs.",
                    next_label="Confirmer les contrôles",
                    step="complements",
                )
            )

    if project is not None:
        checks.append(
            _check(
                "notification",
                "Notification de fin",
                "unverified",
                "L'envoi réel d'une notification n'est pas vérifié par ce parcours.",
                next_label="Voir les notifications du projet",
                to=f"{base}/notifications",
                required=False,
            )
        )

    # Plan de déploiement : la livraison existante, recalculée.
    preview: dict[str, Any] | None = None
    preview_error: dict[str, Any] | None = None
    if project and env and app and version_row and host:
        try:
            preview = releases.preview(
                conn,
                principal,
                project,
                app["slug"],
                {"environment": env["slug"], "version": version_row["version"], "host_deployment_id": host["id"]},
            )
        except ApiError as exc:
            preview_error = {"code": exc.code, "message": exc.message}
    if preview_error:
        checks.append(_check("rules", "Règles de l'environnement", "blocking", preview_error["message"]))
    elif preview is not None:
        others = [b for b in preview["blocked"] if b["code"] not in ("simulated_in_production", "secret_missing")]
        if others:
            for b in others:
                checks.append(_check(f"rule_{b['code']}", "Règles de l'environnement", "blocking", b["message"]))
        else:
            checks.append(
                _check(
                    "rules",
                    "Règles de l'environnement",
                    "validated",
                    "Aucune règle de l'environnement ne refuse cette livraison (registre, exposition, "
                    "porte de qualité).",
                )
            )

    plan = (
        _plan(read, checks, preview, project, env, app, version_row, host, running, approvers, distinct)
        if preview is not None and not preview_error
        else None
    )
    blockers = [
        c
        for c in checks
        if c["status"] == "blocking" or (c["required"] and c["status"] in ("to_complete", "to_confirm"))
    ]
    if read["has_secret"]:
        blockers.insert(0, _check("text_secret", "Demande", "blocking", read["warnings"][0]["message"]))
    if read["machine_creation"]:
        blockers.insert(
            0,
            _check(
                "machine_creation",
                "Nature de la demande",
                "blocking",
                next(i["message"] for i in read["incoherences"] if i["code"] == "machine_creation"),
                next_label="Reformuler la demande",
                step="besoin",
            ),
        )
    if plan is None and not blockers:
        blockers.append(_check("plan", "Plan de déploiement", "to_complete", "Le plan n'a pas pu être calculé."))
    return {
        "reading": {k: v for k, v in read.items() if k not in ("effective",)},
        "selection": eff,
        "checks": checks,
        "plan": plan,
        "can_submit": not blockers and plan is not None,
        "blockers": blockers,
        "status_labels": STATUS_LABELS,
    }


def _line(row: dict[str, Any]) -> str:
    return f"{row['label']} : {row.get('before') or '—'} → {row.get('after') or '—'}"


def _plan(
    read: dict[str, Any],
    checks: list[dict[str, Any]],
    preview: dict[str, Any],
    project: Any,
    env: Any,
    app: Any,
    version_row: Any,
    host: Any,
    running: Any,
    approvers: list[str],
    distinct: bool,
) -> dict[str, Any]:
    """Résumé fonctionnel du déploiement : ce que fera la demande, et ce qu'elle ne fera pas."""
    definition = version_row["definition"]
    origins = {f["id"]: f["origin_label"] for f in read["fields"]}
    def_changed = [r for r in preview["definition_rows"] if r["change"] != "unchanged"]
    files = preview["file_rows"]
    files_changed = [f for f in files if f["change"] != "unchanged"]
    verbs = {"added": "ajouté", "removed": "retiré", "modified": "modifié"}
    modified = [_line(r) for r in def_changed] + [
        f"Fichier {f['path']} : {verbs.get(f['change'], 'modifié')}" for f in files_changed
    ]
    unchanged = ["La VM elle-même : aucune VM n'est créée, redimensionnée ni reconfigurée."]
    if files and len(files_changed) < len(files):
        unchanged.append(f"{len(files) - len(files_changed)} fichier(s) de l'application identiques à ceux en service.")
    same_def = [r for r in preview["definition_rows"] if r["change"] == "unchanged"]
    if same_def:
        unchanged.append(
            "Inchangé dans la définition : "
            + ", ".join(r["label"] for r in same_def[:6])
            + ("…" if len(same_def) > 6 else "")
            + "."
        )
    snap = preview.get("snapshot")
    saved = (
        [
            f"Rendu de la version {snap['app_version']} en service (empreinte {str(snap['digest'])[:12]}), figé "
            "dans la demande à l'envoi."
        ]
        if snap
        else ["Rien n'est en service : rien à sauvegarder."]
    )
    volumes = [str(v.get("name")) for v in definition.get("volumes") or []]
    if volumes:
        saved.append(f"Données des volumes ({', '.join(volumes)}) : non sauvegardées par Rackloom.")
    controls = []
    if definition.get("health_path"):
        controls.append("Réponse du chemin de santé déclaré par l'application (simulée tant que l'exécution l'est).")
    controls.append("Lecture des conteneurs de l'application sur la VM après la livraison.")
    limitations = [
        {"label": c["label"], "status": c["status"], "status_label": c["status_label"], "detail": c["detail"]}
        for c in checks
        if c["status"] in LIMITATIONS
    ]
    if preview.get("rendered", {}).get("hostname"):
        limitations.append(
            {
                "label": "Enregistrement DNS",
                "status": "unavailable",
                "status_label": STATUS_LABELS["unavailable"],
                "detail": preview["dns"]["label"],
            }
        )
    window = next((c["detail"] for c in checks if c["id"] == "window"), None)
    if running is not None and running["app_version"] != version_row["version"]:
        rollback = (
            f"Revenir à la version {running['app_version']} reste possible après la livraison : une nouvelle "
            "livraison, approuvée elle aussi, depuis la page de l'application, à partir de l'instantané figé."
            + (" Cet instantané décrit une livraison simulée." if running["simulated"] else "")
        )
    elif running is not None:
        rollback = "La version en service reste la même : aucun retour arrière n'est nécessaire."
    else:
        rollback = (
            "Aucune version précédente dans cet environnement : un retour arrière consisterait à retirer "
            "l'application, ce que ce parcours ne fait pas."
        )
    return {
        "nature": "Livraison d'une application sur une VM existante : aucune VM n'est créée.",
        "what": f"{definition.get('title') or app['slug']}, version {version_row['version']}",
        "source": (
            f"Version {version_row['version']} publiée de l'application (image "
            f"{apps_mod.short_image(definition['image'])} épinglée par empreinte)"
        ),
        "repository": next((f["display"] for f in read["fields"] if f["id"] == "source" and f["display"]), None),
        "target": host["label"],
        "environment": env["name"],
        "is_production": bool(env["is_production"] or env["kind"] == "prod"),
        "current_version": running["app_version"] if running else None,
        "current_simulated": bool(running and running["simulated"]),
        "new_version": version_row["version"],
        "modified": modified or ["Aucun fichier ne change par rapport à ce qui est en service."],
        "unchanged": unchanged,
        "saved": saved,
        "controls": controls,
        "limitations": limitations,
        "approvers": approvers,
        "approval_rule": approval_rule(distinct, bool(env["is_production"] or env["kind"] == "prod")),
        "window": window,
        "rollback": rollback,
        "origins": origins,
        "digest": preview["digest"],
        "interruption": "Le service de l'application redémarre pendant la livraison.",
    }


def submit(conn: Conn, principal: Principal, body: Any, *, request_id: str | None = None) -> dict[str, Any]:
    """Ouvre la demande de livraison par le chemin existant, la soumet au plan, et l'inscrit au journal."""
    text, _sel = _clean(body)
    result = evaluate(conn, principal, body)
    if not result["can_submit"]:
        first = result["blockers"][0] if result["blockers"] else {"label": "Plan", "detail": "incomplet"}
        raise ApiError(
            422,
            "express_not_ready",
            f"{first['label']} : {first['detail']}",
            details={"blockers": [b["id"] for b in result["blockers"]]},
        )
    plan = result["plan"]
    if body.get("expected_digest") != plan["digest"]:
        raise ApiError(
            409,
            "stale_snapshot",
            "le plan a changé depuis votre lecture : relisez-le avant de l'envoyer en approbation",
            details={"digest": plan["digest"]},
        )
    eff = result["selection"]
    project = projects.get_project(conn, principal, eff["project"])
    reason = (REASON_PREFIX + re.sub(r"\s+", " ", text))[:500]
    release = releases.create(
        conn,
        principal,
        project,
        eff["application"],
        {
            "environment": eff["environment"],
            "version": int(eff["version"]),
            "host_deployment_id": eff["host"],
            "reason": reason,
            "expected_digest": plan["digest"],
        },
        request_id=request_id,
    )
    change_id = UUID(release["change_id"])
    if eff.get("moment") == "not_before" and eff.get("not_before"):
        from ..scheduling import start as schedule_start

        schedule_start.set_schedule(
            conn,
            principal,
            change_id,
            {"not_before": eff["not_before"], "reason": "Moment choisi dans le parcours « Déployer une application »"},
            request_id,
        )
    change = service.get_change(conn, principal, change_id)
    workflow.require_action(conn, principal, "change", change, "submit")
    service.submit(conn, principal, change_id, change["current_revision_no"], request_id)
    change = service.get_change(conn, principal, change_id)
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="express.deploy.submit",
        outcome="ok",
        project_id=project["id"],
        correlation_id=change_id,
        targets={
            "change": service.change_ref(change),
            "app": eff["application"],
            "version": int(eff["version"]),
            "environment": plan["environment"],
            "host": plan["target"],
            "digest": plan["digest"],
            "simulated": True,
        },
        policy_decision={
            "origins": {f["id"]: f["origin"] for f in result["reading"]["fields"]},
            "limitations": [c["id"] for c in result["checks"] if c["status"] in LIMITATIONS],
        },
        request_id=request_id,
    )
    from ..coach import drafts

    drafts.delete(conn, principal, WIZARD, None, None)
    return {"change_id": str(change_id), "ref": service.change_ref(change), "state": change["state"]}
