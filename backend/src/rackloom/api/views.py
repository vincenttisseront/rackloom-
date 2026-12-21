"""Représentations renvoyées par l'API. Aucune donnée hors périmètre, aucun secret, aucun plan brut."""


from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from .. import hosts as hosts_mod
from .. import outcome, registry, resolver, wording, workflow
from ..audit import journal as audit_journal
from ..changes import presentation
from ..changes.service import change_ref
from ..changes.transitions import STATES
from ..db import Conn
from ..identity.authz import Principal
from ..intake.readiness import readiness_required
from ..projects import calendars, freezes

SERVICE_STATUS = {
    "unknown": "Non vérifié",
    "ready": "Prêt",
    "created_not_ready": "Créé, pas prêt",
    "failed": "Échec",
    "verification_unavailable": "Vérification indisponible",
    "unavailable": "Indisponible",
}


DEPLOYMENT_STATUS = {"pending": "En préparation", "active": "Actif", "failed": "Échec", "abandoned": "Abandonné"}


HOST_STATES = {
    "created": "Créée",
    "no_address": "Sans adresse",
    "unreachable": "Injoignable",
    "enrolled": "Préparation vérifiée",
    "configured": "Configurée",
    "config_failed": "Configuration en échec",
    "verified": "Vérifiée",
    "verify_failed": "Vérification en échec",
    "wave_blocked": "Vague non lancée (échec précédent)",
    "out_of_scope": "Hors de la liste approuvée",
}


SOURCE_LABELS = {
    "user": "Vous", "suggestion": "Proposé par l'assistant", "template": "Profil de service",
    "template_default": "Défaut du profil", "environment_default": "Seul environnement disponible",
    "environment_policy": "Politique de l'environnement", "environment_policy_default": "Politique de l'environnement",
    "inventory": "Inventaire", "tie_break": "Départage", "platform": "Plateforme",
    "deployment_pinned": "Version du déploiement", "template_latest_published": "Dernière version publiée",
    "template_latest_promoted": "Dernière version promue pour l'environnement",
    "upgrade_requested": "Mise à jour du socle (dernière version promue)",
    "project_preference": "Préférence de projet",
}


GROUP_LABELS = {"service": "Service et versions", "placement": "Placement", "reseau": "Réseau",
                "dimensionnement": "Dimensionnement", "execution": "Exécution", "gouvernance": "Gouvernance"}


SIMULATED_STEPS = resolver.SIMULATED_STEP_LABELS


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def freeze_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    s = freezes.summary(row)
    return {**s, "id": str(s["id"]), "frozen_at": iso(s["frozen_at"])} if s else None


def environment_view(conn: Conn, principal: Principal, env: dict[str, Any], *,
                     history: bool = False) -> dict[str, Any]:
    """État de gel, calendrier et actions permises ; aucune donnée d'un autre projet."""
    current = freezes.active(conn, env["id"])
    out: dict[str, Any] = {
        "id": str(env["id"]), "slug": env["slug"], "name": env["name"], "kind": env["kind"],
        "is_production": env["is_production"],
        "frozen": current is not None, "freeze": freeze_view(current),
        "calendar": calendars.summary(conn, env["id"]),
        "write_jobs": freezes.write_jobs(conn, env["id"]),
        "allowed_actions": workflow.available_actions(conn, principal, "environment", env),
        "readiness_required": readiness_required(conn, env),
    }
    if "project_slug" in env:
        out["project"] = {"id": str(env["project_id"]), "slug": env["project_slug"], "name": env["project_name"]}
    if history:
        out["history"] = [{**h, "id": str(h["id"]), "frozen_at": iso(h["frozen_at"]), "lifted_at": iso(h["lifted_at"])}
                          for h in freezes.history(conn, env["id"])]
    return out


def _rendered_headline(summary: dict[str, Any]) -> str | None:
    """Livraison et accès Linux : aucun Terraform, le titre décrit le rendu approuvé."""
    if summary.get("access_apply"):
        accounts = summary.get("accounts") or []
        n = {c: sum(1 for a in accounts if a.get("change") == c) for c in ("added", "modified", "locked")}
        return (
            f"Accès Linux : {n['added']} compte(s) ajouté(s), {n['modified']} modifié(s), "
            f"{n['locked']} verrouillé(s), aucune VM"
        )
    if summary.get("app_deploy"):
        return f"Livraison d'application sur {summary.get('hostname') or 'l’hôte Docker'}, aucune VM"
    return None


def plan_headline(counts: dict[str, int]) -> str:
    """« 1 VM de labo à créer, 0 modification, 0 suppression, 0 remplacement » (§1.1, étape 8)."""
    def n(count: int, word: str) -> str:
        return f"{count} {word}{'s' if count > 1 else ''}"
    return (f"{counts['create']} VM de labo à créer, {n(counts['update'], 'modification')}, "
            f"{n(counts['delete'], 'suppression')}, {n(counts['replace'], 'remplacement')}")


def plan_details(resolution: dict[str, Any]) -> dict[str, Any]:
    """Panneau « Détails du plan » : valeurs résolues par thème, en lecture seule, avec provenance."""
    groups: dict[str, list[dict[str, Any]]] = {g: [] for g in GROUP_LABELS}
    for pointer, v in sorted(resolution.get("values", {}).items()):
        groups[v["group"]].append({
            "pointer": pointer, "value": v["value"], "label": v.get("label"), "source": v["source"],
            "source_label": SOURCE_LABELS.get(v["source"], v["source"]), "ref": v.get("ref"),
            "applied": v.get("applied", True), "candidates": v.get("candidates")})
    inv = resolution.get("inventory", {})
    cap = resolution.get("capacity") or {}
    return {"groups": [{"group": g, "label": GROUP_LABELS[g], "values": vals} for g, vals in groups.items() if vals],
            "inventory": {"observed_at": inv.get("observed_at"), "simulated": inv.get("simulated", True)},
            "capacity": {
                "observed_at": cap.get("observed_at"),
                "age_seconds": (
                    int((datetime.now(UTC) - datetime.fromisoformat(cap["observed_at"])).total_seconds())
                    if cap.get("observed_at") else None
                ),
                "reservation": False,
                "notice": cap.get("notice") or "Mesure d'inventaire, pas une réservation.",
                "simulated": cap.get("simulated", True),
                "resources": [
                    {
                        "resource": r.get("resource"),
                        "target": r.get("target"),
                        "free": r.get("free"),
                        "need": r.get("need"),
                        "unit": r.get("unit"),
                        "ok": r.get("ok"),
                    }
                    for r in cap.get("resources") or []
                ],
            } if cap else None,
            "simulated_steps": [{"key": s, "label": SIMULATED_STEPS.get(s, s)}
                                for s in resolution.get("simulated_steps", [])],
            "preview_limits": resolution.get("preview_limits", [])}


def ansible_contract(resolution: dict[str, Any]) -> dict[str, Any]:
    comps = []
    titles = {c["slug"]: c["title"] for c in resolution.get("components", [])}
    for c in resolution.get("components", []):
        effects = c.get("effects", {})
        ports = [{"port": str(p["port"]).format(**c["config"]), "proto": p.get("proto", "tcp")}
                 for p in effects.get("ports", [])]
        comps.append({"slug": c["slug"], "version": c["version"], "title": c["title"],
                      "role": f"{c['role']['name']}@{c['role']['version']}", "config": c["config"],
                      "packages": effects.get("packages", []), "services": effects.get("services", []),
                      "ports": ports, "files": effects.get("files", []), "reboot": effects.get("reboot"),
                      "elevation": "rackloom-config (sudo)", "verification_level": c.get("verification_level"),
                      # Résolutions antérieures à l'ordre déduit : position d'origine, aucune attente connue.
                      "position": c.get("position", len(comps) + 1),
                      "after": [{"slug": d, "title": titles.get(d, d)} for d in c.get("after", [])]})
    return {"components": comps,
            "check_mode": {"covered": [], "not_covered": ["toutes les tâches : les VM n'existent pas avant "
                                                          "l'application"],
                           "limits": resolution.get("preview_limits", [])},
            "identities": {"configure": "rackloom-config (élévation)", "collect": "rackloom-collect (sans élévation)"}}


def revision_view(conn: Conn, revision: dict[str, Any], project: dict[str, Any]) -> dict[str, Any]:
    resolution = revision["resolved"]
    return {
        "revision_no": revision["revision_no"], "version_no": revision["version_no"],
        "outcome": revision["outcome"], "resolution_digest": revision["resolution_digest"],
        "created_at": iso(revision["created_at"]),
        "summary": resolver.summary(resolution, project),
        "blocks": revision["block_reasons"],
        "missing": resolution.get("missing", []),
        "template": resolution.get("template"),
        "environment": resolution.get("environment"),
        "inputs": resolution.get("inputs"),
        "input_sources": resolution.get("input_sources"),
        "instances": resolution.get("instances", []),
        "details": plan_details(resolution) if resolution["outcome"] != "blocked" else None,
        "provenance": revision["provenance"],
    }


def plan_view(conn: Conn, plan: dict[str, Any], revision: dict[str, Any]) -> dict[str, Any]:
    resolution = revision["resolved"]
    summary = plan["summary"]
    counts = summary["vm_counts"]
    risks = []
    if summary.get("destructive"):
        risks.append(
            {
                "code": "destructive",
                "level": "blocking",
                "text": f"Le plan supprime ({counts['delete']}) ou remplace ({counts['replace']}) des "
                "ressources : approbation impossible au lot 1.",
            }
        )
    if summary.get("retirement"):
        risks.append(
            {
                "code": "retirement",
                "level": "warning",
                "text": (
                    f"Plan de retrait ({counts.get('delete', 0)} ressource(s)) : "
                    "aucune suppression réelle tant que non approuvé et exécuté ; "
                    "exécution locale simulée (pas de destroy Terraform)."
                ),
            }
        )
    if summary.get("app_deploy"):
        risks.append(
            {
                "code": "interruption",
                "level": "warning",
                "text": "Livraison d'application : brève interruption pendant le remplacement du conteneur "
                "(exécution simulée).",
            }
        )
    elif summary.get("access_apply"):
        locked = sum(1 for a in summary.get("accounts") or [] if a.get("change") == "locked")
        risks.append(
            {
                "code": "access",
                "level": "warning" if locked else "info",
                "text": "Accès Linux : comptes et droits sudo posés sur la machine (pose simulée)"
                + (f" ; {locked} compte(s) verrouillé(s), données conservées." if locked else "."),
            }
        )
    elif summary.get("interruption") and not summary.get("retirement"):
        risks.append(
            {
                "code": "interruption",
                "level": "warning",
                "text": "Redémarrage : interruption de service pendant l'exécution (jamais masquée).",
            }
        )
    elif summary.get("interruption") and summary.get("retirement"):
        risks.append(
            {
                "code": "interruption",
                "level": "warning",
                "text": "Retrait : interruption de service si exécuté (jamais masquée).",
            }
        )
    if resolution["environment"]["is_production"]:
        risks.append({"code": "production", "level": "warning", "text": "Déploiement en production."})
    risks.append(
        {
            "code": "approval",
            "level": "info",
            "text": "Approbation requise par un approbateur distinct du demandeur."
            if resolution["approval"]["distinct_approver"]
            else "Approbation requise.",
        }
    )
    return {
        "id": str(plan["id"]),
        "status": plan["status"],
        "revision_no": plan["revision_no"],
        "version_no": plan["version_no"],
        "valid_until": iso(plan["valid_until"]),
        "created_at": iso(plan["created_at"]),
        "bundle_digest": plan["bundle_digest"],
        "headline": _rendered_headline(summary) or plan_headline(counts),
        "counts": counts,
        "terraform_version": summary.get("terraform_version"),
        "vms": [
            {"name": v["name"], "action": v["action"], "attributes": v.get("attributes", {})}
            for v in summary.get("vms", [])
        ],
        "resources": [
            {"address": r["address"], "type": r["type"], "action": r["action"]} for r in summary.get("resources", [])
        ],
        "destructive": summary.get("destructive", False),
        "interruption": bool(summary.get("interruption")),
        "restart": bool(summary.get("restart")),
        "retirement": bool(summary.get("retirement")),
        "risks": risks,
        "details": plan_details(resolution),
        "ansible": ansible_contract(resolution),
        "verifications": [resolver.CHECK_LABELS[c["type"]].format(**c) for c in resolution["health_checks"]],
        "waves": (plan["bundle"].get("targets") or {}).get("waves") or [],
        "plan_sha256": plan["plan_sha256"],
        "app_deploy": (
            {
                "hostname": summary.get("hostname"),
                "rendered_digest": summary.get("rendered_digest"),
                "files": summary.get("files") or [],
            }
            if summary.get("app_deploy")
            else None
        ),
        "access_apply": (
            {
                "rendered_digest": summary.get("rendered_digest"),
                "accounts": summary.get("accounts") or [],
                "files": summary.get("files") or [],
            }
            if summary.get("access_apply")
            else None
        ),
        "bundle": {
            "template": plan["bundle"]["template"],
            "components": [
                {"slug": c["slug"], "version": c["version"], "digest": c["digest"]}
                for c in plan["bundle"]["components"]
            ],
            "terraform": plan["bundle"]["terraform"],
            "policy_bundle": plan["bundle"]["policy_bundle"],
            "environment": plan["bundle"]["environment"],
            "request": plan["bundle"]["request"],
            "runner_images": plan["bundle"]["runner_images"],
        },
    }


def _last_transition(conn: Conn, change_id) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM state_transitions WHERE change_id = %s ORDER BY id DESC LIMIT 1",
                        (change_id,)).fetchone()


def change_summary(conn: Conn, change: dict[str, Any]) -> dict[str, Any]:
    env = conn.execute("SELECT slug, name, is_production FROM environments WHERE id = %s",
                       (change["environment_id"],)).fetchone() if change["environment_id"] else None
    last = _last_transition(conn, change["id"])
    detail = (last["detail"] or {}) if last else {}
    reason = detail.get("message")
    if reason is None and change["state"] == "rejected" and detail.get("comment"):
        # Un refus n'a pas de message système : son motif est le commentaire obligatoire de l'approbateur.
        reason = f"Demande refusée : {detail['comment']}"
    # T02 : « Succès » seulement si aucune étape n'a été simulée ; relu ici pour toutes les listes.
    simulated = change["state"] in ("succeeded", "partially_succeeded", "failed") and outcome.is_simulated(
        conn, change["id"])
    from ..inbox import statusline

    return {"id": str(change["id"]), "ref": change_ref(change), "kind": change["kind"],
            "kind_label": presentation.kind_label(change["kind"]), "title": change["title"],
            "state": change["state"],
            # T07 : « Approuvée » précise ce qui est attendu (gel, heure demandée, fenêtre, file).
            "state_label": statusline.state_label(
                conn, change, outcome.state_label(change["state"], STATES[change["state"]], simulated)),
            "outcome": outcome.classify(change["state"], simulated), "simulated": simulated,
            "reason": reason,
            "reason_tone": presentation.reason_tone(change["state"]),
            "environment": dict(env) if env else None,
            "deployment_id": str(change["deployment_id"]) if change["deployment_id"] else None,
            "current_version_no": change["current_version_no"], "current_revision_no": change["current_revision_no"],
            "created_at": iso(change["created_at"]), "updated_at": iso(change["updated_at"])}


def _delivery_row(conn: Conn, change: dict[str, Any]) -> dict[str, Any] | None:
    """Livraison d'application ou pose d'accès portée par la demande, si c'en est une."""
    if change["kind"] == "app_deploy":
        from ..apps import releases as app_releases

        return app_releases.for_change(conn, change["id"])
    if change["kind"] == "access_apply":
        from ..accounts import applies as access_applies

        return access_applies.for_change(conn, change["id"])
    return None


def _change_subject(conn: Conn, change: dict[str, Any], version: dict[str, Any] | None,
                    revision: dict[str, Any] | None, deployment: dict[str, Any] | None,
                    delivery: dict[str, Any] | None) -> dict[str, Any] | None:
    """Ce que la demande concerne réellement : jamais le service hôte d'une livraison ou d'un accès."""
    kind = change["kind"]
    host = ((delivery or {}).get("rendered") or {}).get("host") or {}
    if kind == "app_deploy" and delivery:
        app = conn.execute("SELECT slug FROM project_apps WHERE id = %s", (delivery["app_id"],)).fetchone()
        slug = app["slug"] if app else None
        return {"type": "application", "type_label": "Application",
                "label": f"{slug or 'application'} version {delivery['app_version']}",
                "app": slug, "host_label": host.get("label")}
    if kind == "access_apply" and delivery:
        return {"type": "access", "type_label": "Accès Linux",
                "label": f"Déclaration d'accès version {delivery['access_version']}",
                "host_label": host.get("label")}
    if kind != "create" and deployment:
        summary = deployment_summary(conn, deployment)
        return {"type": "deployment", "type_label": "Service déployé",
                "label": f"{summary['template']['title']} {summary['template']['version']}",
                "deployment_id": str(deployment["id"])}
    template = None
    if revision and revision.get("template_version_id"):
        template = registry.template_by_id(conn, revision["template_version_id"])
    elif deployment:
        template = registry.template_by_id(conn, deployment["template_version_id"])
    if template:
        return {"type": "service", "type_label": "Service du catalogue",
                "label": f"{template['contract']['title']} {template['version']}"}
    slug = (((version or {}).get("need") or {}).get("service") or {}).get("template")
    return {"type": "service", "type_label": "Service du catalogue", "label": slug} if slug else None


def _change_result(change: dict[str, Any], deployment: dict[str, Any] | None,
                   delivery: dict[str, Any] | None, simulated: bool) -> dict[str, Any] | None:
    """Résultat de la demande, seulement une fois l'exécution terminée. Le service déployé n'est le
    résultat que s'il est l'objet de la demande ; sinon le résultat est la livraison ou la pose d'accès.
    `simulated` : au moins une étape de la demande a été simulée (T02)."""
    if not presentation.execution_finished(change["state"]):
        return None
    if presentation.service_is_subject(change["kind"]):
        return {"object": "service", "deployment_id": str(deployment["id"]) if deployment else None,
                "simulated": simulated}
    if delivery is None:
        return {"object": "none", "title": presentation.kind_label(change["kind"]),
                "label": outcome.state_label(change["state"], STATES[change["state"]], simulated),
                "tone": "bad" if change["state"] == "failed" else "neutral", "simulated": simulated}
    if change["kind"] == "app_deploy":
        from ..apps import releases as app_releases

        title, labels = "Livraison", app_releases.STATE_LABELS
    else:
        from ..accounts import applies as access_applies

        title, labels = "Pose des accès", access_applies.STATE_LABELS
    simulated = simulated or bool(delivery["simulated"])
    tone = "bad" if delivery["state"] == "failed" or change["state"] == "failed" else (
        "neutral" if simulated else "ok")
    return {"object": change["kind"], "title": title,
            "label": labels.get(delivery["state"], wording.JOB_STATE_FALLBACK), "tone": tone, "simulated": simulated}


def _execution_steps(conn: Conn, change: dict[str, Any]) -> dict[str, Any]:
    """Étapes enregistrées de la demande, réelles et simulées présentées séparément (T02)."""
    from ..executions.queue import JOB_LABELS

    split = outcome.steps(conn, change["id"])
    for group in split.values():
        for step in group:
            step["job_label"] = JOB_LABELS.get(step["job_kind"], wording.JOB_FALLBACK)
            step["name"] = wording.step_name(step["name"])
    return {**split, "simulated_note": outcome.SIMULATED_NOTE if split["simulated"] else None}


def change_view(conn: Conn, principal: Principal, change: dict[str, Any]) -> dict[str, Any]:
    project = conn.execute("SELECT * FROM projects WHERE id = %s", (change["project_id"],)).fetchone()
    version = conn.execute("SELECT * FROM request_versions WHERE change_id = %s AND version_no = %s",
                           (change["id"], change["current_version_no"])).fetchone()
    if version is None and change["kind"] == "modify":
        # Point de départ d'une modification : le besoin en vigueur sur le déploiement.
        version = conn.execute(
            "SELECT v.* FROM changes c JOIN request_versions v ON v.change_id = c.id "
            "AND v.version_no = c.current_version_no WHERE c.deployment_id = %s "
            "AND c.state IN ('succeeded', 'partially_succeeded') ORDER BY c.created_at DESC LIMIT 1",
            (change["deployment_id"],)).fetchone()
    revision = conn.execute("SELECT * FROM request_revisions WHERE change_id = %s AND revision_no = %s",
                            (change["id"], change["current_revision_no"])).fetchone()
    plan = conn.execute("SELECT * FROM plans WHERE change_id = %s ORDER BY created_at DESC LIMIT 1",
                        (change["id"],)).fetchone()
    deployment = conn.execute("SELECT * FROM deployments WHERE id = %s",
                              (change["deployment_id"],)).fetchone() if change["deployment_id"] else None
    pending_retry = conn.execute("SELECT id, host_ids, bundle_digest, requested_at FROM retry_requests "
                                 "WHERE change_id = %s AND status = 'pending' ORDER BY requested_at DESC LIMIT 1",
                                 (change["id"],)).fetchone()
    creator = conn.execute("SELECT display_name FROM users WHERE id = %s", (change["created_by"],)).fetchone()
    from .. import itsm as itsm_mod

    itsm_tickets = itsm_mod.list_tickets_for_change(conn, change["id"])
    delivery = _delivery_row(conn, change)
    last = _last_transition(conn, change["id"])
    summary = change_summary(conn, change)
    from ..approvals import decisions as approval_decisions
    from ..apps import delivery_request
    from ..dryrun import delivery as delivery_dryrun
    from ..express import brief as deployment_brief
    from ..inbox import statusline

    is_delivery = change["kind"] == "app_deploy" and delivery is not None

    return {
        **summary,
        # T08 : la décision d'approbation, visible sans ouvrir la chronologie.
        "decisions": approval_decisions.for_change(conn, change),
        "execution_steps": _execution_steps(conn, change),
        # T07 : où en est la demande, qui doit agir, quelle est l'action suivante.
        "status_line": statusline.build(conn, principal, change, label=summary["state_label"],
                                        reason=summary["reason"]),
        "subject": _change_subject(conn, change, version, revision, deployment, delivery),
        "stage": presentation.stage(change["state"], has_version=bool(change["current_version_no"]),
                                    previous_state=last["from_state"] if last else None),
        "result": _change_result(change, deployment, delivery, summary["simulated"]),
        "project": {"id": str(project["id"]), "slug": project["slug"], "name": project["name"]},
        "created_by": creator["display_name"] if creator else None,
        # T09 : une livraison n'a pas de besoin saisi ; ses informations sont rangées par origine réelle.
        "need": version["need"] if version and not is_delivery else None,
        "need_provenance": version["provenance"] if version and not is_delivery else None,
        "delivery_request": delivery_request.sections(
            conn, change, delivery, version,
            {"label": SERVICE_STATUS.get(deployment["service_status"], "À vérifier"),
             "checked_at": deployment["service_checked_at"]} if deployment else None,
        ) if is_delivery else None,
        # Parcours express : présentation du déploiement à l'approbateur, puis exécution et vérification.
        "deployment_brief": deployment_brief.build(conn, principal, change, delivery) if is_delivery else None,
        "revision": revision_view(conn, revision, project) if revision else None,
        "plan": plan_view(conn, plan, conn.execute(
            "SELECT * FROM request_revisions WHERE change_id = %s AND revision_no = %s",
            (change["id"], plan["revision_no"])).fetchone()) if plan else None,
        "deployment": (
            {
                **deployment_summary(conn, deployment),
                # « subject » : le service est l'objet de la demande ; « host » : il ne fait que l'héberger.
                "role": "subject" if presentation.service_is_subject(change["kind"]) else "host",
                "service_card": _service_card(conn, deployment, principal),
            }
            if deployment
            else None
        ),
        "pending_retry": {"id": str(pending_retry["id"]), "host_ids": pending_retry["host_ids"],
                          "bundle_digest": pending_retry["bundle_digest"],
                          "requested_at": iso(pending_retry["requested_at"])} if pending_retry else None,
        "environment_freeze": freeze_view(freezes.active(conn, change["environment_id"]))
        if change["environment_id"] else None,
        "itsm": {
            "tickets": itsm_tickets,
            "simulated": True,
        },
        # T10 : la simulation à blanc d'une livraison porte sur la livraison ; sinon le bouton n'est pas offert.
        "simulation": delivery_dryrun.availability(principal, change) if is_delivery else None,
        "allowed_actions": workflow.available_actions(conn, principal, "change", change),
        # Lien de lecture (pas une action) : offert seulement à qui peut lire le journal de ce projet.
        "audit_readable": audit_journal.can_read(principal, change["project_id"]),
    }


def _composition_view(conn: Conn, dep: dict[str, Any], host_rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """F02 : résumé des membres de composition et de leur état (lecture seule)."""
    from .. import composition as composition_mod

    tpl = registry.template_by_id(conn, dep["template_version_id"])
    contract = tpl["contract"]
    if not composition_mod.has_composition(contract):
        return None
    by_member: dict[str, list[dict[str, Any]]] = {}
    for h in host_rows:
        mid = h.get("composition_member")
        if mid:
            by_member.setdefault(mid, []).append(h)
    members_out = []
    for m in composition_mod.members(contract):
        hosts_m = by_member.get(m["id"]) or []
        members_out.append(
            {
                "id": m["id"],
                "title": m["title"],
                "depends_on": list(m.get("depends_on") or []),
                "hosts": [
                    {
                        "id": str(h["id"]),
                        "name": h["name"],
                        "deployment_state": h["deployment_state"],
                    }
                    for h in hosts_m
                ],
            }
        )
    return {"members": members_out}


def deployment_summary(conn: Conn, dep: dict[str, Any]) -> dict[str, Any]:
    tpl = registry.template_by_id(conn, dep["template_version_id"])
    env = conn.execute("SELECT slug, name, is_production FROM environments WHERE id = %s",
                       (dep["environment_id"],)).fetchone()
    return {"id": str(dep["id"]), "template": {"slug": dep["template_slug"], "version": tpl["version"],
                                               "title": tpl["contract"]["title"], "status": tpl["status"]},
            "environment": dict(env), "status": dep["status"], "status_label": DEPLOYMENT_STATUS[dep["status"]],
            "instances": dep["instances"],
            "service_status": dep["service_status"], "service_status_label": SERVICE_STATUS[dep["service_status"]],
            "service_reason": dep["service_reason"], "service_checked_at": iso(dep["service_checked_at"]),
            "created_at": iso(dep["created_at"])}


def _service_card(conn: Conn, dep: dict[str, Any], principal: Principal | None = None) -> dict[str, Any]:
    from ..deployments import service_card

    return service_card.build(conn, dep, principal=principal)


def deployment_view(conn: Conn, principal: Principal, dep: dict[str, Any]) -> dict[str, Any]:
    from ..deployments import service_card

    changes = conn.execute("SELECT * FROM changes WHERE deployment_id = %s ORDER BY created_at", (dep["id"],))
    host_rows = conn.execute("SELECT * FROM hosts WHERE deployment_id = %s ORDER BY name", (dep["id"],)).fetchall()
    return {
        **deployment_summary(conn, dep),
        "project_id": str(dep["project_id"]),
        # T06 : chaque contrôle de santé porte son libellé ; l'écran n'affiche pas le code du contrôle.
        "service_checks": [
            {**block, "checks": [{**c, "label": wording.check_label(c.get("type"))}
                                 for c in (block.get("checks") or []) if isinstance(c, dict)]}
            for block in (dep["service_checks"] or []) if isinstance(block, dict)
        ],
        "service_card": service_card.build(conn, dep, principal=principal),
        "hosts": [
            {
                "id": str(h["id"]),
                "name": h["name"],
                "deployment_state": h["deployment_state"],
                "deployment_state_label": HOST_STATES.get(h["deployment_state"], h["deployment_state"]),
                "composition_member": h.get("composition_member"),
                "health": hosts_mod.health(conn, h),
            }
            for h in host_rows
        ],
        "composition": _composition_view(conn, dep, host_rows),
        "changes": [change_summary(conn, c) for c in changes.fetchall()],
        "allowed_actions": workflow.available_actions(conn, principal, "deployment", dep),
    }


def job_view(conn: Conn, job: dict[str, Any]) -> dict[str, Any]:
    from ..executions import quotas as fair

    steps = conn.execute("SELECT * FROM job_steps WHERE job_id = %s ORDER BY seq", (job["id"],)).fetchall()
    wait = job.get("wait_reason")
    # T06 : libellés fonctionnels fournis par le serveur ; l'écran n'affiche jamais le code.
    refusal = next((s["summary"].get("reason") for s in reversed(steps)
                    if s["state"] == "failed" and isinstance(s["summary"], dict) and s["summary"].get("reason")),
                   None) if job["blocked_reason"] else None
    from ..executions.queue import JOB_LABELS

    return {"id": str(job["id"]), "kind": job["kind"], "class": job["class"], "state": job["state"],
            "kind_label": JOB_LABELS.get(job["kind"], wording.JOB_FALLBACK),
            "state_label": wording.job_state_label(job["state"]),
            "attempts": job["attempts"], "blocked_reason": job["blocked_reason"],
            "blocked_reason_label": wording.block_reason_label(job["blocked_reason"], refusal),
            "wait_reason": wait,
            "wait_reason_label": fair.waiting_reason_label(wait),
            "dispatched_at": iso(job["dispatched_at"]), "cancel_requested_at": iso(job["cancel_requested_at"]),
            "created_at": iso(job["created_at"]), "finished_at": iso(job["finished_at"]),
            # T02 : un job dont une étape est simulée n'est jamais affiché « réussi ».
            "simulated": any(s["simulated"] for s in steps),
            "steps": [{"seq": s["seq"], "name": wording.step_name(s["name"]), "state": s["state"],
                       "simulated": s["simulated"],
                       "started_at": iso(s["started_at"]), "finished_at": iso(s["finished_at"]),
                       "summary": s["summary"]} for s in steps]}


def _event_data(data: dict[str, Any], event_type: str = "") -> dict[str, Any]:
    if isinstance(data.get("step"), str):
        return {**data, "step": wording.step_name(data["step"])}
    # T07 : un changement d'état déjà enregistré se relit avec le libellé en vigueur (« En attente
    # d'approbation », pas l'ancien « Plan prêt »). Une fin en simulation garde son libellé propre.
    if event_type == "change.state" and data.get("to") in STATES and data["to"] != "succeeded":
        return {**data, "label": STATES[data["to"]]}
    return data


def event_view(row: dict[str, Any]) -> dict[str, Any]:
    from ..events import scrub_event_data
    from ..executions.queue import JOB_LABELS

    data = row["data"] if isinstance(row["data"], dict) else {}
    # T06 : libellés fonctionnels de l'événement et, pour un événement de job, de l'étape concernée.
    job_label = (JOB_LABELS.get(str(data.get("kind")), wording.JOB_FALLBACK)
                 if str(row["type"]).startswith("job.") else None)
    return {"id": row["id"], "type": row["type"], "label": wording.event_label(row["type"]),
            "job_label": job_label,
            "source": row["source"], "severity": row["severity"],
            "occurred_at": iso(row["occurred_at"]), "job_id": str(row["job_id"]) if row["job_id"] else None,
            "correlation_id": str(row["correlation_id"]) if row["correlation_id"] else None,
            "data": _event_data(scrub_event_data(data), str(row["type"]))}


def host_view(conn: Conn, host: dict[str, Any]) -> dict[str, Any]:
    base = hosts_mod.view(conn, host)
    dep = conn.execute("SELECT * FROM deployments WHERE id = %s", (host["deployment_id"],)).fetchone()
    tpl = registry.template_by_id(conn, host["template_version_id"])
    base["deployment"] = {"id": str(dep["id"]), "service_status": dep["service_status"],
                          "service_status_label": SERVICE_STATUS[dep["service_status"]]}
    base["template"] = {"slug": tpl["slug"], "version": tpl["version"], "title": tpl["contract"]["title"]}
    return base
