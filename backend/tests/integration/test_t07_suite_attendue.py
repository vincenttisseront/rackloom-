"""T07 : chaque demande dit où elle en est, qui doit agir et quelle est l'action suivante.

La ligne est calculée à partir des états et des actions déjà calculés par le serveur ; elle n'ouvre aucune
action. « Plan prêt » se lit « En attente d'approbation » ; « Approuvée » précise ce qui est attendu (gel,
heure demandée, fenêtre, file) ; un blocage affiche sa cause lisible.

Niveau de preuve : testé localement (PostgreSQL éphémère) ; livraison d'application SIMULÉE, calendrier et
états bloqués plantés.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from test_adr0022_apps import APP, _fiche, _plant_host, _publish, _release
from test_adr0023_vague5a import _history

from rackloom.ids import uuid7

API = "/api/v1"


def _line(client, change_id):
    r = client.get(f"{API}/changes/{change_id}")
    assert r.status_code == 200, r.text
    return r.json()


def _to_approval(api, conn, demo):
    _plant_host(conn, demo)
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, {**APP, "secrets": []}, 0).status_code == 200
    _preview, release = _release(alice)
    change_id = release["change_id"]
    change = alice.get(f"{API}/changes/{change_id}").json()
    sub = alice.post(f"{API}/changes/{change_id}/submit", json={"revision_no": change["revision"]["revision_no"]})
    assert sub.status_code == 200, sub.text
    return alice, change_id


def test_brouillon_puis_en_attente_d_approbation(api, conn, demo, worker_env):
    alice = api("alice")
    draft = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Site vitrine"}).json()
    line = _line(alice, draft["id"])["status_line"]
    assert line["where"] == "Brouillon, pas encore soumise" and line["cause"] is None
    assert line["who"] == "Un opérateur du projet" and line["you"] is True
    assert line["next_action"] in ("submit", "edit") and line["next"]

    alice, change_id = _to_approval(api, conn, demo)
    view = _line(alice, change_id)
    # « Plan prêt » devient « En attente d'approbation », sur la page comme dans les listes.
    assert view["state"] == "plan_ready" and view["state_label"] == "En attente d'approbation"
    listed = {c["id"]: c for c in alice.get(f"{API}/projects/vitrine/changes").json()}
    assert listed[change_id]["state_label"] == "En attente d'approbation"
    line = view["status_line"]
    assert line["where"] == "En attente d'approbation"
    assert line["who"] == "Un approbateur du projet" and line["who_names"]
    assert line["next_action"] == "approve" and "approuver ou le refuser" in line["next"]
    # La demandeuse n'est pas celle qui doit agir ; l'approbateur, si.
    assert line["you"] is False
    assert _line(api("bruno"), change_id)["status_line"]["you"] is True
    # La ligne décrit, elle n'ouvre rien : les actions restent celles calculées par le serveur.
    assert "approve" not in {a["action"] for a in view["allowed_actions"]}
    # Un changement d'état enregistré avant ce libellé se relit avec le libellé en vigueur.
    conn.execute("UPDATE events SET data = jsonb_set(data, '{label}', '\"Plan prêt\"') "
                 "WHERE correlation_id = %s AND type = 'change.state' AND data->>'to' = 'plan_ready'", (change_id,))
    conn.commit()
    states = [e["data"] for e in alice.get(f"{API}/changes/{change_id}/events").json() if e["type"] == "change.state"]
    assert [d["label"] for d in states if d["to"] == "plan_ready"] == ["En attente d'approbation"]


def test_approuvee_distingue_gel_heure_demandee_fenetre_et_file(api, conn, demo, worker_env):
    alice, change_id = _to_approval(api, conn, demo)
    plan = _line(alice, change_id)["plan"]
    d = api("bruno").post(f"{API}/changes/{change_id}/approvals",
                          json={"decision": "approved", "plan_id": plan["id"], "bundle_digest": plan["bundle_digest"]})
    assert d.status_code == 200, d.text

    def state():
        view = _line(alice, change_id)
        assert view["state"] == "approved"
        listed = {c["id"]: c for c in alice.get(f"{API}/projects/vitrine/changes").json()}
        assert listed[change_id]["state_label"] == view["state_label"] == view["status_line"]["where"]
        return view["status_line"]

    # File d'exécution : le job attend simplement un worker.
    line = state()
    assert line["where"] == "Approuvée, en file d'exécution" and line["wait"]["code"] == "queue"
    assert "automatique" in line["who"] and line["next"].startswith("Aucune action")

    # Fenêtre : le job est retenu jusqu'à l'ouverture suivante.
    later = datetime.now(UTC) + timedelta(hours=6)
    conn.execute("UPDATE jobs SET run_after = %s WHERE change_id = %s AND state = 'queued'", (later, change_id))
    conn.commit()
    line = state()
    assert line["where"] == "Approuvée, attend la prochaine fenêtre" and line["wait"]["code"] == "window"
    assert "ouverture suivante" in line["detail"] and line["wait"]["until"]

    # Heure demandée : la même attente, mais voulue par le demandeur.
    row = conn.execute("SELECT project_id, created_by FROM changes WHERE id = %s", (change_id,)).fetchone()
    conn.execute(
        "INSERT INTO change_schedules (id, change_id, project_id, not_before, reason, set_by) "
        "VALUES (%s, %s, %s, %s, 'Après la fermeture', %s)",
        (uuid7(), change_id, row["project_id"], later, row["created_by"]),
    )
    conn.commit()
    line = state()
    assert line["where"] == "Approuvée, attend l'heure demandée" and line["wait"]["code"] == "requested_time"
    assert "heure demandée" in line["detail"]

    # Gel d'urgence : prioritaire, avec la personne qui peut le lever.
    env = conn.execute("SELECT environment_id FROM changes WHERE id = %s", (change_id,)).fetchone()
    conn.execute(
        "INSERT INTO environment_freezes (id, environment_id, project_id, reason, frozen_by) "
        "VALUES (%s, %s, %s, 'Incident en cours', %s)",
        (uuid7(), env["environment_id"], row["project_id"], row["created_by"]),
    )
    conn.commit()
    line = state()
    assert line["where"] == "Approuvée, attend la levée du gel" and line["wait"]["code"] == "freeze"
    assert "approbateur" in line["who"] and "Lever le gel" in line["next"]


def test_blocage_et_refus_affichent_leur_cause(api, conn, demo):
    alice = api("alice")
    start = datetime.now(UTC) - timedelta(hours=2)
    blocked = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Bloquée"}).json()
    _history(conn, blocked["id"], start, [("validated", 5), ("planning", 6), ("plan_ready", 10), ("approved", 20),
                                           ("blocked", 25)])
    project_id = conn.execute("SELECT project_id FROM changes WHERE id = %s", (blocked["id"],)).fetchone()["project_id"]
    job = uuid7()
    conn.execute(
        "INSERT INTO jobs (id, change_id, project_id, kind, class, state, idempotency_key, blocked_reason, "
        "finished_at) VALUES (%s, %s, %s, 'tf_apply', 'write', 'blocked', %s, 'bundle_mismatch', now())",
        (job, blocked["id"], project_id, f"t07-{job}"),
    )
    conn.commit()
    view = _line(alice, blocked["id"])
    line = view["status_line"]
    assert line["where"] == "Bloquée au démarrage" and line["tone"] == "bad"
    # La cause est lisible : jamais le code du blocage.
    assert line["cause"] == "Dossier d'exécution modifié depuis l'approbation"
    assert line["who"] and line["next"]

    done = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Terminée"}).json()
    _history(conn, done["id"], start, [("validated", 5), ("planning", 6), ("plan_ready", 10), ("approved", 20),
                                       ("executing", 25), ("verifying", 30), ("succeeded", 35)])
    line = _line(alice, done["id"])["status_line"]
    assert line["where"] == "Succès" and line["who"] == "Personne" and line["next"].startswith("Aucune action")

    running = alice.post(f"{API}/projects/vitrine/changes", json={"title": "En cours"}).json()
    _history(conn, running["id"], start, [("validated", 5), ("planning", 6), ("plan_ready", 10), ("approved", 20),
                                          ("executing", 25)])
    line = _line(alice, running["id"])["status_line"]
    assert line["where"] == "Exécution en cours" and "automatique" in line["who"]
