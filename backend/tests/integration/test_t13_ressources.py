"""T13 : ressources autorisées d'un environnement choisies dans l'inventaire disponible.

Niveau de preuve : testé localement (PostgreSQL éphémère, inventaire SIMULÉ vsphere-fake).
"""

from __future__ import annotations

from flows import need
from rackloom.changes import service

API = "/api/v1"
URL = f"{API}/admin/projects/paie/environments/developpement/resources"
SELECTION = {
    "service_template": ["ubuntu-web"],
    "image": ["vm-500"],
    "cluster": ["domain-c10"],
    "datastore": ["datastore-201"],
    "folder": ["group-v23"],
    "network": ["network-101"],
}


def _project(api, conn):
    chloe = str(conn.execute("SELECT id FROM users WHERE email = 'chloe@demo.invalid'").fetchone()["id"])
    decl = {"name": "Paie", "code": "paie", "referent": chloe,
            "environments": [{"name": "Développement", "kind": "dev", "production": False}]}
    body = {"declaration": decl, "reason": "Nouvelle équipe", "expected_version": 0}
    r = api("admin").post(f"{API}/admin/projects", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _publish(admin, selection, expected=0, reason="Ressources du développement"):
    return admin.post(URL, json={"selection": selection, "reason": reason, "expected_version": expected})


def test_reserve_a_l_administrateur(api, conn):
    _project(api, conn)
    alice = api("alice")
    assert alice.get(URL).status_code == 403
    assert _publish(alice, SELECTION).status_code == 403


def test_inventaire_affiche_tel_quel_et_autorisations_existantes(api):
    view = api("admin").get(f"{API}/admin/projects/vitrine/environments/dev/resources").json()
    assert view["inventory"]["status"] == "ok" and view["inventory"]["simulated"] is True
    assert view["inventory"]["label"] == "Inventaire simulé"
    assert "network-101" in {i["stable_id"] for i in view["inventory"]["items"]["network"]}
    assert view["selection"]["network"] == ["network-101", "network-102", "network-190"]
    assert view["version"] == 0 and view["versions"] == []
    assert "ubuntu-web" in {s["stable_id"] for s in view["services"]}


def _folder_relevé(conn, name):
    """Le relevé contient le dossier du nouvel environnement, comme le vCenter le montrerait une fois créé."""
    snap = conn.execute("SELECT * FROM inventory_snapshots WHERE status = 'ok' ORDER BY observed_at DESC LIMIT 1"
                        ).fetchone()
    conn.execute(
        "INSERT INTO inventory_items (id, snapshot_id, connector_id, kind, stable_id, name, parent_stable_id, "
        "attributes, observed_at) VALUES (gen_random_uuid(), %s, %s, 'folder', 'group-v99', %s, 'datacenter-1', "
        "'{}'::jsonb, %s)",
        (snap["id"], snap["connector_id"], name, snap["observed_at"]),
    )
    conn.commit()


def test_un_projet_neuf_resout_une_demande_sans_ligne_de_commande(api, conn, demo):
    admin = api("admin")
    project = _project(api, conn)
    _folder_relevé(conn, "paie/developpement")
    empty = admin.get(URL).json()
    assert all(v == [] for v in empty["selection"].values())
    pv = admin.post(f"{URL}/preview", json={"selection": SELECTION}).json()
    assert pv["changed"] == 6 and pv["missing"] == [] and pv["snapshot"]["version"] == 0
    assert all(r["change"] == "added" for r in pv["rows"])
    r = _publish(admin, {**SELECTION, "folder": ["group-v99"]})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 1 and r.json()["selection"]["network"] == ["network-101"]
    v1 = conn.execute("SELECT * FROM resource_grant_versions WHERE project_id = %s", (project["id"],)).fetchone()
    assert v1["selection"]["cluster"] == ["domain-c10"] and v1["inventory_snapshot_id"] is not None
    assert conn.execute("SELECT 1 FROM audit_log WHERE action = 'grant.publish' AND project_id = %s",
                        (project["id"],)).fetchone()

    alice_id = str(conn.execute("SELECT id FROM users WHERE email = 'alice@demo.invalid'").fetchone()["id"])
    binding = {"user_id": alice_id, "role": "operator", "project_id": project["id"]}
    grant = admin.post(f"{API}/role-bindings", json=binding)
    assert grant.status_code == 200, grant.text
    p = demo.principal("alice")
    change = service.create_change(conn, p, demo.project("paie"), "Serveur web")
    res = service.add_version(conn, p, change["id"], {"need": need(environment="developpement"), "base_version_no": 0})
    assert res["revision"]["outcome"] == "resolved", res["revision"]["resolved"].get("blocks")


def test_refus_et_retrait_versionne(api, conn):
    admin = api("admin")
    _project(api, conn)
    bad = _publish(admin, {**SELECTION, "network": ["network-999"]})
    assert bad.status_code == 422 and bad.json()["code"] == "resource_unknown"
    assert bad.json()["field"] == "/selection/network"
    assert _publish(admin, {"subnet": ["x"]}).json()["code"] == "unknown_field"
    assert _publish(admin, {"service_template": ["inconnu"]}).json()["code"] == "resource_unknown"
    assert _publish(admin, SELECTION).status_code == 200
    assert _publish(admin, SELECTION, expected=1).json()["code"] == "no_change"
    fewer = {**SELECTION, "network": []}
    assert _publish(admin, fewer, expected=0).json()["code"] == "stale_snapshot"
    pv = admin.post(f"{URL}/preview", json={"selection": fewer}).json()
    assert [(r["field"], r["change"]) for r in pv["rows"] if r["change"] != "unchanged"] == [
        ("network:network-101", "removed")]
    assert "Réseaux" in pv["missing"]
    r = _publish(admin, fewer, expected=1, reason="Réseau retiré")
    assert r.status_code == 200 and r.json()["version"] == 2
    row = conn.execute("SELECT revoked_at FROM resource_grants WHERE stable_id = 'network-101' AND "
                       "environment_id = (SELECT e.id FROM environments e JOIN projects p ON p.id = e.project_id "
                       "WHERE p.slug = 'paie')").fetchone()
    assert row["revoked_at"] is not None
    v2 = conn.execute("SELECT * FROM resource_grant_versions WHERE version = 2").fetchone()
    assert v2["snapshot"]["network"] == ["network-101"] and v2["previous_version"] == 1
    # Rétablir réutilise l'autorisation existante.
    assert _publish(admin, SELECTION, expected=2).status_code == 200


def test_inventaire_jamais_collecte(api, conn):
    conn.execute("UPDATE inventory_snapshots SET status = 'error'")
    conn.commit()
    admin = api("admin")
    _project(api, conn)  # le projet se crée sans inventaire
    view = admin.get(URL).json()
    assert view["inventory"]["status"] == "required" and view["inventory"]["label"] == "Inventaire requis"
    r = _publish(admin, SELECTION)
    assert r.status_code == 409 and r.json()["code"] == "inventory_required"
    only_services = _publish(admin, {"service_template": ["ubuntu-web"]})
    assert only_services.status_code == 200, only_services.text


def test_projet_clos(api, conn):
    admin = api("admin")
    _project(api, conn)
    closed = admin.post(f"{API}/admin/projects/paie/close", json={"reason": "Fin", "expected_version": 1})
    assert closed.status_code == 200
    assert _publish(admin, SELECTION).json()["code"] == "project_closed"
    assert admin.get(URL).status_code == 200
