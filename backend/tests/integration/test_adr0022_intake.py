"""ADR-0022, vague 1 : fiche projet versionnée, instantané avant modification, suites de prompts,
grille « prêt à déployer », questionnaire dérivé du template et traçabilité d'une demande.

Niveau de preuve : testé localement (PostgreSQL éphémère, assistant fictif SIMULÉ).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

import flows
from rackloom import intake
from rackloom.changes import service
from rackloom.errors import ApiError
from rackloom.intake import readiness, suites

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]

FICHE = {
    "purpose": "Portail de réservation des salles de réunion",
    "app_kind": "web",
    "owner_email": "alice@demo.invalid",
    "exposure": "internal",
    "personal_data": True,
    "criticality": "medium",
    "backup": "daily",
}


def _publish(client, context, expected, reason="Première fiche"):
    return client.post(
        f"{API}/projects/vitrine/context",
        json={
            "context": context,
            "reason": reason,
            "expected_version": expected,
            "suite": {"slug": "cadrage-projet", "version": "1.0.0"},
        },
    )


def test_suites_chargees_et_evaluees(conn):
    rows = {(r["slug"], r["version"]): r for r in suites.list_all(conn)}
    assert ("cadrage-projet", "1.0.0") in rows and ("cadrage-demande", "1.0.0") in rows
    view = suites.view(rows[("cadrage-projet", "1.0.0")])
    assert view["steps_count"] == 4
    assert {e["result"] for e in view["evaluation"]} == {"valid", "locked_field", "unknown_field", "missing_field"}


def test_suite_immuable_et_scenarios_rejoues(conn, tmp_path):
    src = ROOT / "catalog" / "prompts" / "cadrage-projet" / "1.0.0" / "suite.yaml"
    raw = yaml.safe_load(src.read_text(encoding="utf-8"))
    raw["title"] = "Titre modifié"
    dest = tmp_path / "prompts" / "cadrage-projet" / "1.0.0"
    dest.mkdir(parents=True)
    (dest / "suite.yaml").write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")
    with pytest.raises(suites.SuiteInvalid, match="immuable"):
        suites.load_catalog(conn, tmp_path)
    conn.rollback()
    # Un scénario dont le résultat attendu est faux empêche le chargement d'une nouvelle version.
    raw["version"] = "1.0.1"
    raw["scenarios"][0]["expect"] = "locked_field"
    with pytest.raises(suites.SuiteInvalid, match="scénario"):
        suites.check(raw)
    # Une question sur un champ technique est refusée.
    raw["scenarios"][0]["expect"] = "valid"
    raw["steps"][0]["questions"][0]["field"] = "vcpu"
    with pytest.raises(suites.SuiteInvalid, match="absent de la fiche"):
        suites.check(raw)


@pytest.mark.parametrize(
    "patch,code",
    [
        ({"purpose": "VM sur 10.1.2.3"}, "locked_field"),
        ({"notes": "mettre sur le VLAN 42"}, "locked_field"),
        ({"vcpu": 4}, "unknown_field"),
        ({"exposure": "dmz"}, "invalid_value"),
        ({"repository": "https://user:jeton@github.com/org/depot"}, "invalid_value"),
        ({"backup_owner_email": "alice@demo.invalid"}, "invalid_value"),
    ],
)
def test_fiche_refuse_la_technique(patch, code):
    with pytest.raises(ApiError) as exc:
        intake.validate({**FICHE, **patch})
    assert exc.value.code == code


def test_apercu_avant_modification_puis_publication(api, conn):
    alice = api("alice")
    ctx = alice.get(f"{API}/projects/vitrine/context").json()
    assert ctx["current"] is None and ctx["can_edit"] is True and ctx["suite"]["slug"] == "cadrage-projet"
    first = alice.post(f"{API}/projects/vitrine/context/preview", json={"context": FICHE}).json()
    assert first["snapshot"] is None and first["changed"] == 7
    assert {r["change"] for r in first["rows"]} == {"added", "unchanged"}
    r = _publish(alice, FICHE, 0)
    assert r.status_code == 200, r.text
    v1 = r.json()
    assert v1["version"] == 1 and v1["suite"]["slug"] == "cadrage-projet"

    changed = {**FICHE, "exposure": "public", "backup_owner_email": "bruno@demo.invalid"}
    prev = alice.post(f"{API}/projects/vitrine/context/preview", json={"context": changed}).json()
    # L'instantané montré est l'état courant, figé avant la modification.
    assert prev["snapshot"]["version"] == 1 and prev["snapshot"]["digest"] == v1["digest"]
    rows = {row["field"]: row for row in prev["rows"]}
    assert rows["exposure"]["before"] == "Interne" and rows["exposure"]["after"] == "Internet"
    assert rows["exposure"]["change"] == "modified" and rows["backup_owner_email"]["change"] == "added"

    # Aperçu périmé : quelqu'un d'autre a publié entre-temps.
    assert _publish(alice, changed, 0).json()["code"] == "stale_snapshot"
    v2 = _publish(alice, changed, 1, "Ouverture sur Internet").json()
    assert v2["version"] == 2 and v2["previous_version"] == 1 and v2["previous_digest"] == v1["digest"]
    detail = alice.get(f"{API}/projects/vitrine/context/versions/2").json()
    assert {r["field"] for r in detail["rows"] if r["change"] != "unchanged"} == {"exposure", "backup_owner_email"}

    # Revenir à la version 1 crée une version 3 au contenu de la 1, sans rien réécrire.
    v3 = alice.post(
        f"{API}/projects/vitrine/context/restore", json={"version": 1, "reason": "Retour", "expected_version": 2}
    ).json()
    assert v3["version"] == 3 and v3["restored_from"] == 1 and v3["digest"] == v1["digest"]
    versions = alice.get(f"{API}/projects/vitrine/context").json()["versions"]
    assert [v["version"] for v in versions] == [3, 2, 1]
    conn.commit()
    actions = {
        r["action"]
        for r in conn.execute("SELECT action FROM audit_log WHERE action LIKE 'project.context.%'").fetchall()
    }
    assert actions == {"project.context.publish", "project.context.restore"}


def test_perimetre_et_droits(api):
    assert api("chloe").get(f"{API}/projects/vitrine/context").status_code == 404
    assert _publish(api("david"), FICHE, 0).status_code in (403, 404)
    assert (
        api("alice").post(f"{API}/projects/vitrine/context/preview", json={"context": {**FICHE, "x": 1}}).json()["code"]
        == "unknown_field"
    )


def test_grille_pret_a_deployer(api, conn, demo):
    alice = api("alice")
    grids = {g["environment"]["slug"]: g for g in alice.get(f"{API}/projects/vitrine/readiness").json()["environments"]}
    assert grids["dev"]["ready"] is False and grids["prod"]["ready"] is False
    assert _publish(alice, FICHE, 0).status_code == 200
    grids = {g["environment"]["slug"]: g for g in alice.get(f"{API}/projects/vitrine/readiness").json()["environments"]}
    assert grids["dev"]["ready"] is True
    prod = {ln["code"]: ln for ln in grids["prod"]["lines"]}
    assert prod["backup_owner"]["blocking"] and prod["maintenance_window"]["blocking"]
    assert grids["prod"]["ready"] is False and grids["prod"]["required_by_policy"] is False


def test_grille_bloquante_si_la_politique_l_exige(api, conn, demo):
    admin = api("admin")
    dev = demo.env("vitrine", "dev")
    assert (
        api("alice")
        .post(f"{API}/admin/environments/{dev['id']}/readiness", json={"required": True, "reason": "x"})
        .status_code
        == 403
    )
    r = admin.post(f"{API}/admin/environments/{dev['id']}/readiness", json={"required": True, "reason": "Cadrage"})
    assert r.status_code == 200, r.text
    conn.commit()
    p = demo.principal("alice")
    change = service.create_change(conn, p, demo.project("vitrine"), "Sans fiche")
    res = service.add_version(conn, p, change["id"], {"need": flows.need(), "base_version_no": 0})
    with pytest.raises(ApiError) as exc:
        service.submit(conn, p, change["id"], res["revision_no"])
    assert exc.value.code == "readiness_incomplete"
    conn.rollback()
    assert _publish(api("alice"), FICHE, 0).status_code == 200
    conn.commit()
    sub = flows.create_and_submit(conn, demo)
    trace = api("alice").get(f"{API}/changes/{sub['id']}/intake-trace").json()
    assert trace["submissions"][0]["context_version"] == 1
    assert trace["submissions"][0]["readiness"]["ready"] is True
    assert trace["submissions"][0]["suite"]["slug"] == "cadrage-demande"


def test_questionnaire_derive_du_template(api, conn, demo):
    alice = api("alice")
    q = alice.get(
        f"{API}/projects/vitrine/questionnaire", params={"template": "ubuntu-web", "environment": "dev"}
    ).json()
    by = {x["field"]: x for x in q["questions"]}
    assert set(by) == {"/inputs/quantity", "/inputs/size_tier", "/inputs/usage", "/inputs/lifetime_until"}
    assert by["/inputs/lifetime_until"]["required"] is True and by["/inputs/lifetime_until"]["status"] == "missing"
    assert by["/inputs/quantity"]["required"] is False and by["/inputs/quantity"]["constraint"]["max"] == 2
    assert "processeurs" in by["/inputs/size_tier"]["help"]
    assert q["next_question"] == "/inputs/lifetime_until" and q["remaining"] == 1
    # Aucune valeur technique dans les questions ni les contraintes.
    dump = str(q)
    for forbidden in ("vcpu", "memory_mb", "datastore", "network", "cluster"):
        assert forbidden not in dump
    assert _publish(alice, {**FICHE, "end_of_life": flows.until(10)}, 0).status_code == 200
    q = alice.post(
        f"{API}/projects/vitrine/questionnaire",
        json={"template": "ubuntu-web", "environment": "dev", "inputs": {"lifetime_until": flows.until(5)}},
    ).json()
    by = {x["field"]: x for x in q["questions"]}
    assert q["remaining"] == 0 and by["/inputs/lifetime_until"]["status"] == "answered"
    assert by["/inputs/usage"]["suggestion"]["source"] == "fiche projet"
    assert (
        api("chloe").get(f"{API}/projects/compta/questionnaire", params={"template": "ubuntu-app-base"}).status_code
        == 404
    )


def test_assistant_reprend_la_fiche_et_trace(api, conn, demo):
    alice = api("alice")
    assert (
        api("admin").put(f"{API}/admin/assistant", json={"adapter": "fake", "scenario": "nominal"}).status_code == 200
    )
    assert _publish(alice, FICHE, 0).status_code == 200
    change = alice.post(f"{API}/projects/vitrine/changes", json={"title": "Via l'assistant"}).json()
    conv = alice.post(f"{API}/projects/vitrine/conversations", json={"change_id": change["id"]}).json()["id"]
    res = alice.post(
        f"{API}/conversations/{conv}/messages", json={"message": "Je veux une VM Ubuntu avec Nginx"}
    ).json()
    patch = {p["path"]: p["value"] for p in res["turn"]["need_patch"]}
    assert patch["/inputs/usage"] == FICHE["purpose"][:80]
    need = flows.need(usage=patch["/inputs/usage"])
    r = alice.post(f"{API}/changes/{change['id']}/versions", json={"need": need, "base_version_no": 0})
    assert r.status_code == 200, r.text
    trace = alice.get(f"{API}/changes/{change['id']}/intake-trace").json()
    decisions = {d["field"]: d for d in trace["decisions"]}
    assert decisions["/inputs/usage"]["origin"] == "Proposé par l'assistant, confirmé par l'humain"
    assert decisions["/inputs/lifetime_until"]["origin"] == "Saisi par l'humain"
    assert any(t["role"] == "Assistant" for t in trace["conversation"])
    assert api("chloe").get(f"{API}/changes/{change['id']}/intake-trace").status_code == 404


def test_grille_calcul_direct(conn, demo):
    project, prod = demo.project("vitrine"), demo.env("vitrine", "prod")
    g = readiness.grid(conn, project, prod)
    assert g["context_version"] is None and g["blocking_count"] >= 6
