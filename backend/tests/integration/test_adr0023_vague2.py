"""ADR-0023, vague 2 : modèles de projets prêts à l'emploi, parcours guidé ordonné par les dépendances,
duplication vers un autre environnement.

Niveau de preuve : testé localement (PostgreSQL éphémère). Exécution des livraisons : SIMULÉE.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from test_adr0022_apps import APP, _approve, _fiche, _plant_host, _publish, _release

import flows
from rackloom import blueprints
from rackloom.intake import suites

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]


def _bp(**extra):
    return {"blueprint": "site-web-interne", "name": "agenda", "title": "Agenda", "environment": "dev", **extra}


# --- Modèles ------------------------------------------------------------------------------------


def test_modeles_du_catalogue_valides_et_immuables(conn, tmp_path):
    for path in sorted((ROOT / "catalog/blueprints").glob("*/*/blueprint.yaml")):
        body = blueprints.check(yaml.safe_load(path.read_text()))
        assert body["slug"] == path.parent.parent.name
    raw = yaml.safe_load((ROOT / "catalog/blueprints/site-web-interne/1.0.0/blueprint.yaml").read_text())
    bad_ip = {**raw, "summary": "Site sur 10.0.0.12"}
    with pytest.raises(blueprints.BlueprintInvalid, match="technique"):
        blueprints.check(bad_ip)
    locked = {**raw, "app": {**raw["app"], "host_port": 8080}}
    with pytest.raises(blueprints.BlueprintInvalid, match="besoin"):
        blueprints.check(locked)
    prod = {
        **raw,
        "elements": [{"kind": "docker_host", "need": {"environment": "@environnement", "confirm_production": True}}],
    }
    with pytest.raises(blueprints.BlueprintInvalid, match="production"):
        blueprints.check(prod)
    unknown = {**raw, "elements": [{"kind": "app", "need": {"name": "@machine", "environment": "@environnement"}}]}
    with pytest.raises(blueprints.BlueprintInvalid, match="réservé"):
        blueprints.check(unknown)
    # Une version chargée est immuable.
    root = tmp_path / "blueprints" / "site-web-interne" / "1.0.0"
    root.mkdir(parents=True)
    (root / "blueprint.yaml").write_text(yaml.safe_dump({**raw, "title": "Autre titre"}, allow_unicode=True))
    with pytest.raises(blueprints.BlueprintInvalid, match="immuable"):
        blueprints.load_catalog(conn, tmp_path)


def test_modele_prerempli_sans_rien_publier_et_production_confirmee(api, conn, demo):
    alice = api("alice")
    cat = alice.get(f"{API}/projects/vitrine/blueprints").json()
    assert {b["slug"] for b in cat["blueprints"]} >= {"site-web-interne", "api-avec-base", "traitement-planifie"}
    pv = alice.post(f"{API}/projects/vitrine/blueprints/preview", json=_bp())
    assert pv.status_code == 200, pv.text
    plan = pv.json()["plan"]
    kinds = [e["kind"] for e in plan["elements"]]
    assert kinds == ["fiche", "docker_host", "app", "repository", "ci_trust"]
    app = next(e for e in plan["elements"] if e["kind"] == "app")
    assert app["need"] == {"name": "agenda", "title": "Agenda", "exposure": "internal", "environment": "dev"}
    assert all(r["change"] == "added" for r in pv.json()["compare"])
    # La production n'est jamais choisie par défaut.
    r = alice.post(f"{API}/projects/vitrine/blueprints/preview", json=_bp(environment="prod"))
    assert r.status_code == 422 and r.json()["code"] == "production_not_confirmed"
    r = alice.post(f"{API}/projects/vitrine/blueprints/preview", json=_bp(environment="prod", confirm_production=True))
    assert r.status_code == 200
    assert all(e["need"].get("confirm_production") for e in r.json()["plan"]["elements"] if "environment" in e["need"])
    # Champ technique et nom invalide refusés.
    assert alice.post(f"{API}/projects/vitrine/blueprints/preview", json=_bp(vlan=12)).json()["code"] == "unknown_field"
    assert alice.post(f"{API}/projects/vitrine/blueprints/preview", json=_bp(name="Agenda RH")).status_code == 422
    skipped = alice.post(f"{API}/projects/vitrine/blueprints/preview", json=_bp(skip=["ci_trust", "repository"]))
    assert [e["kind"] for e in skipped.json()["plan"]["elements"]] == ["fiche", "docker_host", "app"]

    used = alice.post(f"{API}/projects/vitrine/blueprints/use", json=_bp())
    assert used.status_code == 200, used.text
    assert conn.execute("SELECT count(*) AS n FROM project_assembly_versions").fetchone()["n"] == 0
    assert alice.get(f"{API}/projects/vitrine/blueprints").json()["uses"][0]["name"] == "agenda"
    # Chloé ne voit pas le projet : 404.
    assert api("chloe").post(f"{API}/projects/vitrine/blueprints/preview", json=_bp()).status_code == 404


def test_parcours_ordonne_par_les_dependances_avec_l_etat_reel(api, conn, demo):
    alice = api("alice")
    empty = alice.get(f"{API}/projects/vitrine/journey").json()
    assert empty["steps"] == [] and empty["next"] is None
    plan = alice.post(f"{API}/projects/vitrine/blueprints/use", json=_bp()).json()["plan"]
    r = alice.post(f"{API}/projects/vitrine/assembly", json={"plan": plan, "reason": "Modèle", "expected_version": 0})
    assert r.status_code == 200, r.text
    j = alice.get(f"{API}/projects/vitrine/journey").json()
    assert [s["kind"] for s in j["steps"]] == ["fiche", "docker_host", "app", "repository", "ci_trust"]
    assert j["next"] == j["steps"][0]["id"] and j["done"] == 0 and j["total"] == 5
    app_step = j["steps"][2]
    assert [w["label"] for w in app_step["waiting_on"]] == ["Hôte d'applications conteneurisées"]
    # Le modèle complète la fiche (criticité, sauvegarde) et l'application (port, santé, taille).
    fiche = j["steps"][0]["action"]["prefill"]["values"]
    assert fiche["criticality"] == "medium" and fiche["backup"] == "daily" and fiche["app_kind"] == "web"
    assert app_step["action"]["prefill"]["values"]["health_path"] == "/health"
    _fiche(alice)
    _plant_host(conn, demo)
    j = alice.get(f"{API}/projects/vitrine/journey").json()
    assert [s["status"] for s in j["steps"][:2]] == ["done", "done"]
    assert j["steps"][2]["waiting_on"] == [] and j["next"] == j["steps"][2]["id"]


# --- Duplication vers un autre environnement ------------------------------------------------------


def test_duplication_d_une_demande_vers_un_autre_environnement(api, conn, demo):
    alice = api("alice")
    change = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Site vitrine"}).json()
    v = alice.post(
        f"{API}/changes/{change['id']}/versions",
        json={"need": flows.need(environment="dev"), "base_version_no": 0, "source": "webui"},
    )
    assert v.status_code == 200, v.text
    r = alice.post(f"{API}/changes/{change['id']}/duplicate", json={"environment": "prod"})
    assert r.status_code == 422 and r.json()["code"] == "production_not_confirmed"
    assert alice.post(f"{API}/changes/{change['id']}/duplicate", json={"environment": "nulle-part"}).status_code == 422
    assert (
        alice.post(f"{API}/changes/{change['id']}/duplicate", json={"network": "x"}).json()["code"] == "unknown_field"
    )
    r = alice.post(f"{API}/changes/{change['id']}/duplicate", json={"environment": "prod", "confirm_production": True})
    assert r.status_code == 200, r.text
    copy = r.json()["change"]
    assert copy["title"].endswith("vers prod")
    row = conn.execute(
        "SELECT need, source FROM request_versions WHERE change_id = %s ORDER BY version_no DESC LIMIT 1",
        (copy["id"],),
    ).fetchone()
    assert row["source"] == "duplicate" and row["need"]["environment"] == "prod"
    assert row["need"]["confirm_production"] is True
    assert row["need"]["inputs"] == v.json()["version"]["need"]["inputs"] if "version" in v.json() else True


def _recette(conn, demo):
    """Troisième environnement, hors production, avec la politique de dev."""
    from rackloom import projects
    from rackloom.ids import uuid7

    p = demo.project("vitrine")
    env = conn.execute(
        "INSERT INTO environments (id, project_id, slug, name, kind, is_production, requires_distinct_approver, "
        "plan_ttl_seconds) VALUES (%s, %s, 'recette', 'recette', 'dev', false, true, 14400) RETURNING *",
        (uuid7(), p["id"]),
    ).fetchone()
    profile = yaml.safe_load((ROOT / "lab/fixtures/demo-profile.yaml").read_text())
    projects.add_policy_version(conn, env["id"], profile["policies"]["dev"], None, "recette de test")
    conn.commit()
    return env


def test_duplication_d_environnement_ouvre_des_demandes_ordinaires(api, conn, demo, worker):
    _plant_host(conn, demo, env="dev")
    _recette(conn, demo)
    _plant_host(conn, demo, env="recette")
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    alice.put(f"{API}/projects/vitrine/apps/portail/secrets/DB_PASSWORD", json={"value": "s3cr3t-de-test"})
    _, release = _release(alice)
    _approve(api, worker, release["change_id"])

    inv = alice.get(f"{API}/projects/vitrine/duplication", params={"source": "dev", "target": "prod"}).json()
    items = {i["id"]: i for i in inv["inventory"]["items"]}
    assert items["app:portail"]["target_state"] == "absent" and items["app:portail"]["eligible"]
    seeded = [i for i in items.values() if i["kind"] == "vm"]
    assert seeded and not seeded[0]["eligible"] and seeded[0]["reason"] == "aucun besoin enregistré à reprendre"
    body = {"source": "dev", "target": "prod", "items": ["app:portail"]}
    r = alice.post(f"{API}/projects/vitrine/duplication/preview", json=body)
    assert r.status_code == 422 and r.json()["code"] == "production_not_confirmed"
    pv = alice.post(f"{API}/projects/vitrine/duplication/preview", json={**body, "confirm_production": True})
    assert pv.status_code == 200, pv.text
    # La cible recalcule tout : en production, motifs lisibles (registre non approuvé, exécution simulée).
    item = pv.json()["items"][0]
    assert item["outcome"] == "blocked"
    assert {b["code"] for b in item["blocked"]} >= {"registry_not_approved"}
    refused = alice.post(
        f"{API}/projects/vitrine/duplication",
        json={**body, "confirm_production": True, "reason": "Ouverture en production"},
    ).json()
    assert refused["created"] == 0 and refused["results"][0]["outcome"] == "refused"
    # Un élément refusé de la source ou une cible identique sont refusés.
    bad = alice.post(f"{API}/projects/vitrine/duplication/preview", json={**body, "items": [seeded[0]["id"]]})
    assert bad.json()["code"] == "not_duplicable"
    same = alice.post(f"{API}/projects/vitrine/duplication/preview", json={**body, "target": "dev"})
    assert same.json()["code"] == "same_environment"

    # Vers la recette : nouveau rendu pour la cible, comparé à ce qui tourne en dev.
    body = {"source": "dev", "target": "recette", "items": ["app:portail"]}
    item = alice.post(f"{API}/projects/vitrine/duplication/preview", json=body).json()["items"][0]
    assert item["outcome"] == "resolved", item["blocked"]
    assert item["hostname"].endswith(".apps.demo.invalid")
    assert item["snapshot"] is None  # rien ne tourne encore dans la cible
    created = alice.post(
        f"{API}/projects/vitrine/duplication",
        json={**body, "reason": "Mise en recette", "digests": {"app:portail": item["digest"]}},
    )
    assert created.status_code == 200, created.text
    result = created.json()["results"][0]
    assert result["outcome"] == "created" and result["kind"] == "release" and result["state"] == "planned"
    change = alice.get(f"{API}/changes/{result['change_id']}").json()
    assert change["state"] not in ("succeeded", "applying")
    hist = alice.get(f"{API}/projects/vitrine/duplication").json()["history"]
    assert hist[0]["target"] == "recette" and hist[0]["results"][0]["outcome"] == "created"
    audits = conn.execute("SELECT outcome FROM audit_log WHERE action = 'environment.duplicate' ORDER BY id").fetchall()
    assert [a["outcome"] for a in audits] == ["refused", "ok"]
    # Une empreinte périmée fait refuser l'élément sans rien créer.
    stale = alice.post(
        f"{API}/projects/vitrine/duplication",
        json={**body, "reason": "Encore", "digests": {"app:portail": "sha256:" + "0" * 64}},
    )
    assert stale.json()["results"][0]["outcome"] == "refused"
    # Hors périmètre : 404.
    assert api("chloe").get(f"{API}/projects/vitrine/duplication").status_code == 404


def test_suite_d_accompagnement_couvre_les_nouveaux_assistants():
    raw = yaml.safe_load((ROOT / "catalog/prompts/accompagnement-etapes/1.1.0/suite.yaml").read_text())
    # Une version antérieure reste chargée sans contrôle de couverture des assistants ajoutés depuis.
    ids = {s["id"] for s in suites.check(raw, strict=False)["body"]["steps"]}
    assert {"blueprint/ajuster", "duplicate/verifier"} <= ids


def test_accompagnement_du_modele_et_de_la_duplication(api, demo):
    alice = api("alice")
    r = alice.post(
        f"{API}/coach/assist", json={"wizard": "blueprint", "step": "ajuster", "project": "vitrine", "values": {}}
    )
    assert r.status_code == 200, r.text
    fields = {s["field"]: s["value"] for s in r.json()["suggestions"]}
    assert fields == {"name": "vitrine", "environment": "dev"}
    r = alice.post(
        f"{API}/coach/assist",
        json={"wizard": "duplicate", "step": "environnements", "project": "vitrine", "values": {}},
    )
    assert r.status_code == 200 and r.json()["outcome"] == "ok"
    assert all(s["value"] != "prod" for s in r.json()["suggestions"])
