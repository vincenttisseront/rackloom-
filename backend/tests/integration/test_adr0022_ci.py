"""ADR-0022, vague 4 : CI sans secret long (DP13) et porte de qualité (DP16).

Niveau de preuve : testé localement (PostgreSQL éphémère, émetteur OIDC de test signé avec une
clé générée à la volée). Aucun fournisseur de CI réel, aucune source d'analyse réelle.
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from authlib.jose import JsonWebKey, JsonWebToken
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from test_adr0022_apps import APP, IMAGE, _fiche, _plant_host, _publish

API = "/api/v1"
ISSUER = "https://ci.demo.invalid"
NEW_IMAGE = "registry.demo.invalid/vitrine/portail:1.5.0@sha256:" + "b" * 64


class Signer:
    def __init__(self, kid: str = "k1") -> None:
        self.kid = kid
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.private = key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        pub = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        self.public = JsonWebKey.import_key(pub, {"kty": "RSA", "kid": kid, "use": "sig", "alg": "RS256"}).as_dict()

    def token(self, **overrides) -> str:
        now = int(time.time())
        claims = {
            "iss": ISSUER,
            "aud": "rackloom",
            "iat": now,
            "nbf": now,
            "exp": now + 300,
            "jti": str(uuid.uuid4()),
            "repository": "equipe/vitrine-portail",
            "ref": "refs/heads/main",
            "sha": "c" * 40,
            "workflow_ref": "equipe/vitrine-portail/.github/workflows/build.yml@refs/heads/main",
        }
        claims.update(overrides)
        claims = {k: v for k, v in claims.items() if v is not None}
        return JsonWebToken(["RS256"]).encode({"alg": "RS256", "kid": self.kid}, claims, self.private).decode()


def _issuer_def(signer: Signer, **over):
    return {
        "title": "CI de démonstration",
        "issuer": ISSUER,
        "audience": "rackloom",
        "claims": {"repository": "repository", "ref": "ref", "sha": "sha", "workflow": "workflow_ref"},
        "jwks": {"keys": [signer.public]},
        **over,
    }


def _declare_issuer(admin, signer: Signer, expected: int = 0):
    r = admin.post(
        f"{API}/admin/ci/issuers",
        json={
            "slug": "ci-demo",
            "definition": _issuer_def(signer),
            "reason": "CI du labo",
            "expected_version": expected,
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


TRUST = {
    "trusts": [
        {
            "issuer": "ci-demo",
            "repository": "equipe/vitrine-portail",
            "refs": ["refs/heads/main", "refs/tags/v*"],
            "environments": ["dev"],
            "apps": ["portail"],
        }
    ]
}


def _setup(api, conn, demo, signer):
    host = _plant_host(conn, demo)
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    assert (
        alice.put(f"{API}/projects/vitrine/apps/portail/secrets/DB_PASSWORD", json={"value": "x-test"}).status_code
        == 200
    )
    _declare_issuer(api("admin"), signer)
    r = alice.post(f"{API}/projects/vitrine/ci", json={"declaration": TRUST, "reason": "CI", "expected_version": 0})
    assert r.status_code == 200, r.text
    return host, alice


def _exchange(client, token, project="vitrine"):
    return client.post(f"{API}/ci/oidc/exchange", json={"project": project, "token": token})


# --- Émetteurs ----------------------------------------------------------------------------------


def test_emetteur_cles_publiques_seulement_et_instantane(api, demo):
    signer = Signer()
    admin = api("admin")
    assert (
        api("alice").post(f"{API}/admin/ci/issuers/preview", json={"slug": "ci-demo", "definition": {}}).status_code
        == 403
    )
    private = dict(signer.public, d="AAAA")
    bad = admin.post(
        f"{API}/admin/ci/issuers/preview",
        json={"slug": "ci-demo", "definition": _issuer_def(signer, jwks={"keys": [private]})},
    )
    assert bad.status_code == 422 and bad.json()["code"] == "private_key_refused"
    http = admin.post(
        f"{API}/admin/ci/issuers/preview",
        json={"slug": "ci-demo", "definition": _issuer_def(signer, issuer="http://x.invalid")},
    )
    assert http.status_code == 422 and http.json()["field"] == "/definition/issuer"
    first = admin.post(f"{API}/admin/ci/issuers/preview", json={"slug": "ci-demo", "definition": _issuer_def(signer)})
    assert first.json()["snapshot"] is None and first.json()["changed"] > 0
    v1 = _declare_issuer(admin, signer)
    assert v1["version"] == 1 and v1["keys"][0]["kid"] == "k1"

    # Rotation : l'instantané de la version en vigueur est figé dans la comparaison.
    other = Signer("k2")
    rotated = _issuer_def(signer, jwks={"keys": [signer.public, other.public]})
    pv = admin.post(f"{API}/admin/ci/issuers/preview", json={"slug": "ci-demo", "definition": rotated}).json()
    assert pv["snapshot"]["version"] == 1
    assert {r["field"]: r["change"] for r in pv["rows"]}["key.k2"] == "added"
    stale = admin.post(
        f"{API}/admin/ci/issuers",
        json={"slug": "ci-demo", "definition": rotated, "reason": "Rotation", "expected_version": 0},
    )
    assert stale.status_code == 409 and stale.json()["code"] == "stale_snapshot"
    ok = admin.post(
        f"{API}/admin/ci/issuers",
        json={"slug": "ci-demo", "definition": rotated, "reason": "Rotation", "expected_version": 1},
    )
    assert ok.status_code == 200 and ok.json()["version"] == 2


# --- Confiance CI du projet ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("patch", "code", "field"),
    [
        ({"token": "x"}, "locked_field", "/declaration/trusts/0/token"),
        ({"issuer": "inconnu"}, "issuer_unknown", "/declaration/trusts/0/issuer"),
        ({"refs": ["refs/heads/*"]}, "invalid_value", "/declaration/trusts/0/refs/0"),
        ({"refs": ["refs/heads/ma*in"]}, "invalid_value", "/declaration/trusts/0/refs/0"),
        ({"environments": []}, "invalid_value", "/declaration/trusts/0/environments"),
        ({"apps": ["absente"]}, "invalid_value", "/declaration/trusts/0/apps/0"),
    ],
)
def test_confiance_refuse_technique_et_portee_implicite(api, conn, demo, patch, code, field):
    signer = Signer()
    _plant_host(conn, demo)
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    _declare_issuer(api("admin"), signer)
    trust = {"trusts": [{**TRUST["trusts"][0], **patch}]}
    r = alice.post(f"{API}/projects/vitrine/ci/preview", json={"declaration": trust})
    assert r.status_code == 422, r.text
    assert (r.json()["code"], r.json()["field"]) == (code, field)


def test_confiance_versions_instantane_et_perimetre(api, conn, demo, worker_env):
    signer = Signer()
    _host, alice = _setup(api, conn, demo, signer)
    wider = {"trusts": [{**TRUST["trusts"][0], "environments": ["dev", "prod"]}]}
    pv = alice.post(f"{API}/projects/vitrine/ci/preview", json={"declaration": wider}).json()
    assert pv["snapshot"]["version"] == 1 and pv["changed"] == 1
    r = alice.post(f"{API}/projects/vitrine/ci", json={"declaration": wider, "reason": "Prod", "expected_version": 1})
    assert r.status_code == 200 and r.json()["version"] == 2
    back = alice.post(
        f"{API}/projects/vitrine/ci/restore", json={"version": 1, "reason": "Retour", "expected_version": 2}
    )
    assert back.status_code == 200 and back.json()["restored_from"] == 1
    view = alice.get(f"{API}/projects/vitrine/ci").json()
    assert [v["version"] for v in view["versions"]] == [3, 2, 1]
    assert view["current"]["trusts"][0]["environments"] == ["dev"]
    assert "id-token: write" in view["workflow_example"] and "rlci_" not in view["workflow_example"]
    assert (
        api("david")
        .post(f"{API}/projects/vitrine/ci", json={"declaration": TRUST, "reason": "x", "expected_version": 3})
        .status_code
        == 403
    )
    assert api("chloe").get(f"{API}/projects/vitrine/ci").status_code == 404


# --- Échange et livraison -----------------------------------------------------------------------


def test_echange_refuse_sans_dire_pourquoi_et_consigne_le_motif(api, conn, demo, worker_env):
    signer = Signer()
    _setup(api, conn, demo, signer)
    anon = api()
    intruder = Signer()  # même kid, autre clé : signature invalide
    now = int(time.time())
    cases = {
        "audience_mismatch": signer.token(aud="autre"),
        "expired": signer.token(iat=now - 900, nbf=now - 900, exp=now - 600),
        "issuer_unknown": signer.token(iss="https://autre.demo.invalid"),
        "signature_invalid": intruder.token(),
        "repository_not_trusted": signer.token(repository="equipe/autre"),
        "ref_not_trusted": signer.token(ref="refs/heads/feature-x"),
        "lifetime_too_long": signer.token(exp=now + 7200),
        "jti_missing": signer.token(jti=None),
    }
    for code, token in cases.items():
        r = _exchange(anon, token)
        assert r.status_code == 401, (code, r.text)
        assert r.json() == {"code": "ci_token_refused", "message": "jeton CI refusé"}
    replay = signer.token()
    assert _exchange(anon, replay).status_code == 200
    assert _exchange(anon, replay).status_code == 401
    assert _exchange(anon, signer.token(), project="compta").status_code == 401
    codes = [
        r["code"] for r in conn.execute("SELECT code FROM ci_attempts WHERE outcome = 'refused' ORDER BY created_at")
    ]
    for code in [*cases, "jti_replayed", "no_trust"]:
        assert code in codes, code
    refusals = api("alice").get(f"{API}/projects/vitrine/ci").json()["activity"]["refusals"]
    assert {r["code"] for r in refusals} >= {"ref_not_trusted", "jti_replayed", "repository_not_trusted"}
    # Un refus pour un autre projet n'apparaît pas dans celui-ci.
    assert all(r["code"] != "no_trust" for r in refusals)


def test_livraison_proposee_par_la_ci_puis_approuvee_par_une_personne(api, conn, demo, worker):
    signer = Signer()
    _host, alice = _setup(api, conn, demo, signer)
    anon = api()
    tag = signer.token(ref="refs/tags/v1.5.0")
    session = _exchange(anon, tag)
    assert session.status_code == 200, session.text
    body = session.json()
    assert body["environments"] == ["dev"] and body["apps"] == ["portail"]
    bearer = {"Authorization": f"Bearer {body['access_token']}"}

    # La session ne vaut que sur la route de livraison : aucune autre lecture ni écriture.
    assert anon.get(f"{API}/projects/vitrine/apps", headers=bearer).status_code == 401
    out_of_scope = anon.post(
        f"{API}/ci/apps/portail/deliveries", headers=bearer, json={"environment": "prod", "image": NEW_IMAGE}
    )
    assert out_of_scope.status_code == 403 and out_of_scope.json()["code"] == "ci_scope_refused"
    technical = anon.post(
        f"{API}/ci/apps/portail/deliveries",
        headers=bearer,
        json={"environment": "dev", "image": NEW_IMAGE, "exposure": "public"},
    )
    assert technical.status_code == 422 and technical.json()["code"] == "locked_field"

    d = anon.post(f"{API}/ci/apps/portail/deliveries", headers=bearer, json={"environment": "dev", "image": NEW_IMAGE})
    assert d.status_code == 200, d.text
    delivery = d.json()
    assert delivery["app_version"] == 2 and delivery["new_version"] is True and delivery["state"] == "plan_ready"
    change = alice.get(f"{API}/changes/{delivery['change_id']}").json()
    assert change["state"] == "plan_ready"
    version = alice.get(f"{API}/projects/vitrine/apps/portail/versions/2").json()
    assert version["version"]["definition"]["image"] == NEW_IMAGE
    assert "CI equipe/vitrine-portail@refs/tags/v1.5.0" in version["version"]["reason"]

    # La session CI ne peut pas approuver ; une personne habilitée le fait.
    plan = change["plan"]
    approve = anon.post(
        f"{API}/changes/{delivery['change_id']}/approvals",
        headers=bearer,
        json={"decision": "approved", "plan_id": plan["id"], "bundle_digest": plan["bundle_digest"]},
    )
    assert approve.status_code == 401
    ok = api("bruno").post(
        f"{API}/changes/{delivery['change_id']}/approvals",
        json={"decision": "approved", "plan_id": plan["id"], "bundle_digest": plan["bundle_digest"]},
    )
    assert ok.status_code == 200, ok.text
    worker.drain(kinds=["app_deploy"])
    assert alice.get(f"{API}/changes/{delivery['change_id']}").json()["state"] == "succeeded"

    activity = alice.get(f"{API}/projects/vitrine/ci").json()["activity"]["sessions"][0]
    assert activity["deliveries"] == 1 and activity["ref"] == "refs/tags/v1.5.0" and activity["sha"] == "c" * 12
    actions = {r["action"] for r in conn.execute("SELECT action FROM audit_log WHERE action LIKE 'ci.%%'")}
    assert {"ci.oidc.exchange", "ci.delivery.create"} <= actions

    # Session expirée : refusée.
    conn.execute("UPDATE ci_sessions SET expires_at = now() - interval '1 minute'")
    conn.commit()
    late = anon.post(f"{API}/ci/apps/portail/deliveries", headers=bearer, json={"environment": "dev", "image": IMAGE})
    assert late.status_code == 401 and late.json()["code"] == "ci_session_invalid"


# --- Porte de qualité ---------------------------------------------------------------------------


def _source(api):
    r = api("admin").post(
        f"{API}/admin/quality/sources", json={"slug": "scanoria", "title": "Scanoria", "reason": "Analyse des images"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["token"].startswith("rlq_")
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _verdict(api, headers, image=IMAGE, verdict="pass", **counts):
    return api().post(
        f"{API}/quality/verdicts",
        headers=headers,
        json={
            "image": image,
            "verdict": verdict,
            "counts": {"critical": 0, "high": 0, "medium": 2, "low": 5, **counts},
            "scanned_at": datetime.now(UTC).isoformat(),
            "report_ref": "SCAN-2026-0042",
        },
    )


def _require_gate(api, demo, **gate):
    dev = demo.env("vitrine", "dev")
    r = api("admin").post(
        f"{API}/admin/environments/{dev['id']}/containers",
        json={
            "allowed_registries": ["registry.demo.invalid"],
            "quality_gate": {"required": True, **gate},
            "reason": "Porte de qualité",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["quality_gate"]["required"] is True


def test_verdict_strict_et_source_revocable(api, demo):
    headers = _source(api)
    assert api("alice").get(f"{API}/admin/ci").status_code == 403
    assert _verdict(api, {"Authorization": "Bearer rlq_faux"}).status_code == 401
    bad = api().post(f"{API}/quality/verdicts", headers=headers, json={"image": IMAGE, "verdict": "pass", "url": "x"})
    assert bad.status_code == 422 and bad.json()["code"] == "unknown_field"
    unpinned = _verdict(api, headers, image="registry.demo.invalid/vitrine/portail:1.4.2")
    assert unpinned.status_code == 422 and unpinned.json()["code"] == "image_not_pinned"
    link = api().post(
        f"{API}/quality/verdicts",
        headers=headers,
        json={
            "image": IMAGE,
            "verdict": "pass",
            "counts": {},
            "scanned_at": datetime.now(UTC).isoformat(),
            "report_ref": "https://x.invalid/r",
        },
    )
    assert link.status_code == 422 and link.json()["field"] == "/report_ref"
    future = api().post(
        f"{API}/quality/verdicts",
        headers=headers,
        json={
            "image": IMAGE,
            "verdict": "pass",
            "counts": {},
            "scanned_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
    )
    assert future.status_code == 422
    assert _verdict(api, headers).status_code == 200
    sources = api("admin").get(f"{API}/admin/ci").json()["sources"]
    assert sources[0]["verdicts"] == 1 and "token" not in sources[0]
    rv = api("admin").post(f"{API}/admin/quality/sources/scanoria/revoke", json={"reason": "Fin du contrat"})
    assert rv.status_code == 200
    assert _verdict(api, headers).status_code == 401


def test_porte_de_qualite_bloque_puis_admission_revérifie(api, conn, demo, worker):
    _plant_host(conn, demo)
    alice = api("alice")
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    assert (
        alice.put(f"{API}/projects/vitrine/apps/portail/secrets/DB_PASSWORD", json={"value": "x-test"}).status_code
        == 200
    )
    headers = _source(api)

    # Porte non exigée : le statut est montré, rien n'est bloqué.
    pv = alice.post(f"{API}/projects/vitrine/apps/portail/release-preview", json={"environment": "dev"}).json()
    assert pv["quality"]["required"] is False and pv["quality"]["status"] == "missing" and pv["blocked"] == []

    _require_gate(api, demo, max_high=1)
    pv = alice.post(f"{API}/projects/vitrine/apps/portail/release-preview", json={"environment": "dev"}).json()
    assert [b["code"] for b in pv["blocked"]] == ["quality_verdict_missing"]
    assert _verdict(api, headers, high=2).status_code == 200
    pv = alice.post(f"{API}/projects/vitrine/apps/portail/release-preview", json={"environment": "dev"}).json()
    assert [b["code"] for b in pv["blocked"]] == ["quality_gate_failed"] and "2 haute(s)" in pv["blocked"][0]["message"]
    assert _verdict(api, headers, high=1).status_code == 200
    pv = alice.post(f"{API}/projects/vitrine/apps/portail/release-preview", json={"environment": "dev"}).json()
    assert pv["blocked"] == [] and pv["quality"]["status"] == "pass"
    r = alice.post(
        f"{API}/projects/vitrine/apps/portail/releases",
        json={"environment": "dev", "reason": "Mise en service", "expected_digest": pv["digest"]},
    )
    assert r.status_code == 200, r.text
    change_id = r.json()["change_id"]
    change = alice.get(f"{API}/changes/{change_id}").json()
    alice.post(f"{API}/changes/{change_id}/submit", json={"revision_no": change["revision"]["revision_no"]})
    plan = alice.get(f"{API}/changes/{change_id}").json()["plan"]
    ok = api("bruno").post(
        f"{API}/changes/{change_id}/approvals",
        json={"decision": "approved", "plan_id": plan["id"], "bundle_digest": plan["bundle_digest"]},
    )
    assert ok.status_code == 200, ok.text

    # Un verdict non conforme arrive après l'approbation : R150 refuse au démarrage du job.
    assert _verdict(api, headers, verdict="fail", critical=1).status_code == 200
    worker.drain(kinds=["app_deploy"])
    job = conn.execute(
        "SELECT state, blocked_reason FROM jobs WHERE change_id = %s AND kind = 'app_deploy'", (change_id,)
    ).fetchone()
    assert (job["state"], job["blocked_reason"]) == ("blocked", "quality_gate_failed")
    assert alice.get(f"{API}/changes/{change_id}").json()["state"] == "blocked"

    quality = alice.get(f"{API}/projects/vitrine/apps/portail/quality").json()
    assert quality["versions"][0]["verdict"]["verdict"] == "fail"
    assert {g["environment"]: g["gate"]["status"] for g in quality["gates"]}["dev"] == "failed"
    assert len(quality["history"]) == 3
    assert api("chloe").get(f"{API}/projects/vitrine/apps/portail/quality").status_code == 404
