"""Écran Inventaire (lecture de la dernière collecte) et vue plateforme du tableau de bord.

Niveau de preuve : testé localement (PostgreSQL éphémère). Inventaire : SIMULÉ (vsphere-fake, lab/fixtures).
"""

from __future__ import annotations

API = "/api/v1"


def test_inventaire_reserve_a_l_administrateur(api, demo):
    assert api("alice").get(f"{API}/admin/inventory").status_code == 403
    r = api("admin").get(f"{API}/admin/inventory")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is True and body["connector"]["simulated"] is True
    assert body["counts"]["cluster"] == 3 and body["counts"]["vm"] >= 2
    cl = next(c for c in body["clusters"] if c["name"] == "cl-dev-a")
    assert cl["cpu"]["used_pct"] == 30 and cl["memory"]["total_mb"] == 262144
    assert cl["vm_count"] >= 2
    # Stockage trié du plus rempli au moins rempli.
    pcts = [d["used_pct"] for d in body["datastores"]]
    assert pcts == sorted(pcts, reverse=True)
    vm = next(v for v in body["vms"] if v["name"] == "orphan-web-legacy")
    assert vm["power"] == "poweredOn" and vm["vcpu"] == 2 and vm["cluster"] == "cl-dev-a"
    assert vm["folder"] == "vitrine/dev" and vm["managed"] is None
    ext = next(v for v in body["vms"] if v["name"] == "external-tf-managed")
    assert ext["external_owner"] == "terraform:other-state"
    net = next(n for n in body["networks"] if n["name"] == "net-dev-vitrine-a")
    assert net["vlan"] == 101 and any(g.startswith("Vitrine") for g in net["granted_to"])
    assert body["summary"]["power"]["poweredOn"] >= 2 and body["history"][-1]["status"] == "ok"


def test_tableau_de_bord_vue_plateforme_et_activite(api, demo):
    admin = api("admin").get(f"{API}/dashboard").json()
    inv = admin["platform"]["inventory"]
    assert inv["available"] is True and inv["counts"]["datastore"] == 3 and inv["simulated"] is True
    assert {r["label"] for r in admin["platform"]["capacity"]} == {"Processeur", "Mémoire", "Stockage"}
    alice = api("alice").get(f"{API}/dashboard").json()
    assert alice["platform"] is None
    assert len(alice["activity"]) == 14 and set(alice["activity"][0]) == {"day", "succeeded", "simulated", "failed"}
    assert [p["key"] for p in alice["pipeline"]] == ["to_complete", "to_approve", "approved", "running", "attention"]
