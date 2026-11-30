"""ADR-0014 : désactivation explicite de la vérification du certificat (vCenter, Ollama externe).

Faux vCenter HTTPS et faux Ollama HTTPS sur 127.0.0.1, CA de test jetable : aucun serveur réel.
Niveau de preuve : testé localement.
"""

from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

from support.vcenter_http import ollama_http_server, vcenter_https_server

API = "/api/v1"


def _audit(conn, action: str) -> list[dict]:
    return conn.execute("SELECT * FROM audit_log WHERE action = %s ORDER BY id", (action,)).fetchall()


def test_vcenter_verification_active_par_defaut(api, demo, tmp_path: Path):
    admin = api("admin")
    assert admin.get(f"{API}/platform/status").json()["vcenter"]["verify_certificate"] is True
    with vcenter_https_server(tmp_path) as srv:
        saved = admin.put(f"{API}/admin/vcenter", json={"url": srv["url"], "username": srv["username"]})
        assert saved.status_code == 200, saved.text
        assert saved.json()["connector"]["verify_certificate"] is True
        # CA non importée : la vérification refuse le certificat, sans repli.
        res = admin.post(f"{API}/admin/vcenter/test").json()
        assert (res["status"], res["code"]) == ("failed", "unknown_ca")


def test_vcenter_desactivation_test_collecte_audit_et_reactivation(api, conn, demo, tmp_path: Path, worker):
    admin = api("admin")
    with vcenter_https_server(tmp_path) as srv:
        off = admin.put(
            f"{API}/admin/vcenter",
            json={"url": srv["url"], "username": srv["username"], "password": srv["password"],
                  "verify_certificate": False},
        )
        assert off.status_code == 200, off.text
        assert off.json()["connector"]["verify_certificate"] is False
        assert off.json()["verify_certificate"] is False
        status = admin.get(f"{API}/platform/status").json()
        assert status["vcenter"]["verify_certificate"] is False

        disabled = _audit(conn, "connector.tls_verification_disabled")
        assert len(disabled) == 1
        assert disabled[0]["targets"]["connector"] == "vcenter" and disabled[0]["targets"]["url"] == srv["url"]

        # Réenregistrer sans le champ conserve le choix et n'ajoute pas d'entrée d'audit.
        kept = admin.put(f"{API}/admin/vcenter", json={"url": srv["url"], "username": srv["username"]})
        assert kept.json()["connector"]["verify_certificate"] is False
        assert len(_audit(conn, "connector.tls_verification_disabled")) == 1

        res = admin.post(f"{API}/admin/vcenter/test").json()
        assert res["status"] == "ok" and res["tls_verified"] is False, res
        assert "SANS vérification" in res["message"]
        assert len(res["certificate_sha256"].split(":")) == 32
        test_audit = _audit(conn, "connector.test")[-1]
        assert test_audit["targets"]["tls_verified"] is False

        job_id = UUID(admin.post(f"{API}/admin/vcenter/collect").json()["collection"]["id"])
        assert worker.drain(kinds=["inventory_refresh"]) == ["inventory_refresh"]
        job = conn.execute("SELECT * FROM jobs WHERE id = %s", (job_id,)).fetchone()
        assert job["state"] == "succeeded", job["result"]
        assert job["result"]["tls_verified"] is False and "NON vérifié" in job["result"]["message"]
        assert "POST /api/session" in srv["calls"]

        on = admin.put(f"{API}/admin/vcenter",
                       json={"url": srv["url"], "username": srv["username"], "verify_certificate": True})
        assert on.json()["connector"]["verify_certificate"] is True
        assert len(_audit(conn, "connector.tls_verification_enabled")) == 1
        res = admin.post(f"{API}/admin/vcenter/test").json()
        assert (res["status"], res["code"]) == ("failed", "unknown_ca")

        # Avec la CA importée, la vérification complète réussit.
        admin.put(f"{API}/admin/vcenter", json={"url": srv["url"], "username": srv["username"],
                                                 "ca_pem": srv["ca_pem"]})
        res = admin.post(f"{API}/admin/vcenter/test").json()
        assert res["status"] == "ok" and res["tls_verified"] is True

    dump = json.dumps([r["targets"] for r in conn.execute("SELECT targets FROM audit_log").fetchall()])
    assert srv["password"] not in dump


def test_vcenter_champ_strict_reauth_et_droits(api, demo):
    admin = api("admin")
    for value in ("false", 0, None.__class__.__name__):
        r = admin.put(f"{API}/admin/vcenter",
                      json={"url": "https://vc.test.invalid", "username": "x", "verify_certificate": value})
        assert (r.status_code, r.json()["field"]) == (422, "/verify_certificate"), r.text
    # Les autres noms restent refusés : seul `verify_certificate`, sur cet écran, existe.
    for field in ("insecure", "tls_verify", "skip_tls_verify"):
        r = admin.put(f"{API}/admin/vcenter", json={"url": "https://vc.test.invalid", "username": "x", field: True})
        assert r.status_code == 422 and r.json()["code"] == "unknown_field"

    assert api("alice").put(f"{API}/admin/vcenter", json={"url": "https://vc.test.invalid", "username": "x",
                                                           "verify_certificate": False}).status_code == 403
    client = api()
    from conftest import DEMO_PASSWORD

    r = client.post("/api/v1/auth/login", json={"email": "admin@demo.invalid", "password": DEMO_PASSWORD})
    client.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    refused = client.put(f"{API}/admin/vcenter",
                         json={"url": "https://vc.test.invalid", "username": "x", "verify_certificate": False})
    assert refused.status_code == 403 and refused.json()["code"] == "reauth_required"


def test_ollama_https_desactivation_et_chat(api, conn, demo, tmp_path: Path):
    from rackloom import chat

    admin = api("admin")
    content = chat._turn("Je propose le serveur web.", patch=[{"path": "/service/template", "value": "ubuntu-web"}])
    with ollama_http_server(content, tls_dir=tmp_path) as srv:
        saved = admin.put(f"{API}/admin/ollama", json={"url": srv["url"], "model": "qwen2.5:7b"})
        assert saved.status_code == 200 and saved.json()["verify_certificate"] is True
        res = admin.post(f"{API}/admin/ollama/test").json()
        assert (res["status"], res["code"]) == ("failed", "tls_untrusted")

        off = admin.put(f"{API}/admin/ollama",
                        json={"url": srv["url"], "model": "qwen2.5:7b", "verify_certificate": False})
        assert off.status_code == 200 and off.json()["verify_certificate"] is False
        assert admin.get(f"{API}/platform/status").json()["assistant"]["ollama_verify_certificate"] is False
        assert len(_audit(conn, "connector.tls_verification_disabled")) == 1
        res = admin.post(f"{API}/admin/ollama/test").json()
        assert res["status"] == "ok" and res["tls_verified"] is False and "NON vérifié" in res["message"]

        assert admin.put(f"{API}/admin/assistant", json={"adapter": "ollama", "scenario": "nominal"}).status_code == 200
        alice = api("alice")
        conv = alice.post(f"{API}/projects/vitrine/conversations", json={}).json()["id"]
        turn = alice.post(f"{API}/conversations/{conv}/messages", json={"message": "Une VM Ubuntu de test"})
        assert turn.status_code == 200 and turn.json()["adapter"] == "ollama", turn.text

        on = admin.put(f"{API}/admin/ollama", json={"url": srv["url"], "model": "qwen2.5:7b",
                                                     "verify_certificate": True, "ca_pem": srv["ca_pem"]})
        assert on.json()["verify_certificate"] is True
        assert len(_audit(conn, "connector.tls_verification_enabled")) == 1
        res = admin.post(f"{API}/admin/ollama/test").json()
        assert res["status"] == "ok" and res["tls_verified"] is True


def test_ollama_http_refuse_la_desactivation(api, demo):
    admin = api("admin")
    r = admin.put(f"{API}/admin/ollama",
                  json={"url": "http://ia.test.invalid", "model": "llama3.1:8b", "verify_certificate": False})
    assert (r.status_code, r.json()["field"]) == (422, "/verify_certificate")
    ok = admin.put(f"{API}/admin/ollama", json={"url": "http://ia.test.invalid", "model": "llama3.1:8b"})
    assert ok.json()["verify_certificate"] is True
    assert admin.get(f"{API}/platform/status").json()["assistant"]["ollama_verify_certificate"] is True


def test_ollama_liste_des_modeles(api, conn, demo):
    admin = api("admin")
    early = admin.post(f"{API}/admin/ollama/models").json()
    assert (early["status"], early["code"]) == ("failed", "not_configured")
    with ollama_http_server(models=["qwen2.5:7b", "llama3.1:8b"]) as srv:
        # L'adresse s'enregistre sans modèle ; le modèle se choisit ensuite dans la liste.
        saved = admin.put(f"{API}/admin/ollama", json={"url": srv["url"]})
        assert saved.status_code == 200, saved.text
        assert saved.json()["model"] is None
        listed = admin.post(f"{API}/admin/ollama/models").json()
        assert listed["status"] == "ok" and listed["models"] == ["llama3.1:8b", "qwen2.5:7b"]
        row = conn.execute("SELECT last_test_result FROM connectors WHERE slug = 'ollama'").fetchone()
        assert row["last_test_result"] is None
        picked = admin.put(f"{API}/admin/ollama", json={"url": srv["url"], "model": "qwen2.5:7b"})
        assert picked.json()["model"] == "qwen2.5:7b"
    with ollama_http_server(models=[]) as srv:
        admin.put(f"{API}/admin/ollama", json={"url": srv["url"]})
        empty = admin.post(f"{API}/admin/ollama/models").json()
        assert (empty["status"], empty["code"], empty["models"]) == ("failed", "no_models", [])
    admin.put(f"{API}/admin/ollama", json={"url": "http://127.0.0.1:9"})
    down = admin.post(f"{API}/admin/ollama/models").json()
    assert (down["status"], down["code"]) == ("failed", "unreachable")
    assert api("alice").post(f"{API}/admin/ollama/models").status_code == 403
