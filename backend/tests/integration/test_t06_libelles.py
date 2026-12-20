"""T06 : la nature d'une demande et les libellés fonctionnels arrivent du serveur sur la page, les listes,
la boîte « À traiter », la recherche, les notifications, les étapes d'exécution et les causes de blocage.

Niveau de preuve : testé localement (PostgreSQL éphémère) ; jobs et événements plantés.
"""

from __future__ import annotations

import re

from test_t02_termine_simule import _finished, _job

from rackloom.channels import send
from rackloom.ids import uuid7

API = "/api/v1"
CODE = re.compile(r"^[a-z0-9]+([_.][a-z0-9]+)+$")


def test_nature_en_clair_dans_les_listes_la_boite_et_la_recherche(api, conn, demo):
    alice = api("alice")
    created = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Portail de test"}).json()
    # La page et les listes reçoivent le libellé de la nature (les huit libellés : test unitaire).
    listed = {c["id"]: c for c in alice.get(f"{API}/projects/vitrine/changes").json()}
    assert listed[created["id"]]["kind_label"] == "Création"
    assert alice.get(f"{API}/changes/{created['id']}").json()["kind_label"] == "Création"

    box = alice.get(f"{API}/inbox").json()
    items = [i for i in box["mine"] + box["waiting"] if i["change_id"] == created["id"]]
    assert items and items[0]["kind_label"] == "Création"
    found = alice.get(f"{API}/search", params={"q": "Portail de test"}).json()
    details = [i["detail"] for g in found["groups"] if g["key"] == "changes" for i in g["items"]]
    assert details and details[0].startswith("Création · ")


def test_jobs_blocages_et_chronologie_sans_code(api, conn, demo):
    alice = api("alice")
    change_id = _finished(conn, alice, "Livrée", [("Démarrage du conteneur (simulé)", True)])
    project_id = conn.execute("SELECT project_id FROM changes WHERE id = %s", (change_id,)).fetchone()["project_id"]
    # Job de livraison (absent de l'ancienne table de l'écran) et job d'une nature inconnue.
    _job(conn, change_id, [("Rendu", False)], kind="app_deploy")
    blocked = uuid7()
    conn.execute(
        "INSERT INTO jobs (id, change_id, project_id, kind, class, state, idempotency_key, blocked_reason, "
        "finished_at) VALUES (%s, %s, %s, 'tf_apply', 'write', 'blocked', %s, 'self_approval', now())",
        (blocked, change_id, project_id, f"t06-{blocked}"),
    )
    other = uuid7()
    conn.execute(
        "INSERT INTO jobs (id, change_id, project_id, kind, class, state, idempotency_key, blocked_reason, "
        "finished_at) VALUES (%s, %s, %s, 'tf_apply', 'write', 'blocked', %s, 'code_jamais_vu', now())",
        (other, change_id, project_id, f"t06-{other}"),
    )
    conn.execute(
        "INSERT INTO job_steps (job_id, seq, name, state, summary, finished_at) VALUES "
        "(%s, 1, 'Admission', 'failed', '{\"reason\": \"plan modifié depuis l''approbation\"}'::jsonb, now())",
        (other,),
    )
    for etype in ("app.release_created", "type.jamais_vu"):
        conn.execute(
            "INSERT INTO events (type, source, project_id, correlation_id, severity, data, dedupe_key) "
            "VALUES (%s, 'system', %s, %s, 'info', '{}'::jsonb, %s)",
            (etype, project_id, change_id, f"t06-{etype}-{change_id}"),
        )
    conn.execute(
        "INSERT INTO events (type, source, project_id, correlation_id, severity, data, dedupe_key) "
        "VALUES ('job.failed', 'job', %s, %s, 'error', '{\"kind\": \"app_deploy\"}'::jsonb, %s)",
        (project_id, change_id, f"t06-job-{change_id}"),
    )
    conn.commit()

    jobs = {j["id"]: j for j in alice.get(f"{API}/changes/{change_id}/jobs").json()}
    for j in jobs.values():
        assert j["kind_label"] and not CODE.match(j["kind_label"]) and j["state_label"]
    delivery = next(j for j in jobs.values() if j["kind"] == "app_deploy")
    assert delivery["kind_label"].startswith("Livraison d'application")
    assert jobs[str(blocked)]["state_label"] == "Bloqué"
    assert jobs[str(blocked)]["blocked_reason_label"] == "L'approbateur doit être distinct de l'auteur de la demande"
    # Code sans libellé : le message de la règle qui a refusé, lisible, plutôt que le code.
    assert jobs[str(other)]["blocked_reason_label"] == "Plan modifié depuis l'approbation"

    events = alice.get(f"{API}/changes/{change_id}/events").json()
    labels = {e["type"]: e for e in events}
    assert labels["app.release_created"]["label"] == "Livraison d'application préparée"
    assert labels["type.jamais_vu"]["label"] == "Événement enregistré"
    assert labels["job.failed"]["job_label"].startswith("Livraison d'application")
    assert all(not CODE.match(e["label"]) for e in events)
    steps = alice.get(f"{API}/changes/{change_id}").json()["execution_steps"]
    assert all(not CODE.match(s["job_label"]) for s in steps["real"] + steps["simulated"])


def test_notification_dit_la_nature(api, conn, demo):
    alice = api("alice")
    change_id = _finished(conn, alice, "Réelle", [("Application du plan", False)])
    project = conn.execute("SELECT * FROM projects WHERE slug = 'vitrine'").fetchone()
    row = conn.execute("SELECT id FROM changes WHERE id = %s", (change_id,)).fetchone()
    for to, cat, expected in (("succeeded", "successes", "Demandes réussies · Création"),
                              ("failed", "failures", "Échecs et résultats incertains · Création")):
        event = {"type": "change.state", "correlation_id": row["id"], "data": {"to": to}}
        msg = send._message(conn, event, cat, project)
        assert msg["category"] == expected
