"""T14 : journal d'audit complet, filtrable et compréhensible (audit fonctionnel v0.24.0, E6)."""

from __future__ import annotations

import ast
from pathlib import Path

import flows
from rackloom.audit import labels

API = "/api/v1"
SRC = Path(__file__).resolve().parents[2] / "src" / "rackloom"


def _codes() -> tuple[set[str], set[str]]:
    """Codes d'action littéraux et préfixes des codes composés, tels qu'écrits dans `src/`."""
    literals: set[str] = set()
    prefixes: set[str] = set()

    def collect(node: ast.AST) -> None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            literals.add(node.value)
        elif isinstance(node, ast.IfExp):
            collect(node.body)
            collect(node.orelse)
        elif isinstance(node, ast.JoinedStr):
            head = node.values[0]
            assert isinstance(head, ast.Constant), ast.unparse(node)
            prefixes.add(str(head.value))
        else:
            raise AssertionError(f"code d'action non analysable : {ast.unparse(node)}")

    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if name not in ("record", "audit_record"):
                continue
            for kw in node.keywords:
                if kw.arg == "action":
                    collect(kw.value)
    return literals, prefixes


def test_audit_labels_couvrent_toutes_les_actions():
    literals, prefixes = _codes()
    assert len(literals) > 150
    missing = sorted(c for c in literals if c not in labels.ACTIONS)
    assert not missing, f"actions sans libellé : {missing}"
    for prefix in prefixes:
        assert any(code.startswith(prefix) for code in labels.ACTIONS), f"aucun libellé pour {prefix}…"
    for code in labels.ACTIONS:
        assert labels.family(code) in labels.FAMILIES, code
    assert labels.action_label("inconnu.chose") == "Autre action : action non répertoriée"


def _ids(entries):
    return {e["id"] for e in entries}


def test_auditeur_de_projet_ne_voit_que_son_projet(api, conn, demo):
    alice = api("alice")
    draft = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Wiki interne"})
    assert draft.status_code in (200, 201), draft.text
    conn.execute(
        "INSERT INTO role_bindings (id, user_id, role, project_id, granted_by) "
        "SELECT gen_random_uuid(), u.id, 'auditor', p.id, u.id FROM users u, projects p "
        "WHERE u.email = 'chloe@demo.invalid' AND p.slug = 'vitrine'"
    )
    conn.commit()
    # Chloé est opératrice sur compta et devient auditrice de vitrine seulement.
    chloe = api("chloe")
    r = chloe.get(f"{API}/audit")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["scope"]["kind"] == "projects"
    assert "vitrine" in {p["slug"] for p in body["scope"]["projects"]}
    assert "uniquement" in body["scope"]["label"]
    assert body["entries"], "le journal de vitrine contient au moins l'ouverture de la demande"
    vitrine = demo.project("vitrine")
    assert {e["project_id"] for e in body["entries"]} == {str(vitrine["id"])}
    assert body["chain"]["checked"] is None
    # Compta : visible pour Chloé (opératrice) mais sans rôle d'auditeur → 403 ; projet invisible → 404.
    assert chloe.get(f"{API}/audit?project=compta").status_code == 403
    assert api("alice").get(f"{API}/audit").status_code == 403


def test_admin_sans_role_d_audit_lit_la_plateforme_seulement(api):
    body = api("admin").get(f"{API}/audit").json()
    assert body["scope"]["kind"] == "platform"
    assert "plateforme uniquement" in body["scope"]["label"]
    assert all(e["project_id"] is None for e in body["entries"])
    assert api("admin").get(f"{API}/audit?project=vitrine").status_code in (403, 404)


def test_filtres_noms_et_libelles(api, conn, demo):
    alice = api("alice")
    created = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Wiki interne"}).json()
    change_id = created.get("id") or created["change"]["id"]
    david = api("david")
    full = david.get(f"{API}/audit").json()
    assert full["scope"]["kind"] == "all"
    assert full["chain"]["ok"] is True and full["chain"]["checked"] >= 1
    # Aucune entrée n'affiche un identifiant à la place d'un nom.
    for e in full["entries"]:
        assert e["action_label"] and e["action_label"] != e["action"]
        assert e["actor"]["name"] and e["actor"]["name"] != e["actor"]["id"]
        assert e["outcome_label"]
    # Demande, sous sa référence CHG-… ou son identifiant.
    by_change = david.get(f"{API}/audit?change={change_id}").json()
    assert by_change["entries"] and all(
        e["change"] and e["change"]["id"] == change_id for e in by_change["entries"]
    )
    ref = by_change["filters"]["change"]["ref"]
    assert _ids(david.get(f"{API}/audit?change={ref}").json()["entries"]) == _ids(by_change["entries"])
    entry = by_change["entries"][-1]
    assert entry["project"]["name"] and entry["change"]["ref"] == ref
    # Personne.
    alice_id = str(demo.user("alice")["id"])
    by_actor = david.get(f"{API}/audit?actor={alice_id}").json()
    assert by_actor["entries"] and {e["actor"]["name"] for e in by_actor["entries"]} == {"Alice (opératrice)"}
    assert alice_id in {p["id"] for p in full["options"]["people"]}
    # Projet.
    by_project = david.get(f"{API}/audit?project=vitrine").json()
    assert {e["project"]["slug"] for e in by_project["entries"]} == {"vitrine"}
    # Action et famille.
    login = david.get(f"{API}/audit?action=auth.login").json()
    assert login["entries"] and {e["action"] for e in login["entries"]} == {"auth.login"}
    assert {e["action_label"] for e in login["entries"]} == {"Connexion"}
    fam = david.get(f"{API}/audit?family=auth").json()
    assert {e["action"].split(".")[0] for e in fam["entries"]} == {"auth"}
    assert david.get(f"{API}/audit?family=nimporte").status_code == 422
    # Période.
    today = full["entries"][0]["at"][:10]
    assert david.get(f"{API}/audit?since={today}&until={today}").json()["entries"]
    empty = david.get(f"{API}/audit?until=2000-01-01").json()
    assert empty["entries"] == [] and "Aucune entrée" in empty["empty_notice"]
    assert david.get(f"{API}/audit?since=2026-02-02&until=2026-01-01").status_code == 422
    assert david.get(f"{API}/audit?since=hier").status_code == 422


def test_pagination_et_lien_depuis_la_demande(api, demo):
    alice = api("alice")
    created = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Wiki interne"}).json()
    change_id = created.get("id") or created["change"]["id"]
    david = api("david")
    first = david.get(f"{API}/audit?limit=2").json()
    assert first["has_more"] is True and len(first["entries"]) == 2
    nxt = david.get(f"{API}/audit?limit=2&before={first['next_before']}").json()
    assert not _ids(first["entries"]) & _ids(nxt["entries"])
    assert max(_ids(nxt["entries"])) < min(_ids(first["entries"]))
    assert david.get(f"{API}/changes/{change_id}").json()["audit_readable"] is True
    assert alice.get(f"{API}/changes/{change_id}").json()["audit_readable"] is False


def test_simulation_a_blanc_et_modele_de_projet_au_journal(api, demo):
    alice = api("alice")
    used = alice.post(
        f"{API}/projects/vitrine/blueprints/use",
        json={"blueprint": "site-web-interne", "name": "agenda", "title": "Agenda", "environment": "dev"},
    )
    assert used.status_code == 200, used.text
    david = api("david")
    bp = david.get(f"{API}/audit?action=blueprint.use").json()["entries"]
    assert len(bp) == 1 and bp[0]["action_label"] == "Modèle de projet utilisé"
    assert bp[0]["actor"]["name"] == "Alice (opératrice)" and bp[0]["project"]["slug"] == "vitrine"
    assert {d["label"] for d in bp[0]["details"]} >= {"Modèle de projet", "Version du modèle"}

    before = len(david.get(f"{API}/audit?action=dryrun.run").json()["entries"])
    run = alice.post(f"{API}/projects/vitrine/dry-run", json={"need": flows.need(environment="dev")})
    assert run.status_code == 200, run.text
    dr = david.get(f"{API}/audit?action=dryrun.run").json()["entries"]
    assert len(dr) == before + 1
    assert dr[0]["action_label"] == "Simulation à blanc lancée" and dr[0]["simulated"] is True
    assert dr[0]["outcome_label"] == "Passerait"


def test_aucun_secret_dans_le_journal(api, conn):
    from rackloom import audit

    audit.record(conn, actor_type="system", actor_id=None, action="connector.secret.put", outcome="ok",
                 targets={"connector": "vsphere", "password": "canari-secret-t14"})
    conn.commit()
    text = api("david").get(f"{API}/audit?action=connector.secret.put").text
    assert "canari-secret-t14" not in text
