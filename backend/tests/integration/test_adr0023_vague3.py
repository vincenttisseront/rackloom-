"""ADR-0023, vague 3 : simulation à blanc, retour arrière en un clic, ordre déduit des dépendances.

Niveau de preuve : testé localement (PostgreSQL éphémère). Exécution des livraisons : SIMULÉE.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
import yaml
from psycopg.types.json import Jsonb
from test_adr0022_apps import APP, _approve, _fiche, _plant_host, _publish, _release

import flows
from rackloom import registry
from rackloom.ids import uuid7
from rackloom.intake import suites
from rackloom.projects import freezes

API = "/api/v1"


def _counts(conn) -> tuple[int, ...]:
    conn.commit()
    return tuple(
        conn.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"]
        for t in ("changes", "request_versions", "request_revisions", "jobs", "ipam_reservations", "name_reservations")
    )


# --- Ordre déduit des dépendances ---------------------------------------------------------------


def test_ordre_d_installation_deduit_des_dependances(conn):
    assert registry.component_order([("traefik", ["docker"]), ("docker", [])]) == ["docker", "traefik"]
    # Sans contrainte, l'ordre du template est gardé ; une dépendance absente est ignorée ici.
    assert registry.component_order([("nginx", []), ("fail2ban", ["absent"])]) == ["nginx", "fail2ban"]
    with pytest.raises(registry.CatalogError, match="circulaire"):
        registry.component_order([("a", ["b"]), ("b", ["a"])])
    row = registry.template(conn, "docker-host", "1.0.0")
    reordered = {**row["contract"], "components": list(reversed(row["contract"]["components"]))}
    comps = registry.template_components(conn, reordered)
    assert [(c["slug"], c["position"], c["after"]) for c in comps] == [
        ("docker", 1, []),
        ("traefik", 2, ["docker"]),
    ]


def test_ordre_affiche_dans_le_catalogue(api):
    admin = api("admin")
    r = admin.get(f"{API}/admin/templates/docker-host/versions/1.0.0")
    assert r.status_code == 200, r.text
    assert [(c["slug"], c["after"]) for c in r.json()["components"]] == [("docker", []), ("traefik", ["docker"])]


# --- Simulation à blanc -------------------------------------------------------------------------


def test_simulation_a_blanc_ne_cree_rien(api, conn, demo):
    alice = api("alice")
    before = _counts(conn)
    r = alice.post(f"{API}/projects/vitrine/dry-run", json={"need": flows.need(environment="dev")})
    assert r.status_code == 200, r.text
    sim = r.json()
    assert _counts(conn) == before
    assert sim["outcome"] == "pass", sim
    assert [s["id"] for s in sim["steps"]] == ["resolution", "plan", "approval", "execution", "configuration", "health"]
    assert sim["environment"]["slug"] == "dev"
    execution = next(s for s in sim["steps"] if s["id"] == "execution")
    assert {c["id"] for c in execution["checks"]} == {"R010", "R020", "R080", "R090", "R095", "R140"}
    assert any(x["id"] == "R040" for x in execution["later"])
    config = next(s for s in sim["steps"] if s["id"] == "configuration")
    assert config["components"][0]["position"] == 1
    assert "aucune demande" in sim["note"]
    row = conn.execute("SELECT * FROM dry_runs").fetchone()
    assert (row["subject"], row["outcome"], row["blocked_at"]) == ("need", "pass", None)
    hist = alice.get(f"{API}/projects/vitrine/dry-runs").json()["items"]
    assert hist[0]["outcome"] == "pass" and hist[0]["environment"] == "dev"

    # Même schéma de besoin que la demande : un champ technique est refusé.
    bad = alice.post(f"{API}/projects/vitrine/dry-run", json={"need": {**flows.need(environment="dev"), "vlan": 120}})
    assert bad.status_code == 422 and bad.json()["code"] == "locked_field"
    # Hors périmètre : 404 ; dans le périmètre sans le rôle opérateur : 403.
    assert api("chloe").post(f"{API}/projects/vitrine/dry-run", json={"need": flows.need()}).status_code == 404
    assert api("bruno").post(f"{API}/projects/vitrine/dry-run", json={"need": flows.need()}).status_code == 403


def test_simulation_bloquee_par_le_gel_et_reponse_manquante(api, conn, demo):
    freezes.freeze(conn, demo.principal("bruno", step_up=True), demo.env("vitrine", "dev")["id"], "Gel de test")
    conn.commit()
    alice = api("alice")
    sim = alice.post(f"{API}/projects/vitrine/dry-run", json={"need": flows.need(environment="dev")}).json()
    assert sim["outcome"] == "blocked" and sim["blocked_at"] == "execution"
    assert "env_frozen" in sim["codes"]
    assert "Démarrage de l'exécution" in sim["label"]
    # Sans environnement choisi et avec plusieurs candidats : réponse manquante, rien de plus.
    sim = alice.post(f"{API}/projects/vitrine/dry-run", json={"need": flows.need()}).json()
    if sim["outcome"] == "incomplete":
        assert sim["steps"][0]["status"] == "incomplete" and len(sim["steps"]) == 1


def test_simulation_d_une_demande_existante(api, conn, demo):
    alice = api("alice")
    change = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Agenda"}).json()
    v = alice.post(f"{API}/changes/{change['id']}/versions",
                   json={"need": flows.need(environment="dev"), "base_version_no": 0, "source": "webui"})
    assert v.status_code == 200, v.text
    r = alice.post(f"{API}/changes/{change['id']}/dry-run", json={})
    assert r.status_code == 200, r.text
    assert r.json()["outcome"] == "pass"
    assert alice.get(f"{API}/changes/{change['id']}").json()["state"] == "draft"
    row = conn.execute("SELECT subject, change_id FROM dry_runs").fetchone()
    assert row["subject"] == "change" and str(row["change_id"]) == change["id"]


# --- Retour arrière -----------------------------------------------------------------------------


def test_retour_arriere_d_une_application_en_un_clic(api, conn, demo, worker):
    _plant_host(conn, demo, env="dev")
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    alice.put(f"{API}/projects/vitrine/apps/portail/secrets/DB_PASSWORD", json={"value": "s3cr3t-de-test"})
    _, r1 = _release(alice)
    _approve(api, worker, r1["change_id"])
    listing = alice.get(f"{API}/projects/vitrine/rollback").json()
    item = next(i for i in listing["items"] if i["id"] == "app:portail:dev")
    assert not item["eligible"] and item["reason"].startswith("aucune version précédente")

    assert _publish(alice, {**APP, "size": "medium"}, 1, reason="Plus de mémoire").status_code == 200
    _, r2 = _release(alice)
    _approve(api, worker, r2["change_id"])
    items = alice.get(f"{API}/projects/vitrine/rollback").json()["items"]
    item = next(i for i in items if i["id"] == "app:portail:dev")
    assert item["eligible"] and (item["current"], item["target"]) == ("version 2", "version 1")

    pv = alice.post(f"{API}/projects/vitrine/rollback/preview", json={"item": "app:portail:dev"})
    assert pv.status_code == 200, pv.text
    preview = pv.json()
    assert preview["outcome"] == "ready" and preview["target_version"] == 1
    assert "memory" in {r["field"] for r in preview["rows"]}
    body = {"item": "app:portail:dev", "reason": "Version 2 trop gourmande"}
    stale = alice.post(f"{API}/projects/vitrine/rollback", json={**body, "digest": "0" * 64})
    assert stale.status_code == 409 and stale.json()["code"] == "stale_preview"
    done = alice.post(f"{API}/projects/vitrine/rollback", json={**body, "digest": preview["digest"]})
    assert done.status_code == 200, done.text
    out = done.json()
    change = alice.get(f"{API}/changes/{out['change_id']}").json()
    assert change["state"] in ("draft", "plan_ready") and change["title"].startswith("Revenir à portail v1")
    release = conn.execute("SELECT rollback_of, app_version FROM app_releases WHERE change_id = %s",
                           (out["change_id"],)).fetchone()
    assert release["app_version"] == 1 and str(release["rollback_of"]) == preview["target_release_id"]
    hist = alice.get(f"{API}/projects/vitrine/rollback").json()
    assert hist["history"][0]["to"] == "version 1" and hist["history"][0]["reason"] == body["reason"]
    again = alice.post(f"{API}/projects/vitrine/rollback", json={**body, "digest": preview["digest"]})
    assert again.status_code == 409 and again.json()["code"] == "not_rollbackable"
    audits = [r["action"] for r in conn.execute("SELECT action FROM audit_log WHERE action LIKE 'rollback.%%'")]
    assert audits == ["rollback.prepare"]
    # Rien ne s'exécute à la préparation ; l'approbation reste humaine (ici, Bruno).
    assert not conn.execute("SELECT 1 FROM jobs WHERE change_id = %s AND kind = 'app_deploy'",
                            (out["change_id"],)).fetchone()
    assert api("chloe").get(f"{API}/projects/vitrine/rollback").status_code == 404


def _vm(conn, demo, alice, *, instances, needs):
    """Déploiement planté et ses demandes réussies successives (création puis modifications)."""
    p, e = demo.project("vitrine"), demo.env("vitrine", "dev")
    tpl = conn.execute(
        "SELECT id FROM template_versions WHERE slug = 'ubuntu-web' AND status = 'published' "
        "ORDER BY version DESC LIMIT 1"
    ).fetchone()
    ids = []
    for i, need in enumerate(needs):
        c = alice.post(f"{API}/projects/vitrine/changes", json={"title": f"Étape {i}"}).json()
        v = alice.post(
            f"{API}/changes/{c['id']}/versions",
            json={"need": need, "base_version_no": 0, "source": "webui"},
        )
        assert v.status_code == 200, v.text
        ids.append(c["id"])
    stack_id, dep_id = uuid7(), uuid7()
    conn.execute("SET CONSTRAINTS ALL DEFERRED")
    conn.execute(
        "INSERT INTO stacks (id, slug, project_id, environment_id, backend_kind, backend_ref) "
        "VALUES (%s, %s, %s, %s, 'local_demo', 'v3')",
        (stack_id, f"v3-{stack_id.hex}", p["id"], e["id"]),
    )
    conn.execute(
        "INSERT INTO deployments (id, project_id, environment_id, template_slug, template_version_id, stack_id, "
        "created_by_change_id, owner_id, status, service_status, service_reason, service_checked_at, service_checks, "
        "instances) VALUES (%s, %s, %s, 'ubuntu-web', %s, %s, %s, %s, 'active', 'ready', 'ok', now(), '[]', %s)",
        (dep_id, p["id"], e["id"], tpl["id"], stack_id, ids[0], demo.user("alice")["id"],
         Jsonb([{"name": f"vit-dev-web-{n:02d}", "size_tier": "standard", "vcpu": 2, "memory_mb": 4096, "disk_gb": 40}
                for n in range(1, instances + 1)])),
    )
    now = datetime.now(UTC)
    for i, cid in enumerate(ids):
        conn.execute(
            "UPDATE changes SET kind = %s, deployment_id = %s, state = 'succeeded', updated_at = %s WHERE id = %s",
            ("create" if i == 0 else "modify", dep_id, now - timedelta(days=len(ids) - i), cid),
        )
    conn.commit()
    return dep_id, ids


def test_retour_arriere_d_une_machine_reprend_le_besoin_precedent(api, conn, demo):
    alice = api("alice")
    first = flows.need(environment="dev", size_tier="standard", lifetime_until=flows.until(10))
    second = flows.need(environment="dev", size_tier="standard", lifetime_until=flows.until(20))
    dep_id, ids = _vm(conn, demo, alice, instances=1, needs=[first, second])
    item_id = f"vm:{dep_id}"
    item = next(i for i in alice.get(f"{API}/projects/vitrine/rollback").json()["items"] if i["id"] == item_id)
    assert item["eligible"], item
    pv = alice.post(f"{API}/projects/vitrine/rollback/preview", json={"item": item_id}).json()
    assert pv["outcome"] == "ready", pv["blocked"]
    assert pv["rows"] == [{"field": "lifetime_until", "label": "Date de fin", "before": flows.until(20),
                           "after": flows.until(10), "change": "modified"}]
    done = alice.post(f"{API}/projects/vitrine/rollback",
                      json={"item": item_id, "reason": "Date de fin d'origine", "digest": pv["digest"]})
    assert done.status_code == 200, done.text
    change = alice.get(f"{API}/changes/{done.json()['change_id']}").json()
    assert change["state"] == "draft" and change["title"].startswith("Retour arrière vers CHG-")
    version = conn.execute("SELECT source, need FROM request_versions WHERE change_id = %s",
                           (done.json()["change_id"],)).fetchone()
    assert version["source"] == "rollback" and version["need"]["inputs"]["lifetime_until"] == flows.until(10)


def test_retour_arriere_qui_supprimerait_une_machine_est_bloque(api, conn, demo):
    alice = api("alice")
    one = flows.need(environment="dev", size_tier="standard", quantity=1)
    two = flows.need(environment="dev", size_tier="standard", quantity=2)
    dep_id, _ = _vm(conn, demo, alice, instances=2, needs=[one, two])
    pv = alice.post(f"{API}/projects/vitrine/rollback/preview", json={"item": f"vm:{dep_id}"}).json()
    assert pv["outcome"] == "blocked"
    assert "deletion_blocked" in {b["code"] for b in pv["blocked"]}
    r = alice.post(f"{API}/projects/vitrine/rollback",
                   json={"item": f"vm:{dep_id}", "reason": "Une seule machine", "digest": pv["digest"]})
    assert r.status_code == 422 and r.json()["code"] in {"deletion_blocked", *[b["code"] for b in pv["blocked"]]}


# --- Accompagnement -----------------------------------------------------------------------------


def test_suite_1_2_0_et_accompagnement_des_nouveaux_assistants(api):
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    raw = yaml.safe_load((root / "catalog/prompts/accompagnement-etapes/1.2.0/suite.yaml").read_text())
    ids = {s["id"] for s in suites.check(raw, strict=False)["body"]["steps"]}
    assert {"dryrun/lecture", "rollback/element", "rollback/verifier"} <= ids
    alice = api("alice")
    r = alice.post(f"{API}/coach/assist", json={"wizard": "dryrun", "step": "lecture", "project": "vitrine",
                                                 "values": {}, "observed": ["env_frozen"]})
    assert r.status_code == 200, r.text
    assert any("gelé" in t for t in r.json()["tips"])
    r = alice.post(f"{API}/coach/assist", json={"wizard": "rollback", "step": "verifier", "project": "vitrine",
                                                 "values": {}})
    assert r.status_code == 200 and r.json()["questions"]
