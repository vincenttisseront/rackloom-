"""T10 : simulation à blanc propre à une livraison d'application.

Elle vérifie la livraison elle-même, jamais un parcours de machines : le rendu attendu (recalculé et comparé
au rendu figé), les fichiers concernés, les contrôles applicables, la fenêtre et le gel, les personnes
pouvant approuver et ce qui sera revérifié au démarrage. Rien n'est créé, déposé ni démarré ; seule la
trace de la simulation est consignée, comme pour toute simulation à blanc.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from .. import audit
from ..apps import releases as app_releases
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..identity.authz import Principal, require_project, require_role
from ..ids import uuid7
from ..resolver import containers

# États où la livraison n'a pas commencé : il reste quelque chose à simuler.
SIMULABLE = ("draft", "needs_info", "resolution_blocked", "validated", "planning", "plan_ready", "plan_expired",
             "approved")
BUTTON = "Simuler la livraison à blanc"
TOO_LATE = "La livraison est déjà exécutée ou close : il n'y a plus rien à simuler."
OPERATORS_ONLY = "La simulation à blanc est réservée aux opérateurs du projet."
FILE_CHANGES = {"added": "ajouté", "removed": "retiré", "modified": "modifié", "unchanged": "inchangé"}

# Revérifié seulement au démarrage réel (invariants 10 et 16) : annoncé, jamais simulé.
LATER = [
    "Approbation valide, liée à cette demande, à son plan et à son rendu",
    "Empreinte du rendu identique dans la livraison, la demande d'exécution et le plan approuvé",
    "Droits du demandeur et de l'approbateur toujours en vigueur",
    "Gel et fenêtre de changement rejoués au moment du démarrage",
]
NOTE = ("Simulation à blanc de la livraison : aucune demande, aucun job n'a été créé, aucun fichier n'a été "
        "déposé et aucun conteneur n'a été démarré. Le résultat vaut pour maintenant ; tout est revérifié à "
        "l'approbation et au démarrage.")


def availability(principal: Principal, change: dict[str, Any]) -> dict[str, Any]:
    """Ce que la page peut proposer : la simulation de la livraison, ou la raison de son absence."""
    if change["state"] not in SIMULABLE:
        # Livraison exécutée ou close : plus rien à simuler, et rien à expliquer sur la page.
        return {"subject": "delivery", "available": False, "label": BUTTON, "reason": None}
    allowed = principal.has_role("operator", change["project_id"], change.get("environment_id"))
    return {"subject": "delivery", "available": allowed, "label": BUTTON,
            "reason": None if allowed else OPERATORS_ONLY}


def _approvers(conn: Conn, change: dict[str, Any]) -> list[str]:
    """Personnes pouvant approuver : rôle approbateur en vigueur, jamais l'auteur de la demande."""
    rows = conn.execute(
        "SELECT DISTINCT u.display_name FROM role_bindings b JOIN users u ON u.id = b.user_id "
        "WHERE b.role = 'approver' AND b.revoked_at IS NULL AND u.status = 'active' "
        "AND b.project_id = %s AND (b.environment_id IS NULL OR b.environment_id = %s) AND b.user_id <> %s "
        "ORDER BY u.display_name",
        (change["project_id"], change["environment_id"], change["created_by"]),
    ).fetchall()
    return [r["display_name"] for r in rows]


def _step(step_id: str, label: str, status: str, summary: str, details: list[str],
          codes: list[str] | None = None, **extra: Any) -> dict[str, Any]:
    return {"id": step_id, "label": label, "status": status, "summary": summary, "details": details,
            "codes": codes or [], **extra}


def run(conn: Conn, principal: Principal, change: dict[str, Any]) -> dict[str, Any]:
    """Simule la livraison portée par la demande, sans rien créer ; consigne la simulation."""
    from . import OUTCOME_LABELS, _checks_now

    require_project(principal, change["project_id"])
    require_role(principal, "operator", change["project_id"], change.get("environment_id"))
    release = app_releases.for_change(conn, change["id"])
    if release is None:
        raise ApiError(409, "no_delivery", "aucune livraison n'est rattachée à cette demande")
    if change["state"] not in SIMULABLE:
        raise ApiError(409, "nothing_to_simulate", TOO_LATE)
    project = conn.execute("SELECT * FROM projects WHERE id = %s", (change["project_id"],)).fetchone()
    env = conn.execute("SELECT * FROM environments WHERE id = %s", (release["environment_id"],)).fetchone()
    app = conn.execute("SELECT slug FROM project_apps WHERE id = %s", (release["app_id"],)).fetchone()
    assert project is not None and env is not None and app is not None
    frozen = release["rendered"] or {}
    host_label = (frozen.get("host") or {}).get("label") or "l'hôte choisi"
    subject = f"{app['slug']} version {release['app_version']} sur {host_label}"
    steps: list[dict[str, Any]] = []

    # 1. Rendu attendu : recalculé aujourd'hui avec les mêmes choix, comparé au rendu figé de la demande.
    preview: dict[str, Any] | None = None
    try:
        preview = app_releases.preview(conn, principal, project, app["slug"], {
            "environment": env["slug"], "version": release["app_version"],
            "host_deployment_id": str(release["host_deployment_id"])})
    except ApiError as exc:
        steps.append(_step("rendering", "Rendu attendu", "blocked",
                           "Le rendu de cette livraison ne peut plus être recalculé aujourd'hui.",
                           [exc.message], [exc.code]))
    if preview is not None:
        same = preview["digest"] == release["rendered_digest"]
        details = [subject, f"Empreinte du rendu figé : {str(release['rendered_digest'])[:16]}"]
        if not same:
            details.append("Le rendu recalculé aujourd'hui diffère du rendu figé : la définition, la fiche du projet "
                           "ou les secrets ont changé depuis. Seul le rendu figé serait approuvé et exécuté ; pour "
                           "prendre le changement en compte, préparez une nouvelle livraison.")
        steps.append(_step("rendering", "Rendu attendu", "ok",
                           "Le rendu recalculé aujourd'hui est identique au rendu figé de la demande." if same
                           else "Le rendu figé reste celui qui serait exécuté, mais il n'est plus à jour.",
                           details, rendering_current=same))

    # 2. Fichiers concernés : ce qui serait déposé, comparé à ce qui est en service.
    rows = containers.compare_files(release.get("snapshot"), frozen)
    changed = [r for r in rows if r["change"] != "unchanged"]
    steps.append(_step("files", "Fichiers concernés", "ok",
                       f"{len(rows)} fichier(s) dans la livraison, dont {len(changed)} différent(s) de ce qui est "
                       "en service." if release.get("snapshot")
                       else f"{len(rows)} fichier(s) dans la livraison : première livraison dans cet environnement.",
                       [f"{r['path']} : {FILE_CHANGES.get(r['change'], 'modifié')}" for r in rows]))

    # 3. Contrôles applicables : ceux qui refuseraient cette livraison si elle était préparée aujourd'hui.
    if preview is not None:
        blocked = preview.get("blocked") or []
        gate = preview.get("quality") or {}
        details = [b["message"] for b in blocked]
        if gate.get("label") and gate["label"] not in details:
            details.append(str(gate["label"]))
        steps.append(_step("controls", "Contrôles applicables", "blocked" if blocked else "ok",
                           "Un contrôle refuserait cette livraison aujourd'hui." if blocked
                           else "Aucun contrôle ne refuse cette livraison aujourd'hui.",
                           details, [b["code"] for b in blocked]))

    # 4. Personnes pouvant approuver.
    names = _approvers(conn, change)
    steps.append(_step("approval", "Approbation", "ok" if names else "blocked",
                       "Par un approbateur du projet, distinct de l'auteur de la demande.",
                       [f"Peuvent approuver aujourd'hui : {', '.join(names)}"] if names
                       else ["Personne ne peut approuver cette livraison aujourd'hui."],
                       [] if names else ["no_approver"], approvers=names))

    # 5. Fenêtre, gel et démarrage : contrôles du point d'admission évaluables aujourd'hui.
    checks = _checks_now(conn, principal, project, env, job_kind="app_deploy")
    failing = [c for c in checks if not c["ok"]]
    steps.append(_step("execution", "Fenêtre, gel et démarrage", "blocked" if failing else "ok",
                       "Contrôles évaluables aujourd'hui ; tous sont rejoués au démarrage réel.",
                       [c["reason"] for c in failing] or ["Ni gel ni fenêtre fermée ne bloquerait aujourd'hui."],
                       [c["code"] for c in failing if c["code"]], checks=checks,
                       later=[{"id": f"later-{i}", "label": label} for i, label in enumerate(LATER)]))

    # 6. Après le démarrage : ce que l'exécution ferait, et ce qu'elle ne fait pas encore réellement.
    after = ["Dépôt des fichiers sur l'hôte : simulé (aucun hôte Docker de laboratoire validé)",
             "Démarrage du conteneur : simulé"]
    if frozen.get("hostname"):
        after += ["Route d'accès : simulée", "Enregistrement DNS : non disponible, à créer hors de Rackloom"]
    steps.append(_step("health", "Après le démarrage", "ok",
                       "L'exécution d'une livraison est aujourd'hui simulée : la demande se terminerait en "
                       "« Terminé (simulé) », sans vérification réelle du service.",
                       after, simulated=True))

    first_blocked = next((s for s in steps if s["status"] == "blocked"), None)
    outcome = "blocked" if first_blocked else "pass"
    codes = sorted({c for s in steps for c in s["codes"]})
    digest = hashlib.sha256(json.dumps({"release": str(release["id"]), "rendered": release["rendered_digest"],
                                        "outcome": outcome, "codes": codes},
                                       sort_keys=True).encode()).hexdigest()
    row = conn.execute(
        "INSERT INTO dry_runs (id, project_id, environment_id, change_id, subject, outcome, blocked_at, codes, "
        "digest, created_by) VALUES (%s, %s, %s, %s, 'change', %s, %s, %s, %s, %s) RETURNING id, created_at",
        (uuid7(), project["id"], env["id"], change["id"], outcome, first_blocked["id"] if first_blocked else None,
         Jsonb(codes), digest, principal.user_id),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="dryrun.run",
        outcome=outcome,
        project_id=project["id"],
        correlation_id=change["id"],
        targets={"dry_run": str(row["id"]), "change": str(change["id"]), "environment": env["name"],
                 "nature": "app_deploy", "app": app["slug"], "simulated": True},
        policy_decision={"blocked_at": first_blocked["label"] if first_blocked else None},
    )
    label = OUTCOME_LABELS[outcome]
    if first_blocked:
        label += f" à l'étape « {first_blocked['label']} »"
    return {
        "id": str(row["id"]),
        "at": row["created_at"].isoformat(),
        "subject": "delivery",
        "title": "Simulation à blanc de la livraison",
        "outcome": outcome,
        "label": label,
        "blocked_at": first_blocked["id"] if first_blocked else None,
        "environment": {"slug": env["slug"], "name": env["name"], "is_production": env["is_production"]},
        "steps": steps,
        "codes": codes,
        "estimate": None,
        "digest": digest,
        "note": NOTE,
    }
