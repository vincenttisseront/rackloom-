"""ADR-0022, vague 3 : accès Linux tirés de l'annuaire (DP11), comptes de service (DP12) et
observation des conteneurs en lecture seule (DP10).

Niveau de preuve : testé localement (PostgreSQL éphémère). Pose des comptes sur la machine et
lecture de l'état des conteneurs : SIMULÉES ; certificats SSH des personnes : non disponibles.
"""

from __future__ import annotations

import pytest
from test_adr0022_apps import APP, _fiche, _plant_host, _publish, _release
from test_adr0022_apps import _approve as _approve_release

from rackloom import clock
from rackloom.db import Jsonb
from rackloom.ids import uuid7
from rackloom.resolver import accounts as resolver

API = "/api/v1"

DECL = {
    "grants": [
        {"subject": {"kind": "role", "ref": "operator"}, "level": "operate"},
        {"subject": {"kind": "user", "ref": "bruno@demo.invalid"}, "level": "read"},
    ],
    "service_accounts": [
        {"name": "sauvegarde", "purpose": "Export nocturne des réservations", "data_dir": True, "credential": True}
    ],
}


def _publish_access(client, declaration, expected, reason="Accès de l'équipe"):
    return client.post(
        f"{API}/projects/vitrine/linux-access",
        json={"declaration": declaration, "reason": reason, "expected_version": expected},
    )


def _apply(client, *, env="dev", host=None):
    body = {"environment": env}
    if host is not None:
        body["host_deployment_id"] = str(host)
    pv = client.post(f"{API}/projects/vitrine/linux-access/apply-preview", json=body)
    assert pv.status_code == 200, pv.text
    preview = pv.json()
    assert preview["blocked"] == [], preview["blocked"]
    r = client.post(
        f"{API}/projects/vitrine/linux-access/applies",
        json={**body, "reason": "Accès de l'équipe", "expected_digest": preview["digest"]},
    )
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
    worker.drain(kinds=["access_apply"])
    return plan


# --- Déclaration -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("declaration", "code", "field"),
    [
        ({"grants": [{"subject": {"kind": "role", "ref": "operator"}, "level": "read", "login": "x"}]},
         "locked_field", "/grants/0/login"),
        ({"grants": [{"subject": {"kind": "role", "ref": "operator"}, "level": "read", "sudo": "ALL"}]},
         "locked_field", "/grants/0/sudo"),
        ({"service_accounts": [{"name": "batch", "purpose": "x", "uid": 1000}]}, "locked_field",
         "/service_accounts/0/uid"),
        ({"grants": [{"subject": {"kind": "user", "ref": "chloe@demo.invalid"}, "level": "read"}]},
         "subject_unknown", "/grants/0/subject/ref"),
        ({"grants": [{"subject": {"kind": "group", "ref": "cn=admins"}, "level": "read"}]},
         "invalid_value", "/grants/0/subject/kind"),
        ({"grants": [{"subject": {"kind": "role", "ref": "operator"}, "level": "read", "environments": ["qa"]}]},
         "invalid_value", "/grants/0/environments/0"),
        ({"service_accounts": [{"name": "Batch!", "purpose": "x"}]}, "invalid_value", "/service_accounts/0/name"),
        ({"hosts": ["10.0.0.1"]}, "locked_field", "/hosts"),
        ({"extra": 1}, "unknown_field", "/extra"),
    ],
)  # fmt: skip
def test_declaration_refuse_les_valeurs_techniques(api, demo, declaration, code, field):
    r = _publish_access(api("alice"), declaration, 0)
    assert r.status_code == 422, r.text
    assert (r.json()["code"], r.json()["field"]) == (code, field)


def test_versions_instantane_avant_modification_et_retour(api, conn, demo):
    alice = api("alice")
    pv = alice.post(f"{API}/projects/vitrine/linux-access/preview", json={"declaration": DECL}).json()
    assert pv["snapshot"] is None and pv["changed"] == 3
    assert _publish_access(alice, DECL, 0).status_code == 200
    stale = _publish_access(alice, {**DECL, "service_accounts": []}, 0)
    assert stale.status_code == 409 and stale.json()["code"] == "stale_snapshot"
    assert _publish_access(alice, DECL, 1).json()["code"] == "no_change"
    v2 = {**DECL, "grants": DECL["grants"][:1]}
    pv2 = alice.post(f"{API}/projects/vitrine/linux-access/preview", json={"declaration": v2}).json()
    assert pv2["snapshot"]["version"] == 1
    assert {r["label"]: r["change"] for r in pv2["rows"]}["Accès : bruno@demo.invalid"] == "removed"
    assert _publish_access(alice, v2, 1, reason="Bruno n'a plus besoin d'accès").status_code == 200
    back = alice.post(
        f"{API}/projects/vitrine/linux-access/restore",
        json={"version": 1, "reason": "Retour à l'accès initial", "expected_version": 2},
    )
    assert back.status_code == 200, back.text
    assert (back.json()["version"], back.json()["restored_from"]) == (3, 1)
    got = alice.get(f"{API}/projects/vitrine/linux-access").json()
    assert [v["version"] for v in got["versions"]] == [3, 2, 1]
    assert got["credentials"] == [{"name": "sauvegarde", "present": False}]
    v = alice.get(f"{API}/projects/vitrine/linux-access/versions/2").json()
    assert any(r["change"] == "removed" for r in v["rows"])
    actions = [
        r["action"]
        for r in conn.execute(
            "SELECT action FROM audit_log WHERE action LIKE 'access.version.%%' ORDER BY id"
        ).fetchall()
    ]
    assert actions == ["access.version.publish", "access.version.publish", "access.version.restore"]
    # Un auditeur lit mais ne modifie pas la déclaration ; hors périmètre : 404.
    assert api("david").get(f"{API}/projects/vitrine/linux-access").status_code == 200
    assert _publish_access(api("david"), {"grants": []}, 3).status_code == 403
    assert api("chloe").get(f"{API}/projects/vitrine/linux-access").status_code == 404


# --- Rendu pur -------------------------------------------------------------------------------


MEMBERS = [
    {"user_id": "u-alice", "email": "alice@demo.invalid", "display_name": "Alice", "directory_login": "ALICE.M",
     "roles": ["operator"]},
    {"user_id": "u-bruno", "email": "bruno@demo.invalid", "display_name": "Bruno", "directory_login": None,
     "roles": ["approver"]},
]  # fmt: skip
HOST = {"deployment_id": "d-1", "label": "vit-dev-web-01", "names": ["vit-dev-web-01"], "services": ["nginx"]}


def _render(declaration, *, env=("dev", "dev"), rules=None, previous=None, present=frozenset({"sauvegarde"})):
    return resolver.render(
        declaration={"grants": [], "service_accounts": [], **declaration},
        access_version=1,
        members=MEMBERS,
        project={"slug": "vitrine", "code": "vit"},
        environment={"slug": env[0], "kind": env[1]},
        rules=rules or {},
        host=HOST,
        previous=previous,
        credentials_present=set(present),
    )


def test_rendu_pur_deterministe_identifiants_et_sudo_exacts(demo):
    decl = {
        "grants": [
            {"subject": {"kind": "role", "ref": "operator"}, "level": "operate", "environments": []},
            {"subject": {"kind": "user", "ref": "bruno@demo.invalid"}, "level": "read", "environments": []},
        ],
        "service_accounts": [
            {"name": "sauvegarde", "purpose": "Export", "environments": [], "data_dir": True, "credential": True}
        ],
    }
    a, b = _render(decl), _render(decl)
    assert a["digest"] == b["digest"] and a["blocked"] == []
    accounts = {x["login"]: x for x in a["rendered"]["accounts"]}
    assert set(accounts) == {"alice-m", "bruno", "svc-vit-sauvegarde"}
    assert accounts["alice-m"]["origin"] == "ldap" and accounts["bruno"]["origin"] == "derived"
    assert accounts["alice-m"]["principals"] == ["alice-m@vit-dev"]
    assert accounts["svc-vit-sauvegarde"]["shell"] == "/usr/sbin/nologin"
    assert accounts["svc-vit-sauvegarde"]["home"] == "/srv/vit/sauvegarde"
    assert 200000 <= accounts["bruno"]["uid"] < 300000 <= accounts["svc-vit-sauvegarde"]["uid"] < 400000
    sudo = next(f for f in a["rendered"]["files"] if f["path"] == "/etc/sudoers.d/rackloom-vit")["content"]
    assert "*" not in sudo and "/usr/bin/systemctl restart nginx.service" in sudo and "--no-pager" in sudo
    assert "rl-vit-admin" not in sudo
    # Jamais la production par défaut : sans environnement listé, rien en production.
    prod = _render(decl, env=("prod", "prod"))
    assert [x["login"] for x in prod["rendered"]["accounts"]] == []
    # Administration : refusée sans la politique, sudo complet sinon.
    admin = {"grants": [{"subject": {"kind": "role", "ref": "operator"}, "level": "admin", "environments": []}]}
    assert [x["code"] for x in _render(admin)["blocked"]] == ["admin_not_allowed"]
    allowed = _render(admin, rules={"linux_access": {"admin_allowed": True}})
    assert allowed["blocked"] == []
    assert any("%rl-vit-admin ALL=(ALL) NOPASSWD: ALL" in f["content"] for f in allowed["rendered"]["files"])
    # Secret attendu absent : blocage lisible.
    assert [x["code"] for x in _render(decl, present=frozenset())["blocked"]] == ["credential_missing"]
    # Un compte qui n'a plus d'accès est verrouillé, jamais supprimé.
    later = _render({**decl, "grants": decl["grants"][:1]}, previous=a["rendered"])
    bruno = next(x for x in later["rendered"]["accounts"] if x["login"] == "bruno")
    assert bruno["locked"] is True and bruno["principals"] == [] and bruno["uid"] == accounts["bruno"]["uid"]
    rows = {r["login"]: r["change"] for r in resolver.compare_accounts(a["rendered"], later["rendered"])}
    assert rows == {"alice-m": "unchanged", "svc-vit-sauvegarde": "unchanged", "bruno": "locked"}
    principals = {f["path"]: f["content"] for f in later["rendered"]["files"]}
    assert principals["/etc/ssh/rackloom_principals/bruno"] == ""


def test_identifiant_reserve_ou_en_collision_bloque(demo):
    members = [
        {"user_id": "u1", "email": "root@demo.invalid", "display_name": "R", "directory_login": None,
         "roles": ["operator"]},
        {"user_id": "u2", "email": "jean@a.invalid", "display_name": "J1", "directory_login": "jean",
         "roles": ["operator"]},
        {"user_id": "u3", "email": "jean@b.invalid", "display_name": "J2", "directory_login": None,
         "roles": ["operator"]},
    ]  # fmt: skip
    out = resolver.render(
        declaration={"grants": [{"subject": {"kind": "role", "ref": "operator"}, "level": "read", "environments": []}]},
        access_version=1,
        members=members,
        project={"slug": "vitrine", "code": "vit"},
        environment={"slug": "dev", "kind": "dev"},
        rules={},
        host=HOST,
        previous=None,
        credentials_present=set(),
    )
    assert {b["code"] for b in out["blocked"]} == {"login_reserved", "login_collision"}


# --- Application approuvée -------------------------------------------------------------------


def test_application_approuvee_puis_verrouillage_sans_suppression(api, conn, demo, worker):
    host = _plant_host(conn, demo, template="ubuntu-web")
    alice = api("alice")
    assert _publish_access(alice, DECL, 0).status_code == 200
    blocked = alice.post(f"{API}/projects/vitrine/linux-access/apply-preview", json={"environment": "dev"}).json()
    assert [b["code"] for b in blocked["blocked"]] == ["credential_missing"]
    assert blocked["host"]["deployment_id"] == str(host) and blocked["host"]["services"] == ["nginx"]
    s = alice.put(f"{API}/projects/vitrine/linux-access/credentials/sauvegarde", json={"value": "jeton-de-test-42"})
    assert s.status_code == 200 and s.json() == {"name": "sauvegarde", "present": True, "replaced": False}

    preview, applied = _apply(alice)
    assert preview["snapshot"] is None and preview["certificates"]["status"] == "unavailable"
    assert {r["login"]: r["change"] for r in preview["account_rows"]} == {
        "alice": "added",
        "bruno": "added",
        "svc-vit-sauvegarde": "added",
    }
    plan = _approve(api, worker, applied["change_id"])
    assert plan["plan_sha256"] == applied["rendered_digest"]
    assert alice.get(f"{API}/changes/{applied['change_id']}").json()["state"] == "succeeded"
    a1 = alice.get(f"{API}/access-applies/{applied['id']}").json()
    assert a1["state"] == "applied" and a1["simulated"] is True and a1["accounts_active"] == 3
    steps = {
        st["name"]: st
        for st in conn.execute(
            "SELECT s.name, s.simulated, s.state FROM job_steps s JOIN jobs j ON j.id = s.job_id "
            "WHERE j.change_id = %s",
            (applied["change_id"],),
        ).fetchall()
    }
    assert steps["Groupes et comptes (simulé)"]["simulated"] is True
    assert steps["Certificats SSH des personnes"]["state"] == "skipped"
    page = alice.get(f"{API}/projects/vitrine/linux-access").text
    assert "jeton-de-test-42" not in page and "jeton-de-test-42" not in str(a1)
    plan_view = alice.get(f"{API}/changes/{applied['change_id']}").json()["plan"]
    assert plan_view["access_apply"]["rendered_digest"] == applied["rendered_digest"]

    # Bruno n'a plus d'accès : son compte est verrouillé, pas supprimé ; l'instantané est figé.
    assert _publish_access(alice, {**DECL, "grants": DECL["grants"][:1]}, 1, reason="Retrait").status_code == 200
    preview2, applied2 = _apply(alice)
    assert preview2["snapshot"]["access_version"] == 1
    assert {r["login"]: r["change"] for r in preview2["account_rows"]}["bruno"] == "locked"
    _approve(api, worker, applied2["change_id"])
    assert alice.get(f"{API}/access-applies/{applied['id']}").json()["state"] == "superseded"
    hosts = alice.get(f"{API}/projects/vitrine/linux-access").json()["hosts"]
    row = next(h for h in hosts if h["deployment_id"] == str(host))
    assert (row["applied_version"], row["accounts_active"], row["accounts_locked"]) == (2, 2, 1)


def test_rendu_modifie_apres_approbation_bloque_et_perimetre(api, conn, demo, worker):
    _plant_host(conn, demo, template="ubuntu-web")
    foreign = _plant_host(conn, demo, project="compta", template="ubuntu-web")
    alice = api("alice")
    assert _publish_access(alice, {"grants": DECL["grants"]}, 0).status_code == 200
    hidden = alice.post(
        f"{API}/projects/vitrine/linux-access/apply-preview",
        json={"environment": "dev", "host_deployment_id": str(foreign)},
    )
    assert hidden.status_code == 404
    prod = alice.post(f"{API}/projects/vitrine/linux-access/apply-preview", json={"environment": "prod"}).json()
    assert {"host_missing", "simulated_in_production"} <= {b["code"] for b in prod["blocked"]}
    pv = alice.post(f"{API}/projects/vitrine/linux-access/apply-preview", json={"environment": "dev"}).json()
    denied = api("bruno").post(
        f"{API}/projects/vitrine/linux-access/applies",
        json={"environment": "dev", "reason": "x", "expected_digest": pv["digest"]},
    )
    assert denied.status_code == 403
    stale = alice.post(
        f"{API}/projects/vitrine/linux-access/applies",
        json={"environment": "dev", "reason": "x", "expected_digest": "0" * 64},
    )
    assert stale.status_code == 409 and stale.json()["code"] == "stale_snapshot"

    _pv, applied = _apply(alice)
    view = alice.get(f"{API}/changes/{applied['change_id']}").json()
    alice.post(f"{API}/changes/{applied['change_id']}/submit", json={"revision_no": view["revision"]["revision_no"]})
    plan = alice.get(f"{API}/changes/{applied['change_id']}").json()["plan"]
    api("bruno").post(
        f"{API}/changes/{applied['change_id']}/approvals",
        json={"decision": "approved", "plan_id": plan["id"], "bundle_digest": plan["bundle_digest"]},
    )
    conn.execute("UPDATE access_applies SET rendered_digest = %s WHERE id = %s", ("0" * 64, applied["id"]))
    conn.commit()
    worker.drain(kinds=["access_apply"])
    assert alice.get(f"{API}/changes/{applied['change_id']}").json()["state"] == "blocked"
    assert alice.get(f"{API}/access-applies/{applied['id']}").json()["state"] == "failed"


def test_administration_linux_autorisee_par_la_politique(api, demo):
    dev = demo.env("vitrine", "dev")
    body = {"allowed_registries": ["registry.demo.invalid"], "linux_admin_allowed": "oui", "reason": "x"}
    assert api("admin").post(f"{API}/admin/environments/{dev['id']}/containers", json=body).status_code == 422
    r = api("admin").post(
        f"{API}/admin/environments/{dev['id']}/containers", json={**body, "linux_admin_allowed": True}
    )
    assert r.status_code == 200, r.text
    assert r.json()["linux_admin_allowed"] is True


# --- Observation des conteneurs --------------------------------------------------------------


def test_observation_en_lecture_seule_et_ecart(api, conn, demo, worker):
    _plant_host(conn, demo)
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, {**APP, "secrets": []}, 0).status_code == 200
    nothing = alice.post(f"{API}/projects/vitrine/apps/portail/observe", json={"environment": "dev"})
    assert nothing.status_code == 409 and nothing.json()["code"] == "not_deployed"
    _preview, release = _release(alice)
    _approve_release(api, worker, release["change_id"])
    obs = {o["environment"]: o for o in alice.get(f"{API}/projects/vitrine/apps/portail").json()["observations"]}
    assert obs["dev"]["status"] == "not_observed" and obs["prod"]["status"] == "not_deployed"

    r = alice.post(f"{API}/projects/vitrine/apps/portail/observe", json={"environment": "dev"})
    assert r.status_code == 200, r.text
    worker.drain(kinds=["app_observe"])
    job = conn.execute("SELECT class, state FROM jobs WHERE id = %s", (r.json()["job_id"],)).fetchone()
    assert (job["class"], job["state"]) == ("read", "succeeded")
    dev = {o["environment"]: o for o in alice.get(f"{API}/projects/vitrine/apps/portail").json()["observations"]}["dev"]
    # T04 : une lecture simulée reste « Simulé », jamais « Conforme ».
    assert dev["status"] == "simulated" and dev["simulated"] is True and dev["drifts"] == []
    assert dev["reading"]["proof"] == "simulated" and dev["status_label"] == "Simulé"

    # Une image différente dans une lecture simulée : différence montrée, ni écart ni remise en conformité.
    app_id = conn.execute("SELECT app_id FROM app_releases WHERE id = %s", (release["id"],)).fetchone()["app_id"]
    conn.execute(
        "INSERT INTO app_observations (id, app_id, environment_id, release_id, host_deployment_id, observed, "
        "simulated, source) SELECT %s, app_id, environment_id, id, host_deployment_id, %s, true, 'simulated' "
        "FROM app_releases WHERE id = %s",
        (
            uuid7(),
            Jsonb({"state": "running", "image": APP["image"].replace("1.4.2", "1.4.3"), "restarts": 4,
                   "hostname": "portail.vitrine.dev.apps.demo.invalid"}),
            release["id"],
        ),
    )  # fmt: skip
    conn.commit()
    dev = {o["environment"]: o for o in alice.get(f"{API}/projects/vitrine/apps/portail").json()["observations"]}["dev"]
    assert dev["status"] == "simulated" and dev["drifts"] == []
    assert dev["differences"] == ["l'image qui tourne n'est pas celle de la livraison en service"]
    assert not any(r["drift"] for r in dev["rows"]) and any(r["differs"] for r in dev["rows"])
    fleet_app = next(a for a in alice.get(f"{API}/projects/vitrine/fleet").json()["apps"] if a["app"] == "portail")
    assert fleet_app["observation"]["status"] == "simulated" and fleet_app["reconcilable"] is False
    refused = alice.post(f"{API}/projects/vitrine/fleet/reconcile",
                         json={"item": "app:portail:dev", "reason": "Image remplacée"})
    assert refused.status_code == 409 and refused.json()["code"] == "no_real_drift", refused.text

    # La même différence lue par la découverte SSH, récente : écart nommé et compté, jamais corrigé ici.
    conn.execute(
        "INSERT INTO app_observations (id, app_id, environment_id, release_id, host_deployment_id, observed, "
        "simulated, source) SELECT %s, app_id, environment_id, id, host_deployment_id, %s, false, 'ssh-discovery' "
        "FROM app_releases WHERE id = %s",
        (
            uuid7(),
            Jsonb({"state": "running", "image": APP["image"].replace("1.4.2", "1.4.3"), "restarts": 4,
                   "hostname": "portail.vitrine.dev.apps.demo.invalid", "read_at": clock.now().isoformat()}),
            release["id"],
        ),
    )  # fmt: skip
    conn.commit()
    dev = {o["environment"]: o for o in alice.get(f"{API}/projects/vitrine/apps/portail").json()["observations"]}["dev"]
    assert dev["status"] == "drift" and dev["reading"]["source_label"] == "Découverte SSH"
    assert dev["drifts"] == ["l'image qui tourne n'est pas celle de la livraison en service"]
    body = alice.get(f"{API}/projects/vitrine/fleet").json()
    fleet_app = next(a for a in body["apps"] if a["app"] == "portail")
    assert fleet_app["reconcilable"] is True and body["summary"]["drift"] >= 1
    assert conn.execute("SELECT count(*) AS n FROM app_releases WHERE app_id = %s", (app_id,)).fetchone()["n"] == 1
    assert (
        api("bruno").post(f"{API}/projects/vitrine/apps/portail/observe", json={"environment": "dev"}).status_code
        == 403
    )
    assert (
        api("chloe").post(f"{API}/projects/vitrine/apps/portail/observe", json={"environment": "dev"}).status_code
        == 404
    )
