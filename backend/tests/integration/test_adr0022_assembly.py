"""ADR-0022, vague 5 : plan d'assemblage depuis une phrase (DP06) et import de rôles AWX (DP15 voie A).

Niveau de preuve : testé localement (PostgreSQL éphémère, assistant fictif SIMULÉ, exports AWX de
démonstration). Aucun appel à AWX ni à un modèle réel ; le dossier d'import est chargé par le vrai
chargeur du catalogue sur une copie temporaire.
"""

from __future__ import annotations

import gzip
import io
import json
import shutil
import tarfile
from pathlib import Path

import pytest
from test_adr0022_apps import APP, _fiche, _publish

from rackloom import assembly, registry
from rackloom.awximport import analyzers, demo, render

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]


# --- Import AWX : analyse pure -------------------------------------------------------------------


def _analysis(name):
    files = analyzers.check_files(demo.DEMOS[name]["files"])
    return files, analyzers.analyze(files)


def test_analyse_d_un_role_propre_et_variables_venues_d_awx():
    _files, a = _analysis("awx-chrony")
    assert a["counts"]["blocking"] == 0
    assert [f["code"] for f in a["findings"]] == ["awx_variable"]
    assert a["findings"][0]["sources"] == [{"path": "templates/chrony.conf.j2", "line": 6}]
    variables = {v["name"]: v for v in a["variables"]}
    assert variables["ntp_zone"]["origin"] == "awx" and variables["ntp_zone"]["exposable"]
    assert variables["chrony_allow_networks"]["exposable"] is False
    assert a["effects"]["packages"] == ["chrony"]
    assert a["effects"]["services"] == [{"unit": "chrony", "enabled": True, "state": "started"}]
    assert {m["module"] for m in a["modules"]} == {"apt", "template", "service"}


def test_analyse_d_un_role_herite_cumule_les_refus_sans_reveler_de_secret():
    _files, a = _analysis("awx-legacy")
    blocking = {f["code"] for f in a["findings"] if f["severity"] == "blocking"}
    assert blocking == {
        "secret_literal",
        "ansible_var_refused",
        "delegation_refused",
        "pipe_to_shell",
        "insecure_fetch",
        "tls_check_disabled",
        "role_dependency",
        "ssh_host_key_check_disabled",
    }
    warnings = {f["code"] for f in a["findings"] if f["severity"] == "warning"}
    assert {"shell_not_idempotent", "ignore_errors", "no_log_missing", "account_elsewhere", "hardcoded_address"} <= (
        warnings
    )
    assert "changeme" not in json.dumps(a)
    assert next(v for v in a["variables"] if v["name"] == "db_password")["default"] is None


@pytest.mark.parametrize(
    "files,code",
    [
        ([{"path": "tasks/main.yml", "content": "$ANSIBLE_VAULT;1.1;AES256\n3061"}], "vault_refused"),
        (
            [{"path": "tasks/main.yml", "content": "- x: 1"}, {"path": "files/id_rsa", "content": "k"}],
            ("secret_file_refused"),
        ),
        ([{"path": "../tasks/main.yml", "content": "- x: 1"}], "invalid_files"),
        ([{"path": "handlers/main.yml", "content": "- x: 1"}], "entry_missing"),
        (
            [{"path": "tasks/main.yml", "content": "- a: 1"}, {"path": "tasks/main.yml", "content": "- b: 1"}],
            ("invalid_files"),
        ),
        ([{"path": "tasks/main.yml", "content": "- a: 1", "url": "https://x.invalid"}], "invalid_files"),
    ],
)
def test_fichiers_du_role_bornes_et_secrets_refuses(files, code):
    with pytest.raises(analyzers.FilesInvalid) as exc:
        analyzers.check_files(files)
    assert exc.value.code == code


def test_playbook_et_yaml_illisible_refuses():
    files = analyzers.check_files([{"path": "tasks/main.yml", "content": "- hosts: all\n  tasks: []\n"}])
    assert [f["code"] for f in analyzers.analyze(files)["findings"]] == ["playbook_not_role"]
    with pytest.raises(analyzers.FilesInvalid) as exc:
        analyzers.analyze(analyzers.check_files([{"path": "tasks/main.yml", "content": "- a: [1, 2\n"}]))
    assert exc.value.code == "yaml_invalid"


def test_dossier_d_import_charge_par_le_vrai_chargeur_du_catalogue(tmp_path):
    files, a = _analysis("awx-chrony")
    choices = render.default_choices(a, "chrony")
    unmapped = render.render(files, a, {**render.validate_choices(choices, a), "parameters": {}}, source_label="x")
    assert [b["code"] for b in unmapped["blocked"]] == ["awx_variable_unmapped"]

    out = render.render(files, a, render.validate_choices(choices, a), source_label="démo")
    assert out["blocked"] == []
    again = render.render(files, a, render.validate_choices(choices, a), source_label="démo")
    assert again["digest"] == out["digest"]
    shutil.copytree(ROOT / "catalog", tmp_path / "catalog")
    for f in out["files"]:
        path = tmp_path / f["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f["content"], encoding="utf-8")
    found = registry.scan(tmp_path / "catalog")
    comp = next(c for c in found["components"] if c["slug"] == "chrony")
    assert comp["implementation"] == {"ansible_role": "rackloom.chrony", "version": "1.0.0"}
    assert set(comp["contract"]["parameters"]) == {"chrony_maxsources", "chrony_log_measurements", "ntp_zone"}
    role = tmp_path / "catalog/ansible/roles/rackloom.chrony/1.0.0"
    # Le rôle d'origine n'est pas réécrit ; le point d'entrée contrôle les paramètres reçus.
    assert (role / "tasks/awx-main.yml").read_text() == demo.CHRONY_TASKS
    assert "rackloom_params.ntp_zone is string" in (role / "tasks/main.yml").read_text()
    assert "ntp_zone: '{{ rackloom_params.ntp_zone }}'" in (role / "vars/main.yml").read_text()
    assert not (role / "defaults").exists()


@pytest.mark.parametrize(
    "patch,code",
    [
        ({"slug": "Majuscules"}, "invalid_choices"),
        ({"version": "1.0"}, "invalid_choices"),
        ({"parameters": {"fantome": {"expose": True, "type": "string"}}}, "unknown_variable"),
        ({"parameters": {"chrony_allow_networks": {"expose": True, "type": "string"}}}, "not_exposable"),
        ({"parameters": {"chrony_maxsources": {"expose": True, "type": "integer", "default": "x"}}}, "invalid_choices"),
        ({"ansible_role": "autre"}, "unknown_field"),
    ],
)
def test_choix_du_composant_controles(patch, code):
    _files, a = _analysis("awx-chrony")
    with pytest.raises(render.ChoicesInvalid) as exc:
        render.validate_choices({**render.default_choices(a, "chrony"), **patch}, a)
    assert exc.value.code == code


# --- Import AWX : API ----------------------------------------------------------------------------


def _choices(api_client, body):
    r = api_client.post(f"{API}/admin/awx-imports/analyze", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_import_awx_par_l_api_sans_contenu_conserve(api, conn):
    ines = api("ines")
    assert (
        api("alice").post(f"{API}/admin/awx-imports/analyze", json={"source": "demo", "demo": "awx-chrony"}).status_code
        == 403
    )
    listing = ines.get(f"{API}/admin/awx-imports").json()
    assert [s["id"] for s in listing["sources"]] == ["pasted", "demo", "awx"]
    assert listing["sources"][2]["available"] is False and listing["publication"]["available"] is False
    assert ines.post(f"{API}/admin/awx-imports/analyze", json={"source": "awx"}).json()["code"] == "awx_unavailable"

    body = {"source": "demo", "demo": "awx-chrony"}
    an = _choices(ines, body)
    assert an["simulated"] is True and an["counts"]["blocking"] == 0
    assert conn.execute("SELECT count(*) AS n FROM awx_imports").fetchone()["n"] == 0
    full = {**body, "choices": an["choices"]}
    pv = ines.post(f"{API}/admin/awx-imports/preview", json=full).json()
    assert pv["blocked"] == [] and pv["component"]["role"] == "rackloom.chrony"

    rec = ines.post(f"{API}/admin/awx-imports", json=full)
    assert rec.status_code == 200, rec.text
    stored = conn.execute("SELECT * FROM awx_imports").fetchone()
    assert stored["blocked"] is False and stored["component"] == "chrony@1.0.0"
    assert stored["dossier_digest"] == pv["digest"]
    assert "chrony.conf" not in json.dumps(stored["files"]).replace("chrony.conf.j2", "")
    assert all(set(f) == {"path", "bytes", "lines", "sha256"} for f in stored["files"])

    a1 = ines.post(f"{API}/admin/awx-imports/archive", json=full)
    a2 = ines.post(f"{API}/admin/awx-imports/archive", json=full)
    assert a1.status_code == 200 and a1.content == a2.content
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(a1.content))) as tar:
        names = tar.getnames()
    assert "catalog/components/chrony/1.0.0/component.yaml" in names
    assert "catalog/ansible/roles/rackloom.chrony/1.0.0/IMPORT.md" in names

    legacy = {"source": "demo", "demo": "awx-legacy"}
    lc = {**legacy, "choices": _choices(ines, legacy)["choices"]}
    refused = ines.post(f"{API}/admin/awx-imports/archive", json=lc)
    assert refused.status_code == 422 and refused.json()["code"] == "secret_literal"
    assert ines.post(f"{API}/admin/awx-imports", json=lc).json()["blocked"] is True

    taken = {**full, "choices": {**an["choices"], "slug": "nginx", "version": "1.0.0"}}
    codes = [b["code"] for b in ines.post(f"{API}/admin/awx-imports/preview", json=taken).json()["blocked"]]
    assert "version_exists" in codes

    actions = [
        r["action"]
        for r in conn.execute("SELECT action FROM audit_log WHERE action LIKE 'awx.import.%%' ORDER BY id").fetchall()
    ]
    assert actions == ["awx.import.record", "awx.import.export", "awx.import.export", "awx.import.record"]
    assert len(ines.get(f"{API}/admin/awx-imports").json()["imports"]) == 2


def test_perimetre_awx_reserve_a_l_administrateur(api):
    assert api("ines").get(f"{API}/admin/awx-perimeter").status_code == 403
    r = api("admin").get(f"{API}/admin/awx-perimeter")
    assert r.status_code == 200
    assert r.json()["inventory"].splitlines()[2] == "[geres_par_rackloom]"


def test_historique_awx_lisible_par_l_administrateur_sans_droit_d_importer(api):
    admin = api("admin").get(f"{API}/admin/awx-imports")
    assert admin.status_code == 200
    assert admin.json()["can_import"] is False and admin.json()["can_see_perimeter"] is True
    refused = api("admin").post(f"{API}/admin/awx-imports/analyze", json={"source": "demo", "demo": "awx-chrony"})
    assert refused.status_code == 403
    ines = api("ines").get(f"{API}/admin/awx-imports").json()
    assert ines["can_import"] is True and ines["can_see_perimeter"] is False
    assert api("alice").get(f"{API}/admin/awx-imports").status_code == 403


# --- Plan d'assemblage ---------------------------------------------------------------------------


SCOPE = {
    "environments": {"dev": {"name": "dev", "kind": "dev"}, "prod": {"name": "prod", "kind": "prod"}},
    "app_kinds": {"web": "Application web", "api": "API"},
    "fiche_exposures": {"internal": "Interne"},
    "dependencies": {"postgresql": "Base PostgreSQL"},
}


def _el(kind, **need):
    return {"kind": kind, "need": need}


@pytest.mark.parametrize(
    "elements,prod,code",
    [
        ([_el("app", name="agenda", environment="dev", vlan="120")], False, "locked_field"),
        ([_el("fiche", purpose="Agenda sur 10.0.0.5")], False, "technical_value"),
        ([_el("app", name="agenda", environment="prod")], False, "production_not_requested"),
        ([{"kind": "load_balancer", "need": {}}], False, "unknown_kind"),
        ([_el("app", name="agenda", environment="qualif")], False, "unknown_environment"),
        (
            [_el("app", name="agenda", environment="dev"), _el("app", name="agenda", environment="dev")],
            False,
            "duplicate",
        ),
        ([_el("app", name="agenda", environment="dev", confirm_production=True)], False, "locked_field"),
    ],
)
def test_plan_de_besoin_seulement(elements, prod, code):
    with pytest.raises(assembly.PlanInvalid) as exc:
        assembly.validate_plan({"elements": elements}, SCOPE, explicit_production=prod)
    assert exc.value.code == code


def test_plan_ordonne_par_dependances():
    plan = assembly.validate_plan(
        {
            "elements": [
                _el("repository", name="agenda"),
                _el("app", name="agenda", environment="dev"),
                _el("docker_host", environment="dev"),
                _el("fiche", app_kind="web"),
            ]
        },
        SCOPE,
        explicit_production=False,
    )
    assert [(e["id"], e["kind"], e["after"]) for e in plan["elements"]] == [
        ("e1", "fiche", []),
        ("e2", "docker_host", ["e1"]),
        ("e3", "app", ["e2"]),
        ("e4", "repository", ["e3"]),
    ]


def _assistant(api, scenario):
    assert api("admin").put(f"{API}/admin/assistant", json={"adapter": "fake", "scenario": scenario}).status_code == 200


SENTENCE = (
    "Je veux l'appli agenda en recette, accessible sur un nom interne, avec un dépôt GitHub, une base postgres et Kafka"
)


def _publish_docker_host(conn, fx) -> None:
    row = conn.execute(
        "SELECT digest, status FROM template_versions WHERE slug = 'docker-host' AND version = '1.0.0'"
    ).fetchone()
    assert row is not None
    if row["status"] != "published":
        registry.publish_action(
            conn, fx.principal("pub"), "docker-host", "1.0.0", "publish", "Hôte d'applications", row["digest"]
        )
        conn.commit()


def test_proposition_revalidee_consignee_et_jamais_appliquee(api, conn, demo):
    alice = api("alice")
    _assistant(api, "nominal")
    r = alice.post(f"{API}/projects/vitrine/assembly/propose", json={"sentence": SENTENCE})
    assert r.status_code == 200, r.text
    body = r.json()
    p = body["proposal"]
    assert p["outcome"] == "ok" and p["simulated"] is True
    kinds = [e["kind"] for e in p["elements"]]
    assert kinds == ["fiche", "docker_host", "app", "dns_name", "repository", "ci_trust", "design"]
    assert p["elements"][0]["need"]["dependencies"] == ["postgresql"]
    st = body["statuses"]
    assert st["e1"]["status"] == "todo" and st["e1"]["action"]["prefill"]["kind"] == "fiche"
    assert st["e2"]["status"] == "blocked" and "docker-host" in st["e2"]["label"] and st["e2"]["action"] is None
    _publish_docker_host(conn, demo)
    pv = alice.post(
        f"{API}/projects/vitrine/assembly/preview", json={"plan": {"sentence": SENTENCE, "elements": p["elements"]}}
    )
    assert pv.status_code == 200, pv.text
    assert pv.json()["statuses"]["e2"]["action"]["prefill"] == {
        "kind": "demande",
        "values": {"template": "docker-host", "environment": "dev"},
    }
    assert pv.json()["statuses"]["e5"]["action"]["prefill"]["values"] == {
        "name": "agenda",
        "app": "agenda",
        "environment": "dev",
    }
    assert st["e4"]["status"] == "unavailable" and "ADR-0018" in st["e4"]["label"]
    assert st["e6"]["status"] == "blocked" and st["e7"]["status"] == "design"
    assert conn.execute("SELECT count(*) AS n FROM project_apps").fetchone()["n"] == 0
    assert conn.execute("SELECT count(*) AS n FROM project_assembly_versions").fetchone()["n"] == 0

    for scenario, code in (
        ("asks_vlan", "locked_field"),
        ("defaults_prod", "production_not_requested"),
        ("schema_violation", "unknown_kind"),
        ("invalid_json", "invalid_json"),
    ):
        _assistant(api, scenario)
        out = alice.post(f"{API}/projects/vitrine/assembly/propose", json={"sentence": "L'appli agenda en recette"})
        assert out.status_code == 200, out.text
        assert (out.json()["proposal"]["outcome"], out.json()["proposal"]["code"]) == ("rejected", code), scenario
        assert out.json()["proposal"]["elements"] == []
    _assistant(api, "unavailable")
    down = alice.post(f"{API}/projects/vitrine/assembly/propose", json={"sentence": "L'appli agenda"}).json()
    assert down["proposal"]["outcome"] == "unavailable" and "à la main" in down["notice"]
    _assistant(api, "nominal")
    prod = alice.post(f"{API}/projects/vitrine/assembly/propose", json={"sentence": "L'appli agenda en production"})
    env = next(e for e in prod.json()["proposal"]["elements"] if e["kind"] == "app")["need"]
    assert env["environment"] == "prod" and env["confirm_production"] is True
    assert api("chloe").get(f"{API}/projects/vitrine/assembly").status_code == 404
    assert api("chloe").post(f"{API}/projects/vitrine/assembly/propose", json={"sentence": "x"}).status_code == 404
    rows = conn.execute("SELECT outcome, code FROM assembly_proposals ORDER BY created_at").fetchall()
    assert [r["outcome"] for r in rows] == ["ok", "rejected", "rejected", "rejected", "rejected", "unavailable", "ok"]


def test_plan_publie_instantane_comparaison_et_retour(api, conn):
    alice = api("alice")
    _assistant(api, "nominal")
    proposal = alice.post(f"{API}/projects/vitrine/assembly/propose", json={"sentence": SENTENCE}).json()["proposal"]
    plan = {
        "sentence": proposal["sentence"],
        "elements": [
            {"kind": e["kind"], "need": e["need"]} for e in proposal["elements"] if e["kind"] in ("fiche", "app")
        ],
    }
    pv = alice.post(f"{API}/projects/vitrine/assembly/preview", json={"plan": plan})
    assert pv.status_code == 200, pv.text
    assert pv.json()["snapshot"] is None and pv.json()["changed"] == 2
    prod_plan = {"elements": [_el("app", name="agenda", environment="prod")]}
    assert alice.post(f"{API}/projects/vitrine/assembly/preview", json={"plan": prod_plan}).json()["code"] == (
        "production_not_requested"
    )
    confirmed = {"elements": [_el("app", name="agenda", environment="prod", confirm_production=True)]}
    assert alice.post(f"{API}/projects/vitrine/assembly/preview", json={"plan": confirmed}).status_code == 200

    v1 = alice.post(
        f"{API}/projects/vitrine/assembly",
        json={"plan": plan, "reason": "Plan de l'agenda", "expected_version": 0, "proposal_id": proposal["id"]},
    )
    assert v1.status_code == 200, v1.text and v1.json()["version"] == 1
    assert (
        alice.post(
            f"{API}/projects/vitrine/assembly", json={"plan": plan, "reason": "x", "expected_version": 0}
        ).json()["code"]
        == "stale_snapshot"
    )
    assert (
        alice.post(
            f"{API}/projects/vitrine/assembly", json={"plan": plan, "reason": "x", "expected_version": 1}
        ).json()["code"]
        == "no_change"
    )
    view = alice.get(f"{API}/projects/vitrine/assembly").json()
    assert [s["status"] for s in view["steps"]] == ["todo", "todo"] and view["done"] == 0

    # Le plan ne crée rien : la fiche et l'application passent par leurs assistants, puis l'état suit.
    _fiche(alice)
    assert _publish(alice, APP, 0, slug="agenda").status_code == 200
    view = alice.get(f"{API}/projects/vitrine/assembly").json()
    assert [s["status"] for s in view["steps"]] == ["todo", "done"]

    plan2 = {
        **plan,
        "elements": [
            *plan["elements"],
            _el("service_account", name="svc-agenda", purpose="exécution", environment="dev"),
        ],
    }
    v2 = alice.post(f"{API}/projects/vitrine/assembly", json={"plan": plan2, "reason": "Compte", "expected_version": 1})
    assert v2.json()["version"] == 2
    detail = alice.get(f"{API}/projects/vitrine/assembly/versions/2").json()
    assert [r["change"] for r in detail["rows"]].count("added") == 1
    back = alice.post(
        f"{API}/projects/vitrine/assembly/restore", json={"version": 1, "reason": "Retour", "expected_version": 2}
    )
    assert back.json()["version"] == 3 and back.json()["restored_from"] == 1
    stored = conn.execute("SELECT plan, snapshot FROM project_assembly_versions WHERE version = 3").fetchone()
    assert len(stored["snapshot"]["elements"]) == 3 and len(stored["plan"]["elements"]) == 2
    actions = [
        r["action"]
        for r in conn.execute(
            "SELECT action FROM audit_log WHERE action LIKE 'assembly.plan.%%' ORDER BY id"
        ).fetchall()
    ]
    assert actions == ["assembly.plan.publish", "assembly.plan.publish", "assembly.plan.restore"]
