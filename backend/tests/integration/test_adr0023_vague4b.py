"""ADR-0023, vague 4b : état des serveurs et des conteneurs d'infrastructure, dérive continue, mises à jour.

Niveau de preuve : testé localement (PostgreSQL éphémère). Observations des conteneurs et livraisons : SIMULÉES.
Aucune version plus récente de Traefik n'est inventée dans le catalogue : la mise à jour du socle est exercée
avec une version de test du template publiée dans un catalogue temporaire.
"""

from __future__ import annotations

import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml
from test_adr0022_apps import APP, _approve, _fiche, _plant_host, _publish, _release

import flows
from rackloom import clock, fleet, registry
from rackloom.config import get_settings
from rackloom.db import Jsonb
from rackloom.fleet import actions
from rackloom.ids import uuid7
from rackloom.intake import suites
from rackloom.worker import handlers

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]


def _host(conn, demo, alice, *, template="docker-host", name="vit-dev-ctr-01", need=None):
    """Déploiement planté avec une vraie demande de création réussie (son besoin sert aux demandes suivantes)."""
    need = need or flows.need(template=template, environment="dev", size_tier="test_leger")
    c = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Hôte"}).json()
    v = alice.post(f"{API}/changes/{c['id']}/versions", json={"need": need, "base_version_no": 0, "source": "webui"})
    assert v.status_code == 200, v.text
    p, e = demo.project("vitrine"), demo.env("vitrine", "dev")
    tpl = conn.execute(
        "SELECT id FROM template_versions WHERE slug = %s AND version = '1.0.0'", (template,)
    ).fetchone()
    stack_id, dep_id = uuid7(), uuid7()
    conn.execute("SET CONSTRAINTS ALL DEFERRED")
    conn.execute(
        "INSERT INTO stacks (id, slug, project_id, environment_id, backend_kind, backend_ref) "
        "VALUES (%s, %s, %s, %s, 'local_demo', 'v4b')",
        (stack_id, f"v4b-{stack_id.hex}", p["id"], e["id"]),
    )
    conn.execute(
        "INSERT INTO deployments (id, project_id, environment_id, template_slug, template_version_id, stack_id, "
        "created_by_change_id, owner_id, status, service_status, service_reason, service_checked_at, service_checks, "
        "instances) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'active', 'ready', 'ok', now(), '[]', %s)",
        (dep_id, p["id"], e["id"], template, tpl["id"], stack_id, c["id"], demo.user("alice")["id"],
         Jsonb([{"name": name, "size_tier": "test_leger", "vcpu": 2, "memory_mb": 4096, "disk_gb": 40}])),
    )
    conn.execute(
        "UPDATE changes SET deployment_id = %s, state = 'succeeded', updated_at = %s WHERE id = %s",
        (dep_id, datetime.now(UTC) - timedelta(days=1), c["id"]),
    )
    conn.commit()
    return dep_id, c["id"]


def _publish_test_version(conn, demo, tmp_path) -> dict:
    """docker-host 1.0.0 publié, puis une 1.1.0 de test (journal d'accès Traefik coupé) publiée et promue."""
    row = conn.execute("SELECT digest, status FROM template_versions WHERE slug = 'docker-host' "
                       "AND version = '1.0.0'").fetchone()
    if row["status"] != "published":
        registry.publish_action(conn, demo.principal("pub"), "docker-host", "1.0.0", "publish", "Hôte", row["digest"])
    cat = tmp_path / "catalog"
    shutil.copytree(ROOT / "catalog", cat)
    src = cat / "templates" / "docker-host" / "1.0.0" / "template.yaml"
    data = yaml.safe_load(src.read_text(encoding="utf-8"))
    data["version"] = "1.1.0"
    for comp in data["components"]:
        if comp["component"] == "traefik":
            comp["config"]["access_log"] = False
    (cat / "templates" / "docker-host" / "1.1.0").mkdir()
    (cat / "templates" / "docker-host" / "1.1.0" / "template.yaml").write_text(
        yaml.safe_dump(data, allow_unicode=True), encoding="utf-8"
    )
    registry.load(conn, cat)
    new = conn.execute("SELECT * FROM template_versions WHERE slug = 'docker-host' AND version = '1.1.0'").fetchone()
    registry.publish_action(conn, demo.principal("pub"), "docker-host", "1.1.0", "publish", "Test", new["digest"])
    conn.commit()
    return new


# --- Lecture de l'état ---------------------------------------------------------------------------


def test_etat_des_serveurs_et_conteneurs_d_infrastructure(api, conn, demo, worker):
    alice = api("alice")
    dep_id, _ = _host(conn, demo, alice)
    r = alice.get(f"{API}/projects/vitrine/fleet")
    assert r.status_code == 200, r.text
    body = r.json()
    assert any(s["deployment_id"] == str(dep_id) for s in body["servers"])
    host = next(i for i in body["infra"] if i["deployment_id"] == str(dep_id))
    comps = {c["slug"]: c for c in host["components"]}
    assert set(comps) == {"docker", "traefik"}
    # L'image attendue de Traefik est celle que le rôle du catalogue épingle par empreinte.
    defaults = yaml.safe_load((ROOT / "catalog/ansible/roles/rackloom.traefik/1.0.0/defaults/main.yml").read_text())
    assert comps["traefik"]["image"] == defaults["rackloom_traefik_image"] and "@sha256:" in comps["traefik"]["image"]
    assert comps["traefik"]["status"] == "not_observed" and host["update"] is None
    assert comps["traefik"]["reading"]["proof"] == "none" and comps["traefik"]["reading"]["read_at"] is None
    assert host["policy"]["mode"] == "manual"
    assert api("chloe").get(f"{API}/projects/vitrine/fleet").status_code == 404

    first = alice.post(f"{API}/projects/vitrine/fleet/hosts/{dep_id}/observe")
    assert first.status_code == 200 and first.json()["queued"] is True, first.text
    assert alice.post(f"{API}/projects/vitrine/fleet/hosts/{dep_id}/observe").json()["queued"] is False
    assert api("bruno").post(f"{API}/projects/vitrine/fleet/hosts/{dep_id}/observe").status_code == 403
    worker.drain(kinds=["infra_observe"])
    host = next(i for i in alice.get(f"{API}/projects/vitrine/fleet").json()["infra"]
                if i["deployment_id"] == str(dep_id))
    # T04 : une lecture simulée reste « Simulé », jamais « Conforme ».
    assert {c["status"] for c in host["components"]} == {"simulated"}
    assert all(c["simulated"] for c in host["components"])
    assert {c["reading"]["proof"] for c in host["components"]} == {"simulated"}
    assert {c["status_label"] for c in host["components"]} == {"Simulé"}
    job = conn.execute("SELECT state, result FROM jobs WHERE kind = 'infra_observe'").fetchone()
    assert job["state"] == "succeeded" and job["result"]["correction"] is False

    # Une lecture simulée qui diffère du catalogue reste « Simulé » : ni écart, ni compteur, ni correction.
    dep = conn.execute("SELECT * FROM deployments WHERE id = %s", (dep_id,)).fetchone()
    observed = fleet.simulate_infra(conn, dep)
    for c in observed["components"]:
        if c["slug"] == "traefik":
            c["image"] = "docker.io/library/traefik:latest"
    fleet.record_infra(conn, dep, observed, simulated=True, source="simulated")
    conn.commit()
    body = alice.get(f"{API}/projects/vitrine/fleet").json()
    host = next(i for i in body["infra"] if i["deployment_id"] == str(dep_id))
    traefik = next(c for c in host["components"] if c["slug"] == "traefik")
    assert traefik["status"] == "simulated" and host["drift"] is False and host["reconcilable"] is False
    assert traefik["drifts"] == [] and traefik["differences"] == ["l'image qui tourne n'est pas celle du catalogue"]
    assert body["summary"]["drift"] == 0 and body["summary"]["simulated"] >= 2
    refused = alice.post(f"{API}/projects/vitrine/fleet/reconcile", json={"item": f"vm:{dep_id}", "reason": "Écart vu"})
    assert refused.status_code == 409 and refused.json()["code"] == "no_real_drift", refused.text

    # Lecture réelle et récente qui diffère : « Écart », compté, corrigeable ; même nombre au tableau de bord.
    real = {**observed, "read_at": clock.now().isoformat()}
    fleet.record_infra(conn, dep, real, simulated=False, source="ssh-discovery")
    conn.commit()
    body = alice.get(f"{API}/projects/vitrine/fleet").json()
    host = next(i for i in body["infra"] if i["deployment_id"] == str(dep_id))
    traefik = next(c for c in host["components"] if c["slug"] == "traefik")
    assert traefik["status"] == "drift" and host["drift"] is True
    assert traefik["drifts"] == ["l'image qui tourne n'est pas celle du catalogue"]
    assert traefik["reading"]["source_label"] == "Découverte SSH" and traefik["reading"]["freshness"] == "recent"
    assert body["summary"]["drift"] >= 1
    card = next(p for p in alice.get(f"{API}/dashboard").json()["projects"] if p["slug"] == "vitrine")
    assert card["drift"] == body["summary"]["drift"]

    # La même lecture réelle, vieille de plus de 26 heures : « Lecture périmée », plus comptée ni corrigeable.
    with clock.frozen_at(clock.now() + timedelta(hours=26, minutes=1)):
        body = alice.get(f"{API}/projects/vitrine/fleet").json()
        host = next(i for i in body["infra"] if i["deployment_id"] == str(dep_id))
        traefik = next(c for c in host["components"] if c["slug"] == "traefik")
        assert traefik["status"] == "stale_read" and traefik["status_label"] == "Lecture périmée"
        assert traefik["reading"]["stale_since"] is not None and host["drift"] is False
        assert body["summary"]["drift"] == 0 and body["summary"]["stale_read"] >= 1
        card = next(p for p in alice.get(f"{API}/dashboard").json()["projects"] if p["slug"] == "vitrine")
        assert card["drift"] == 0
        stale = alice.post(f"{API}/projects/vitrine/fleet/reconcile",
                           json={"item": f"vm:{dep_id}", "reason": "Écart vu"})
        assert stale.status_code == 409 and stale.json()["code"] == "no_real_drift"
    with clock.frozen_at(clock.now() + timedelta(hours=25, minutes=59)):
        host = next(i for i in alice.get(f"{API}/projects/vitrine/fleet").json()["infra"]
                    if i["deployment_id"] == str(dep_id))
        assert next(c for c in host["components"] if c["slug"] == "traefik")["status"] == "drift"

    # Lecture impossible : « Observation indisponible », jamais un écart.
    fleet.record_infra(conn, dep, {"template_version_id": str(dep["template_version_id"]), "components": [],
                                   "unavailable": "la découverte SSH n'a encore jamais lu cette machine"},
                       simulated=False, source="ssh-discovery")
    conn.commit()
    host = next(i for i in alice.get(f"{API}/projects/vitrine/fleet").json()["infra"]
                if i["deployment_id"] == str(dep_id))
    assert {c["status"] for c in host["components"]} == {"unavailable"} and host["drift"] is False
    assert all("jamais lu" in c["reading"]["reason"] for c in host["components"])


# --- Mise à jour du socle d'un hôte --------------------------------------------------------------


def test_mise_a_jour_du_socle_fixee_sur_la_demande(api, conn, demo, tmp_path):
    alice = api("alice")
    dep_id, _ = _host(conn, demo, alice)
    target = _publish_test_version(conn, demo, tmp_path)
    host = next(i for i in alice.get(f"{API}/projects/vitrine/fleet").json()["infra"]
                if i["deployment_id"] == str(dep_id))
    assert host["update"]["label"] == "docker-host 1.0.0 → 1.1.0"
    assert [c["slug"] for c in host["update"]["components"]] == ["traefik"]

    item = f"host:{dep_id}"
    locked = alice.post(f"{API}/projects/vitrine/fleet/update",
                        json={"item": item, "reason": "Correctif", "version": "1.1.0"})
    assert locked.status_code == 422 and locked.json()["code"] == "locked_field"
    assert api("bruno").post(f"{API}/projects/vitrine/fleet/update",
                             json={"item": item, "reason": "Correctif"}).status_code == 403
    assert api("chloe").post(f"{API}/projects/vitrine/fleet/update",
                             json={"item": item, "reason": "Correctif"}).status_code == 404
    r = alice.post(f"{API}/projects/vitrine/fleet/update", json={"item": item, "reason": "Correctif Traefik"})
    assert r.status_code == 200, r.text
    out = r.json()
    change = conn.execute("SELECT * FROM changes WHERE id = %s", (out["change_id"],)).fetchone()
    assert change["kind"] == "modify" and change["target_template_version_id"] == target["id"]
    assert change["title"].startswith("Mettre à jour vit-dev-ctr-01 vers docker-host 1.1.0")
    rev = alice.get(f"{API}/changes/{out['change_id']}").json()["revision"]
    assert rev["template"]["version"] == "1.1.0" and rev["template"]["template_version_id"] == str(target["id"])
    assert rev["provenance"]["/service/version"]["source"] == "upgrade_requested", rev["provenance"]
    # Une nouvelle version du besoin garde la cible (jamais recalculée en silence).
    need = conn.execute("SELECT need FROM request_versions WHERE change_id = %s", (out["change_id"],)).fetchone()
    again = alice.post(f"{API}/changes/{out['change_id']}/versions",
                       json={"need": need["need"], "base_version_no": 1, "source": "webui"})
    assert again.status_code == 200, again.text
    assert alice.get(f"{API}/changes/{out['change_id']}").json()["revision"]["template"]["version"] == "1.1.0"
    busy = alice.post(f"{API}/projects/vitrine/fleet/update", json={"item": item, "reason": "Encore"})
    assert busy.status_code == 409 and busy.json()["code"] == "change_in_progress"
    assert [a["action"] for a in conn.execute("SELECT action FROM audit_log WHERE action LIKE 'fleet.%%'")] \
        == ["fleet.update"]
    # Le plan appliqué épingle la nouvelle version sur le déploiement ; aucun job créé à la préparation.
    assert not conn.execute("SELECT 1 FROM jobs WHERE change_id = %s", (out["change_id"],)).fetchone()
    handlers._record_upgrade(conn, change)
    assert conn.execute("SELECT template_version_id FROM deployments WHERE id = %s",
                        (dep_id,)).fetchone()["template_version_id"] == target["id"]


def test_socle_en_automatique_sous_le_role_du_worker(api, conn, demo, tmp_path):
    alice = api("alice")
    dep_id, _ = _host(conn, demo, alice)
    target = _publish_test_version(conn, demo, tmp_path)
    r = alice.put(f"{API}/projects/vitrine/fleet/policy",
                  json={"item": f"host:{dep_id}", "mode": "auto", "reason": "Correctifs du socle"})
    assert r.status_code == 200, r.text
    conn.commit()
    with conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL ROLE rackloom_worker")
        assert actions.sweep(conn)["auto_updates"] == 1
        run = conn.execute("SELECT * FROM update_runs").fetchone()
        assert run["outcome"] in ("submitted", "opened"), run["reason"]
        change = conn.execute("SELECT * FROM changes WHERE id = %s", (run["change_id"],)).fetchone()
        assert change["target_template_version_id"] == target["id"]
        assert not conn.execute("SELECT 1 FROM approvals WHERE change_id = %s", (change["id"],)).fetchone()
        assert actions.sweep(conn)["auto_updates"] == 0


# --- Applications : manuelle ou automatique ------------------------------------------------------


def test_mise_a_jour_d_application_manuelle_puis_automatique(api, conn, demo, worker):
    alice = api("alice")
    _plant_host(conn, demo)
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    alice.put(f"{API}/projects/vitrine/apps/portail/secrets/DB_PASSWORD", json={"value": "s3cr3t-de-test"})
    _preview, release = _release(alice)
    _approve(api, worker, release["change_id"])
    v2 = {**APP, "env": [{"name": "APP_MODE", "value": "maintenance"}]}
    assert _publish(alice, v2, 1, reason="Mode maintenance").status_code == 200
    item = next(a for a in alice.get(f"{API}/projects/vitrine/fleet").json()["apps"] if a["app"] == "portail")
    assert item["id"] == "app:portail:dev" and item["update"]["label"] == "v1 → v2"
    assert item["policy"]["mode"] == "manual"

    bad = alice.put(f"{API}/projects/vitrine/fleet/policy", json={"item": item["id"], "mode": "toujours",
                                                                  "reason": "Suivre"})
    assert bad.status_code == 422
    assert api("bruno").put(f"{API}/projects/vitrine/fleet/policy",
                            json={"item": item["id"], "mode": "auto", "reason": "Suivre"}).status_code == 403
    r = alice.put(f"{API}/projects/vitrine/fleet/policy",
                  json={"item": item["id"], "mode": "auto", "reason": "Suivre les versions publiées"})
    assert r.status_code == 200 and r.json()["mode"] == "auto", r.text
    conn.commit()

    # La faucheuse tourne sous le rôle du worker : elle ouvre et dépose la demande, sans l'approuver.
    with conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL ROLE rackloom_worker")
        out = actions.sweep(conn)
        assert out["auto_updates"] == 1
        run = conn.execute("SELECT * FROM update_runs").fetchone()
        assert run["outcome"] == "submitted", run["reason"]
        change = conn.execute("SELECT * FROM changes WHERE id = %s", (run["change_id"],)).fetchone()
        assert change["created_by"] == demo.user("alice")["id"]
        assert change["state"] not in ("approved", "applying", "succeeded")
        assert not conn.execute("SELECT 1 FROM approvals WHERE change_id = %s", (change["id"],)).fetchone()
        # Un deuxième tour n'ouvre rien de plus.
        assert actions.sweep(conn)["auto_updates"] == 0
        assert conn.execute("SELECT count(*) AS n FROM update_runs").fetchone()["n"] == 1

    manual = alice.post(f"{API}/projects/vitrine/fleet/update", json={"item": item["id"], "reason": "Passer en v2"})
    assert manual.status_code == 200, manual.text
    assert alice.post(f"{API}/projects/vitrine/fleet/update",
                      json={"item": item["id"], "reason": "Encore"}).json()["code"] == "change_in_progress"


def test_automatique_ignore_si_le_droit_est_retire(api, conn, demo, worker):
    alice = api("alice")
    _plant_host(conn, demo)
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    alice.put(f"{API}/projects/vitrine/apps/portail/secrets/DB_PASSWORD", json={"value": "s3cr3t-de-test"})
    _preview, release = _release(alice)
    _approve(api, worker, release["change_id"])
    assert _publish(alice, {**APP, "title": "Portail 2"}, 1, reason="Titre").status_code == 200
    assert alice.put(f"{API}/projects/vitrine/fleet/policy",
                     json={"item": "app:portail:dev", "mode": "auto", "reason": "Suivre"}).status_code == 200
    conn.execute("DELETE FROM role_bindings WHERE user_id = %s AND role = 'operator'", (demo.user("alice")["id"],))
    conn.commit()
    assert actions.sweep(conn)["auto_updates"] == 0
    run = conn.execute("SELECT outcome, reason FROM update_runs").fetchone()
    assert run["outcome"] == "skipped" and "droit" in run["reason"]
    assert actions.sweep(conn)["auto_updates"] == 0
    assert conn.execute("SELECT count(*) AS n FROM update_runs").fetchone()["n"] == 1


# --- Vérification continue et remise en conformité -----------------------------------------------


def test_verification_continue_puis_remise_en_conformite(api, conn, demo):
    alice = api("alice")
    need = flows.need(environment="dev", size_tier="standard")
    dep_id, _ = _host(conn, demo, alice, template="ubuntu-web", name="vit-dev-web-01", need=need)
    assert alice.put(f"{API}/projects/vitrine/fleet/checks",
                     json={"interval_minutes": 30, "reason": "Toutes les demi-heures"}).status_code == 422
    assert api("bruno").put(f"{API}/projects/vitrine/fleet/checks",
                            json={"interval_minutes": 60, "reason": "Chaque heure"}).status_code == 403
    r = alice.put(f"{API}/projects/vitrine/fleet/checks", json={"interval_minutes": 60, "reason": "Chaque heure"})
    assert r.status_code == 200 and r.json()["interval_minutes"] == 60, r.text
    conn.commit()
    assert [p["slug"] for p in fleet.due_projects(conn)] == ["vitrine"]
    with conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL ROLE rackloom_worker")
        out = actions.sweep(conn)
        assert out["checks"] == 1
        assert conn.execute("SELECT count(*) AS n FROM drift_scans WHERE deployment_id = %s",
                            (dep_id,)).fetchone()["n"] == 1
        assert fleet.due_projects(conn) == []
        with clock.frozen_at(clock.now() + timedelta(minutes=61)):
            assert [p["slug"] for p in fleet.due_projects(conn)] == ["vitrine"]

    now = alice.post(f"{API}/projects/vitrine/fleet/check")
    assert now.status_code == 200 and now.json()["drift_scans"] >= 1, now.text
    # T04 : aucune machine comparée (pas de fiche machine ni de fichier de labo) : « Non observé », pas « Conforme ».
    server = next(s for s in alice.get(f"{API}/projects/vitrine/fleet").json()["servers"]
                  if s["deployment_id"] == str(dep_id))
    assert server["drift"]["status"] == "not_observed" and server["reconcilable"] is False
    assert alice.post(f"{API}/projects/vitrine/fleet/reconcile",
                      json={"item": f"vm:{dep_id}", "reason": "Écart vu"}).json()["code"] == "no_real_drift"

    # Écart réel : la ressource de labo a été modifiée hors Rackloom (vCPU 2 attendu, 4 lu).
    dep = conn.execute("SELECT * FROM deployments WHERE id = %s", (dep_id,)).fetchone()
    conn.execute(
        "INSERT INTO hosts (id, project_id, environment_id, deployment_id, template_version_id, change_id, stack_id, "
        "vm_stable_id, name, deployment_state) VALUES (%s, %s, %s, %s, %s, %s, %s, 'vm-t04', 'vit-dev-web-01', "
        "'verified')",
        (uuid7(), dep["project_id"], dep["environment_id"], dep_id, dep["template_version_id"],
         dep["created_by_change_id"], dep["stack_id"]),
    )
    lab = Path(get_settings().data_dir) / "demo-infra" / str(dep_id)
    lab.mkdir(parents=True, exist_ok=True)
    (lab / "vit-dev-web-01.json").write_text('{"vcpu": 4, "memory_mb": 4096, "disk_gb": 40}', encoding="utf-8")
    conn.commit()
    assert alice.post(f"{API}/projects/vitrine/fleet/check").status_code == 200
    body = alice.get(f"{API}/projects/vitrine/fleet").json()
    server = next(s for s in body["servers"] if s["deployment_id"] == str(dep_id))
    assert server["drift"]["status"] == "drift" and server["reconcilable"] is True
    assert server["drift"]["reading"]["proof"] == "lab" and server["drift"]["reading"]["read_at"]
    assert body["summary"]["drift"] >= 1
    card = next(p for p in alice.get(f"{API}/dashboard").json()["projects"] if p["slug"] == "vitrine")
    assert card["drift"] == body["summary"]["drift"]

    # Plus de 26 heures sans nouvelle lecture : « Lecture périmée », la remise en conformité est refusée.
    with clock.frozen_at(clock.now() + timedelta(hours=27)):
        server = next(s for s in alice.get(f"{API}/projects/vitrine/fleet").json()["servers"]
                      if s["deployment_id"] == str(dep_id))
        assert server["drift"]["status"] == "stale_read" and server["reconcilable"] is False
        assert alice.post(f"{API}/projects/vitrine/fleet/reconcile",
                          json={"item": f"vm:{dep_id}", "reason": "Écart vu"}).status_code == 409

    bad = alice.post(f"{API}/projects/vitrine/fleet/update", json={"item": f"vm:{dep_id}", "reason": "Mettre à jour"})
    assert bad.status_code == 422
    r = alice.post(f"{API}/projects/vitrine/fleet/reconcile", json={"item": f"vm:{dep_id}", "reason": "Écart vu"})
    assert r.status_code == 200, r.text
    change = conn.execute("SELECT * FROM changes WHERE id = %s", (r.json()["change_id"],)).fetchone()
    assert change["kind"] == "modify" and change["title"].startswith("Remettre en conformité")
    assert change["target_template_version_id"] is None
    version = conn.execute("SELECT need FROM request_versions WHERE change_id = %s", (change["id"],)).fetchone()
    assert version["need"]["inputs"] == need["inputs"]


def test_suite_1_4_0_et_accompagnement_de_l_etat(api):
    raw = yaml.safe_load((ROOT / "catalog/prompts/accompagnement-etapes/1.4.0/suite.yaml").read_text())
    ids = {s["id"] for s in suites.check(raw, strict=False)["body"]["steps"]}
    assert {"etat/lecture", "etat/action"} <= ids
    alice = api("alice")
    r = alice.post(f"{API}/coach/assist", json={"wizard": "etat", "step": "action", "project": "vitrine",
                                                 "values": {}})
    assert r.status_code == 200, r.text
    assert r.json()["questions"] and any("approbation reste humaine" in t for t in r.json()["tips"])
    r = alice.post(f"{API}/coach/assist", json={"wizard": "etat", "step": "action", "project": "vitrine",
                                                 "values": {"image": "traefik:latest"}})
    assert r.status_code == 200 and "traefik:latest" not in r.text
