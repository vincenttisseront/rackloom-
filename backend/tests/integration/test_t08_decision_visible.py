"""T08 : la décision d'approbation est visible en permanence sur la page d'une demande.

Sans ouvrir la chronologie : qui a approuvé ou refusé, la date et l'heure, le commentaire, le contenu et
l'empreinte concernés, et si la décision vaut encore. Une seule décision humaine par plan : aucun second
approbateur, aucun relecteur.

Niveau de preuve : testé localement (PostgreSQL éphémère) ; livraison d'application SIMULÉE, révocation,
démarrage d'exécution et perte de rôle plantés.
"""

from __future__ import annotations

from datetime import datetime

from test_t07_suite_attendue import API, _line, _to_approval

FIELDS = {"id", "subject", "subject_label", "decision", "decision_label", "by", "at", "comment", "about",
          "digest", "validity"}


def _decide(client, change_id, plan, decision, comment=None):
    body = {"decision": decision, "plan_id": plan["id"], "bundle_digest": plan["bundle_digest"]}
    if comment:
        body["comment"] = comment
    r = client.post(f"{API}/changes/{change_id}/approvals", json=body)
    assert r.status_code == 200, r.text


def test_approbation_visible_avec_son_auteur_sa_date_son_contenu_et_sa_validite(api, conn, demo, worker_env):
    alice = api("alice")
    draft = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Site vitrine"}).json()
    empty = _line(alice, draft["id"])["decisions"]
    assert empty["items"] == [] and "Aucune décision" in empty["empty"]

    alice, change_id = _to_approval(api, conn, demo)
    view = _line(alice, change_id)
    assert view["decisions"]["items"] == [] and "attend la décision d'un approbateur" in view["decisions"]["empty"]
    plan = view["plan"]

    _decide(api("bruno"), change_id, plan, "approved", "Conforme à la fenêtre de jeudi")
    bruno_name = conn.execute("SELECT display_name FROM users WHERE email = 'bruno@demo.invalid'").fetchone()
    # La demandeuse la voit sans rien ouvrir ; l'approbateur voit la même chose.
    for who in ("alice", "bruno"):
        decisions = _line(api(who), change_id)["decisions"]
        assert decisions["empty"] is None and len(decisions["items"]) == 1
        d = decisions["items"][0]
        # Ni session ni contexte d'authentification : seulement ce qui décrit la décision.
        assert set(d) == FIELDS
        assert d["decision"] == "approved" and d["decision_label"] == "Approuvé" and d["subject_label"] == "Plan"
        assert d["by"] == bruno_name["display_name"]
        assert datetime.fromisoformat(d["at"]).tzinfo is not None
        assert d["comment"] == "Conforme à la fenêtre de jeudi"
        assert d["digest"] == plan["bundle_digest"] and "plan courant" in d["about"]
        assert d["validity"]["code"] == "valid" and d["validity"]["label"] == "Valide"
        assert "ne sert qu'une fois" in d["validity"]["detail"]

    def validity():
        return _line(alice, change_id)["decisions"]["items"][0]["validity"]

    # L'approbateur perd son rôle : la décision le dit avant que l'exécution ne soit refusée.
    bruno_id = conn.execute("SELECT id FROM users WHERE email = 'bruno@demo.invalid'").fetchone()["id"]
    conn.execute("UPDATE role_bindings SET revoked_at = now() WHERE user_id = %s AND role = 'approver'", (bruno_id,))
    conn.commit()
    v = validity()
    assert v["code"] == "at_risk" and "n'a plus le rôle d'approbateur" in v["detail"]
    conn.execute("UPDATE role_bindings SET revoked_at = NULL WHERE user_id = %s AND role = 'approver'", (bruno_id,))
    conn.commit()
    assert validity()["code"] == "valid"

    # L'exécution a démarré : la décision a servi, elle ne resservira pas.
    conn.execute("UPDATE executions SET started_at = now(), state = 'running' WHERE change_id = %s", (change_id,))
    conn.commit()
    v = validity()
    assert v["code"] == "used" and v["label"] == "Utilisée" and "ne peut pas resservir" in v["detail"]


def test_refus_visible_avec_son_motif_puis_decision_revoquee(api, conn, demo, worker_env):
    alice, change_id = _to_approval(api, conn, demo)
    plan = _line(alice, change_id)["plan"]
    _decide(api("bruno"), change_id, plan, "rejected", "Le port publié ne convient pas")
    view = _line(alice, change_id)
    assert view["state"] == "rejected"
    d = view["decisions"]["items"][0]
    assert d["decision_label"] == "Refusé" and d["comment"] == "Le port publié ne convient pas"
    assert d["digest"] == plan["bundle_digest"]
    assert d["validity"]["code"] == "rejected" and "ne sera pas exécuté" in d["validity"]["detail"]
    # Une seule décision par plan : pas de seconde approbation, pas de relecteur.
    again = api("bruno").post(f"{API}/changes/{change_id}/approvals", json={
        "decision": "approved", "plan_id": plan["id"], "bundle_digest": plan["bundle_digest"]})
    assert again.status_code == 409
    assert len(_line(alice, change_id)["decisions"]["items"]) == 1



def test_decision_revoquee_ou_caduque_dite_en_clair(api, conn, demo, worker_env):
    alice, change_id = _to_approval(api, conn, demo)
    plan = _line(alice, change_id)["plan"]
    _decide(api("bruno"), change_id, plan, "approved")
    # Le plan approuvé n'est plus le plan courant : la décision ne le couvre plus.
    conn.execute("UPDATE plans SET status = 'superseded' WHERE id = %s", (plan["id"],))
    conn.commit()
    d = _line(alice, change_id)["decisions"]["items"][0]
    assert d["validity"]["code"] == "stale" and d["validity"]["label"] == "Caduque"
    # Une approbation révoquée par une nouvelle version du besoin le dit en clair, jamais par son code.
    conn.execute("UPDATE approvals SET revoked_at = now(), revoked_reason = 'new_version' WHERE change_id = %s",
                 (change_id,))
    conn.commit()
    d = _line(alice, change_id)["decisions"]["items"][0]
    assert d["comment"] is None
    assert d["validity"]["code"] == "revoked" and d["validity"]["label"] == "Révoquée"
    assert "besoin a été modifié" in d["validity"]["detail"] and "new_version" not in d["validity"]["detail"]
