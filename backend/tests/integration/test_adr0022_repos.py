"""ADR-0022, vague 4b : lecture du dépôt (DP03) et dépôts GitHub standardisés (DP14).

Niveau de preuve : testé localement (PostgreSQL éphémère, fichiers d'exemple). Aucun appel à GitHub :
la lecture directe et la création de dépôt sont non disponibles tant que l'accès n'est pas défini.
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
from test_adr0022_ci import Signer

from rackloom import repos
from rackloom.repoprofile import analyzers, demo

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]
GITHUB = "https://token.actions.githubusercontent.com"


# --- Analyseurs ----------------------------------------------------------------------------------


def _facts(name):
    return analyzers.analyze(demo.REPOS[name]["files"])["facts"]


def test_analyseurs_tirent_des_faits_sans_garder_de_valeur():
    facts = _facts("vitrine-node")
    by_kind = {}
    for f in facts:
        by_kind.setdefault(f["kind"], []).append(f["value"])
    assert by_kind["container_port"] == [3000]
    assert by_kind["health_path"] == ["/healthz"]
    assert "SESSION_SECRET" in by_kind["secret"] and "SMTP_PASSWORD" in by_kind["secret"]
    assert "NODE_ENV" in by_kind["env"] and "SESSION_SECRET" not in by_kind["env"]
    assert {"name": "uploads", "mount_path": "/app/uploads"} in by_kind["volume"]
    assert by_kind["app_kind"] == ["web"]
    assert set(by_kind["dependency"]) == {"postgresql", "redis", "smtp"}
    dumped = json.dumps(facts) + json.dumps(analyzers.file_rows(demo.REPOS["vitrine-node"]["files"]))
    for value in ("change-me", "postgres://", "vitrine.demo.invalid", "development"):
        assert value not in dumped
    # Un réglage refusé devient une information, jamais une suggestion.
    api = _facts("api-python")
    ignored = {f["display"] for f in api if f["kind"] == "ignored"}
    assert any("privilégié" in d for d in ignored) and any("Socket" in d for d in ignored)
    assert any("Réseau de l'hôte" in d for d in ignored) and any("ANSIBLE_" in d for d in ignored)
    assert all(not f["selectable"] for f in api if f["target"] == "info")
    assert any(f["kind"] == "root_user" for f in api)
    assert [f["value"] for f in api if f["kind"] == "app_kind"] == ["api"]


@pytest.mark.parametrize(
    "files,code",
    [
        ([{"path": ".env", "content": "A=1"}], "secret_file_refused"),
        ([{"path": "id_rsa.pem", "content": "x"}], "secret_file_refused"),
        ([{"path": "Makefile", "content": "x"}], "invalid_value"),
        ([{"path": "Dockerfile", "content": "x" * (65 * 1024)}], "invalid_value"),
        ([{"path": "Dockerfile", "content": "a"}, {"path": "Dockerfile", "content": "b"}], "invalid_value"),
        ([{"path": "Dockerfile", "content": "a", "url": "https://x.invalid"}], "invalid_value"),
        ([], "missing_field"),
    ],
)
def test_fichiers_lus_bornes_et_fichiers_de_secrets_refuses(files, code):
    with pytest.raises(analyzers.FilesInvalid) as exc:
        analyzers.check_files(files)
    assert exc.value.code == code


def test_suggestion_un_seul_port_et_faits_d_information_exclus():
    facts = analyzers.analyze([{"path": "Dockerfile", "content": "FROM node:20\nEXPOSE 3000 8080\n"}])["facts"]
    ports = [f["id"] for f in facts if f["kind"] == "container_port"]
    assert len(ports) == 2
    with pytest.raises(analyzers.FilesInvalid) as exc:
        analyzers.suggest(facts, ports)
    assert exc.value.code == "conflicting_facts"
    info = next(f["id"] for f in facts if f["target"] == "info")
    with pytest.raises(analyzers.FilesInvalid) as exc:
        analyzers.suggest(facts, [info])
    assert exc.value.code == "not_selectable"
    assert analyzers.suggest(facts, [ports[1]])["app"] == {"container_port": 8080}


# --- Lecture par l'API ---------------------------------------------------------------------------


def test_lecture_enregistree_sans_contenu_puis_suggestion(api, conn, demo):
    alice = api("alice")
    _fiche(alice)
    pasted = {"source": "pasted", "files": [{"path": "Dockerfile", "content": "FROM nginx:1.27\nEXPOSE 8080\n"}]}
    pv = alice.post(f"{API}/projects/vitrine/repo-profiles/analyze", json=pasted)
    assert pv.status_code == 200, pv.text
    assert pv.json()["simulated"] is False and pv.json()["counts"]["app"] == 1
    assert conn.execute("SELECT count(*) AS n FROM repo_profiles").fetchone()["n"] == 0

    gh = alice.post(f"{API}/projects/vitrine/repo-profiles/analyze", json={"source": "github"})
    assert gh.status_code == 409 and gh.json()["code"] == "github_unavailable"

    rec = alice.post(f"{API}/projects/vitrine/repo-profiles", json={"source": "demo", "demo": "vitrine-node"})
    assert rec.status_code == 200, rec.text
    profile = rec.json()
    assert profile["simulated"] is True and profile["source"] == "demo"
    assert all(set(f) == {"path", "bytes", "lines", "sha256"} for f in profile["files"])
    stored = conn.execute("SELECT files, facts FROM repo_profiles").fetchone()
    assert "change-me" not in json.dumps(stored["files"]) + json.dumps(stored["facts"])

    listing = alice.get(f"{API}/projects/vitrine/repo-profiles").json()
    assert [s["id"] for s in listing["sources"]] == ["pasted", "demo", "github"]
    assert listing["sources"][2]["available"] is False
    assert listing["profiles"][0]["id"] == profile["id"] and "facts" not in listing["profiles"][0]

    chosen = [f["id"] for f in profile["facts"] if f["preselected"]]
    sg = alice.post(f"{API}/projects/vitrine/repo-profiles/{profile['id']}/suggest", json={"facts": chosen})
    assert sg.status_code == 200, sg.text
    body = sg.json()
    assert body["app"]["container_port"] == 3000 and body["app"]["health_path"] == "/healthz"
    assert body["fiche_merged"]["app_kind"] == "web"
    assert {"postgresql", "redis", "smtp"} <= set(body["fiche_merged"]["dependencies"])
    assert body["fiche_version"] == 1

    # La suggestion repasse par l'assistant habituel : validation complète, aucun raccourci.
    definition = {**APP, **body["app"]}
    definition["env"] = [{"name": e["name"], "value": "x"} for e in body["app"]["env"]]
    preview = alice.post(f"{API}/projects/vitrine/apps/preview", json={"slug": "portail", "definition": definition})
    assert preview.status_code == 200, preview.text
    fiche = alice.post(f"{API}/projects/vitrine/context/preview", json={"context": body["fiche_merged"]})
    assert fiche.status_code == 200, fiche.text

    actions = [
        r["action"]
        for r in conn.execute(
            "SELECT action FROM audit_log WHERE action LIKE 'repo.profile.%%' ORDER BY id"
        ).fetchall()
    ]
    assert actions == ["repo.profile.record", "repo.profile.suggest"]

    assert api("david").post(f"{API}/projects/vitrine/repo-profiles", json=pasted).status_code == 403
    assert api("chloe").get(f"{API}/projects/vitrine/repo-profiles/{profile['id']}").status_code == 404
    bad = alice.post(f"{API}/projects/vitrine/repo-profiles/{profile['id']}/suggest", json={"facts": ["f999"]})
    assert bad.status_code == 422 and bad.json()["code"] == "unknown_fact"


# --- Gabarits ------------------------------------------------------------------------------------


def test_gabarit_charge_immuable_et_controle(conn, demo, tmp_path):
    row = conn.execute("SELECT * FROM repo_templates WHERE slug = 'app-conteneur'").fetchone()
    assert row is not None and row["body"]["settings"]["visibility"] == "private"
    shutil.copytree(ROOT / "catalog" / "repos", tmp_path / "repos")
    path = tmp_path / "repos" / "app-conteneur" / "1.0.0" / "repo.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("required_reviews: 1", "required_reviews: 2"))
    with pytest.raises(repos.TemplateInvalid, match="immuable"):
        repos.load_catalog(conn, tmp_path)
    conn.rollback()
    base = repos.check_template(row["body"])
    for patch, message in (
        ({"settings": {**base["settings"], "visibility": "public"}}, "privés"),
        (
            {
                "settings": {
                    **base["settings"],
                    "protection": {**base["settings"]["protection"], "allow_force_pushes": True},
                }
            },
            "interdites",
        ),
        ({"files": [{"path": "x.yml", "content": "[[secret_value]]"}]}, "repère inconnu"),
        ({"files": [{"path": "../x", "content": "x"}]}, "chemin"),
    ):
        with pytest.raises(repos.TemplateInvalid, match=message):
            repos.check_template({**base, **patch})


# --- Organisations autorisées et dossier de dépôts -----------------------------------------------


def _orgs(admin, orgs, expected):
    return admin.post(
        f"{API}/admin/github",
        json={"settings": {"organizations": orgs}, "reason": "Organisations du labo", "expected_version": expected},
    )


def _github_issuer(admin):
    signer = Signer()
    r = admin.post(
        f"{API}/admin/ci/issuers",
        json={
            "slug": "github",
            "definition": {
                "title": "GitHub Actions",
                "issuer": GITHUB,
                "audience": "rackloom-labo",
                "claims": {"repository": "repository", "ref": "ref", "sha": "sha", "workflow": "workflow_ref"},
                "jwks": {"keys": [signer.public]},
            },
            "reason": "CI GitHub",
            "expected_version": 0,
        },
    )
    assert r.status_code == 200, r.text


ENTRY = {
    "name": "vitrine-portail",
    "organization": "equipe",
    "template": "app-conteneur@1.0.0",
    "app": "portail",
    "environment": "dev",
}


def test_organisations_autorisees_reservees_a_l_administrateur(api, demo):
    admin = api("admin")
    assert (
        api("alice").post(f"{API}/admin/github/preview", json={"settings": {"organizations": ["x"]}}).status_code == 403
    )
    bad = admin.post(f"{API}/admin/github/preview", json={"settings": {"organizations": ["-x"]}})
    assert bad.status_code == 422
    pv = admin.post(f"{API}/admin/github/preview", json={"settings": {"organizations": ["equipe", "Labo"]}}).json()
    assert pv["snapshot"] is None and pv["changed"] == 2
    assert _orgs(admin, ["equipe", "Labo"], 0).json()["version"] == 1
    assert _orgs(admin, ["equipe"], 0).status_code == 409
    assert _orgs(admin, ["Labo", "equipe"], 1).json()["code"] == "no_change"
    pv2 = admin.post(f"{API}/admin/github/preview", json={"settings": {"organizations": ["equipe"]}}).json()
    assert pv2["snapshot"]["version"] == 1
    assert [(r["label"], r["change"]) for r in pv2["rows"]] == [
        ("Organisation equipe", "unchanged"),
        ("Organisation Labo", "removed"),
    ]


@pytest.mark.parametrize(
    "patch,code",
    [
        ({"visibility": "public"}, "locked_field"),
        ({"workflow": "on: push"}, "locked_field"),
        ({"organization": "inconnue"}, "organization_not_allowed"),
        ({"template": "app-conteneur@9.9.9"}, "template_unknown"),
        ({"app": "fantome"}, "app_not_defined"),
        ({"name": "Majuscules"}, "invalid_value"),
        ({"environment": "prod-inexistant"}, "invalid_value"),
    ],
)
def test_dossier_refuse_les_valeurs_techniques(api, demo, patch, code):
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    assert _orgs(api("admin"), ["equipe"], 0).status_code == 200
    r = alice.post(
        f"{API}/projects/vitrine/repos/preview", json={"declaration": {"repositories": [{**ENTRY, **patch}]}}
    )
    assert r.status_code == 422 and r.json()["code"] == code, r.text


def _tar(raw):
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(raw))) as tar:
        return {m.name: tar.extractfile(m).read().decode() for m in tar.getmembers()}


def test_dossier_rendu_instantane_archive_et_retour(api, conn, demo):
    admin, alice = api("admin"), api("alice")
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    assert _orgs(admin, ["equipe"], 0).status_code == 200
    decl = {"repositories": [ENTRY]}

    # Sans émetteur GitHub, le rendu bloque avec un motif lisible.
    pv = alice.post(f"{API}/projects/vitrine/repos/preview", json={"declaration": decl}).json()
    assert pv["snapshot"] is None and pv["rows"][0]["change"] == "added"
    assert [b["code"] for b in pv["rendered"][0]["blocked"]] == ["ci_issuer_missing"]
    _github_issuer(admin)
    pv = alice.post(f"{API}/projects/vitrine/repos/preview", json={"declaration": decl}).json()
    rendered = pv["rendered"][0]
    assert rendered["blocked"] == [] and rendered["repository"] == "equipe/vitrine-portail"
    assert rendered["creation"]["available"] is False
    paths = [f["path"] for f in rendered["files"]]
    assert paths == [".github/workflows/rackloom.yml", "rackloom.yaml", "SECURITY.md", ".github/dependabot.yml"]
    workflow = rendered["files"][0]["content"]
    assert "audience=rackloom-labo" in workflow and "/api/v1/ci/apps/portail/deliveries" in workflow
    assert "registry.demo.invalid/vitrine/portail" in workflow and "id-token: write" in workflow
    assert "rlci_" not in workflow and "[[" not in workflow
    settings = {r["key"]: r["value"] for r in rendered["settings"]}
    assert settings["visibility"] == "Privé" and settings["protection.allow_force_pushes"] == "Interdite"
    assert rendered["ci_trust"]["status"] == "missing"
    assert rendered["ci_trust"]["prefill"]["repository"] == "equipe/vitrine-portail"

    r = alice.post(
        f"{API}/projects/vitrine/repos", json={"declaration": decl, "reason": "Dépôt", "expected_version": 0}
    )
    assert r.status_code == 200, r.text
    assert (
        alice.post(
            f"{API}/projects/vitrine/repos", json={"declaration": decl, "reason": "x", "expected_version": 0}
        ).json()["code"]
        == "stale_snapshot"
    )

    # La confiance CI déclarée depuis le préremplissage satisfait le contrôle.
    trust = {"trusts": [{"issuer": "github", **rendered["ci_trust"]["prefill"]}]}
    ok = alice.post(f"{API}/projects/vitrine/ci", json={"declaration": trust, "reason": "CI", "expected_version": 0})
    assert ok.status_code == 200, ok.text
    view = alice.get(f"{API}/projects/vitrine/repos").json()
    assert view["rendered"][0]["ci_trust"]["status"] == "ok"
    assert view["rendered"][0]["digest"] == rendered["digest"]

    a1 = alice.get(f"{API}/projects/vitrine/repos/archive", params={"repository": "equipe/vitrine-portail"})
    a2 = alice.get(f"{API}/projects/vitrine/repos/archive", params={"repository": "EQUIPE/vitrine-portail"})
    assert a1.status_code == 200 and a1.headers["content-type"] == "application/gzip"
    assert a1.content == a2.content
    files = _tar(a1.content)
    assert sorted(files) == sorted(f"vitrine-portail/{p}" for p in paths)
    assert files["vitrine-portail/rackloom.yaml"] == rendered["files"][1]["content"]
    assert alice.get(f"{API}/projects/vitrine/repos/archive", params={"repository": "equipe/x"}).status_code == 404
    assert (
        api("chloe")
        .get(f"{API}/projects/vitrine/repos/archive", params={"repository": "equipe/vitrine-portail"})
        .status_code
        == 404
    )

    # Une fiche modifiée change le rendu (et son empreinte) ; une organisation retirée le bloque.
    r2 = alice.post(
        f"{API}/projects/vitrine/repos",
        json={"declaration": {"repositories": []}, "reason": "Retrait", "expected_version": 1},
    )
    assert r2.status_code == 200
    back = alice.post(
        f"{API}/projects/vitrine/repos/restore", json={"version": 1, "reason": "Retour", "expected_version": 2}
    )
    assert back.status_code == 200 and back.json()["restored_from"] == 1
    hist = alice.get(f"{API}/projects/vitrine/repos").json()
    assert [v["version"] for v in hist["versions"]] == [3, 2, 1]
    v2 = alice.get(f"{API}/projects/vitrine/repos/versions/2").json()
    assert v2["rows"][0]["change"] == "removed"
    assert _orgs(admin, ["autre"], 1).status_code == 200
    blocked = alice.get(f"{API}/projects/vitrine/repos").json()["rendered"][0]["blocked"]
    assert [b["code"] for b in blocked] == ["organization_not_allowed"]
    refused = alice.get(f"{API}/projects/vitrine/repos/archive", params={"repository": "equipe/vitrine-portail"})
    assert refused.status_code == 422 and refused.json()["code"] == "organization_not_allowed"

    assert (
        api("david")
        .post(f"{API}/projects/vitrine/repos", json={"declaration": decl, "reason": "x", "expected_version": 3})
        .status_code
        == 403
    )
    assert api("chloe").get(f"{API}/projects/vitrine/repos").status_code == 404
    actions = {
        r["action"]
        for r in conn.execute("SELECT action FROM audit_log WHERE action LIKE 'repo.dossier.%%'").fetchall()
    }
    assert actions == {"repo.dossier.publish", "repo.dossier.restore", "repo.dossier.export"}
