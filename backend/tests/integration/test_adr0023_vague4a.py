"""ADR-0023, vague 4a : calendrier du projet, heure d'exécution demandée, rappels et récurrences.

Niveau de preuve : testé localement (PostgreSQL éphémère, horloge figée). Livraisons et correctifs : SIMULÉS.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import yaml
from test_adr0022_apps import APP, _fiche, _plant_host, _publish, _release
from test_f19_patch_waves import _plant_enrolled

from rackloom import clock, scheduling
from rackloom.intake import suites
from rackloom.scheduling import recurring, start

API = "/api/v1"


def _app_change(api, conn, demo):
    alice = api("alice")
    _plant_host(conn, demo)
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    alice.put(f"{API}/projects/vitrine/apps/portail/secrets/DB_PASSWORD", json={"value": "s3cr3t-de-test"})
    _preview, release = _release(alice)
    return release["change_id"]


def _approve(api, change_id):
    alice, bruno = api("alice"), api("bruno")
    change = alice.get(f"{API}/changes/{change_id}").json()
    sub = alice.post(f"{API}/changes/{change_id}/submit", json={"revision_no": change["revision"]["revision_no"]})
    assert sub.status_code == 200, sub.text
    plan = alice.get(f"{API}/changes/{change_id}").json()["plan"]
    d = bruno.post(
        f"{API}/changes/{change_id}/approvals",
        json={"decision": "approved", "plan_id": plan["id"], "bundle_digest": plan["bundle_digest"]},
    )
    assert d.status_code == 200, d.text
    return d.json()


# --- Calendrier du projet --------------------------------------------------------------------


def test_calendrier_du_projet_semaine_et_droits(api, conn, demo):
    alice, bruno, chloe = api("alice"), api("bruno"), api("chloe")
    r = alice.get(f"{API}/projects/vitrine/calendar")
    assert r.status_code == 200, r.text
    cal = r.json()
    dev = next(e for e in cal["environments"] if e["slug"] == "dev")
    assert dev["state"]["code"] == "open" and dev["state"]["writable"] is True
    assert len(dev["week"]) == 7 and dev["week"][0]["open"] == ["toute la journée"]
    assert dev["can_manage"] is False
    assert next(e for e in bruno.get(f"{API}/projects/vitrine/calendar").json()["environments"]
                if e["slug"] == "dev")["can_manage"] is True
    assert chloe.get(f"{API}/projects/vitrine/calendar").status_code == 404

    env_id = dev["id"]
    w = bruno.post(f"{API}/environments/{env_id}/calendar/windows",
                   json={"weekdays": [1, 3], "start_local": "20:00", "end_local": "02:00", "label": "Soirées"})
    assert w.status_code == 200, w.text
    dev = next(e for e in alice.get(f"{API}/projects/vitrine/calendar").json()["environments"] if e["slug"] == "dev")
    slots = {c["date"]: c["open"] for c in dev["week"]}
    # Mardi (1) et jeudi (3) : 20:00–24:00, puis 00:00–02:00 le lendemain.
    for day, opened in slots.items():
        wd = datetime.fromisoformat(day).weekday()
        expected = []
        if wd in (2, 4):
            expected.append("00:00–02:00")
        if wd in (1, 3):
            expected.append("20:00–24:00")
        assert opened == expected, (day, opened)


def test_impact_d_un_gel_et_d_une_premiere_fenetre_sans_ecriture(api, conn, demo, worker):
    alice = api("alice")
    change_id = _app_change(api, conn, demo)
    at = (clock.now() + timedelta(hours=3)).replace(microsecond=0)
    s = alice.put(f"{API}/changes/{change_id}/schedule",
                  json={"not_before": at.isoformat(), "remind_minutes": 60, "reason": "Trafic faible le soir"})
    assert s.status_code == 200, s.text
    conn.commit()
    windows_before = conn.execute("SELECT count(*) AS n FROM change_windows").fetchone()["n"]
    freezes_before = conn.execute("SELECT count(*) AS n FROM calendar_freezes").fetchone()["n"]

    r = alice.post(f"{API}/projects/vitrine/calendar/impact", json={
        "environment": "dev", "kind": "freeze", "reason": "Fin d'année",
        "starts_at": (at - timedelta(hours=1)).isoformat(), "ends_at": (at + timedelta(days=1)).isoformat(),
    })
    assert r.status_code == 200, r.text
    imp = r.json()
    assert [a["change_id"] for a in imp["affected"]] == [change_id]
    assert imp["affected"][0]["why"] == "dans la période de gel"
    assert imp["can_manage"] is False and "aucune n'est annulée" in imp["lines"][-1]

    r = alice.post(f"{API}/projects/vitrine/calendar/impact", json={
        "environment": "dev", "kind": "window", "weekdays": [(at.weekday() + 2) % 7],
        "start_local": "06:00", "end_local": "07:00",
    })
    assert r.status_code == 200, r.text
    assert "Première fenêtre" in r.json()["lines"][0]
    assert [a["change_id"] for a in r.json()["affected"]] == [change_id]

    bad = alice.post(f"{API}/projects/vitrine/calendar/impact", json={"environment": "dev", "kind": "nope"})
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_kind"
    extra = alice.post(f"{API}/projects/vitrine/calendar/impact",
                       json={"environment": "dev", "kind": "freeze", "address": "x"})
    assert extra.status_code == 422 and extra.json()["code"] == "field_not_allowed"
    conn.commit()
    assert conn.execute("SELECT count(*) AS n FROM change_windows").fetchone()["n"] == windows_before
    assert conn.execute("SELECT count(*) AS n FROM calendar_freezes").fetchone()["n"] == freezes_before


# --- Heure d'exécution demandée --------------------------------------------------------------


def test_heure_demandee_retarde_le_premier_job_et_se_fige_a_l_approbation(api, conn, demo, worker):
    alice, chloe = api("alice"), api("chloe")
    change_id = _app_change(api, conn, demo)
    now = clock.now()
    soon = alice.put(f"{API}/changes/{change_id}/schedule",
                     json={"not_before": (now + timedelta(minutes=1)).isoformat(), "reason": "test"})
    assert soon.status_code == 422 and soon.json()["code"] == "too_soon"
    naive = alice.put(f"{API}/changes/{change_id}/schedule",
                      json={"not_before": "2030-01-01T10:00:00", "reason": "test"})
    assert naive.status_code == 422 and naive.json()["code"] == "invalid_datetime"
    far = alice.put(f"{API}/changes/{change_id}/schedule",
                    json={"not_before": (now + timedelta(days=120)).isoformat(), "reason": "test"})
    assert far.status_code == 422 and far.json()["code"] == "too_far"
    tech = alice.put(f"{API}/changes/{change_id}/schedule", json={"run_after": now.isoformat(), "reason": "x"})
    assert tech.status_code == 422 and tech.json()["code"] == "field_not_allowed"
    assert chloe.put(f"{API}/changes/{change_id}/schedule", json={"reason": "abc"}).status_code == 404

    at = (now + timedelta(hours=2)).replace(microsecond=0)
    r = alice.put(f"{API}/changes/{change_id}/schedule",
                  json={"not_before": at.isoformat(), "remind_minutes": 60, "reason": "Utilisateurs prévenus"})
    assert r.status_code == 200, r.text
    view = r.json()
    assert datetime.fromisoformat(view["not_before"]) == at
    assert datetime.fromisoformat(view["effective_start"]) == at
    assert view["editable"] is True and view["set_by"]

    _approve(api, change_id)
    conn.commit()
    job = conn.execute("SELECT * FROM jobs WHERE change_id = %s AND kind = 'app_deploy'", (change_id,)).fetchone()
    assert job["kind"] == "app_deploy" and job["run_after"] == at
    locked = alice.put(f"{API}/changes/{change_id}/schedule", json={"not_before": None, "reason": "plus tôt"})
    assert locked.status_code == 409 and locked.json()["code"] == "schedule_locked"
    after = alice.get(f"{API}/changes/{change_id}/schedule").json()
    assert after["editable"] is False and "approuvé" in after["locked_reason"]

    cal = alice.get(f"{API}/projects/vitrine/calendar").json()
    dev = next(e for e in cal["environments"] if e["slug"] == "dev")
    assert [(w["change_id"], w["because"]) for w in dev["waiting"]] == [(change_id, "heure demandée")]
    audit = conn.execute("SELECT * FROM audit_log WHERE action = 'change.schedule' ORDER BY id").fetchall()
    assert audit and audit[-1]["versions"]["not_before"] == at.isoformat()

    # Rappel une heure avant, une seule fois, au demandeur et à l'approbateur.
    with clock.frozen_at(at - timedelta(minutes=30)):
        assert start.remind(conn)["reminders"] == 1
        start.remind(conn)
    conn.commit()
    notes = conn.execute(
        "SELECT n.title, u.email FROM notifications n JOIN users u ON u.id = n.user_id "
        "WHERE n.dedupe_key LIKE 'schedule.reminder:%%' ORDER BY u.email"
    ).fetchall()
    assert [n["email"].split("@")[0] for n in notes] == ["alice", "bruno"]
    assert "démarre dans 30 min" in notes[0]["title"]


def test_heure_passee_sans_approbation_signalee(api, conn, demo, worker):
    alice = api("alice")
    change_id = _app_change(api, conn, demo)
    at = (clock.now() + timedelta(hours=1)).replace(microsecond=0)
    assert alice.put(f"{API}/changes/{change_id}/schedule",
                     json={"not_before": at.isoformat(), "reason": "Fenêtre client"}).status_code == 200
    conn.commit()
    with clock.frozen_at(at + timedelta(minutes=5)):
        start.remind(conn)
        start.remind(conn)
    conn.commit()
    rows = conn.execute("SELECT title FROM notifications WHERE dedupe_key LIKE 'schedule.missed:%%'").fetchall()
    assert len(rows) == 1 and "heure demandée est passée" in rows[0]["title"]


# --- Récurrences -----------------------------------------------------------------------------


def test_recurrence_ouvre_un_brouillon_au_nom_de_son_porteur(api, conn, demo):
    alice, chloe = api("alice"), api("chloe")
    dep_id, _hosts = _plant_enrolled(conn, demo, names=["vit-dev-web-31", "vit-dev-web-32"], dep_name_prefix="rec")
    body = {"deployment_id": str(dep_id), "kind": "patch", "cadence": "monthly", "weekday": 0, "week_of_month": 1,
            "time_local": "21:00", "title": "Correctifs mensuels", "reason": "Correctifs de sécurité"}
    pv = alice.post(f"{API}/projects/vitrine/recurrences/preview", json=body)
    assert pv.status_code == 200, pv.text
    preview = pv.json()
    assert preview["rhythm"] == "le 1er lundi du mois à 21:00"
    assert preview["hosts"] == ["vit-dev-web-31", "vit-dev-web-32"] and len(preview["next"]) == 3
    for iso in preview["next_iso"]:
        d = datetime.fromisoformat(iso).astimezone(__import__("zoneinfo").ZoneInfo(preview["timezone"]))
        assert d.weekday() == 0 and d.day <= 7 and d.hour == 21
    assert chloe.post(f"{API}/projects/vitrine/recurrences/preview", json=body).status_code == 404
    weekly_bad = alice.post(f"{API}/projects/vitrine/recurrences/preview",
                            json={**body, "cadence": "weekly", "weekday": 9})
    assert weekly_bad.status_code == 422 and weekly_bad.json()["code"] == "invalid_weekdays"
    extra = alice.post(f"{API}/projects/vitrine/recurrences/preview", json={**body, "command": "apt upgrade"})
    assert extra.status_code == 422 and extra.json()["code"] == "field_not_allowed"

    r = alice.post(f"{API}/projects/vitrine/recurrences", json=body)
    assert r.status_code == 200, r.text
    plan = r.json()
    assert plan["state"] == "active" and plan["owner"]
    conn.commit()
    due = conn.execute("SELECT next_due_at FROM recurring_plans WHERE id = %s", (plan["id"],)).fetchone()["next_due_at"]

    before = conn.execute("SELECT count(*) AS n FROM jobs").fetchone()["n"]
    with clock.frozen_at(due + timedelta(minutes=1)):
        out = scheduling.sweep(conn)
    conn.commit()
    assert out["recurrences"] == 1
    run = conn.execute("SELECT * FROM recurring_runs WHERE plan_id = %s", (plan["id"],)).fetchone()
    assert run["outcome"] == "opened" and run["change_id"] is not None
    change = conn.execute("SELECT * FROM changes WHERE id = %s", (run["change_id"],)).fetchone()
    assert change["kind"] == "patch" and change["state"] == "draft"
    assert change["created_by"] == demo.user("alice")["id"]
    assert conn.execute("SELECT count(*) AS n FROM jobs").fetchone()["n"] == before
    nxt = conn.execute("SELECT next_due_at FROM recurring_plans WHERE id = %s", (plan["id"],)).fetchone()
    assert nxt["next_due_at"] > due + timedelta(days=20)

    # Échéance suivante : la campagne précédente est encore ouverte, l'échéance est ignorée et consignée.
    with clock.frozen_at(nxt["next_due_at"] + timedelta(minutes=1)):
        scheduling.sweep(conn)
    conn.commit()
    runs = conn.execute(
        "SELECT outcome, reason FROM recurring_runs WHERE plan_id = %s ORDER BY due_at", (plan["id"],)
    ).fetchall()
    assert [r["outcome"] for r in runs] == ["opened", "skipped"]
    assert "déjà en cours" in runs[1]["reason"]
    listed = alice.get(f"{API}/projects/vitrine/recurrences").json()["items"][0]
    assert [x["outcome"] for x in listed["runs"]] == ["skipped", "opened"]
    assert listed["runs"][1]["change_ref"].startswith("CHG-")

    pause = alice.post(f"{API}/recurrences/{plan['id']}/pause", json={"reason": "Gel de fin d'année"})
    assert pause.status_code == 200 and pause.json()["state"] == "paused"
    assert alice.post(f"{API}/recurrences/{plan['id']}/pause", json={"reason": "encore"}).status_code == 409
    assert chloe.post(f"{API}/recurrences/{plan['id']}/resume", json={"reason": "reprise"}).status_code == 404
    resume = alice.post(f"{API}/recurrences/{plan['id']}/resume", json={"reason": "Reprise en janvier"})
    assert resume.status_code == 200 and resume.json()["state"] == "active"
    stop = alice.post(f"{API}/recurrences/{plan['id']}/revoke", json={"reason": "Remplacée"})
    assert stop.status_code == 200 and stop.json()["state"] == "revoked"
    actions = [r["action"] for r in conn.execute(
        "SELECT action FROM audit_log WHERE action LIKE 'recurrence.%%' ORDER BY id").fetchall()]
    assert actions == ["recurrence.create", "recurrence.open", "recurrence.pause", "recurrence.resume",
                       "recurrence.revoke"]


def test_faucheuse_sous_le_role_worker(api, conn, demo, worker):
    """Rappels et récurrences tournent dans la faucheuse : le rôle `rackloom_worker` doit suffire."""
    alice = api("alice")
    dep_id, _hosts = _plant_enrolled(conn, demo, names=["vit-dev-web-41"], dep_name_prefix="recw")
    body = {"deployment_id": str(dep_id), "cadence": "weekly", "weekday": 2, "time_local": "06:30",
            "reason": "Correctifs hebdomadaires"}
    assert alice.post(f"{API}/projects/vitrine/recurrences", json=body).status_code == 200
    change_id = _app_change(api, conn, demo)
    at = (clock.now() + timedelta(hours=2)).replace(microsecond=0)
    assert alice.put(f"{API}/changes/{change_id}/schedule",
                     json={"not_before": at.isoformat(), "reason": "Heure creuse"}).status_code == 200
    _approve(api, change_id)
    conn.commit()
    due = conn.execute("SELECT next_due_at FROM recurring_plans").fetchone()["next_due_at"]
    with conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL ROLE rackloom_worker")
        with clock.frozen_at(max(due, at - timedelta(minutes=30)) + timedelta(minutes=1)):
            out = scheduling.sweep(conn)
        assert out["recurrences"] == 1
        assert conn.execute("SELECT outcome FROM recurring_runs").fetchone()["outcome"] == "opened"


def test_suite_1_3_0_et_accompagnement(api, conn):
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    raw = yaml.safe_load((root / "catalog/prompts/accompagnement-etapes/1.3.0/suite.yaml").read_text())
    ids = {s["id"] for s in suites.check(raw, strict=False)["body"]["steps"]}
    assert {"calendrier/type", "calendrier/quand", "calendrier/verifier", "planification/heure",
            "recurrence/cible", "recurrence/rythme", "recurrence/verifier"} <= ids
    alice = api("alice")
    r = alice.post(f"{API}/coach/assist", json={"wizard": "planification", "step": "heure", "project": "vitrine",
                                                 "values": {}})
    assert r.status_code == 200, r.text
    assert any("pas avant" in t for t in r.json()["tips"])
    assert r.json()["questions"]
    assert recurring.next_due(
        {"cadence": "weekly", "weekday": 6, "week_of_month": None, "time_local": datetime(2026, 1, 1, 3, 0).time(),
         "timezone": "Europe/Paris"},
        datetime(2026, 3, 28, 12, 0, tzinfo=UTC),
    ) == datetime(2026, 3, 29, 1, 0, tzinfo=UTC)  # dimanche du passage à l'heure d'été, 03:00 locale
