"""T09 : une livraison d'application n'est plus présentée comme un besoin saisi.

La page range chaque information sous son origine réelle (saisie par une personne, observée, proposée par
l'assistant, calculée par Rackloom) ; les valeurs de portage du circuit d'approbation ne sont jamais dites
« saisies par l'humain » ; « Modifier le besoin » n'est offert, et accepté, que s'il existe un besoin humain.

Niveau de preuve : testé localement (PostgreSQL éphémère) ; livraison d'application SIMULÉE.
"""

from __future__ import annotations

from test_t07_suite_attendue import API, _line, _to_approval
from test_t08_decision_visible import _decide

CARRIER = {"Libellé d'usage", "Échéance technique du dossier", "Taille de l'hôte"}


def _actions(view):
    return {a["action"] for a in view["allowed_actions"]}


def test_la_livraison_distingue_saisi_observe_propose_et_calcule(api, conn, demo, worker_env):
    alice, change_id = _to_approval(api, conn, demo)
    view = _line(alice, change_id)
    assert view["kind"] == "app_deploy"
    # Les valeurs de portage ne sont plus servies comme « le besoin ».
    assert view["need"] is None and view["need_provenance"] is None
    sections = view["delivery_request"]
    assert set(sections) == {"human", "observed", "assistant", "required", "editable", "editable_note"}

    human = {i["label"]: i for i in sections["human"]["items"]}
    assert set(human) == {"Application", "Version à livrer", "Environnement", "Hôte d'applications", "Motif"}
    assert human["Application"]["value"] == "portail" and human["Motif"]["value"] == "Mise en service"
    assert all(i["origin"] == "Saisi par une personne" for i in human.values())
    assert sections["human"]["by"] and sections["human"]["at"]
    # Rien de ce que Rackloom a produit ne figure parmi les valeurs saisies.
    assert not CARRIER & set(human)

    observed = sections["observed"]["items"]
    assert observed[0]["label"] == "En service avant cette livraison" and "première livraison" in observed[0]["value"]
    assert all(i["origin"] == "Observé" for i in observed)

    assert sections["assistant"]["items"] == [] and "Aucune proposition" in sections["assistant"]["empty"]

    required = sections["required"]
    assert required["items"] and all(i["origin"] == "Calculé par Rackloom" for i in required["items"])
    assert {i["label"] for i in required["carrier"]} <= CARRIER and required["carrier"]
    assert "Personne ne les a saisies" in required["carrier_note"]
    # Aucun secret : seulement leur nombre.
    secrets = next(i for i in required["items"] if i["label"] == "Secrets référencés")
    assert "jamais affichées" in secrets["value"]

    # La traçabilité ne dit jamais « saisi par l'humain » pour une valeur produite automatiquement.
    trace = alice.get(f"{API}/changes/{change_id}/intake-trace").json()
    assert trace["decisions"]
    assert all("Calculé par Rackloom" in d["origin"] and "saisi par l'humain" not in d["origin"].lower()
               for d in trace["decisions"])


def test_modifier_le_besoin_n_existe_pas_pour_une_livraison(api, conn, demo, worker_env):
    alice, change_id = _to_approval(api, conn, demo)
    view = _line(alice, change_id)
    assert view["delivery_request"]["editable"] is False
    assert "nouvelle livraison" in view["delivery_request"]["editable_note"]
    _decide(api("bruno"), change_id, view["plan"], "rejected", "Mauvaise fenêtre")
    view = _line(alice, change_id)
    # Refusée : une demande de machines offrirait « Modifier le besoin » ; une livraison, non.
    assert view["state"] == "rejected" and "edit" not in _actions(view)
    assert "nouvelle livraison" in view["status_line"]["next"]
    # Masquer le bouton n'est pas un contrôle : la route refuse aussi.
    need = {"schema": "rackloom.need/v1", "service": {"template": "ubuntu-web"}, "environment": "dev",
            "inputs": {"usage": "Autre chose"}, "confirm_production": False}
    r = alice.post(f"{API}/changes/{change_id}/versions",
                   json={"need": need, "base_version_no": view["current_version_no"], "source": "webui"})
    assert r.status_code == 409 and r.json()["code"] in ("action_unavailable", "not_editable")
    assert "livraison" in r.json()["message"]


def test_une_demande_de_machines_garde_son_besoin_modifiable(api, conn, demo):
    alice = api("alice")
    draft = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Site vitrine"}).json()
    view = _line(alice, draft["id"])
    assert view["delivery_request"] is None and "edit" in _actions(view)
