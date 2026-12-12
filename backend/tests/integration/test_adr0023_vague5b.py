"""ADR-0023, vague 5b : qualité de l'IA et rapport hebdomadaire par projet.

Niveau de preuve : testé localement (PostgreSQL éphémère, assistant fictif SIMULÉ). Aucun e-mail : le canal
arrive avec les notifications (vague 6) et reste « non disponible ».
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import yaml
from test_adr0022_apps import _fiche
from test_adr0023_coach import DIGEST, _assistant
from test_adr0023_vague5a import _history

from rackloom import clock, reports
from rackloom.intake import suites

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]
# Lundi 14 décembre 2026, 8 h à Paris : la semaine du 7 au 13 est révolue et son rapport est dû.
MONDAY_8H = datetime(2026, 12, 14, 7, 0, tzinfo=UTC)
LAST_WEEK = date(2026, 12, 7)


# --- Qualité de l'IA ---------------------------------------------------------------------------------


def _turns(api):
    alice = api("alice")
    _assistant(api, "nominal")
    _fiche(alice)
    body = {"wizard": "app", "step": "service", "project": "vitrine",
            "values": {"image": f"registry.example.invalid/nginx:1.27@sha256:{DIGEST}", "container_port": "80x"}}
    turn = alice.post(f"{API}/coach/assist", json=body).json()
    assert turn["outcome"] == "ok" and len(turn["suggestions"]) >= 2
    tid = turn["turn_id"]
    for index, decision in ((0, "applied"), (1, "dismissed")):
        r = alice.post(f"{API}/coach/turns/{tid}/feedback", json={"index": index, "decision": decision})
        assert r.status_code == 200, r.text
    _assistant(api, "asks_vlan")
    refused = alice.post(f"{API}/coach/assist", json=body).json()
    assert (refused["outcome"], refused["code"]) == ("rejected", "technical_value")
    _assistant(api, "unavailable")
    assert alice.post(f"{API}/coach/assist", json=body).json()["outcome"] == "unavailable"
    return len(turn["suggestions"])


def test_qualite_de_l_ia_comptes_seulement(api):
    offered = _turns(api)
    r = api("admin").get(f"{API}/insights/ai-quality", params={"days": 7})
    assert r.status_code == 200, r.text
    coach = r.json()["coach"]
    assert coach["turns"] == 3 and coach["outcomes"] == {"ok": 1, "rejected": 1, "unavailable": 1}
    assert coach["rejection_rate"] == 33 and coach["simulated_share"] == 100
    assert coach["suggestions"] == {"offered": offered, "applied": 1, "dismissed": 1,
                                    "undecided": offered - 2, "acceptance_rate": 50}
    assert coach["rejection_codes"] == [{"code": "technical_value", "label": "valeur technique proposée", "count": 1}]
    step = next(s for s in coach["steps"] if (s["wizard"], s["step"]) == ("app", "service"))
    assert step["turns"] == 3 and step["rejection_rate"] == 33 and step["acceptance_rate"] == 50
    assert step["wizard_label"] == "Définition d’application" and step["step_label"] == "Service"
    assert r.json()["watch"] == [{"wizard": "app", "step": "service", "label": "Définition d’application / Service",
                                  "rejection_rate": 33}]
    # Aucune saisie ni aucun conseil ne sort de l'écran.
    raw = json.dumps(r.json())
    assert "nginx" not in raw and "VLAN" not in raw and "80x" not in raw
    for who in ("david", "ines"):
        assert api(who).get(f"{API}/insights/ai-quality").status_code == 200
    assert api("alice").get(f"{API}/insights/ai-quality").status_code == 403
    assert api("admin").get(f"{API}/insights/ai-quality", params={"days": 12}).status_code == 422


# --- Rapport hebdomadaire ----------------------------------------------------------------------------


def _week(conn, api):
    alice = api("alice")
    ok = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Portail : nouvelle version"}).json()
    ko = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Portail : correctif"}).json()
    start = datetime(2026, 12, 8, 8, 0, tzinfo=UTC)
    steps = [("validated", 10), ("planning", 10), ("plan_ready", 15), ("approved", 240), ("executing", 250)]
    _history(conn, ok["id"], start, [*steps, ("verifying", 270), ("succeeded", 280)])
    _history(conn, ko["id"], start, [*steps, ("failed", 300)])
    return ok, ko


def test_abonnement_dans_rackloom_e_mail_non_disponible(api, conn):
    alice = api("alice")
    r = alice.get(f"{API}/projects/vitrine/reports")
    assert r.status_code == 200, r.text
    sub = r.json()["subscription"]
    assert sub["app"] is False and sub["email"]["available"] is False and "non disponible" in sub["email"]["label"]
    assert "lundi" in r.json()["schedule"] and "Europe/Paris" in r.json()["schedule"]
    r = alice.put(f"{API}/projects/vitrine/reports/subscription", json={"channel": "app", "enabled": True})
    assert r.status_code == 200 and r.json()["app"] is True
    r = alice.put(f"{API}/projects/vitrine/reports/subscription", json={"channel": "email", "enabled": True})
    assert r.status_code == 422 and r.json()["code"] == "channel_unavailable"
    r = alice.put(f"{API}/projects/vitrine/reports/subscription", json={"enabled": True, "to": "x@demo.invalid"})
    assert r.status_code == 422
    assert api("chloe").get(f"{API}/projects/vitrine/reports").status_code == 404
    assert api("admin").get(f"{API}/projects/vitrine/reports").status_code == 404
    assert api("david").get(f"{API}/projects/vitrine/reports").status_code == 200
    audit = conn.execute("SELECT count(*) AS n FROM audit_log WHERE action = 'report.subscription'").fetchone()
    assert audit["n"] == 1


def test_rapport_compose_le_lundi_sous_le_role_du_worker(api, conn, demo):
    _week(conn, api)
    alice_id = demo.user("alice")["id"]
    alice = api("alice")
    assert alice.put(f"{API}/projects/vitrine/reports/subscription",
                     json={"channel": "app", "enabled": True}).status_code == 200
    conn.commit()
    with conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL ROLE rackloom_worker")
        with clock.frozen_at(datetime(2026, 12, 14, 5, 30, tzinfo=UTC)):  # 6 h 30 à Paris : pas encore
            assert reports.sweep(conn)["weekly_reports"] == 0
        with clock.frozen_at(MONDAY_8H):
            made = reports.sweep(conn)["weekly_reports"]
            assert made >= 2  # chaque projet a son rapport
            assert reports.sweep(conn)["weekly_reports"] == 0
        row = conn.execute("SELECT r.* FROM weekly_reports r JOIN projects p ON p.id = r.project_id "
                           "WHERE p.slug = 'vitrine'").fetchone()
        assert row["week_start"] == LAST_WEEK and row["source"] == "schedule"
        body = row["body"]
        assert (body["changes"]["succeeded"], body["changes"]["failed"]) == (1, 1)
        assert [c["outcome"] for c in body["changes"]["list"]] == ["Réussie", "Échec"]
        assert body["lead_time"]["count"] == 1 and body["lead_time"]["bottleneck"] == "Attente d'approbation"
        assert any("échec" in h for h in body["highlights"])
        notes = conn.execute("SELECT * FROM notifications WHERE kind = 'weekly_report'").fetchall()
        assert len(notes) == 1 and notes[0]["user_id"] == alice_id
        assert notes[0]["href"] == "/projets/vitrine/rapports/2026-12-07"


def test_role_retire_plus_de_rapport(api, conn, demo):
    alice = api("alice")
    alice.put(f"{API}/projects/vitrine/reports/subscription", json={"channel": "app", "enabled": True})
    conn.execute("UPDATE role_bindings SET revoked_at = now() WHERE user_id = %s", (demo.user("alice")["id"],))
    conn.commit()
    with clock.frozen_at(MONDAY_8H):
        reports.sweep(conn)
    assert conn.execute("SELECT count(*) AS n FROM notifications WHERE kind = 'weekly_report'").fetchone()["n"] == 0


def test_lecture_apercu_et_semaine_inconnue(api, conn):
    _week(conn, api)
    with clock.frozen_at(MONDAY_8H):
        reports.sweep(conn)
    conn.commit()
    alice = api("alice")
    listing = alice.get(f"{API}/projects/vitrine/reports").json()
    assert listing["items"][0]["week_start"] == "2026-12-07" and listing["items"][0]["failed"] == 1
    r = alice.get(f"{API}/projects/vitrine/reports/2026-12-07")
    assert r.status_code == 200 and r.json()["changes"]["created"] == 2
    assert alice.get(f"{API}/projects/vitrine/reports/2026-11-30").status_code == 404
    assert alice.get(f"{API}/projects/vitrine/reports/lundi").status_code == 422
    assert api("chloe").get(f"{API}/projects/vitrine/reports/2026-12-07").status_code == 404
    before = conn.execute("SELECT count(*) AS n FROM weekly_reports").fetchone()["n"]
    preview = alice.get(f"{API}/projects/vitrine/reports/preview").json()
    assert preview["preview"] is True and preview["partial"] is True
    assert conn.execute("SELECT count(*) AS n FROM weekly_reports").fetchone()["n"] == before
    # Un rapport enregistré ne change plus.
    try:
        with conn.transaction():
            conn.execute("UPDATE weekly_reports SET source = 'manual'")
        raise AssertionError("rapport modifiable")
    except Exception as exc:  # noqa: BLE001
        assert "ajout seul" in str(exc) or "append" in str(exc).lower() or "refus" in str(exc).lower()


def test_suite_1_6_0_et_accompagnement(api):
    raw = yaml.safe_load((ROOT / "catalog/prompts/accompagnement-etapes/1.6.0/suite.yaml").read_text())
    ids = {s["id"] for s in suites.check(raw, strict=False)["body"]["steps"]}
    assert {"qualite/lecture", "rapport/lecture"} <= ids
    alice = api("alice")
    r = alice.post(f"{API}/coach/assist", json={"wizard": "rapport", "step": "lecture", "project": "vitrine",
                                                 "observed": ["report_failed"]})
    assert r.status_code == 200, r.text
    assert any("relance" in t for t in r.json()["tips"])
    r = api("admin").post(f"{API}/coach/assist", json={"wizard": "qualite", "step": "lecture",
                                                        "observed": ["rejection_high"]})
    assert r.status_code == 200 and any("protection" in t for t in r.json()["tips"])
