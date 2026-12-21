"""Parcours express « Déployer une application » : une phrase, les prérequis, le plan, une seule approbation,
une exécution honnête.

Le parcours réutilise la livraison d'application existante : la demande ouverte est une demande `app_deploy`
ordinaire, soumise au plan, approuvée une fois par une personne, exécutée par le worker et inscrite au journal.

Niveau de preuve : testé localement (PostgreSQL éphémère) ; VM d'applications plantée, livraison SIMULÉE.
"""

from __future__ import annotations

from test_adr0022_apps import APP, _approve, _fiche, _plant_host, _publish, _release

API = "/api/v1"
SENTENCE = "Déploie la nouvelle version du portail sur la VM de dev déjà utilisée par l'équipe Vitrine."
READY = {"version": 2, "moment": "asap", "confirm_replace": True, "confirm_controls": True}


def _running_v1(api, conn, demo, worker):
    """Portail v1 en service (livraison simulée) sur une VM existante, puis v2 publiée."""
    host = _plant_host(conn, demo)
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, {**APP, "secrets": []}, 0).status_code == 200
    _p, rel = _release(alice)
    _approve(api, worker, rel["change_id"])
    v2 = {**APP, "secrets": [], "env": [{"name": "APP_MODE", "value": "maintenance"}]}
    assert _publish(alice, v2, 1, reason="Nouvelle version").status_code == 200
    return alice, host


def _eval(client, text=SENTENCE, selection=None):
    r = client.post(f"{API}/express/deploy/evaluate", json={"text": text, "selection": selection or {}})
    assert r.status_code == 200, r.text
    return r.json()


def _checks(result):
    return {c["id"]: c for c in result["checks"]}


def _field(result, fid):
    return next(f for f in result["reading"]["fields"] if f["id"] == fid)


def test_phrase_prerequis_plan_puis_une_seule_approbation_et_fin_simulee(api, conn, demo, worker):
    alice, host = _running_v1(api, conn, demo, worker)
    jobs_before = conn.execute("SELECT count(*) AS n FROM jobs").fetchone()["n"]

    # Étape 1 : la phrase est reformulée, chaque information avec son origine ; rien n'est écrit.
    first = _eval(alice)
    assert _field(first, "application")["origin"] == "explicit"
    assert _field(first, "environment")["origin"] == "explicit"
    assert _field(first, "host")["origin"] == "known" and _field(first, "host")["value"] == str(host)
    assert _field(first, "version")["origin"] == "proposed" and _field(first, "version")["value"] == 2
    assert _field(first, "requester")["origin"] == "known"
    assert conn.execute("SELECT count(*) AS n FROM jobs").fetchone()["n"] == jobs_before

    # Étape 2 : la grille dit ce qui manque ; seules les questions nécessaires sont posées.
    c = _checks(first)
    assert c["version"]["status"] == "to_complete" and c["window"]["status"] == "to_complete"
    assert c["vm"]["status"] == "validated" and c["vm_allowed"]["status"] == "validated"
    assert c["capability"]["status"] == "simulated" and c["repository"]["status"] == "unavailable"
    assert c["notification"]["status"] == "unverified"
    assert c["vm_observed"]["status"] in ("unverified", "simulated")
    assert {q["field"] for q in first["reading"]["questions"]} == {"version", "moment"}
    assert first["can_submit"] is False and first["plan"] is None
    assert all(set(ch) >= {"status", "status_label", "next", "required"} for ch in first["checks"])

    # Étapes 3 et 4 : la personne confirme ; le plan est celui d'une livraison, jamais d'une création de VM.
    ready = _eval(alice, selection=READY)
    assert _field(ready, "version")["origin"] == "chosen"
    assert ready["can_submit"] is True, ready["blockers"]
    plan = ready["plan"]
    assert plan["current_version"] == 1 and plan["new_version"] == 2
    assert "aucune VM n'est créée" in plan["nature"]
    assert any("APP_MODE" in m or "Variables" in m or "Fichier" in m for m in plan["modified"])
    assert any("VM elle-même" in u for u in plan["unchanged"])
    assert plan["saved"][0].startswith("Rendu de la version 1")
    assert {lim["status"] for lim in plan["limitations"]} >= {"simulated", "unverified", "unavailable"}
    assert plan["approvers"] and "Revenir à la version 1" in plan["rollback"]

    # Un plan relu puis changé n'est pas envoyé.
    stale = alice.post(f"{API}/express/deploy/submit",
                       json={"text": SENTENCE, "selection": READY, "expected_digest": "0" * 64})
    assert stale.status_code == 409 and stale.json()["code"] == "stale_snapshot"

    # Étape 5 : la demande existante est ouverte et soumise ; personne n'a approuvé.
    r = alice.post(f"{API}/express/deploy/submit",
                   json={"text": SENTENCE, "selection": READY, "expected_digest": plan["digest"]})
    assert r.status_code == 200, r.text
    change_id = r.json()["change_id"]
    view = alice.get(f"{API}/changes/{change_id}").json()
    assert view["kind"] == "app_deploy" and view["state"] == "plan_ready"
    assert conn.execute("SELECT count(*) AS n FROM approvals WHERE change_id = %s", (change_id,)).fetchone()["n"] == 0
    audit = conn.execute("SELECT targets, policy_decision FROM audit_log WHERE action = 'express.deploy.submit' "
                         "AND correlation_id = %s", (change_id,)).fetchone()
    assert audit["targets"]["version"] == 2 and audit["policy_decision"]["origins"]["version"] == "chosen"
    assert "capability" in audit["policy_decision"]["limitations"]

    # Page d'approbation spécialisée : nature, besoin, cible, versions, différences, risques, instantané.
    brief = api("bruno").get(f"{API}/changes/{change_id}").json()["deployment_brief"]
    assert brief["express"] is True and brief["need"] == SENTENCE
    assert brief["version"] == {"new": 2, "image": brief["version"]["image"], "current": 1, "current_simulated": True}
    assert "aucune VM n'est créée" in brief["nature"] and brief["requester"]
    assert brief["differences"] and brief["risks"] and brief["controls"] and brief["limitations"]
    assert brief["snapshot"]["digest"] and brief["simulated"]
    assert brief["execution"]["final"] is None
    assert [s["status"] for s in brief["execution"]["steps"]][:2] == ["done", "pending"]
    # Les actions restent celles du serveur : la demandeuse n'approuve pas (approbateur distinct exigé ici).
    assert "approve" not in {a["action"] for a in view["allowed_actions"]}

    # Étape 6 : une approbation humaine, l'exécution simulée, jamais « Succès ».
    plan_row = view["plan"]
    d = api("bruno").post(f"{API}/changes/{change_id}/approvals",
                          json={"decision": "approved", "plan_id": plan_row["id"],
                                "bundle_digest": plan_row["bundle_digest"]})
    assert d.status_code == 200, d.text
    worker.drain(kinds=["app_deploy"])
    done = alice.get(f"{API}/changes/{change_id}").json()
    assert done["state_label"] == "Terminé (simulé)"
    final = done["deployment_brief"]["execution"]["final"]
    assert final["code"] == "simulated" and final["label"] == "Terminé, simulé"
    steps = {s["id"]: s["status"] for s in done["deployment_brief"]["execution"]["steps"]}
    assert steps["deploy"] == "simulated" and steps["approval"] == "done"
    assert done["deployment_brief"]["execution"]["rollback"]["possible"] is True
    assert "Succès" not in str(done["deployment_brief"])


def test_bloquants_secret_creation_de_vm_production_et_aucune_vm(api, conn, demo, worker):
    alice, _host = _running_v1(api, conn, demo, worker)
    # Un secret dans la phrase : jamais repris, jamais renvoyé, envoi refusé.
    secret = _eval(alice, "Déploie le portail en dev, mot de passe: hunter2", READY)
    assert secret["can_submit"] is False and secret["blockers"][0]["id"] == "text_secret"
    assert "hunter2" not in str(secret)
    r = alice.post(f"{API}/express/deploy/submit",
                   json={"text": "Déploie le portail en dev, mot de passe: hunter2", "selection": READY,
                         "expected_digest": "x"})
    assert r.status_code == 422 and r.json()["code"] == "express_not_ready"
    # Une création de VM ne déclenche pas de parcours de création : elle est signalée et bloque l'envoi.
    create = _eval(alice, "Crée une nouvelle VM pour le portail en dev", READY)
    assert create["reading"]["machine_creation"] and create["blockers"][0]["id"] == "machine_creation"
    # Production : aucune VM et déploiement réel non disponible ; le parcours ne crée rien.
    prod = _eval(alice, "Déploie le portail en prod", {"environment": "prod", "version": 2})
    c = _checks(prod)
    assert c["vm"]["status"] == "blocking" and c["vm"]["next"]["to"].endswith("/nouvelle")
    assert c["capability"]["status"] == "blocking" and prod["can_submit"] is False
    # Une valeur technique dans les choix est refusée.
    r = alice.post(f"{API}/express/deploy/evaluate",
                   json={"text": SENTENCE, "selection": {"ip_address": "10.0.0.1"}})
    assert r.status_code == 422 and r.json()["code"] == "locked_field"


def test_brouillon_sans_projet_et_accompagnement(api, demo):
    alice = api("alice")
    r = alice.put(f"{API}/drafts/deployer", json={"step": 1, "title": "Portail en dev",
                                                  "data": {"text": SENTENCE, "selection": {}}})
    assert r.status_code == 200, r.text
    assert alice.get(f"{API}/drafts/deployer").json()["draft"]["data"]["text"] == SENTENCE
    # Un brouillon ne garde jamais de secret.
    bad = alice.put(f"{API}/drafts/deployer", json={"step": 1, "data": {"token": "abc"}})
    assert bad.status_code == 422
    guide = alice.get(f"{API}/coach/wizards/deployer").json()
    assert [s["id"] for s in guide["steps"]] == ["besoin", "prerequis", "complements", "plan", "approbation",
                                               "execution"]
