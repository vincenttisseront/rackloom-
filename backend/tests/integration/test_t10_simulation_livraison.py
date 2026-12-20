"""T10 : « Simuler à blanc » sur une livraison simule la livraison, jamais une création de machines.

La simulation vérifie le rendu attendu, les fichiers concernés, les contrôles applicables, la fenêtre et le
gel, les personnes pouvant approuver et ce qui sera revérifié au démarrage. Rien n'est créé.

Niveau de preuve : testé localement (PostgreSQL éphémère) ; livraison d'application SIMULÉE, gel planté.
"""

from __future__ import annotations

from test_t07_suite_attendue import API, _line, _to_approval
from test_t08_decision_visible import _decide

from rackloom.ids import uuid7

MACHINES = ("Terraform", "Ansible", "Préflight", "machine", "VM")


def _counts(conn, change_id):
    return {t: conn.execute(f"SELECT count(*) AS n FROM {t} WHERE change_id = %s", (change_id,)).fetchone()["n"]
            for t in ("jobs", "plans", "request_versions", "request_revisions", "approvals")}


def _texts(report):
    out = [report["label"], report["note"], report["title"]]
    for s in report["steps"]:
        out += [s["label"], s["summary"], *s["details"]]
        out += [c["label"] for c in s.get("checks") or []] + [x["label"] for x in s.get("later") or []]
    return " ".join(str(x) for x in out)


def test_la_simulation_porte_sur_la_livraison_et_ne_cree_rien(api, conn, demo, worker_env):
    alice, change_id = _to_approval(api, conn, demo)
    view = _line(alice, change_id)
    assert view["simulation"] == {"subject": "delivery", "available": True,
                                  "label": "Simuler la livraison à blanc", "reason": None}
    # L'approbateur n'est pas opérateur : la simulation ne lui est pas offerte, et la raison est dite.
    other = _line(api("bruno"), change_id)["simulation"]
    assert other["available"] is False and "opérateurs" in other["reason"]

    before = _counts(conn, change_id)
    r = alice.post(f"{API}/changes/{change_id}/dry-run", json={})
    assert r.status_code == 200, r.text
    report = r.json()
    assert report["subject"] == "delivery" and report["outcome"] == "pass"
    steps = {s["id"]: s for s in report["steps"]}
    assert list(steps) == ["rendering", "files", "controls", "approval", "execution", "health"]
    # Jamais un parcours de création de machines.
    assert not any(word in _texts(report) for word in MACHINES), _texts(report)

    # Rendu attendu : recalculé et comparé au rendu figé.
    assert steps["rendering"]["rendering_current"] is True
    assert any("portail version" in d for d in steps["rendering"]["details"])
    # Fichiers concernés.
    assert steps["files"]["details"] and all(" : " in d for d in steps["files"]["details"])
    # Contrôles applicables.
    assert steps["controls"]["status"] == "ok"
    # Personnes pouvant approuver : nommées, jamais l'auteur de la demande.
    bruno = conn.execute("SELECT display_name FROM users WHERE email = 'bruno@demo.invalid'").fetchone()
    alice_name = conn.execute("SELECT display_name FROM users WHERE email = 'alice@demo.invalid'").fetchone()
    assert bruno["display_name"] in steps["approval"]["approvers"]
    assert alice_name["display_name"] not in steps["approval"]["approvers"]
    # Fenêtre, gel et démarrage : contrôles d'aujourd'hui et vérifications annoncées pour le démarrage.
    assert {c["id"] for c in steps["execution"]["checks"]} >= {"R080", "R090"}
    assert any("Empreinte du rendu" in x["label"] for x in steps["execution"]["later"])
    # Après le démarrage : l'exécution simulée est dite, pas maquillée.
    assert steps["health"]["simulated"] is True and "Terminé (simulé)" in steps["health"]["summary"]

    # Rien n'a été créé : ni job, ni plan, ni version, ni approbation ; la demande n'a pas bougé.
    assert _counts(conn, change_id) == before
    assert _line(alice, change_id)["state"] == "plan_ready"
    # La simulation est consignée et auditée.
    assert conn.execute("SELECT count(*) AS n FROM dry_runs WHERE change_id = %s", (change_id,)).fetchone()["n"] == 1
    audit = conn.execute("SELECT targets FROM audit_log WHERE action = 'dryrun.run' AND correlation_id = %s",
                         (change_id,)).fetchone()
    assert audit["targets"]["nature"] == "app_deploy"


def test_gel_bloque_la_simulation_puis_plus_rien_a_simuler(api, conn, demo, worker_env):
    alice, change_id = _to_approval(api, conn, demo)
    row = conn.execute("SELECT project_id, environment_id, created_by FROM changes WHERE id = %s",
                       (change_id,)).fetchone()
    conn.execute(
        "INSERT INTO environment_freezes (id, environment_id, project_id, reason, frozen_by) "
        "VALUES (%s, %s, %s, 'Incident en cours', %s)",
        (uuid7(), row["environment_id"], row["project_id"], row["created_by"]),
    )
    conn.commit()
    report = alice.post(f"{API}/changes/{change_id}/dry-run", json={}).json()
    assert report["outcome"] == "blocked" and report["blocked_at"] == "execution"
    assert "Fenêtre, gel et démarrage" in report["label"] and "env_frozen" in report["codes"]
    conn.execute("UPDATE environment_freezes SET lifted_by = %s, lifted_at = now(), lift_reason = 'Incident clos' "
                 "WHERE environment_id = %s AND lifted_at IS NULL", (row["created_by"], row["environment_id"]))
    conn.commit()
    assert alice.post(f"{API}/changes/{change_id}/dry-run", json={}).json()["outcome"] == "pass"

    # Livraison refusée : plus rien à simuler ; le bouton n'est plus offert et la route refuse.
    _decide(api("bruno"), change_id, _line(alice, change_id)["plan"], "rejected", "Mauvaise fenêtre")
    assert _line(alice, change_id)["simulation"]["available"] is False
    late = alice.post(f"{API}/changes/{change_id}/dry-run", json={})
    assert late.status_code == 409 and late.json()["code"] == "nothing_to_simulate"


def test_une_demande_de_machines_garde_sa_simulation(api, conn, demo):
    alice = api("alice")
    draft = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Site vitrine"}).json()
    assert _line(alice, draft["id"])["simulation"] is None
