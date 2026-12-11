"""ADR-0022, vague 2 : hôte d'applications conteneurisées, définition d'application versionnée,
profils d'exposition, rendu Compose et Traefik par le résolveur, livraison approuvée et retour à
la version précédente.

Niveau de preuve : testé localement (PostgreSQL éphémère). Exécution sur l'hôte : SIMULÉE
(aucun hôte Docker de laboratoire) ; DNS : non disponible (ADR-0018).
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from rackloom import registry
from rackloom.apps import exposure
from rackloom.db import Jsonb
from rackloom.ids import uuid7
from rackloom.resolver import containers

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]
DIGEST = "sha256:" + "a" * 64
IMAGE = f"registry.demo.invalid/vitrine/portail:1.4.2@{DIGEST}"

FICHE = {
    "purpose": "Portail de réservation des salles",
    "app_kind": "web",
    "owner_email": "alice@demo.invalid",
    "exposure": "internal",
    "personal_data": False,
    "criticality": "medium",
    "backup": "daily",
}

APP = {
    "title": "Portail",
    "image": IMAGE,
    "container_port": 8080,
    "health_path": "/healthz",
    "exposure": "internal",
    "size": "small",
    "env": [{"name": "APP_MODE", "value": "production"}],
    "secrets": ["DB_PASSWORD"],
    "volumes": [{"name": "data", "mount_path": "/var/lib/portail"}],
}


def _plant_host(conn, demo, *, project="vitrine", env="dev", template="docker-host", status="ready"):
    """Hôte d'applications actif (déploiement planté : la création réelle passe par Terraform)."""
    p = demo.project(project)
    e = demo.env(project, env)
    tpl = conn.execute(
        "SELECT id FROM template_versions WHERE slug = %s ORDER BY version DESC LIMIT 1", (template,)
    ).fetchone()
    alice = demo.user("alice")
    change_id, stack_id, deployment_id = uuid7(), uuid7(), uuid7()
    conn.execute("SET CONSTRAINTS ALL DEFERRED")
    conn.execute(
        "INSERT INTO changes (id, kind, project_id, environment_id, title, state, created_by) "
        "VALUES (%s, 'create', %s, %s, 'hote-seed', 'succeeded', %s)",
        (change_id, p["id"], e["id"], alice["id"]),
    )
    conn.execute(
        "INSERT INTO stacks (id, slug, project_id, environment_id, backend_kind, backend_ref) "
        "VALUES (%s, %s, %s, %s, 'local_demo', 'apps')",
        (stack_id, f"apps-{deployment_id.hex[-12:]}", p["id"], e["id"]),
    )
    name = f"{p['code']}-{env}-ctr-01"
    conn.execute(
        "INSERT INTO deployments (id, project_id, environment_id, template_slug, template_version_id, "
        "stack_id, created_by_change_id, owner_id, status, service_status, service_reason, "
        "service_checked_at, service_checks, instances) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'active', %s, 'contrôles réussis', %s, '[]', %s)",
        (
            deployment_id,
            p["id"],
            e["id"],
            template,
            tpl["id"],
            stack_id,
            change_id,
            alice["id"],
            status,
            datetime.now(UTC),
            Jsonb([{"name": name, "size_tier": "test_leger", "vcpu": 2, "memory_mb": 4096}]),
        ),
    )
    conn.execute("UPDATE changes SET deployment_id = %s WHERE id = %s", (deployment_id, change_id))
    conn.commit()
    return deployment_id


def _fiche(client, exposure_level="internal"):
    r = client.post(
        f"{API}/projects/vitrine/context",
        json={"context": {**FICHE, "exposure": exposure_level}, "reason": "Fiche", "expected_version": 0},
    )
    assert r.status_code == 200, r.text


def _publish(client, definition, expected, slug="portail", reason="Première version"):
    return client.post(
        f"{API}/projects/vitrine/apps",
        json={"slug": slug, "definition": definition, "reason": reason, "expected_version": expected},
    )


def _release(client, *, version=None, host=None, rollback_of=None, env="dev"):
    body = {"environment": env}
    if version is not None:
        body["version"] = version
    if host is not None:
        body["host_deployment_id"] = str(host)
    pv = client.post(f"{API}/projects/vitrine/apps/portail/release-preview", json=body)
    assert pv.status_code == 200, pv.text
    preview = pv.json()
    assert preview["blocked"] == [], preview["blocked"]
    payload = {**body, "reason": "Mise en service", "expected_digest": preview["digest"]}
    if rollback_of:
        payload["rollback_of"] = rollback_of
    r = client.post(f"{API}/projects/vitrine/apps/portail/releases", json=payload)
    assert r.status_code == 200, r.text
    return preview, r.json()


def _approve(api, worker, change_id):
    alice, bruno = api("alice"), api("bruno")
    change = alice.get(f"{API}/changes/{change_id}").json()
    sub = alice.post(f"{API}/changes/{change_id}/submit", json={"revision_no": change["revision"]["revision_no"]})
    assert sub.status_code == 200, sub.text
    view = alice.get(f"{API}/changes/{change_id}").json()
    assert view["state"] == "plan_ready", view["state"]
    plan = view["plan"]
    d = bruno.post(
        f"{API}/changes/{change_id}/approvals",
        json={"decision": "approved", "plan_id": plan["id"], "bundle_digest": plan["bundle_digest"]},
    )
    assert d.status_code == 200, d.text
    worker.drain(kinds=["app_deploy"])
    return plan


# --- Catalogue -------------------------------------------------------------------------------


def test_catalogue_hote_docker_et_profils_d_exposition(conn, demo):
    found = registry.scan(ROOT / "catalog")
    assert {("docker-host", "1.0.0")} <= {(t["slug"], t["version"]) for t in found["templates"]}
    assert {"docker", "traefik"} <= {c["slug"] for c in found["components"]}
    traefik = next(c for c in found["components"] if c["slug"] == "traefik")
    assert traefik["contract"]["depends_on"] == ["docker"]
    assert "nginx" in traefik["contract"]["incompatible_with"]
    rows = exposure.list_all(conn)
    assert [r["exposure"] for r in rows] == ["internal", "partner", "public"]
    public = exposure.for_level(conn, "public")
    assert public["body"]["requires_policy"] == "public_exposure"
    view = exposure.view(public)
    assert any(r["label"] == "Autorisation requise" and "Internet" in r["value"] for r in view["rules"])
    # Rechargement idempotent ; une version chargée est immuable.
    assert exposure.load_catalog(conn, ROOT / "catalog")["loaded"] == 0


def test_profil_d_exposition_immuable_et_controle(conn, demo, tmp_path):
    src = ROOT / "catalog" / "exposure" / "interne" / "1.0.0" / "profile.yaml"
    body = yaml.safe_load(src.read_text(encoding="utf-8"))
    body["rate_limit"] = {"average": 5, "burst": 10}
    target = tmp_path / "exposure" / "interne" / "1.0.0"
    target.mkdir(parents=True)
    (target / "profile.yaml").write_text(yaml.safe_dump(body), encoding="utf-8")
    with pytest.raises(exposure.ProfileInvalid, match="immuable"):
        exposure.load_catalog(conn, tmp_path)
    bad = dict(body, exposure="public")
    bad.pop("requires_policy", None)
    with pytest.raises(exposure.ProfileInvalid, match="autorisation"):
        exposure.check(bad)
    with pytest.raises(exposure.ProfileInvalid, match="AC interne"):
        exposure.check(dict(body, tls={"issuer": "acme"}))


# --- Définition : besoin seulement -----------------------------------------------------------


@pytest.mark.parametrize(
    ("patch", "code", "field"),
    [
        ({"host_port": 8080}, "locked_field", "/host_port"),
        ({"labels": {"traefik.enable": "true"}}, "locked_field", "/labels"),
        ({"privileged": True}, "locked_field", "/privileged"),
        ({"image": "registry.demo.invalid/vitrine/portail:latest"}, "image_not_pinned", "/image"),
        ({"image": f"10.1.2.3:5000/vitrine/portail@{DIGEST}"}, "locked_field", "/image"),
        ({"env": [{"name": "DB_PASSWORD", "value": "x"}]}, "secret_in_env", "/env/0/name"),
        ({"env": [{"name": "DB_HOST", "value": "10.0.0.5"}]}, "locked_field", "/env/0/value"),
        ({"env": [{"name": "ANSIBLE_HOST", "value": "x"}]}, "locked_field", "/env/0/name"),
        ({"volumes": [{"name": "conf", "mount_path": "/etc"}]}, "locked_field", "/volumes/0/mount_path"),
        ({"couleur": "bleu"}, "unknown_field", "/couleur"),
        ({"exposure": None}, "missing_field", "/exposure"),
    ],
)
def test_definition_refuse_les_valeurs_techniques(api, demo, patch, code, field):
    r = api("alice").post(
        f"{API}/projects/vitrine/apps/preview", json={"slug": "portail", "definition": {**APP, **patch}}
    )
    assert r.status_code == 422, r.text
    err = r.json()
    assert (err["code"], err["field"]) == (code, field)


def test_versions_instantane_avant_modification_et_retour(api, conn, demo):
    alice = api("alice")
    pv = alice.post(f"{API}/projects/vitrine/apps/preview", json={"slug": "portail", "definition": APP}).json()
    assert pv["snapshot"] is None and pv["changed"] >= 5
    assert conn.execute("SELECT count(*) AS n FROM project_apps").fetchone()["n"] == 0
    r = _publish(alice, APP, 0)
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 1 and r.json()["image_short"].startswith("vitrine/portail:1.4.2")

    v2 = {**APP, "size": "medium", "env": [{"name": "APP_MODE", "value": "maintenance"}]}
    pv = alice.post(f"{API}/projects/vitrine/apps/preview", json={"slug": "portail", "definition": v2}).json()
    assert pv["snapshot"]["version"] == 1
    changed = {row["field"]: row for row in pv["rows"] if row["change"] != "unchanged"}
    assert set(changed) == {"size", "env"}
    assert changed["size"]["before"] == "Petite" and changed["size"]["after"] == "Moyenne"
    stale = _publish(alice, v2, 0, reason="Taille")
    assert stale.status_code == 409 and stale.json()["code"] == "stale_snapshot"
    assert _publish(alice, v2, 1, reason="Taille").status_code == 200
    same = _publish(alice, v2, 2, reason="Rien")
    assert same.json()["code"] == "no_change"

    back = alice.post(
        f"{API}/projects/vitrine/apps/portail/restore", json={"version": 1, "reason": "Retour", "expected_version": 2}
    )
    assert back.status_code == 200, back.text
    assert back.json()["version"] == 3 and back.json()["restored_from"] == 1
    detail = alice.get(f"{API}/projects/vitrine/apps/portail").json()
    assert [v["version"] for v in detail["versions"]] == [3, 2, 1]
    v3 = alice.get(f"{API}/projects/vitrine/apps/portail/versions/3").json()
    assert {row["field"] for row in v3["rows"] if row["change"] != "unchanged"} == {"size", "env"}
    actions = [
        r["action"]
        for r in conn.execute("SELECT action FROM audit_log WHERE action LIKE 'app.version.%%' ORDER BY id").fetchall()
    ]
    assert actions == ["app.version.publish", "app.version.publish", "app.version.restore"]
    with pytest.raises(Exception):  # noqa: B017 - versions immuables (déclencheur)
        conn.execute("UPDATE app_versions SET reason = 'x'")
    conn.rollback()


# --- Rendu : fonction pure du résolveur ------------------------------------------------------


def _profile(conn, level):
    return exposure.for_level(conn, level)["body"]


def test_rendu_pur_deterministe_et_sans_secret(conn, demo):
    profile = _profile(conn, "internal")
    args = {
        "app_slug": "portail",
        "app_version": 1,
        "definition": APP,
        "project_slug": "vitrine",
        "environment": {"slug": "dev", "kind": "dev"},
        "rules": {"containers": {"allowed_registries": ["registry.demo.invalid"]}},
        "profile": profile,
        "host": {"deployment_id": "x", "label": "vit-dev-ctr-01", "container_capable": True, "service_status": "ready"},
        "declared_exposure": "internal",
        "secrets_present": {"DB_PASSWORD"},
    }
    a, b = containers.render(**args), containers.render(**args)
    assert a["digest"] == b["digest"] and a["blocked"] == []
    files = {f["path"]: f["content"] for f in a["rendered"]["files"]}
    compose = yaml.safe_load(files["apps/rl-vitrine-portail/compose.yaml"])
    app = compose["services"]["app"]
    assert "ports" not in app and app["cap_drop"] == ["ALL"]
    assert app["environment"]["DB_PASSWORD_FILE"] == "/run/secrets/db_password"
    assert compose["networks"]["rl-edge"] == {"external": True}
    route = yaml.safe_load(files["traefik/dynamic/rl-vitrine-portail.yml"])
    router = route["http"]["routers"]["rl-vitrine-portail"]
    assert router["rule"] == "Host(`portail.vitrine.dev.apps.demo.invalid`)"
    middlewares = route["http"]["middlewares"]
    assert middlewares["rl-vitrine-portail-sources"]["ipAllowList"]["sourceRange"] == [
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
    ]
    assert route["http"]["services"]["rl-vitrine-portail"]["loadBalancer"]["servers"] == [
        {"url": "http://rl-vitrine-portail:8080"}
    ]
    sources = {v["key"]: v["source"] for v in a["rendered"]["values"]}
    assert sources["hostname"].startswith("Profil d'exposition interne@")
    # Sans exposition : aucune route ni réseau d'entrée.
    none = containers.render(**{**args, "definition": {**APP, "exposure": "none"}, "profile": None})
    assert [f["path"] for f in none["rendered"]["files"]] == ["apps/rl-vitrine-portail/compose.yaml"]
    assert none["rendered"]["hostname"] is None


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"rules": {}}, "registry_not_approved"),
        ({"declared_exposure": None}, "exposure_not_declared"),
        ({"secrets_present": set()}, "secret_missing"),
        ({"host": None}, "host_missing"),
        ({"host": {"deployment_id": "x", "container_capable": False}}, "host_not_container_capable"),
        ({"host": {"deployment_id": "x", "container_capable": True, "service_status": "failed"}}, "host_not_ready"),
    ],
)
def test_rendu_bloque_avec_motif_lisible(conn, demo, change, code):
    args = {
        "app_slug": "portail",
        "app_version": 1,
        "definition": APP,
        "project_slug": "vitrine",
        "environment": {"slug": "dev", "kind": "dev"},
        "rules": {"containers": {"allowed_registries": ["registry.demo.invalid"]}},
        "profile": _profile(conn, "internal"),
        "host": {"deployment_id": "x", "label": "h", "container_capable": True, "service_status": "ready"},
        "declared_exposure": "internal",
        "secrets_present": {"DB_PASSWORD"},
        **change,
    }
    blocked = containers.render(**args)["blocked"]
    assert [b["code"] for b in blocked] == [code]
    assert blocked[0]["message"]


def test_exposition_partenaire_et_internet_exigent_la_politique(conn, demo):
    base = {
        "app_slug": "portail",
        "app_version": 1,
        "project_slug": "vitrine",
        "environment": {"slug": "dev", "kind": "dev"},
        "host": {"deployment_id": "x", "label": "h", "container_capable": True, "service_status": "ready"},
        "secrets_present": {"DB_PASSWORD"},
        "declared_exposure": "public",
    }
    rules = {"containers": {"allowed_registries": ["registry.demo.invalid"]}}
    partner = containers.render(
        **base, definition={**APP, "exposure": "partner"}, rules=rules, profile=_profile(conn, "partner")
    )
    assert [b["code"] for b in partner["blocked"]] == ["partner_ranges_missing"]
    ok = containers.render(
        **base,
        definition={**APP, "exposure": "partner"},
        rules={**rules, "exposure": {"partner_ranges": ["198.51.100.0/24"]}},
        profile=_profile(conn, "partner"),
    )
    assert ok["blocked"] == []
    public = containers.render(
        **base, definition={**APP, "exposure": "public"}, rules=rules, profile=_profile(conn, "public")
    )
    assert [b["code"] for b in public["blocked"]] == ["public_exposure_not_allowed"]


# --- Livraison approuvée, exécution simulée, retour N-1 --------------------------------------


def test_livraison_approuvee_puis_retour_a_la_version_precedente(api, conn, demo, worker):
    host = _plant_host(conn, demo)
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    blocked = alice.post(f"{API}/projects/vitrine/apps/portail/release-preview", json={"environment": "dev"}).json()
    assert [b["code"] for b in blocked["blocked"]] == ["secret_missing"]
    assert blocked["host"]["deployment_id"] == str(host)
    s = alice.put(f"{API}/projects/vitrine/apps/portail/secrets/DB_PASSWORD", json={"value": "s3cr3t-de-test"})
    assert s.status_code == 200 and s.json() == {"name": "DB_PASSWORD", "present": True, "replaced": False}

    preview, release = _release(alice)
    assert preview["snapshot"] is None
    assert preview["dns"]["status"] == "unavailable" and preview["execution"]["simulated"] is True
    assert all(row["change"] == "added" for row in preview["file_rows"])
    assert release["state"] == "planned" and release["hostname"] == "portail.vitrine.dev.apps.demo.invalid"
    plan = _approve(api, worker, release["change_id"])
    assert plan["plan_sha256"] == release["rendered_digest"]
    done = alice.get(f"{API}/changes/{release['change_id']}").json()
    assert done["state"] == "succeeded"
    r1 = alice.get(f"{API}/app-releases/{release['id']}").json()
    assert r1["state"] == "deployed" and r1["simulated"] is True
    steps = conn.execute(
        "SELECT s.name, s.simulated, s.state FROM job_steps s JOIN jobs j ON j.id = s.job_id "
        "WHERE j.change_id = %s ORDER BY s.started_at",
        (release["change_id"],),
    ).fetchall()
    names = {st["name"]: st for st in steps}
    assert names["Démarrage du conteneur (simulé)"]["simulated"] is True
    assert names["Enregistrement DNS"]["state"] == "skipped"
    assert (
        "s3cr3t-de-test" not in str(r1)
        and "s3cr3t-de-test" not in alice.get(f"{API}/projects/vitrine/apps/portail").text
    )

    # Version 2 : l'instantané de ce qui tourne est figé dans la livraison.
    assert _publish(alice, {**APP, "size": "medium"}, 1, reason="Plus de mémoire").status_code == 200
    preview2, release2 = _release(alice)
    assert preview2["snapshot"]["app_version"] == 1
    assert {row["field"]: row["change"] for row in preview2["value_rows"]}["memory"] == "modified"
    _approve(api, worker, release2["change_id"])
    assert alice.get(f"{API}/app-releases/{release['id']}").json()["state"] == "superseded"

    detail = alice.get(f"{API}/projects/vitrine/apps/portail").json()
    rollback = detail["rollbacks"][0]
    assert (rollback["running_version"], rollback["target_version"]) == (2, 1)
    preview3, release3 = _release(alice, version=1, rollback_of=rollback["target_release_id"])
    assert preview3["snapshot"]["app_version"] == 2
    assert release3["rollback_of"] == rollback["target_release_id"]
    _approve(api, worker, release3["change_id"])
    summary = alice.get(f"{API}/projects/vitrine/apps").json()["apps"][0]
    assert {e["environment"]: e["deployed_version"] for e in summary["environments"]}["dev"] == 1
    actions = [
        r["action"]
        for r in conn.execute("SELECT action FROM audit_log WHERE action LIKE 'app.release.%%' ORDER BY id").fetchall()
    ]
    assert actions == ["app.release.create", "app.release.create", "app.release.rollback"]


def test_rendu_modifie_apres_approbation_bloque_l_execution(api, conn, demo, worker):
    _plant_host(conn, demo)
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, {**APP, "secrets": []}, 0).status_code == 200
    _preview, release = _release(alice)
    alice_view = alice.get(f"{API}/changes/{release['change_id']}").json()
    alice.post(
        f"{API}/changes/{release['change_id']}/submit", json={"revision_no": alice_view["revision"]["revision_no"]}
    )
    plan = alice.get(f"{API}/changes/{release['change_id']}").json()["plan"]
    api("bruno").post(
        f"{API}/changes/{release['change_id']}/approvals",
        json={"decision": "approved", "plan_id": plan["id"], "bundle_digest": plan["bundle_digest"]},
    )
    conn.execute("UPDATE app_releases SET rendered_digest = %s WHERE id = %s", ("0" * 64, release["id"]))
    conn.commit()
    worker.drain(kinds=["app_deploy"])
    assert alice.get(f"{API}/changes/{release['change_id']}").json()["state"] == "blocked"
    assert alice.get(f"{API}/app-releases/{release['id']}").json()["state"] == "failed"


def test_blocages_de_livraison_et_perimetre(api, conn, demo):
    _plant_host(conn, demo)
    other = _plant_host(conn, demo, template="ubuntu-web")
    foreign = _plant_host(conn, demo, project="compta")
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, {**APP, "secrets": []}, 0).status_code == 200
    # Deux hôtes possibles ? Ici un seul hôte de conteneurs : choisi d'office.
    pv = alice.post(f"{API}/projects/vitrine/apps/portail/release-preview", json={"environment": "dev"}).json()
    assert pv["blocked"] == [] and len(pv["hosts"]) == 1
    not_docker = alice.post(
        f"{API}/projects/vitrine/apps/portail/release-preview",
        json={"environment": "dev", "host_deployment_id": str(other)},
    ).json()
    assert [b["code"] for b in not_docker["blocked"]] == ["host_not_container_capable"]
    hidden = alice.post(
        f"{API}/projects/vitrine/apps/portail/release-preview",
        json={"environment": "dev", "host_deployment_id": str(foreign)},
    )
    assert hidden.status_code == 404
    prod = alice.post(f"{API}/projects/vitrine/apps/portail/release-preview", json={"environment": "prod"}).json()
    assert {"host_missing", "registry_not_approved", "simulated_in_production"} <= {b["code"] for b in prod["blocked"]}
    stale = alice.post(
        f"{API}/projects/vitrine/apps/portail/releases",
        json={"environment": "dev", "reason": "x", "expected_digest": "0" * 64},
    )
    assert stale.status_code == 409 and stale.json()["code"] == "stale_snapshot"
    refused = alice.post(
        f"{API}/projects/vitrine/apps/portail/releases",
        json={"environment": "prod", "reason": "x", "expected_digest": pv["digest"]},
    )
    assert refused.status_code == 422
    # Hors périmètre : 404 ; dans le périmètre sans le droit de déployer : 403.
    assert api("chloe").get(f"{API}/projects/vitrine/apps").status_code == 404
    bruno = api("bruno")
    assert bruno.get(f"{API}/projects/vitrine/apps/portail").status_code == 200
    denied = bruno.post(
        f"{API}/projects/vitrine/apps/portail/releases",
        json={"environment": "dev", "reason": "x", "expected_digest": pv["digest"]},
    )
    assert denied.status_code == 403


def test_politique_conteneurs_reservee_a_l_administrateur(api, demo):
    dev = demo.env("vitrine", "dev")
    body = {
        "allowed_registries": ["registry.demo.invalid", "ghcr.io"],
        "public_exposure": False,
        "partner_ranges": ["198.51.100.0/24"],
        "reason": "Registres de l'équipe",
    }
    assert api("alice").post(f"{API}/admin/environments/{dev['id']}/containers", json=body).status_code == 403
    bad = api("admin").post(f"{API}/admin/environments/{dev['id']}/containers", json={**body, "partner_ranges": ["x"]})
    assert bad.status_code == 422
    r = api("admin").post(f"{API}/admin/environments/{dev['id']}/containers", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["allowed_registries"] == ["ghcr.io", "registry.demo.invalid"]
    assert r.json()["partner_ranges"] == ["198.51.100.0/24"]
    got = api("admin").get(f"{API}/admin/environments/{dev['id']}/containers").json()
    assert got["policy_version"] == r.json()["policy_version"]
