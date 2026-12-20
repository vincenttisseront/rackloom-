"""T01 : la page d'une demande ne présente la fiche d'un service comme résultat que si ce service
est l'objet de la demande et que l'exécution est terminée.

Niveau de preuve : testé localement (PostgreSQL éphémère). Livraison et pose d'accès : SIMULÉES.
"""

from __future__ import annotations

from test_adr0022_access import DECL, _apply, _publish_access
from test_adr0022_access import _approve as _approve_access
from test_adr0022_apps import APP, _approve, _fiche, _plant_host, _publish, _release

API = "/api/v1"


def _view(client, change_id):
    r = client.get(f"{API}/changes/{change_id}")
    assert r.status_code == 200, r.text
    return r.json()


def test_livraison_en_brouillon_l_hote_n_est_qu_un_contexte(api, conn, demo, worker):
    host = _plant_host(conn, demo)  # hôte « prêt » : sa fiche ne doit pas passer pour le résultat
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, {**APP, "secrets": []}, 0).status_code == 200
    _preview, release = _release(alice)

    draft = _view(alice, release["change_id"])
    assert draft["state"] == "draft" and draft["kind_label"] == "Livraison d'application"
    assert draft["result"] is None
    assert draft["deployment"]["id"] == str(host) and draft["deployment"]["role"] == "host"
    assert draft["subject"]["type"] == "application" and draft["subject"]["label"] == "portail version 1"
    assert draft["subject"]["host_label"]
    assert (draft["stage"]["step"], draft["stage"]["phase"]) == (2, "submit")

    _approve(api, worker, release["change_id"])
    done = _view(alice, release["change_id"])
    assert done["state"] == "succeeded" and done["stage"]["phase"] == "result"
    # Le résultat est la livraison, jamais le service hôte ; la simulation reste dite.
    assert done["result"]["object"] == "app_deploy" and done["result"]["simulated"] is True
    assert "simul" in done["result"]["label"] and done["result"]["tone"] == "neutral"
    assert done["deployment"]["role"] == "host"


def test_livraison_refusee_motif_visible_et_aucun_resultat(api, conn, demo, worker_env):
    _plant_host(conn, demo)
    alice, bruno = api("alice"), api("bruno")
    _fiche(alice)
    assert _publish(alice, {**APP, "secrets": []}, 0).status_code == 200
    _preview, release = _release(alice)
    change = _view(alice, release["change_id"])
    sub = alice.post(
        f"{API}/changes/{release['change_id']}/submit", json={"revision_no": change["revision"]["revision_no"]}
    )
    assert sub.status_code == 200, sub.text
    waiting = _view(alice, release["change_id"])
    assert waiting["state"] == "plan_ready" and waiting["result"] is None
    assert (waiting["stage"]["step"], waiting["stage"]["phase"]) == (3, "plan")
    plan = waiting["plan"]
    d = bruno.post(
        f"{API}/changes/{release['change_id']}/approvals",
        json={
            "decision": "rejected",
            "plan_id": plan["id"],
            "bundle_digest": plan["bundle_digest"],
            "comment": "Fenêtre inadaptée",
        },
    )
    assert d.status_code == 200, d.text
    refused = _view(alice, release["change_id"])
    assert refused["state"] == "rejected" and refused["result"] is None
    assert refused["reason"] == "Demande refusée : Fenêtre inadaptée" and refused["reason_tone"] == "bad"
    assert refused["deployment"]["role"] == "host"


def test_pose_d_acces_le_resultat_est_la_pose_pas_le_service(api, conn, demo, worker):
    _plant_host(conn, demo, template="ubuntu-web")
    alice = api("alice")
    assert _publish_access(alice, DECL, 0).status_code == 200
    s = alice.put(f"{API}/projects/vitrine/linux-access/credentials/sauvegarde", json={"value": "jeton-de-test-42"})
    assert s.status_code == 200, s.text
    _preview, applied = _apply(alice)

    draft = _view(alice, applied["change_id"])
    assert draft["kind_label"] == "Accès Linux" and draft["result"] is None
    assert draft["subject"]["type"] == "access" and draft["deployment"]["role"] == "host"

    _approve_access(api, worker, applied["change_id"])
    done = _view(alice, applied["change_id"])
    assert done["state"] == "succeeded"
    assert done["result"]["object"] == "access_apply" and done["result"]["simulated"] is True
    assert "simul" in done["result"]["label"]


def test_demande_sans_service_rattache(api, demo):
    alice = api("alice")
    change = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Sans service"}).json()
    view = _view(alice, change["id"])
    assert view["deployment"] is None and view["result"] is None
    assert view["kind_label"] == "Création"
    assert (view["stage"]["step"], view["stage"]["label"]) == (1, "Décrire le besoin")

    cancelled = alice.post(f"{API}/changes/{change['id']}/cancel", json={})
    assert cancelled.status_code == 200, cancelled.text
    stopped = _view(alice, change["id"])
    assert stopped["state"] == "cancelled" and stopped["result"] is None
    assert stopped["stage"]["stopped"] is True and stopped["stage"]["step"] == 1


def test_creation_terminee_le_service_reste_le_resultat(api, conn, demo):
    deployment_id = _plant_host(conn, demo, template="ubuntu-web")
    change_id = conn.execute(
        "SELECT created_by_change_id FROM deployments WHERE id = %s", (deployment_id,)
    ).fetchone()["created_by_change_id"]
    view = _view(api("alice"), change_id)
    assert view["state"] == "succeeded" and view["kind"] == "create"
    assert view["result"] == {"object": "service", "deployment_id": str(deployment_id), "simulated": False}
    assert view["deployment"]["role"] == "subject" and view["deployment"]["service_card"]
    assert view["subject"]["type"] == "service"
