"""T12 : états fonctionnels du projet (En préparation, Actif, Clos).

Un projet clos reste consultable mais n'accepte plus de nouvelle demande, quel qu'en soit le chemin.
Niveau de preuve : testé localement (PostgreSQL éphémère, profil de démonstration).
"""

from __future__ import annotations

import re
from pathlib import Path

from test_adr0022_apps import _fiche

from rackloom import readiness

API = "/api/v1"
SRC = Path(__file__).resolve().parents[2] / "src" / "rackloom"


def _state(client, slug):
    return next(p for p in client.get(f"{API}/projects").json() if p["slug"] == slug)


def _close(admin, slug, reason="Projet terminé", expected=0):
    return admin.post(f"{API}/admin/projects/{slug}/close", json={"reason": reason, "expected_version": expected})


def test_en_preparation_puis_actif_quand_la_fiche_est_publiee(api):
    alice = api("alice")
    before = _state(alice, "vitrine")
    assert before["state"]["code"] == "preparation" and before["state"]["label"] == "En préparation"
    assert before["new_request"] == {"available": True, "reason": None}
    _fiche(alice)
    active = {"code": "active", "label": "Actif", "detail": "fiche de cadrage publiée"}
    assert _state(alice, "vitrine")["state"] == active
    reg = {p["slug"]: p for p in api("admin").get(f"{API}/admin/projects").json()["projects"]}
    assert reg["vitrine"]["state"]["code"] == "active" and reg["compta"]["state"]["code"] == "preparation"


def test_un_projet_neuf_est_en_preparation(api, conn):
    admin = api("admin")
    chloe = str(conn.execute("SELECT id FROM users WHERE email = 'chloe@demo.invalid'").fetchone()["id"])
    decl = {"name": "Paie", "code": "paie", "referent": chloe,
            "environments": [{"name": "Recette", "kind": "test", "production": False}]}
    body = {"declaration": decl, "reason": "Nouvelle équipe", "expected_version": 0}
    r = admin.post(f"{API}/admin/projects", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["state"]["code"] == "preparation"
    # Le référent n'est pas opérateur : l'action « Nouvelle demande » ne lui est pas offerte.
    assert _state(api("chloe"), "paie")["new_request"] == {"available": False, "reason": "rôle opérateur requis"}


def test_clore_un_projet_le_laisse_consultable_sans_nouvelle_demande(api, conn):
    admin, chloe = api("admin"), api("chloe")
    made = chloe.post(f"{API}/projects/compta/changes", json={"title": "Avant clôture"})
    assert made.status_code == 200, made.text
    change_id = made.json()["id"]

    pv = admin.post(f"{API}/admin/projects/compta/close/preview").json()
    assert pv["open_changes"] == 1 and "1 demande(s) en cours" in pv["blocker"]
    blocked = _close(admin, "compta")
    assert blocked.status_code == 409 and blocked.json()["code"] == "changes_in_progress"
    assert chloe.post(f"{API}/changes/{change_id}/cancel", json={}).status_code == 200

    before = readiness.projects_count(conn)
    pv = admin.post(f"{API}/admin/projects/compta/close/preview").json()
    assert pv["blocker"] is None and pv["snapshot"]["version"] == 0
    assert [r["after"] for r in pv["rows"]] == ["Clos"]
    assert _close(admin, "compta", expected=1).json()["code"] == "stale_snapshot"
    assert _close(api("alice"), "compta").status_code == 403
    done = _close(admin, "compta")
    assert done.status_code == 200, done.text
    assert done.json()["state"]["code"] == "closed" and done.json()["version"] == 1

    project = conn.execute("SELECT * FROM projects WHERE slug = 'compta'").fetchone()
    assert project["closed_at"] is not None and project["close_reason"] == "Projet terminé"
    version = conn.execute("SELECT * FROM project_versions WHERE project_id = %s", (project["id"],)).fetchone()
    assert version["declaration"]["closed"] is True and version["snapshot"]["closed"] is False
    assert conn.execute("SELECT 1 FROM audit_log WHERE action = 'project.close' AND project_id = %s",
                        (project["id"],)).fetchone()

    # Premiers pas ne compte plus le projet clos.
    assert readiness.projects_count(conn) == before - 1

    # Consultable : la liste, l'historique et les demandes passées restent lisibles.
    seen = _state(chloe, "compta")
    assert seen["state"]["label"] == "Clos" and seen["new_request"]["available"] is False
    assert chloe.get(f"{API}/projects/compta/changes").status_code == 200
    assert chloe.get(f"{API}/changes/{change_id}").status_code == 200
    # Aucune nouvelle demande, ni modification de la déclaration, ni seconde clôture.
    refused = chloe.post(f"{API}/projects/compta/changes", json={"title": "Après clôture"})
    assert refused.status_code == 409 and refused.json()["code"] == "project_closed"
    decl = {"name": "Compta", "code": "cpt", "referent": str(project["referent_user_id"]),
            "environments": [{"slug": "dev", "name": "dev", "kind": "dev", "production": False}]}
    upd = admin.post(f"{API}/admin/projects/compta/versions",
                     json={"declaration": decl, "reason": "x", "expected_version": 1})
    assert upd.json()["code"] == "project_closed"
    assert _close(admin, "compta", expected=1).json()["code"] == "project_closed"
    # Les autres projets ne sont pas touchés.
    assert api("alice").post(f"{API}/projects/vitrine/changes", json={"title": "Toujours possible"}).status_code == 200


def test_chaque_creation_de_demande_verifie_que_le_projet_est_ouvert():
    """Aucun chemin de création de demande ne contourne la règle « projet clos »."""
    sites = []
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r'"INSERT INTO changes \(', text):
            before = text[: m.start()].splitlines()[-3:]
            sites.append((path.relative_to(SRC), any("require_open(" in line for line in before)))
    assert len(sites) >= 9
    assert [str(p) for p, ok in sites if not ok] == []
