"""T03 : le pilotage sépare les réussites réelles, les demandes terminées en simulation et les échecs.

Taux de réussite (calculé par le serveur, hors simulation), délais (chiffres par catégorie), rapport
hebdomadaire (trois comptes, rapports enregistrés relus), notifications et estimation.

Niveau de preuve : testé localement (PostgreSQL éphémère) ; historiques d'états et étapes plantés.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from test_adr0023_vague5a import _history
from test_t02_termine_simule import DONE, _finished

from rackloom import channels, estimates, reports
from rackloom.channels import send
from rackloom.db import Jsonb
from rackloom.ids import uuid7

API = "/api/v1"
REAL = [("Application du plan", False)]
SIM = [("Redémarrage (simulé)", True)]
# Même parcours que DONE, deux fois plus lent : les demandes simulées ont un délai nettement différent.
SLOW = [(state, minutes * 2) for state, minutes in DONE]


def _failed(conn, client, title, start):
    change = client.post(f"{API}/projects/vitrine/changes", json={"title": title}).json()
    _history(conn, change["id"], start, [*DONE[:5], ("failed", 40)])
    return change["id"]


def test_taux_de_reussite_hors_simulation_et_coherent_avec_les_listes(api, conn, demo):
    alice = api("alice")
    start = datetime.now(UTC) - timedelta(hours=6)
    # Rien de réel terminé : aucun taux, plutôt qu'un 0 % ou un 100 % trompeur.
    _finished(conn, alice, "Simulée 1", SIM, start=start)
    _finished(conn, alice, "Simulée 2", SIM, start=start)
    card = alice.get(f"{API}/dashboard").json()
    assert card["totals"]["week_success_rate"] is None and card["totals"]["week_simulated"] == 2
    assert next(p for p in card["projects"] if p["slug"] == "vitrine")["week"]["success_rate"] is None

    _finished(conn, alice, "Réelle", REAL, start=start)
    _failed(conn, alice, "En échec", start)
    card = alice.get(f"{API}/dashboard").json()
    totals = card["totals"]
    # 1 réussite réelle, 2 simulées, 1 échec : 50 %, pas 75 %.
    assert (totals["week_succeeded"], totals["week_simulated"], totals["week_failed"]) == (1, 2, 1)
    assert totals["week_success_rate"] == 50 and "simulation" in totals["week_rate_note"]
    project = next(p for p in card["projects"] if p["slug"] == "vitrine")
    assert project["week"] == {"succeeded": 1, "simulated": 2, "failed": 1, "success_rate": 50}

    # Même classement que la liste des demandes (donc que la page de détail).
    listed = alice.get(f"{API}/projects/vitrine/changes").json()
    by_outcome: dict[str, int] = {}
    for c in listed:
        by_outcome[c["outcome"]] = by_outcome.get(c["outcome"], 0) + 1
    assert (by_outcome.get("real", 0), by_outcome.get("simulated", 0), by_outcome.get("failed", 0)) == (
        totals["week_succeeded"], totals["week_simulated"], totals["week_failed"])


def test_delais_par_categorie_sans_melange(api, conn, demo):
    alice = api("alice")
    start = datetime.now(UTC) - timedelta(hours=6)
    _finished(conn, alice, "Réelle", REAL, start=start)
    change = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Simulée lente"}).json()
    _history(conn, change["id"], start, SLOW)
    from test_t02_termine_simule import _job
    _job(conn, change["id"], SIM)

    lead = alice.get(f"{API}/insights/lead-times?days=30").json()
    summary = lead["summary"]
    assert (summary["count"], summary["real_count"], summary["simulated_count"], summary["total_count"]) == (
        1, 1, 1, 2)
    # Les chiffres de tête sont ceux des réussites réelles ; la simulation a les siens.
    assert summary["median"] == 35 * 60 and summary["simulated"]["median"] == 70 * 60
    assert summary["label"] == "Réussites réelles" and summary["simulated"]["label"] == "Terminées en simulation"
    assert summary["simulated"]["count"] == 1 and len(summary["simulated"]["stages"]) == 5
    assert "n'entre pas dans la médiane" in lead["simulated_note"]
    scope = lead["scopes"][0]
    assert scope["count"] == 1 and scope["simulated"]["count"] == 1

    card = alice.get(f"{API}/dashboard").json()
    assert card["lead_time"]["count"] == 1 and card["lead_time"]["simulated_count"] == 1
    assert card["lead_time"]["median_label"] == "35 min" and card["lead_time"]["simulated_median_label"] == "1 h 10"
    project = next(p for p in card["projects"] if p["slug"] == "vitrine")
    assert project["lead_time"]["count"] == 1 and project["lead_time"]["simulated_count"] == 1


def test_rapport_hebdomadaire_trois_comptes_et_rapport_ancien_relu(api, conn, demo):
    alice = api("alice")
    project = conn.execute("SELECT * FROM projects WHERE slug = 'vitrine'").fetchone()
    tz = reports.project_tz(conn, project)
    week = reports.last_complete_week(datetime.now(UTC), tz)
    since, _until = reports.bounds(week, tz)
    start = since + timedelta(days=1)
    real = _finished(conn, alice, "Réelle", REAL, start=start)
    sim = _finished(conn, alice, "Simulée", SIM, start=start)
    _failed(conn, alice, "En échec", start)

    body = reports.compose(conn, project, week)
    assert (body["changes"]["succeeded"], body["changes"]["simulated"], body["changes"]["failed"]) == (1, 1, 1)
    assert body["changes"]["success_rate"] == 50
    assert body["lead_time"]["count"] == 1 and body["lead_time"]["simulated"]["count"] == 1

    # Rapport enregistré avant la règle : deux « réussies », aucune ligne de simulation.
    old = {**body, "changes": {"created": 3, "succeeded": 2, "failed": 1, "waiting_now": 0,
                               "list": [{"change_id": sim, "ref": "CHG-0002", "title": "Simulée",
                                         "environment": None, "is_production": False, "outcome": "Réussie"}]},
           "lead_time": {"count": 2, "median_label": "35 min", "p90_label": "35 min", "bottleneck": None}}
    conn.execute(
        "INSERT INTO weekly_reports (id, project_id, week_start, timezone, body, source, generated_at) "
        "VALUES (%s, %s, %s, %s, %s, 'schedule', now())",
        (uuid7(), project["id"], week, tz.key, Jsonb(old)),
    )
    conn.commit()
    read = alice.get(f"{API}/projects/vitrine/reports/{week.isoformat()}").json()
    assert (read["changes"]["succeeded"], read["changes"]["simulated"], read["changes"]["failed"]) == (1, 1, 1)
    assert read["changes"]["success_rate"] == 50 and read["changes"]["created"] == 3
    assert read["reclassified"] is True and "relu" in read["reclassified_note"]
    outcomes = {c["change_id"]: c["outcome"] for c in read["changes"]["list"]}
    assert outcomes[sim] == "Terminée (simulé)" and outcomes[real] == "Réussie"
    assert read["lead_time"]["count"] == 1 and read["lead_time"]["simulated"]["count"] == 1
    listed = alice.get(f"{API}/projects/vitrine/reports").json()["items"][0]
    assert (listed["succeeded"], listed["simulated"], listed["failed"], listed["success_rate"]) == (1, 1, 1, 50)
    # Le rapport enregistré n'est pas réécrit : seule la lecture applique la règle.
    stored = conn.execute("SELECT body FROM weekly_reports WHERE project_id = %s", (project["id"],)).fetchone()
    assert stored["body"]["changes"]["succeeded"] == 2 and "simulated" not in stored["body"]["changes"]


def test_notifications_et_estimation_decrivent_le_resultat(api, conn, demo):
    alice = api("alice")
    real = _finished(conn, alice, "Réelle", REAL)
    sim = _finished(conn, alice, "Simulée", SIM)
    project = conn.execute("SELECT * FROM projects WHERE slug = 'vitrine'").fetchone()

    def message(change_id):
        row = conn.execute("SELECT id FROM changes WHERE id = %s", (change_id,)).fetchone()
        event = {"type": "change.state", "correlation_id": row["id"], "data": {"to": "succeeded"}}
        return send._message(conn, event, "successes", project)

    # L'abonnement couvre les deux fins et le dit ; chaque message dit laquelle.
    assert "réussies ou en simulation" in channels.CATEGORIES["successes"]
    assert message(real)["category"] == "Demandes réussies · Création" and "réussie" in message(real)["title"]
    assert message(sim)["category"] == "Demandes terminées en simulation · Création"
    assert "réussie" not in message(sim)["title"]

    # Estimation : la part simulée de l'historique est dite, jamais présentée comme des réussites réelles.
    samples = [60.0, 70.0, 80.0, 90.0, 100.0]
    assert "réellement réussies" in estimates.execution_range(samples)["note"]
    mixed = estimates.execution_range(samples, simulated=2)
    assert mixed["simulated_samples"] == 2 and "dont 2 terminée(s) en simulation" in mixed["note"]
    only = estimates.execution_range(samples, simulated=5)
    assert "toutes terminées en simulation" in only["note"] and "réussies" not in only["note"]
    assert estimates.execution_range([60.0], simulated=1)["simulated_samples"] == 1
