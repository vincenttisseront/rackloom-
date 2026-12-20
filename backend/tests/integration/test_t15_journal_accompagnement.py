"""T15 : l'accompagnement IA inscrit au journal les conseils retenus et les suggestions appliquées ou écartées,
sans doubler les sources de l'écran « Qualité de l'IA » (audit fonctionnel v0.24.0, E6 critère 2)."""

from __future__ import annotations

import json
from pathlib import Path

from test_adr0022_apps import _fiche

API = "/api/v1"
DIGEST = "a" * 64
SRC = Path(__file__).resolve().parents[2] / "src" / "rackloom"


def _assistant(api, scenario="nominal"):
    assert api("admin").put(f"{API}/admin/assistant", json={"adapter": "fake", "scenario": scenario}).status_code == 200


def _turn(alice):
    body = {
        "wizard": "app",
        "step": "service",
        "project": "vitrine",
        "values": {"image": f"registry.example.invalid/nginx:1.27@sha256:{DIGEST}", "container_port": "80x"},
    }
    r = alice.post(f"{API}/coach/assist", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["outcome"] == "ok" and len(out["suggestions"]) >= 2
    return out


def test_conseil_retenu_puis_appliquer_et_ecarter_donnent_deux_entrees(api, conn, demo):
    alice = api("alice")
    _assistant(api)
    _fiche(alice)
    out = _turn(alice)
    turn = out["turn_id"]
    assert alice.post(f"{API}/coach/turns/{turn}/feedback", json={"index": 0, "decision": "applied"}).status_code == 200
    assert alice.post(f"{API}/coach/turns/{turn}/feedback", json={"index": 1, "decision": "dismissed"}).status_code == 200

    david = api("david")
    fam = david.get(f"{API}/audit?family=coach").json()["entries"]
    by_action = {}
    for e in fam:
        by_action.setdefault(e["action"], []).append(e)
    assert len(by_action["coach.turn.retained"]) == 1
    assert len(by_action["coach.suggestion.applied"]) == 1
    assert len(by_action["coach.suggestion.dismissed"]) == 1

    retained = by_action["coach.turn.retained"][0]
    assert retained["action_label"] == "Conseil de l'assistant retenu (assistant simulé)"
    assert retained["simulated"] is True and retained["ai"] is True
    assert retained["actor"]["name"] == "Alice (opératrice)" and retained["project"]["slug"] == "vitrine"
    assert retained["outcome_label"] == "Retenu"
    applied = by_action["coach.suggestion.applied"][0]
    assert applied["action_label"] == "Suggestion de l'assistant appliquée (assistant simulé)"
    assert applied["outcome_label"] == "Appliquée"
    details = {d["label"]: d["value"] for d in applied["details"]}
    assert details["Assistant"] != "app" and details["Champ"] and details["Simulé"] == "Oui"
    dismissed = by_action["coach.suggestion.dismissed"][0]
    assert dismissed["outcome_label"] == "Écartée"

    # Aucune saisie ni valeur suggérée n'entre au journal.
    rows = conn.execute("SELECT targets FROM audit_log WHERE action LIKE 'coach.%'").fetchall()
    text = json.dumps([r["targets"] for r in rows])
    assert DIGEST not in text and "80x" not in text
    for s in out["suggestions"]:
        if isinstance(s["value"], str) and len(s["value"]) > 3:
            assert s["value"] not in text

    # Filtre par personne : Alice retrouve ses décisions.
    alice_id = str(demo.user("alice")["id"])
    mine = david.get(f"{API}/audit?actor={alice_id}&family=coach").json()["entries"]
    assert {e["action"] for e in mine} == set(by_action)


def test_qualite_de_l_ia_ne_compte_pas_deux_fois(api, conn):
    alice = api("alice")
    _assistant(api)
    _fiche(alice)
    turn = _turn(alice)["turn_id"]
    alice.post(f"{API}/coach/turns/{turn}/feedback", json={"index": 0, "decision": "applied"})
    alice.post(f"{API}/coach/turns/{turn}/feedback", json={"index": 1, "decision": "dismissed"})
    q = api("admin").get(f"{API}/insights/ai-quality", params={"days": 7}).json()["coach"]
    turns = conn.execute("SELECT count(*) AS n FROM coach_turns").fetchone()["n"]
    assert q["turns"] == turns
    assert (q["suggestions"]["applied"], q["suggestions"]["dismissed"]) == (1, 1)
    # L'écran garde ses tables comme seule source : il ne lit pas le journal.
    assert "audit_log" not in (SRC / "insights" / "ai_quality.py").read_text()


def test_conseil_refuse_reste_trace_une_seule_fois(api, conn):
    alice = api("alice")
    _assistant(api, "asks_vlan")
    out = alice.post(
        f"{API}/coach/assist", json={"wizard": "app", "step": "service", "project": "vitrine", "values": {}}
    ).json()
    assert out["outcome"] == "rejected"
    actions = [r["action"] for r in conn.execute("SELECT action FROM audit_log WHERE action LIKE 'coach.%'")]
    assert actions == ["coach.turn"]


def test_assistant_indisponible_rien_de_retenu(api, conn):
    assert api("admin").put(f"{API}/admin/assistant", json={"adapter": "disabled"}).status_code == 200
    alice = api("alice")
    out = alice.post(
        f"{API}/coach/assist", json={"wizard": "app", "step": "service", "project": "vitrine", "values": {}}
    ).json()
    assert out["outcome"] == "unavailable"
    assert conn.execute("SELECT count(*) AS n FROM audit_log WHERE action LIKE 'coach.%'").fetchone()["n"] == 0
