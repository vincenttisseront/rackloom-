"""T05 : disponibilité de l'appliance exposée à l'accueil et à « Premiers pas ».

Niveau de preuve : testé localement (PostgreSQL éphémère, profil de démo). Inventaire : SIMULÉ.
"""

from __future__ import annotations

API = "/api/v1"


def test_statut_plateforme_porte_les_six_niveaux(api, demo):
    body = api("admin").get(f"{API}/platform/status").json()
    r = body["readiness"]
    assert [lv["id"] for lv in r["levels"]] == [
        "installed", "integrations", "project", "project_ready", "real_resources", "limits",
    ]
    levels = {lv["id"]: lv for lv in r["levels"]}
    # Le jeu de démo a des projets prêts, mais tout son inventaire est simulé.
    assert levels["project"]["state"] == "ok"
    assert levels["project_ready"]["state"] == "ok"
    assert levels["real_resources"]["state"] == "simulated"
    assert r["can_receive_requests"] is True and r["real"] is False
    assert any(i["id"] == "vm_creation" for i in levels["limits"]["items"])
    # Aucun nom de projet ne sort de ce résumé (D7).
    assert "Vitrine" not in str(r)


def test_vue_publique_projets_existent(api, demo):
    alice = api("alice").get(f"{API}/platform/readiness")
    assert alice.status_code == 200, alice.text
    assert alice.json()["projects_exist"] is True
    assert alice.json()["who_creates_projects"] == "Administrateur de plateforme"
    assert api().get(f"{API}/platform/readiness").status_code == 401


def test_sans_projet_aucun_projet_pret(api, demo, conn):
    from rackloom import readiness

    # Transaction annulée : la base de test garde son jeu de démo.
    with conn.transaction(force_rollback=True):
        facts = readiness.gather(conn, status={"vcenter": {}, "inventory": {}})
        assert facts["projects"] >= 1
        conn.execute("DELETE FROM role_bindings WHERE role = 'operator'")
        facts = readiness.gather(conn, status={"vcenter": {}, "inventory": {}})
        assert facts["projects_ready"] == 0 and facts["projects_with_operator"] == 0
        r = readiness.assess(facts)
        assert r["can_receive_requests"] is False
        assert "opérateur" in next(lv for lv in r["levels"] if lv["id"] == "project_ready")["detail"]
