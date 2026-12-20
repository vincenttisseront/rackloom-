"""T02 : « Succès » = toutes les étapes réellement exécutées ; « Terminé (simulé) » = au moins une étape
simulée. Même classement sur la page de détail, les listes, la recherche, la chronologie, le tableau de bord,
les délais, le rapport hebdomadaire, les notifications, le retour arrière et la remise en conformité.

Niveau de preuve : testé localement (PostgreSQL éphémère). Livraison et pose d'accès : SIMULÉES ; les étapes
réelles des demandes de machines sont plantées (le parcours Terraform et Ansible réel est couvert par
test_lab_flow et les parcours de bout en bout).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from test_adr0022_access import DECL, _apply, _publish_access
from test_adr0022_access import _approve as _approve_access
from test_adr0022_apps import APP, _approve, _fiche, _plant_host, _publish, _release
from test_adr0023_vague5a import _history

from rackloom import outcome, reports
from rackloom.channels import send
from rackloom.ids import uuid7

API = "/api/v1"
DONE = [("validated", 5), ("planning", 5), ("plan_ready", 10), ("approved", 20), ("executing", 25),
        ("verifying", 30), ("succeeded", 35)]


def _view(client, change_id):
    r = client.get(f"{API}/changes/{change_id}")
    assert r.status_code == 200, r.text
    return r.json()


def _job(conn, change_id, steps, kind="tf_apply"):
    """Job terminé planté avec ses étapes : (nom, simulée)."""
    project_id = conn.execute("SELECT project_id FROM changes WHERE id = %s", (change_id,)).fetchone()["project_id"]
    job_id = uuid7()
    conn.execute(
        "INSERT INTO jobs (id, change_id, project_id, kind, class, state, idempotency_key, finished_at) "
        "VALUES (%s, %s, %s, %s, 'write', 'succeeded', %s, now())",
        (job_id, change_id, project_id, kind, f"t02-{job_id}"),
    )
    for seq, (name, simulated) in enumerate(steps, 1):
        conn.execute(
            "INSERT INTO job_steps (job_id, seq, name, state, simulated, finished_at) "
            "VALUES (%s, %s, %s, 'succeeded', %s, now())",
            (job_id, seq, name, simulated),
        )
    conn.commit()
    return job_id


def _finished(conn, client, title, steps, *, start=None):
    """Demande de création terminée (historique d'états planté) avec les étapes données."""
    change = client.post(f"{API}/projects/vitrine/changes", json={"title": title}).json()
    _history(conn, change["id"], start or datetime.now(UTC) - timedelta(hours=3), DONE)
    _job(conn, change["id"], steps)
    return change["id"]


def _delivered(api, conn, demo, worker):
    _plant_host(conn, demo)
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, {**APP, "secrets": []}, 0).status_code == 200
    _preview, release = _release(alice)
    _approve(api, worker, release["change_id"])
    return alice, release


def test_livraison_simulee_jamais_succes_sur_la_page_les_listes_et_la_chronologie(api, conn, demo, worker):
    alice, release = _delivered(api, conn, demo, worker)
    change_id = release["change_id"]
    view = _view(alice, change_id)
    assert view["state"] == "succeeded"
    assert (view["state_label"], view["outcome"], view["simulated"]) == ("Terminé (simulé)", "simulated", True)
    assert view["result"]["simulated"] is True
    # Étapes réelles et étapes simulées séparées ; aucune étape simulée dans la liste des étapes réelles.
    steps = view["execution_steps"]
    assert "Démarrage du conteneur (simulé)" in [s["name"] for s in steps["simulated"]]
    assert steps["simulated_note"] and all(s["job_label"] for s in steps["simulated"] + steps["real"])
    assert not set(s["name"] for s in steps["real"]) & set(s["name"] for s in steps["simulated"])
    jobs = alice.get(f"{API}/changes/{change_id}/jobs").json()
    assert any(j["simulated"] for j in jobs if j["kind"] == "app_deploy")

    # Listes (projet, accueil) : même libellé que la page.
    listed = {c["id"]: c for c in alice.get(f"{API}/projects/vitrine/changes").json()}
    assert listed[change_id]["state_label"] == "Terminé (simulé)" and listed[change_id]["simulated"] is True
    # Recherche.
    found = alice.get(f"{API}/search", params={"q": "portail"}).json()
    details = [i["detail"] for g in found["groups"] if g["key"] == "changes" for i in g["items"]]
    assert details and all("Terminé (simulé)" in d and "Succès" not in d for d in details)
    # Chronologie : l'événement écrit porte le libellé honnête.
    events = alice.get(f"{API}/changes/{change_id}/events").json()
    final = [e for e in events if e["type"] == "change.state" and e["data"]["to"] == "succeeded"]
    assert final and final[0]["data"]["label"] == "Terminé (simulé)" and final[0]["data"]["simulated"] is True


def test_pose_d_acces_simulee_jamais_succes(api, conn, demo, worker):
    _plant_host(conn, demo, template="ubuntu-web")
    alice = api("alice")
    assert _publish_access(alice, DECL, 0).status_code == 200
    assert alice.put(f"{API}/projects/vitrine/linux-access/credentials/sauvegarde",
                     json={"value": "jeton-de-test-42"}).status_code == 200
    _preview, applied = _apply(alice)
    _approve_access(api, worker, applied["change_id"])
    view = _view(alice, applied["change_id"])
    assert view["state"] == "succeeded" and view["state_label"] == "Terminé (simulé)"
    assert view["outcome"] == "simulated" and view["result"]["simulated"] is True
    assert "Groupes et comptes (simulé)" in [s["name"] for s in view["execution_steps"]["simulated"]]


def test_reel_mixte_et_historique_suivent_la_meme_regle(api, conn, demo):
    alice = api("alice")
    real = _finished(conn, alice, "Machine réelle", [("Application du plan", False), ("Vérification", False)])
    mixed = _finished(conn, alice, "Machine mixte", [("Application du plan", False),
                                                     ("Personnalisation invitée (vCenter fictif)", True)])
    # Réel : toutes les étapes exécutées réellement → « Succès ».
    v = _view(alice, real)
    assert (v["state_label"], v["outcome"], v["simulated"]) == ("Succès", "real", False)
    assert v["execution_steps"]["simulated"] == [] and v["execution_steps"]["simulated_note"] is None
    assert len(v["execution_steps"]["real"]) == 2
    # Mixte : une étape réelle, une étape simulée → le résultat final reste simulé.
    m = _view(alice, mixed)
    assert (m["state_label"], m["outcome"]) == ("Terminé (simulé)", "simulated")
    assert [s["name"] for s in m["execution_steps"]["real"]] == ["Application du plan"]
    assert [s["name"] for s in m["execution_steps"]["simulated"]] == ["Personnalisation invitée (vCenter fictif)"]
    assert outcome.simulated_ids(conn, [real, mixed]) == {conn.execute(
        "SELECT id FROM changes WHERE id = %s", (mixed,)).fetchone()["id"]}

    # Demande ancienne : son événement enregistré disait « Succès » ; il est relu avec la règle.
    conn.execute(
        "INSERT INTO events (type, source, project_id, correlation_id, severity, data, dedupe_key) "
        "SELECT 'change.state', 'system', project_id, id, 'info', "
        "'{\"from\": \"verifying\", \"to\": \"succeeded\", \"label\": \"Succès\"}'::jsonb, %s "
        "FROM changes WHERE id = %s",
        (f"t02-ancien-{mixed}", mixed),
    )
    conn.commit()
    old = [e for e in alice.get(f"{API}/changes/{mixed}/events").json() if e["type"] == "change.state"]
    assert old and old[-1]["data"]["label"] == "Terminé (simulé)" and old[-1]["data"]["simulated"] is True
    kept = [e for e in alice.get(f"{API}/changes/{real}/events").json() if e["type"] == "change.state"]
    assert all(e["data"].get("label") != "Terminé (simulé)" for e in kept)


def test_tableau_de_bord_delais_et_rapport_classent_comme_la_page(api, conn, demo):
    alice = api("alice")
    start = datetime.now(UTC) - timedelta(hours=5)
    real = _finished(conn, alice, "Réelle", [("Application du plan", False)], start=start)
    sim = _finished(conn, alice, "Simulée", [("Redémarrage (simulé)", True)], start=start)
    ko = alice.post(f"{API}/projects/vitrine/changes", json={"title": "En échec"}).json()
    _history(conn, ko["id"], start, [*DONE[:5], ("failed", 40)])

    card = alice.get(f"{API}/dashboard").json()
    project = next(p for p in card["projects"] if p["slug"] == "vitrine")
    assert project["week"] == {"succeeded": 1, "simulated": 1, "failed": 1, "success_rate": 50}
    assert (card["totals"]["week_succeeded"], card["totals"]["week_simulated"], card["totals"]["week_failed"]) == (
        1, 1, 1)
    days = card["activity"]
    assert (sum(d["succeeded"] for d in days), sum(d["simulated"] for d in days), sum(d["failed"] for d in days)) == (
        1, 1, 1)

    lead = alice.get(f"{API}/insights/lead-times?days=30").json()
    assert (lead["summary"]["total_count"], lead["summary"]["real_count"], lead["summary"]["simulated_count"]) == (
        2, 1, 1)
    assert "terminée(s) en simulation" in lead["simulated_note"]
    flags = {i["change_id"]: (i["simulated"], i["outcome_label"]) for i in lead["slowest"]}
    assert flags[sim] == (True, "Terminé (simulé)") and flags[real] == (False, "Aboutie")

    project_row = conn.execute("SELECT * FROM projects WHERE slug = 'vitrine'").fetchone()
    tz = reports.project_tz(conn, project_row)
    local = datetime.now(UTC).astimezone(tz).date()
    body = reports.compose(conn, project_row, local - timedelta(days=local.weekday()), until=datetime.now(UTC))
    assert (body["changes"]["succeeded"], body["changes"]["simulated"], body["changes"]["failed"]) == (1, 1, 1)
    outcomes = {c["change_id"]: (c["outcome"], c["simulated"]) for c in body["changes"]["list"]}
    assert outcomes[sim] == ("Terminée (simulé)", True) and outcomes[real] == ("Réussie", False)
    assert outcomes[ko["id"]] == ("Échec", False)
    assert any("terminée(s) en simulation" in h for h in body["highlights"])


def test_notification_ne_dit_pas_reussie_pour_une_demande_simulee(api, conn, demo):
    alice = api("alice")
    real = _finished(conn, alice, "Réelle", [("Application du plan", False)])
    sim = _finished(conn, alice, "Simulée", [("Redémarrage (simulé)", True)])
    project = conn.execute("SELECT * FROM projects WHERE slug = 'vitrine'").fetchone()

    def message(change_id, data):
        row = conn.execute("SELECT id FROM changes WHERE id = %s", (change_id,)).fetchone()
        event = {"type": "change.state", "correlation_id": row["id"], "data": data}
        return send._message(conn, event, "successes", project)

    # Événement ancien (sans marque) comme événement récent : relu avec la même règle.
    for data in ({"to": "succeeded", "label": "Succès"}, {"to": "succeeded", "simulated": True}):
        msg = message(sim, data)
        assert "terminée en simulation" in msg["title"] and "réussie" not in msg["title"]
        assert msg["category"] == "Demandes terminées en simulation · Création"
    ok = message(real, {"to": "succeeded", "label": "Succès"})
    assert "réussie" in ok["title"] and ok["category"] == "Demandes réussies · Création"


def test_retour_arriere_et_remise_en_conformite_disent_un_point_de_depart_simule(api, conn, demo, worker):
    alice, release = _delivered(api, conn, demo, worker)
    assert _publish(alice, {**APP, "secrets": [], "size": "medium"}, 1, reason="Plus de mémoire").status_code == 200
    _preview, release2 = _release(alice)
    _approve(api, worker, release2["change_id"])

    rollback = alice.get(f"{API}/projects/vitrine/rollback").json()
    item = next(i for i in rollback["items"] if i["kind"] == "app")
    assert item["eligible"] and item["current_simulated"] is True and item["target_simulated"] is True
    assert item["simulated_note"].startswith("Point de départ simulé")
    preview = alice.post(f"{API}/projects/vitrine/rollback/preview", json={"item": item["id"]}).json()
    assert preview["simulated_note"] == item["simulated_note"]

    fleet = alice.get(f"{API}/projects/vitrine/fleet").json()
    app = fleet["apps"][0]
    assert app["starting_point"]["simulated"] is True and "Point de départ simulé" in app["starting_point"]["note"]
    # L'hôte planté n'a aucune étape simulée : son point de départ n'est pas dit simulé.
    host = fleet["infra"][0]["starting_point"] if fleet["infra"] else fleet["servers"][0]["starting_point"]
    assert host is None or host["simulated"] is False
