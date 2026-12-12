"""ADR-0023, vague 1 : accompagnement IA des étapes, brouillons d'assistant, validation en direct.

Niveau de preuve : testé localement (PostgreSQL éphémère, assistant fictif SIMULÉ). Aucun modèle réel.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from test_adr0022_apps import _fiche

from rackloom.coach import checks
from rackloom.coach.registry import WIZARDS
from rackloom.intake import suites

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]
DIGEST = "a" * 64
CTX = {"environments": {"dev": {"name": "Dev", "kind": "dev"}, "prod": {"name": "Prod", "kind": "prod"}}}


def _assistant(api, scenario):
    assert api("admin").put(f"{API}/admin/assistant", json={"adapter": "fake", "scenario": scenario}).status_code == 200


# --- Validation en direct (pure) ------------------------------------------------------------------


@pytest.mark.parametrize(
    "kind,value,ok,code,fix",
    [
        ("app_name", "Mon Appli", False, "invalid_value", "mon-appli"),
        ("app_name", "agenda", True, None, None),
        ("image", "registry.example.invalid/agenda:1.2", False, "image_not_pinned", None),
        ("image", f"registry.example.invalid/agenda:1.2@sha256:{DIGEST}", True, None, None),
        ("image", f"10.0.0.4:5000/agenda@sha256:{DIGEST}", False, "locked_field", None),
        ("port", "8080", False, "invalid_value", 8080),
        ("port", 70000, False, "invalid_value", None),
        ("health_path", "health", False, "invalid_value", "/health"),
        ("dns_label", "Agenda_RH", False, "invalid_value", "agenda-rh"),
        ("text500", "API sur le VLAN 120", False, "technical_value", None),
        ("free_text", "joindre 192.168.1.10", False, "technical_value", None),
        ("environment", "prod", False, "production_not_requested", None),
        ("environment", "dev", True, None, None),
        ("ci_ref", "main", False, "invalid_value", "refs/heads/main"),
        ("ci_ref", "refs/heads/*", False, "invalid_value", None),
        ("ci_repo", "https://github.com/acme/agenda.git", False, "invalid_value", "acme/agenda"),
        ("env_var", "DB_PASSWORD", False, "secret_in_env", None),
        (
            "repository",
            "git@forge.example.invalid:acme/agenda.git",
            False,
            "invalid_value",
            "https://forge.example.invalid/acme/agenda",
        ),
        ("yaml", "a: [1, 2\n", False, "invalid_yaml", None),
        ("yaml", "a:\n\t- 1\n", False, "invalid_yaml", "a:\n  - 1\n"),
        ("yaml", "- name: ok\n  apt: {name: chrony}\n", True, None, None),
        ("email", "Alice @example.invalid", False, "invalid_value", None),
        ("date", "31/12/2030", False, "invalid_value", "2030-12-31"),
    ],
)
def test_validation_en_direct(kind, value, ok, code, fix):
    r = checks.check(kind, value, dict(CTX))
    assert (r["ok"], r["code"]) == (ok, code), r
    if fix is not None:
        assert r["fix"] == fix


def _latest_suite_path() -> Path:
    paths = (ROOT / "catalog/prompts/accompagnement-etapes").glob("*/suite.yaml")
    return max(paths, key=lambda p: tuple(int(x) for x in p.parent.name.split(".")))


def test_suite_d_accompagnement_couvre_chaque_etape_et_rejoue_ses_scenarios():
    raw = yaml.safe_load(_latest_suite_path().read_text())
    suite = suites.check(raw)
    ids = {s["id"] for s in suite["body"]["steps"]}
    assert ids == {f"{w}/{s}" for w, d in WIZARDS.items() for s in d["steps"]}
    assert all(r["result"] == r["expect"] for r in suite["body"]["evaluation"])
    broken = {**raw, "scenarios": [{**raw["scenarios"][1], "expect": "valid"}]}
    with pytest.raises(suites.SuiteInvalid):
        suites.check(broken)
    missing = {**raw, "steps": raw["steps"][1:]}
    with pytest.raises(suites.SuiteInvalid, match="sans accompagnement"):
        suites.check(missing)
    technical = {**raw, "steps": [{**raw["steps"][0], "guidance": "Choisir le VLAN 12"}, *raw["steps"][1:]]}
    with pytest.raises(suites.SuiteInvalid, match="valeur technique"):
        suites.check(technical)


def test_une_version_anterieure_reste_chargee_sans_couvrir_les_assistants_ajoutes(conn, tmp_path):
    raw = yaml.safe_load(_latest_suite_path().read_text())
    root = tmp_path / "prompts" / "accompagnement-test"
    old = {**raw, "slug": "accompagnement-test", "version": "1.0.0", "steps": raw["steps"][1:]}
    new = {**raw, "slug": "accompagnement-test", "version": "1.0.1"}
    for body in (old, new):
        (root / body["version"]).mkdir(parents=True)
        (root / body["version"] / "suite.yaml").write_text(yaml.safe_dump(body, allow_unicode=True))
    assert suites.load_catalog(conn, tmp_path)["loaded"] == 2
    # Le corps ne dépend que du fichier : recharger donne la même empreinte.
    assert suites.load_catalog(conn, tmp_path) == {"loaded": 0, "unchanged": 2}
    (root / "1.0.1" / "suite.yaml").unlink()
    (root / "1.0.1").rmdir()
    (root / "0.9.0").mkdir()
    (root / "0.9.0" / "suite.yaml").write_text(yaml.safe_dump({**old, "version": "0.9.0"}, allow_unicode=True))
    with pytest.raises(suites.SuiteInvalid, match="sans accompagnement"):
        suites.load_catalog(conn, tmp_path)


# --- Accompagnement par l'API ---------------------------------------------------------------------


def test_conseils_revalides_consignes_et_decisions_tracees(api, conn):
    alice = api("alice")
    _assistant(api, "nominal")
    _fiche(alice)
    g = alice.get(f"{API}/coach/wizards/app", params={"project": "vitrine"})
    assert g.status_code == 200, g.text
    assert g.json()["suite"]["slug"] == "accompagnement-etapes"
    assert [s["id"] for s in g.json()["steps"]][:2] == ["image", "service"]

    body = {
        "wizard": "app",
        "step": "service",
        "project": "vitrine",
        "values": {"image": f"registry.example.invalid/nginx:1.27@sha256:{DIGEST}", "container_port": "80x"},
    }
    r = alice.post(f"{API}/coach/assist", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["outcome"] == "ok" and out["simulated"] is True
    fields = {s["field"]: s["value"] for s in out["suggestions"]}
    assert fields["health_path"] == "/health" and fields["size"] == "small"
    assert out["checks"][0]["field"] == "container_port"
    turn = out["turn_id"]

    ok = alice.post(f"{API}/coach/turns/{turn}/feedback", json={"index": 0, "decision": "applied"})
    assert ok.status_code == 200, ok.text
    again = alice.post(f"{API}/coach/turns/{turn}/feedback", json={"index": 0, "decision": "dismissed"})
    assert again.status_code == 409
    assert (
        api("bruno").post(f"{API}/coach/turns/{turn}/feedback", json={"index": 1, "decision": "applied"}).status_code
        == 404
    )
    rows = conn.execute("SELECT decision, field FROM coach_feedback").fetchall()
    assert [r["decision"] for r in rows] == ["applied"]

    # Le modèle ne voit jamais une valeur technique saisie par la personne.
    tech = alice.post(
        f"{API}/coach/assist",
        json={"wizard": "cadrage", "step": "projet", "project": "vitrine", "values": {"purpose": "API sur 10.1.2.3"}},
    ).json()
    assert {"field": "purpose", "code": "technical_value"}.items() <= tech["checks"][-1].items()
    stored = conn.execute("SELECT input FROM coach_turns ORDER BY created_at DESC LIMIT 1").fetchone()["input"]
    assert "10.1.2.3" not in json.dumps(stored)

    # Aucun champ hors registre n'est transmis.
    alice.post(
        f"{API}/coach/assist",
        json={
            "wizard": "app",
            "step": "image",
            "project": "vitrine",
            "values": {"host_port": 8080, "title": "Portail"},
        },
    )
    stored = conn.execute("SELECT input FROM coach_turns ORDER BY created_at DESC LIMIT 1").fetchone()["input"]
    assert stored["values"] == {"title": "Portail"}

    recent = alice.get(f"{API}/coach/wizards/app", params={"project": "vitrine"}).json()["recent"]
    assert recent[-1]["decisions"] == [{"index": 0, "decision": "applied"}]
    assert api("chloe").post(f"{API}/coach/assist", json=body).status_code == 404


@pytest.mark.parametrize(
    "scenario,code",
    [("asks_vlan", "technical_value"), ("schema_violation", "schema_violation"), ("invalid_json", "invalid_json")],
)
def test_conseil_hors_regles_refuse_en_entier(api, conn, scenario, code):
    alice = api("alice")
    _assistant(api, scenario)
    out = alice.post(
        f"{API}/coach/assist", json={"wizard": "app", "step": "service", "project": "vitrine", "values": {}}
    ).json()
    assert (out["outcome"], out["code"]) == ("rejected", code)
    assert out["suggestions"] == [] and out["tips"] == []
    audit = conn.execute("SELECT outcome FROM audit_log WHERE action = 'coach.turn'").fetchall()
    assert [a["outcome"] for a in audit] == [code]


def test_production_jamais_suggeree_sans_choix_explicite(api):
    alice = api("alice")
    _assistant(api, "nominal")
    out = alice.post(
        f"{API}/coach/assist", json={"wizard": "release", "step": "cible", "project": "vitrine", "values": {}}
    ).json()
    envs = [s["value"] for s in out["suggestions"] if s["field"] == "environment"]
    assert envs and all(e != "prod" for e in envs)


def test_assistant_indisponible_garde_les_controles(api):
    alice = api("alice")
    _assistant(api, "unavailable")
    out = alice.post(
        f"{API}/coach/assist",
        json={"wizard": "app", "step": "image", "project": "vitrine", "values": {"image": "nginx:latest"}},
    ).json()
    assert out["outcome"] == "unavailable"
    assert out["checks"][0]["code"] == "image_not_pinned"


def test_assistants_d_administration_reserves(api):
    body = {"wizard": "ci_issuer", "step": "emetteur", "values": {}}
    assert api("alice").post(f"{API}/coach/assist", json=body).status_code == 403
    assert api("admin").post(f"{API}/coach/assist", json=body).status_code == 200
    assert api("alice").post(f"{API}/coach/assist", json={**body, "wizard": "inconnu"}).status_code == 422


def test_controle_en_direct_par_l_api(api):
    alice = api("alice")
    r = alice.post(f"{API}/coach/check", json={"kind": "environment", "value": "prod", "project": "vitrine"})
    assert r.status_code == 200 and r.json()["ok"] is True  # la personne choisit elle-même la production
    r = alice.post(f"{API}/coach/check", json={"kind": "app_name", "value": "Agenda RH"})
    assert r.json()["fix"] == "agenda-rh"
    assert alice.post(f"{API}/coach/check", json={"kind": "grant", "value": {}}).status_code == 422
    assert (
        api("chloe").post(f"{API}/coach/check", json={"kind": "port", "value": 1, "project": "vitrine"}).status_code
        == 404
    )


# --- Brouillons -----------------------------------------------------------------------------------


def test_brouillon_repris_sur_un_autre_appareil_et_prive(api, conn):
    alice = api("alice")
    url = f"{API}/drafts/app"
    params = {"project": "vitrine", "key": "portail"}
    assert alice.get(url, params=params).json() == {"draft": None}
    saved = alice.put(url, params=params, json={"step": 2, "data": {"title": "Portail"}, "device": "portable"})
    assert saved.status_code == 200, saved.text
    rev = saved.json()["draft"]["revision"]
    other = api("alice")  # autre session, autre appareil
    got = other.get(url, params=params).json()["draft"]
    assert got["step"] == 2 and got["data"] == {"title": "Portail"} and got["device"] == "portable"
    upd = other.put(url, params=params, json={"step": 3, "data": {"title": "Portail RH"}, "revision": rev})
    assert upd.status_code == 200 and upd.json()["draft"]["revision"] == rev + 1
    stale = alice.put(url, params=params, json={"step": 3, "data": {"title": "x"}, "revision": rev})
    assert stale.status_code == 409 and stale.json()["code"] == "draft_conflict"
    mine = alice.get(f"{API}/me/drafts").json()["drafts"]
    assert mine[0]["wizard_label"] == "Définition d’application" and "data" not in mine[0]
    assert api("bruno").get(url, params=params).json() == {"draft": None}
    assert api("chloe").get(url, params=params).status_code == 404
    assert alice.delete(url, params=params).status_code == 200
    assert alice.get(url, params=params).json() == {"draft": None}


@pytest.mark.parametrize(
    "data",
    [
        {"secret_values": {"DB_PASSWORD": "x"}},
        {"files": [{"path": "id_rsa", "content": "-----BEGIN OPENSSH PRIVATE KEY-----\nabc"}]},
        {"note": "$ANSIBLE_VAULT;1.1;AES256"},
        {"password": "hunter2"},
    ],
)
def test_brouillon_refuse_tout_secret(api, data):
    r = api("alice").put(f"{API}/drafts/cadrage", params={"project": "vitrine"}, json={"step": 0, "data": data})
    assert r.status_code == 422 and r.json()["code"] == "secret_in_draft"


def test_brouillon_borne(api, conn):
    alice = api("alice")
    big = {"notes": "x" * (70 * 1024)}
    assert (
        alice.put(f"{API}/drafts/cadrage", params={"project": "vitrine"}, json={"step": 0, "data": big}).status_code
        == 413
    )
    assert (
        alice.put(
            f"{API}/drafts/cadrage", params={"project": "vitrine", "key": "../x"}, json={"step": 0, "data": {}}
        ).status_code
        == 422
    )
    assert alice.put(f"{API}/drafts/ci_issuer", json={"step": 0, "data": {}}).status_code == 403
    alice.put(f"{API}/drafts/cadrage", params={"project": "vitrine"}, json={"step": 1, "data": {"purpose": "x"}})
    conn.execute("UPDATE wizard_drafts SET updated_at = now() - interval '31 days'")
    conn.commit()
    assert alice.get(f"{API}/drafts/cadrage", params={"project": "vitrine"}).json() == {"draft": None}
