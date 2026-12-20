"""T05 : disponibilité de l'appliance en six niveaux ; « prête » n'apparaît jamais sans projet.

Niveau de preuve : testé localement (fonction pure, aucune base).
"""

from __future__ import annotations

from typing import Any

from rackloom.readiness import KNOWN_LIMITS, assess, public_view


def facts(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "version": "0.24.1",
        "profile": "production",
        "vcenter": {"configured": True, "credentials": True, "last_test": "ok", "mode": "real"},
        "inventory": {"observed_at": "2026-12-20T10:00:00+00:00", "stale": False, "connector_mode": "real"},
        "assistant": {"adapter": "ollama"},
        "identity": {},
        "projects": 1,
        "projects_with_environment": 1,
        "projects_with_service": 1,
        "projects_with_operator": 1,
        "projects_ready": 1,
    }
    base.update(over)
    return base


def level(r: dict[str, Any], lid: str) -> dict[str, Any]:
    return next(lv for lv in r["levels"] if lv["id"] == lid)


def test_six_niveaux_distincts_dans_l_ordre():
    r = assess(facts())
    assert [lv["id"] for lv in r["levels"]] == [
        "installed", "integrations", "project", "project_ready", "real_resources", "limits",
    ]


def test_appliance_installee_sans_projet_n_est_pas_prete():
    r = assess(facts(projects=0, projects_with_environment=0, projects_with_service=0,
                     projects_with_operator=0, projects_ready=0))
    assert r["can_receive_requests"] is False and r["real"] is False
    assert "Aucun projet" in r["headline"] and "prête" not in r["headline"]
    p = level(r, "project")
    assert p["state"] == "todo" and p["actor"] == "Administrateur de plateforme"
    assert "Aucun projet n’existe" in p["detail"] and "demande" in p["detail"]
    # T11 : l'écran de création de projet existe ; l'étape y mène.
    assert p["action"] == {"label": "Créer un projet", "to": "/admin/projets"} and p["unavailable"] is None
    assert level(r, "project_ready")["state"] == "todo"
    assert level(r, "installed")["state"] == "ok"


def test_projet_sans_operateur_ni_service_dit_ce_qui_manque():
    r = assess(facts(projects_with_service=0, projects_with_operator=0, projects_ready=0))
    pr = level(r, "project_ready")
    assert pr["state"] == "todo" and "service publié" in pr["detail"] and "opérateur" in pr["detail"]
    assert pr["action"] == {"label": "Attribuer un rôle d’opérateur", "to": "/admin/utilisateurs"}
    assert r["can_receive_requests"] is False


def test_connecteur_simule_n_est_jamais_une_ressource_reelle():
    r = assess(facts(vcenter={"mode": "simulated"}, inventory={"observed_at": "x", "stale": False,
                                                              "connector_mode": "simulated"}))
    assert level(r, "integrations")["state"] == "simulated"
    assert level(r, "real_resources")["state"] == "simulated"
    assert r["can_receive_requests"] is True and r["real"] is False
    assert any(i["id"] == "vcenter_simulated" for i in level(r, "limits")["items"])


def test_lecture_perimee_visible():
    r = assess(facts(inventory={"observed_at": "x", "stale": True, "connector_mode": "real"}))
    assert level(r, "real_resources")["state"] == "stale"
    assert r["real"] is False


def test_limite_creation_vm_toujours_affichee_meme_tout_configure():
    r = assess(facts())
    assert r["real"] is True
    items = level(r, "limits")["items"]
    vm = next(i for i in items if i["id"] == "vm_creation")
    assert vm["state"] == "unavailable" and "Aucune machine virtuelle réelle" in vm["detail"]
    assert "Aucune machine virtuelle réelle" in r["headline"]
    assert "prête" not in r["headline"]


def test_vue_publique_sans_contenu_de_projet():
    v = public_view({"projects": 0})
    assert v["projects_exist"] is False and v["who_creates_projects"] == "Administrateur de plateforme"
    assert v["known_limits"] == KNOWN_LIMITS
    # T11 : l'écran de création existe, la limite n'est plus dite.
    assert v["create_project"] == {"label": "Créer un projet", "to": "/admin/projets"}
    assert v["create_project_unavailable"] is None
    assert set(v) == {"projects_exist", "who_creates_projects", "create_project",
                      "create_project_unavailable", "known_limits"}
    assert public_view({"projects": 3})["projects_exist"] is True
