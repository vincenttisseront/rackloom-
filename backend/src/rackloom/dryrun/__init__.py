"""Simulation à blanc d'une demande (ADR-0023, évolution n° 4).

Rejoue ce qui se passerait si la demande était déposée et approuvée maintenant : résolution, contrôles
d'exécution évaluables dès aujourd'hui (gel, calendrier, disjoncteurs, connecteur simulé en production,
contraintes d'organisation), plan, approbation, configuration dans l'ordre déduit des dépendances,
contrôles de santé et durée estimée. Rien n'est créé ni réservé : aucune demande, aucune révision, aucun
job, aucune adresse. Seule une trace de la simulation est consignée (`dry_runs`).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID

from .. import admission, audit, clock, estimates, resolver
from ..changes import service
from ..connectors import circuit
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..identity.authz import Principal, require_project, require_role
from ..ids import uuid7
from ..projects import calendars, freezes

# Contrôles vérifiés seulement au démarrage réel du job (invariant 10) : annoncés, jamais simulés.
LATER = [
    ("R040", "Approbation valide, liée à la révision, au plan et aux cibles"),
    ("R050", "Empreinte du dossier d'exécution identique à celle approuvée"),
    ("R060", "Plan encore valide (durée de vie du plan)"),
    ("R110", "Capacité encore suffisante sur le placement"),
    ("R120", "Réservations d'adresses et de noms prêtes"),
    ("R115", "Sauvegarde vérifiée pour un changement sensible"),
    ("R125", "Licences disponibles"),
    ("R135", "Versions conformes à la matrice de compatibilité"),
]
OUTCOME_LABELS = {
    "pass": "Passerait : rien ne bloque aujourd'hui",
    "blocked": "Bloquerait",
    "incomplete": "Incomplète : des réponses manquent",
}


def _fake_context(conn: Conn, project: dict[str, Any], env: dict[str, Any],
                  job_kind: str = "tf_apply") -> admission.Context:
    """Contexte d'admission sans job ni demande : seules les règles sans écriture s'y évaluent."""
    job = {"id": None, "kind": job_kind, "class": "write", "cancel_requested_at": None, "stack_id": None,
           "payload": {}, "project_id": project["id"], "change_id": None}
    change = {"id": None, "project_id": project["id"], "environment_id": env["id"]}
    return admission.Context(conn=conn, job=job, change=change, environment=env, execution=None, approval=None,
                             plan=None, dry_run=True)


def _checks_now(conn: Conn, principal: Principal, project: dict[str, Any], env: dict[str, Any],
                job_kind: str = "tf_apply") -> list[dict]:
    """Contrôles d'exécution évaluables aujourd'hui, en lecture seule (aucun verrou).

    `job_kind` : l'étape d'écriture simulée (T10 : une livraison n'est pas un parcours de machines)."""
    out: list[dict[str, Any]] = []

    def add(rule_id: str, label: str, ok: bool, reason: str | None = None, code: str | None = None,
            **extra: Any) -> None:
        out.append({"id": rule_id, "label": label, "ok": ok, "reason": reason, "code": code, **extra})

    ctx = _fake_context(conn, project, env, job_kind)
    v = admission.simulated_connector_in_production(ctx)
    add("R010", "Aucun connecteur simulé en production", v.ok, v.reason or None, v.code or None)
    allowed = principal.is_platform_admin or principal.has_role("operator", project["id"], env["id"])
    add("R020", "Droit du demandeur sur l'environnement", allowed,
        None if allowed else "vous n'avez pas le rôle opérateur sur cet environnement",
        None if allowed else "requester_revoked")
    frozen = freezes.active(conn, env["id"])
    add("R080", "Environnement non gelé", frozen is None,
        freezes.refusal(env, frozen) if frozen else None, "env_frozen" if frozen else None)
    cal = calendars.writable(conn, env["id"], clock.now())
    nxt = cal.get("next_open")
    add("R090", "Fenêtre de changement ouverte", bool(cal["ok"]), None if cal["ok"] else cal["reason"],
        None if cal["ok"] else cal["code"], detail=cal["reason"],
        next_open=nxt.isoformat() if nxt is not None else None)
    opened = circuit.open_connectors(conn, circuit.required_kinds(job_kind))
    add("R095", "Connecteurs disponibles (disjoncteurs fermés)", not opened,
        circuit.refusal(opened[0]) if opened else None, "connector_circuit_open" if opened else None)
    v = admission.organization_policy(ctx)
    add("R140", "Contraintes d'organisation respectées", v.ok, v.reason or None, v.code or None)
    return out


def _approvers(conn: Conn, principal: Principal, project: dict[str, Any], env: dict[str, Any],
               distinct: bool) -> int:
    row = conn.execute(
        "SELECT count(DISTINCT b.user_id) AS n FROM role_bindings b JOIN users u ON u.id = b.user_id "
        "WHERE b.role = 'approver' AND b.revoked_at IS NULL AND u.status = 'active' "
        "AND (b.project_id = %s OR b.project_id IS NULL) AND (b.environment_id IS NULL OR b.environment_id = %s) "
        "AND (%s = false OR b.user_id <> %s)",
        (project["id"], env["id"], distinct, principal.user_id),
    ).fetchone()
    return int(row["n"]) if row else 0


def _env_row(conn: Conn, resolution: dict[str, Any]) -> dict[str, Any] | None:
    env = resolution.get("environment") or {}
    if not env.get("id"):
        return None
    return conn.execute("SELECT * FROM environments WHERE id = %s", (UUID(env["id"]),)).fetchone()


def run(conn: Conn, principal: Principal, project: dict[str, Any], need: Any, *,
        change: dict[str, Any] | None = None, deployment: dict[str, Any] | None = None) -> dict[str, Any]:
    """Simule sans rien créer ; consigne la simulation. Même schéma de besoin que la demande (invariant 1)."""
    require_project(principal, project["id"])
    require_role(principal, "operator", project["id"])
    need = resolver.validate_need(need)
    provenance = resolver.validate_provenance({}, need)
    kind = change["kind"] if change else "create"
    res = resolver.resolve(conn, principal=principal, project=project, need=need, provenance=provenance,
                           change_id=change["id"] if change else None, deployment=deployment, change_kind=kind)
    summary = resolver.summary(res, project)
    env = _env_row(conn, res)
    steps: list[dict[str, Any]] = []

    # 1. Résolution : ce que Rackloom choisirait pour ce besoin.
    if res["outcome"] == "blocked":
        steps.append({"id": "resolution", "label": "Résolution du besoin", "status": "blocked",
                      "summary": "Rackloom ne peut pas choisir la technique pour ce besoin.",
                      "details": [b["message"] for b in res["blocks"]],
                      "codes": [b["code"] for b in res["blocks"]]})
    elif res["outcome"] == "incomplete":
        steps.append({"id": "resolution", "label": "Résolution du besoin", "status": "incomplete",
                      "summary": "Des réponses manquent pour choisir la technique.",
                      "details": [m.get("text") or m.get("field") or "réponse manquante" for m in res["missing"]],
                      "codes": ["missing_input"]})
    else:
        steps.append({"id": "resolution", "label": "Résolution du besoin", "status": "ok",
                      "summary": summary["headline"],
                      "details": [f"{resolver.SIMULATED_STEP_LABELS.get(k, k)} : simulé"
                                  for k in (res.get("simulated_steps") or [])],
                      "codes": []})
    resolved = steps[0]["status"] == "ok"

    if resolved and env is not None:
        removes, replaces = summary.get("removes") or [], summary.get("replaces") or []
        plan_details = []
        if summary.get("creates"):
            plan_details.append("créerait : " + ", ".join(summary["creates"]))
        if summary.get("keeps"):
            plan_details.append("garderait : " + ", ".join(summary["keeps"]))
        if removes or replaces:
            plan_details.append("supprimerait ou remplacerait : " + ", ".join(removes + replaces))
        steps.append({
            "id": "plan", "label": "Préflight et plan Terraform",
            "status": "blocked" if removes or replaces else "ok",
            "summary": "Suppression et remplacement sont bloqués en v1 (aucune destruction automatique)."
            if removes or replaces else "Préflight en lecture seule, puis plan revu avant toute écriture.",
            "details": plan_details, "codes": ["deletion_blocked"] if removes or replaces else []})

        distinct = bool((res.get("approval") or {}).get("distinct_approver"))
        n = _approvers(conn, principal, project, env, distinct)
        steps.append({
            "id": "approval", "label": "Approbation", "status": "ok" if n else "blocked",
            "summary": f"Par {summary['approval']}.",
            "details": [f"{n} approbateur(s) possible(s) aujourd'hui" if n else "aucun approbateur possible"],
            "codes": [] if n else ["no_approver"]})

        checks = _checks_now(conn, principal, project, env)
        failing = [c for c in checks if not c["ok"]]
        steps.append({
            "id": "execution", "label": "Démarrage de l'exécution",
            "status": "blocked" if failing else "ok",
            "summary": "Contrôles du point d'admission évaluables aujourd'hui ; tous sont rejoués au démarrage réel.",
            "details": [c["reason"] for c in failing] or ["aucun contrôle ne bloquerait aujourd'hui"],
            "codes": [c["code"] for c in failing if c["code"]], "checks": checks,
            "later": [{"id": i, "label": label} for i, label in LATER]})

        comps = res.get("components") or []
        steps.append({
            "id": "configuration", "label": "Configuration Ansible", "status": "ok",
            "summary": "Composants installés dans l'ordre déduit de leurs dépendances.",
            "details": [], "codes": [],
            "components": [{"position": c.get("position", i + 1), "slug": c["slug"], "title": c["title"],
                            "version": c["version"],
                            "after": [x["title"] for x in comps if x["slug"] in (c.get("after") or [])]}
                           for i, c in enumerate(comps)]})
        steps.append({
            "id": "health", "label": "Contrôles de santé", "status": "ok",
            "summary": "Le service n'est « prêt » qu'après ces contrôles ; un job réussi ne suffit pas.",
            "details": [x.strip() for x in (summary.get("verifications") or "").split(",") if x.strip()],
            "codes": []})

    first_blocked = next((s for s in steps if s["status"] == "blocked"), None)
    if first_blocked:
        outcome = "blocked"
    elif steps[0]["status"] == "incomplete":
        outcome = "incomplete"
    else:
        outcome = "pass"
    codes = sorted({c for s in steps for c in s["codes"]})
    estimate = None
    tpl = (res.get("template") or {}).get("slug")
    if resolved and env is not None and tpl:
        samples, simulated_samples = estimates.samples_mix(
            conn, project["id"], env["id"], tpl, exclude=change["id"] if change else None)
        estimate = estimates.execution_range(samples, simulated=simulated_samples)
    digest = hashlib.sha256(json.dumps({"need": need, "outcome": outcome, "codes": codes,
                                        "resolution": res.get("resolution_digest")},
                                       sort_keys=True, default=str).encode()).hexdigest()
    row = conn.execute(
        "INSERT INTO dry_runs (id, project_id, environment_id, change_id, subject, outcome, blocked_at, codes, "
        "digest, created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id, created_at",
        (uuid7(), project["id"], env["id"] if env else None, change["id"] if change else None,
         "change" if change else "need", outcome, first_blocked["id"] if first_blocked else None, Jsonb(codes),
         digest, principal.user_id),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="dryrun.run",
        outcome=outcome,
        project_id=project["id"],
        correlation_id=change["id"] if change else None,
        targets={"dry_run": str(row["id"]), "change": str(change["id"]) if change else None,
                 "environment": env["name"] if env else None, "simulated": True},
        policy_decision={"blocked_at": first_blocked["label"] if first_blocked else None},
    )
    label = OUTCOME_LABELS[outcome]
    if first_blocked:
        label += f" à l'étape « {first_blocked['label']} »"
    return {
        "id": str(row["id"]),
        "at": row["created_at"].isoformat(),
        "outcome": outcome,
        "label": label,
        "blocked_at": first_blocked["id"] if first_blocked else None,
        "environment": {"slug": env["slug"], "name": env["name"], "is_production": env["is_production"]}
        if env else None,
        "steps": steps,
        "codes": codes,
        "estimate": estimate,
        "digest": digest,
        "note": "Simulation à blanc : aucune demande, aucun job, aucune réservation n'a été créé. "
                "Le résultat vaut pour maintenant ; tout est revérifié au dépôt, à l'approbation et au démarrage.",
    }


def for_change(conn: Conn, principal: Principal, change_id: UUID) -> dict[str, Any]:
    """Simule la version courante d'une demande, sans la soumettre."""
    change = service.get_change(conn, principal, change_id)
    if change["kind"] == "app_deploy":
        # T10 : une livraison se simule pour elle-même, jamais comme une création de machines.
        from . import delivery

        return delivery.run(conn, principal, change)
    version = service.current_version(conn, change)
    if version is None:
        raise ApiError(409, "no_version", "aucun besoin enregistré à simuler")
    project = conn.execute("SELECT * FROM projects WHERE id = %s", (change["project_id"],)).fetchone()
    if project is None:
        raise ApiError(404, "not_found", "projet introuvable")
    deployment = None
    if change.get("deployment_id"):
        deployment = conn.execute("SELECT * FROM deployments WHERE id = %s", (change["deployment_id"],)).fetchone()
    return run(conn, principal, project, version["need"], change=change, deployment=deployment)


def history(conn: Conn, project_id: UUID, limit: int = 20) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT d.*, u.display_name AS by_name, e.slug AS env_slug FROM dry_runs d "
        "JOIN users u ON u.id = d.created_by LEFT JOIN environments e ON e.id = d.environment_id "
        "WHERE d.project_id = %s ORDER BY d.created_at DESC LIMIT %s",
        (project_id, limit),
    ).fetchall()
    return [{"id": str(r["id"]), "at": r["created_at"].isoformat(), "subject": r["subject"],
             "outcome": r["outcome"], "blocked_at": r["blocked_at"], "codes": r["codes"],
             "environment": r["env_slug"], "by": r["by_name"],
             "change_id": str(r["change_id"]) if r["change_id"] else None} for r in rows]
