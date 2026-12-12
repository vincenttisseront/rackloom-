"""ADR-0023, vague 5a : tableau de bord, délais de bout en bout, capacité et coût.

Niveau de preuve : testé localement (PostgreSQL éphémère). Inventaire de la plateforme : SIMULÉ (vsphere-fake).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml
from test_adr0023_vague4b import _host, _publish_test_version

from rackloom import consumption
from rackloom.insights import leadtime
from rackloom.intake import suites

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]


def _history(conn, change_id, start, steps):
    """Historique d'états planté (minutes après `start`) ; la demande finit au dernier état."""
    conn.execute("UPDATE changes SET created_at = %s WHERE id = %s", (start, change_id))
    prev = "draft"
    for state, minutes in steps:
        conn.execute(
            "INSERT INTO state_transitions (change_id, from_state, to_state, reason_code, actor_type, at) "
            "VALUES (%s, %s, %s, 'test', 'system', %s)",
            (change_id, prev, state, start + timedelta(minutes=minutes)),
        )
        prev = state
    conn.execute("UPDATE changes SET state = %s WHERE id = %s", (prev, change_id))
    conn.commit()


def test_etapes_du_delai():
    t0 = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    rows = [("validated", t0 + timedelta(minutes=10)), ("planning", t0 + timedelta(minutes=10)),
            ("plan_ready", t0 + timedelta(minutes=15)), ("draft", t0 + timedelta(minutes=20)),
            ("validated", t0 + timedelta(minutes=30)), ("plan_ready", t0 + timedelta(minutes=35)),
            ("approved", t0 + timedelta(hours=5)), ("executing", t0 + timedelta(hours=6)),
            ("verifying", t0 + timedelta(hours=6, minutes=20)), ("succeeded", t0 + timedelta(hours=6, minutes=30))]
    st = leadtime.stages(t0, rows)
    assert st is not None
    # Le plan retenu est le dernier « plan prêt » avant l'approbation.
    assert st["stages"] == {"preparation": 600.0, "plan": 1500.0, "approval": 15900.0, "start": 3600.0,
                            "execution": 1800.0}
    assert st["total"] == 6.5 * 3600
    assert leadtime.stages(t0, [("validated", t0), ("planning", t0), ("succeeded", t0)]) is None
    assert leadtime.human(45) == "45 s" and leadtime.human(3 * 3600 + 300) == "3 h 05"
    assert leadtime.human(2 * 86400 + 3600) == "2 j 1 h"


def test_delais_par_projet_et_goulot(api, conn, demo):
    alice = api("alice")
    now = datetime.now(UTC)
    for i, wait_h in enumerate((6, 10)):
        c = alice.post(f"{API}/projects/vitrine/changes", json={"title": f"Délai {i}"}).json()
        _history(conn, c["id"], now - timedelta(days=2, hours=i),
                 [("validated", 5), ("planning", 5), ("plan_ready", 10), ("approved", 10 + wait_h * 60),
                  ("executing", 15 + wait_h * 60), ("verifying", 30 + wait_h * 60), ("succeeded", 35 + wait_h * 60)])
    r = alice.get(f"{API}/insights/lead-times?days=30")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["summary"]["count"] == 2 and body["summary"]["bottleneck_key"] == "approval"
    assert body["summary"]["median_label"] == "8 h 35"
    assert body["scopes"][0]["project"] == "vitrine" and len(body["slowest"]) == 2
    assert body["slowest"][0]["longest"] == "Attente d'approbation"
    assert alice.get(f"{API}/insights/lead-times?days=10").status_code == 422
    assert api("chloe").get(f"{API}/insights/lead-times?project=vitrine").status_code == 404
    assert api("chloe").get(f"{API}/insights/lead-times").json()["summary"]["count"] == 0


def test_tableau_de_bord_limite_au_perimetre(api, conn, demo, tmp_path):
    alice = api("alice")
    dep_id, _ = _host(conn, demo, alice)
    _publish_test_version(conn, demo, tmp_path)
    alice.post(f"{API}/projects/vitrine/changes", json={"title": "Brouillon"})
    r = alice.get(f"{API}/dashboard")
    assert r.status_code == 200, r.text
    body = r.json()
    assert [p["slug"] for p in body["projects"]] == ["vitrine"]
    card = body["projects"][0]
    groups = {g["key"]: g["count"] for g in card["groups"]}
    assert groups["to_complete"] >= 1
    assert card["deployments"] == 1 and card["updates"] == 1
    assert any("mise(s) à jour" in a["label"] for a in card["attention"])
    assert body["totals"]["updates"] == 1
    chloe = api("chloe").get(f"{API}/dashboard").json()
    assert [p["slug"] for p in chloe["projects"]] == ["compta"]
    # L'administrateur de plateforme ne lit pas les données des projets sans rôle (D7).
    assert api("admin").get(f"{API}/dashboard").json()["projects"] == []


def test_capacite_et_cout_declare(api, conn, demo):
    alice = api("alice")
    _host(conn, demo, alice)
    r = alice.get(f"{API}/insights/capacity")
    assert r.status_code == 200, r.text
    body = r.json()
    row = next(p for p in body["projects"] if p["project"] == "vitrine")
    assert row["allocated"]["vcpu"] == 2 and row["environments"][0]["environment"] == "dev"
    assert row["cost"]["available"] is False and "non disponible" in row["cost"]["label"]
    assert body["platform"] is None
    consumption.upsert_rate(conn, resource="vcpu", amount_minor=1250, label="vCPU / mois")
    conn.commit()
    row = next(p for p in alice.get(f"{API}/insights/capacity").json()["projects"] if p["project"] == "vitrine")
    assert row["cost"]["available"] is True and row["cost"]["total"] == "25,00 EUR" and row["cost"]["simulated"]

    admin = api("admin").get(f"{API}/insights/capacity").json()
    assert admin["projects"] == []
    platform = admin["platform"]
    assert platform["available"] is True and platform["simulated"] is True
    cpu = platform["totals"][0]
    assert cpu["label"] == "Processeur" and cpu["available"] and cpu["total"] > cpu["free"] > 0
    # Le déploiement planté (2 vCPU sur 30 jours) donne un rythme hebdomadaire et une projection.
    assert platform["growth_per_week"]["vcpu"] > 0 and cpu["weeks_left"] is not None
    assert {c["name"] for c in platform["clusters"]} >= {"cl-dev-a", "cl-prod"}


def test_suite_1_5_0_et_accompagnement_des_indicateurs(api):
    raw = yaml.safe_load((ROOT / "catalog/prompts/accompagnement-etapes/1.5.0/suite.yaml").read_text())
    ids = {s["id"] for s in suites.check(raw, strict=False)["body"]["steps"]}
    assert {"tableau/lecture", "delais/lecture", "capacite/lecture"} <= ids
    alice = api("alice")
    r = alice.post(f"{API}/coach/assist", json={"wizard": "delais", "step": "lecture",
                                                 "observed": ["bottleneck_approval"]})
    assert r.status_code == 200, r.text
    assert any("suppléant" in t for t in r.json()["tips"])
    r = alice.post(f"{API}/coach/assist", json={"wizard": "capacite", "step": "lecture",
                                                 "observed": ["cost_unavailable"]})
    assert r.status_code == 200 and any("non disponible" in t for t in r.json()["tips"])
