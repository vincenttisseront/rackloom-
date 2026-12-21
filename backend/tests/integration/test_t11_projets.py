"""T11 : créer un projet et ses environnements depuis l'application.

Niveau de preuve : testé localement (PostgreSQL éphémère, profil de démonstration).
"""

from __future__ import annotations

import pytest

API = "/api/v1"


def _users(conn) -> dict[str, str]:
    return {r["email"].split("@")[0]: str(r["id"]) for r in conn.execute("SELECT id, email FROM users").fetchall()}


def _decl(conn, **over):
    base = {
        "name": "Paie",
        "code": "paie",
        "referent": _users(conn)["chloe"],
        "environments": [{"name": "Recette", "kind": "test", "production": False}],
    }
    return {**base, **over}


def _create(admin, decl, reason="Nouvelle équipe paie", expected=0):
    body = {"declaration": decl, "reason": reason, "expected_version": expected}
    return admin.post(f"{API}/admin/projects", json=body)


def _demo_state(conn):
    return (
        conn.execute("SELECT id, slug, code, name, referent_user_id FROM projects ORDER BY slug").fetchall(),
        conn.execute("SELECT * FROM environments ORDER BY project_id, slug").fetchall(),
        conn.execute("SELECT count(*) AS n FROM resource_grants").fetchone()["n"],
    )


def test_seul_l_administrateur_declare_un_projet(api, conn):
    alice = api("alice")
    assert alice.get(f"{API}/admin/projects").status_code == 403
    assert alice.post(f"{API}/admin/projects/preview", json={"declaration": _decl(conn)}).status_code == 403
    assert _create(alice, _decl(conn)).status_code == 403


def test_une_preuve_d_identite_recente_est_exigee(api, conn):
    from fastapi.testclient import TestClient

    weak: TestClient = api(None)
    r = weak.post(f"{API}/auth/login", json={"email": "admin@demo.invalid", "password": admin_password()})
    weak.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    refused = _create(weak, _decl(conn))
    assert refused.status_code == 403 and refused.json()["code"] in ("reauth_required", "reauth_stale")
    assert conn.execute("SELECT 1 FROM projects WHERE code = 'paie'").fetchone() is None


def admin_password() -> str:
    from conftest import DEMO_PASSWORD

    return DEMO_PASSWORD


def test_creer_un_projet_et_ses_environnements(api, conn):
    admin = api("admin")
    before = _demo_state(conn)
    decl = _decl(conn, environments=[
        {"name": "Recette", "kind": "test", "production": False},
        {"name": "Production", "kind": "prod", "production": True},
    ])
    pv = admin.post(f"{API}/admin/projects/preview", json={"declaration": decl})
    assert pv.status_code == 200, pv.text
    body = pv.json()
    assert body["snapshot"] is None and body["slug"] == "paie"
    assert body["production"] == ["Production"]
    assert "Administrateur de projet" in body["referent_role"]
    assert [r["change"] for r in body["rows"]] == ["added"] * 5
    # L'aperçu ne crée rien.
    assert conn.execute("SELECT 1 FROM projects WHERE code = 'paie'").fetchone() is None

    r = _create(admin, decl)
    assert r.status_code == 200, r.text
    view = r.json()
    assert view["version"] == 1 and view["can_open"] is False
    assert [(e["slug"], e["kind"], e["production"]) for e in view["environments"]] == [
        ("recette", "test", False),
        ("production", "prod", True),
    ]
    project = conn.execute("SELECT * FROM projects WHERE slug = 'paie'").fetchone()
    envs = conn.execute("SELECT * FROM environments WHERE project_id = %s ORDER BY slug", (project["id"],)).fetchall()
    # Un approbateur distinct n'est exigé que pour la production.
    assert {e["slug"]: e["requires_distinct_approver"] for e in envs} == {"production": True, "recette": False}
    assert {e["slug"]: e["is_production"] for e in envs} == {"production": True, "recette": False}
    for e in envs:
        pol = conn.execute("SELECT * FROM environment_policies WHERE environment_id = %s", (e["id"],)).fetchone()
        assert pol["version"] == 1 and pol["rules"]["approval"]["distinct_approver"] is e["is_production"]
        assert pol["rules"]["explicit_request"] is e["is_production"]
    version = conn.execute("SELECT * FROM project_versions WHERE project_id = %s", (project["id"],)).fetchone()
    assert version["version"] == 1 and version["reason"] == "Nouvelle équipe paie" and version["snapshot"] is None
    actions = [r["action"] for r in conn.execute(
        "SELECT action FROM audit_log WHERE project_id = %s ORDER BY id", (project["id"],)).fetchall()]
    assert "project.create" in actions and "role.grant" in actions
    # Le référent voit le projet ; l'administrateur sans rôle ne lit pas son contenu.
    chloe = api("chloe")
    assert "paie" in [p["slug"] for p in chloe.get(f"{API}/projects").json()]
    assert "project_admin" in next(p for p in chloe.get(f"{API}/projects").json() if p["slug"] == "paie")["roles"]
    assert "paie" not in [p["slug"] for p in admin.get(f"{API}/projects").json()]
    assert admin.get(f"{API}/projects/paie/environments").status_code == 404
    reg = admin.get(f"{API}/admin/projects").json()["projects"]
    assert {p["slug"] for p in reg} >= {"paie", "vitrine", "compta"}
    # Les projets de démonstration restent inchangés.
    after = _demo_state(conn)
    assert [p for p in after[0] if p["slug"] != "paie"] == before[0]
    assert [e for e in after[1] if e["project_id"] != project["id"]] == before[1]
    assert after[2] == before[2]
    assert conn.execute("SELECT count(*) AS n FROM project_versions WHERE project_id <> %s",
                        (project["id"],)).fetchone()["n"] == 0


def test_la_production_n_est_jamais_creee_par_defaut(api, conn):
    admin = api("admin")
    no_flag = _decl(conn, environments=[{"name": "Recette", "kind": "test"}])
    r = _create(admin, no_flag)
    assert r.status_code == 422 and r.json()["field"] == "/declaration/environments/0/production"
    prod_unset = _decl(conn, environments=[{"name": "Prod", "kind": "prod", "production": False}])
    assert _create(admin, prod_unset).json()["field"] == "/declaration/environments/0/production"
    assert conn.execute("SELECT 1 FROM projects WHERE code = 'paie'").fetchone() is None


@pytest.mark.parametrize(
    "over,status,code,field",
    [
        ({"code": "vit"}, 409, "code_taken", "/declaration/code"),
        ({"name": "Vitrine", "code": "vitr"}, 409, "name_taken", "/declaration/name"),
        ({"code": "P4"}, 422, "invalid_value", "/declaration/code"),
        ({"name": "  "}, 422, "missing_field", "/declaration/name"),
        ({"referent": "00000000-0000-0000-0000-000000000000"}, 422, "referent_unknown", "/declaration/referent"),
        ({"environments": []}, 422, "missing_field", "/declaration/environments"),
        ({"network": "lan"}, 422, "locked_field", "/declaration/network"),
        ({"environments": [{"name": "Dev", "kind": "dev", "production": False, "cluster": "c1"}]},
         422, "locked_field", "/declaration/environments/0/cluster"),
        ({"environments": [{"name": "Dev", "kind": "dev", "production": False},
                           {"name": "dev", "kind": "test", "production": False}]},
         422, "duplicate_environment", "/declaration/environments/1/name"),
    ],
)
def test_refus_avec_le_champ_en_cause(api, conn, over, status, code, field):
    r = _create(api("admin"), _decl(conn, **over))
    assert (r.status_code, r.json()["code"], r.json().get("field")) == (status, code, field), r.text


def test_referent_sans_compte_actif_refuse(api, conn):
    conn.execute("UPDATE users SET status = 'disabled' WHERE email = 'chloe@demo.invalid'")
    conn.commit()
    r = _create(api("admin"), _decl(conn))
    assert r.status_code == 422 and r.json()["code"] == "referent_inactive"


def test_un_brouillon_abandonne_ne_cree_rien(api, conn):
    admin = api("admin")
    n = conn.execute("SELECT count(*) AS n FROM projects").fetchone()["n"]
    draft = {"step": 1, "data": {"form": _decl(conn)}, "title": "Paie"}
    put = admin.put(f"{API}/drafts/projet?key=nouveau", json=draft)
    assert put.status_code == 200, put.text
    assert admin.delete(f"{API}/drafts/projet?key=nouveau").status_code == 200
    assert conn.execute("SELECT count(*) AS n FROM projects").fetchone()["n"] == n
    assert conn.execute("SELECT count(*) AS n FROM project_versions").fetchone()["n"] == 0


def test_modifier_la_declaration_garde_l_etat_precedent(api, conn):
    admin = api("admin")
    assert _create(admin, _decl(conn)).status_code == 200
    users = _users(conn)
    changed = _decl(conn, name="Paie et RH", referent=users["alice"], environments=[
        {"slug": "recette", "name": "Recette RH", "kind": "test", "production": False},
        {"name": "Production", "kind": "prod", "production": True},
    ])
    pv = admin.post(f"{API}/admin/projects/preview", json={"project": "paie", "declaration": changed}).json()
    assert pv["snapshot"]["version"] == 1 and pv["snapshot"]["declaration"]["name"] == "Paie"
    assert {r["field"]: r["change"] for r in pv["rows"]} == {
        "name": "modified", "code": "unchanged", "referent": "modified",
        "environment:recette": "modified", "environment:production": "added",
    }
    url = f"{API}/admin/projects/paie/versions"
    stale = admin.post(url, json={"declaration": changed, "reason": "Fusion RH", "expected_version": 0})
    assert stale.status_code == 409 and stale.json()["code"] == "stale_snapshot"
    ok = admin.post(url, json={"declaration": changed, "reason": "Fusion RH", "expected_version": 1})
    assert ok.status_code == 200, ok.text
    assert ok.json()["version"] == 2 and ok.json()["name"] == "Paie et RH"
    v2 = conn.execute("SELECT * FROM project_versions WHERE version = 2").fetchone()
    assert v2["snapshot"]["name"] == "Paie" and v2["previous_version"] == 1
    # Le nouveau référent reçoit le rôle ; l'ancien garde les siens.
    assert "paie" in [p["slug"] for p in api("alice").get(f"{API}/projects").json()]
    assert "paie" in [p["slug"] for p in api("chloe").get(f"{API}/projects").json()]
    same = admin.post(url, json={"declaration": changed, "reason": "Rien", "expected_version": 2})
    assert same.json()["code"] == "no_change"
    hist = admin.get(url).json()
    assert [v["version"] for v in hist["versions"]] == [2, 1]
    assert conn.execute("SELECT 1 FROM audit_log WHERE action = 'project.update'").fetchone()


@pytest.mark.parametrize(
    "envs,code",
    [
        ([], "missing_field"),
        ([{"name": "Autre", "kind": "dev", "production": False}], "environment_removed"),
        ([{"slug": "recette", "name": "Recette", "kind": "prod", "production": True}], "environment_locked"),
    ],
)
def test_un_environnement_ne_se_retire_ni_ne_change_de_nature(api, conn, envs, code):
    admin = api("admin")
    assert _create(admin, _decl(conn)).status_code == 200
    r = admin.post(f"{API}/admin/projects/paie/versions",
                   json={"declaration": _decl(conn, environments=envs), "reason": "x", "expected_version": 1})
    assert r.status_code == 422 and r.json()["code"] == code, r.text


def test_le_code_court_ne_change_plus(api, conn):
    admin = api("admin")
    assert _create(admin, _decl(conn)).status_code == 200
    r = admin.post(f"{API}/admin/projects/paie/versions",
                   json={"declaration": _decl(conn, code="pay"), "reason": "x", "expected_version": 1})
    assert r.json()["code"] == "code_locked"


def test_modifier_un_projet_de_demonstration_part_de_son_etat_courant(api, conn, demo):
    admin = api("admin")
    vit = demo.project("vitrine")
    decl = {
        "name": "Vitrine",
        "code": "vit",
        "referent": str(vit["referent_user_id"]),
        "environments": [
            {"slug": "dev", "name": "dev", "kind": "dev", "production": False},
            {"slug": "prod", "name": "prod", "kind": "prod", "production": True},
        ],
    }
    pv = admin.post(f"{API}/admin/projects/preview", json={"project": "vitrine", "declaration": decl}).json()
    assert pv["snapshot"]["version"] == 0 and pv["changed"] == 0
    r = admin.post(f"{API}/admin/projects/vitrine/versions",
                   json={"declaration": decl, "reason": "Relecture", "expected_version": 0})
    assert r.json()["code"] == "no_change"
