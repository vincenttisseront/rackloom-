"""Écrans guidés : vCenter (configuration, test TLS, collecte réelle par le worker) et Ollama externe.

Niveau de preuve : testé localement contre un faux vCenter HTTPS et un faux Ollama HTTP (127.0.0.1).
Aucun vCenter ni modèle réel.
"""

from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

from rackloom import chat, egress, secrets
from support.vcenter_http import ollama_http_server, vcenter_https_server

API = "/api/v1"


def test_vcenter_configure_collecte_et_secret_jamais_renvoye(api, conn, demo, tmp_path: Path, worker):
    admin = api("admin")
    assert admin.get(f"{API}/admin/vcenter").json()["configured"] is False
    status = admin.get(f"{API}/platform/status").json()
    assert status["vcenter"] == {"configured": False, "credentials": False, "last_test": None, "mode": None,
                                "verify_certificate": True}

    with vcenter_https_server(tmp_path) as srv:
        saved = admin.put(
            f"{API}/admin/vcenter",
            json={"url": srv["url"], "username": srv["username"], "password": srv["password"],
                  "ca_pem": srv["ca_pem"]},
        )
        assert saved.status_code == 200, saved.text
        body = saved.json()
        assert body["configured"] is True and body["credentials"] is True
        assert body["connector"]["password"] == "défini"
        assert body["connector"]["ca_imported"] is True
        assert srv["password"] not in saved.text and "ca_pem" not in json.dumps(body["connector"])
        row = conn.execute("SELECT * FROM connectors WHERE slug = 'vcenter'").fetchone()
        assert row["mode"] == "real" and srv["password"] not in json.dumps(row["config"])
        assert secrets.exists(conn, row["secret_refs"]["password"])
        assert row["capabilities"]["inventory"]["mode"] == "real"

        tested = admin.post(f"{API}/admin/vcenter/test")
        assert tested.status_code == 200, tested.text
        assert tested.json()["status"] == "ok"

        queued = admin.post(f"{API}/admin/vcenter/collect")
        assert queued.status_code == 200, queued.text
        job_id = UUID(queued.json()["collection"]["id"])
        # Une seconde demande pendant que la première est en file renvoie la même collecte.
        again = admin.post(f"{API}/admin/vcenter/collect")
        assert again.json()["collection"]["id"] == str(job_id)

        assert worker.drain(kinds=["inventory_refresh"]) == ["inventory_refresh"]
        job = conn.execute("SELECT * FROM jobs WHERE id = %s", (job_id,)).fetchone()
        assert job["state"] == "succeeded", job["result"]
        assert job["class"] == "read"
        assert job["result"]["counts"] == {
            "cluster": 1, "datacenter": 1, "datastore": 1, "folder": 1, "host": 1, "network": 1, "vm": 1,
        }
        assert "POST /api/session" in srv["calls"] and "DELETE /api/session" in srv["calls"]

    view = admin.get(f"{API}/admin/vcenter").json()
    assert view["inventory"]["item_count"] == 7 and view["inventory"]["stale"] is False
    assert view["collection"]["state"] == "succeeded"
    status = admin.get(f"{API}/platform/status").json()
    assert status["inventory"]["connector_mode"] == "real"
    assert status["vcenter"]["configured"] is True and status["vcenter"]["last_test"] == "ok"
    vm = conn.execute("SELECT * FROM inventory_items WHERE kind = 'vm' AND stable_id = 'vm-20'").fetchone()
    assert vm["attributes"]["power"] == "poweredOn" and vm["attributes"]["memory_mb"] == 4096
    # Le mot de passe n'apparaît ni dans le résultat du job, ni dans les événements, ni dans l'audit.
    for table, column in (("jobs", "result"), ("events", "data"), ("audit_log", "targets")):
        dump = json.dumps([r[column] for r in conn.execute(f"SELECT {column} FROM {table}").fetchall()])  # noqa: S608
        assert "vc-secret-fixture-42" not in dump


def test_vcenter_identifiants_refuses_message_lisible(api, conn, demo, tmp_path: Path, worker):
    admin = api("admin")
    with vcenter_https_server(tmp_path) as srv:
        assert admin.put(
            f"{API}/admin/vcenter",
            json={"url": srv["url"], "username": srv["username"], "password": "faux", "ca_pem": srv["ca_pem"]},
        ).status_code == 200
        job_id = admin.post(f"{API}/admin/vcenter/collect").json()["collection"]["id"]
        worker.drain(kinds=["inventory_refresh"])
    job = conn.execute("SELECT * FROM jobs WHERE id = %s", (UUID(job_id),)).fetchone()
    assert job["state"] == "failed" and job["result"]["error"] == "unauthorized"
    view = admin.get(f"{API}/admin/vcenter").json()
    assert "identifiants refusés" in view["collection"]["message"]
    assert "identifiants refusés" in view["inventory"]["last_error"]["message"]
    assert view["inventory"]["observed_at"] is None


def test_vcenter_validation_et_ca_conservee(api, conn, demo, tmp_path: Path, worker_env):
    admin = api("admin")
    bad = admin.put(f"{API}/admin/vcenter", json={"url": "http://vc.test.invalid", "username": "x"})
    assert bad.status_code == 422 and bad.json()["field"] == "/url"
    skip = admin.put(f"{API}/admin/vcenter", json={"url": "https://vc.test.invalid", "username": "x",
                                                    "insecure": True})
    assert skip.status_code == 422 and skip.json()["code"] == "unknown_field"
    with vcenter_https_server(tmp_path) as srv:
        first = admin.put(f"{API}/admin/vcenter", json={"url": srv["url"], "username": "a", "ca_pem": srv["ca_pem"]})
        assert first.json()["connector"]["ca_imported"] is True
        # Réenregistrer sans CA ni mot de passe garde la CA importée.
        second = admin.put(f"{API}/admin/vcenter", json={"url": srv["url"], "username": "b"})
        assert second.status_code == 200
        assert second.json()["connector"]["ca_imported"] is True
        assert second.json()["connector"]["username"] == "b"
        assert second.json()["credentials"] is False
        missing = admin.post(f"{API}/admin/vcenter/collect")
        assert missing.status_code == 409 and missing.json()["code"] == "credentials_missing"


def test_vcenter_reauth_et_droits(api, demo):
    alice = api("alice")
    assert alice.get(f"{API}/admin/vcenter").status_code == 403
    client = api()
    from conftest import DEMO_PASSWORD

    r = client.post("/api/v1/auth/login", json={"email": "admin@demo.invalid", "password": DEMO_PASSWORD})
    client.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    refused = client.put(f"{API}/admin/vcenter", json={"url": "https://vc.test.invalid", "username": "x"})
    assert refused.status_code == 403 and refused.json()["code"] == "reauth_required"


def test_ollama_externe_configure_teste_active(api, conn, demo):
    admin = api("admin")
    early = admin.put(f"{API}/admin/assistant", json={"adapter": "ollama", "scenario": "nominal"})
    assert early.status_code == 409 and early.json()["code"] == "ollama_not_configured"

    content = chat._turn("Je propose le serveur web.", patch=[{"path": "/service/template", "value": "ubuntu-web"}])
    with ollama_http_server(content) as srv:
        saved = admin.put(f"{API}/admin/ollama", json={"url": srv["url"], "model": "qwen2.5:7b"})
        assert saved.status_code == 200, saved.text
        assert saved.json()["ollama_configured"] is True and saved.json()["unencrypted"] is True

        tested = admin.post(f"{API}/admin/ollama/test").json()
        assert tested["status"] == "ok" and tested["model_present"] is True
        assert "llama3.1:8b" in tested["models"]

        missing = admin.put(f"{API}/admin/ollama", json={"url": srv["url"], "model": "mistral:7b"})
        assert missing.status_code == 200
        res = admin.post(f"{API}/admin/ollama/test").json()
        assert res["status"] == "failed" and res["code"] == "model_missing" and "ollama pull" in res["message"]
        admin.put(f"{API}/admin/ollama", json={"url": srv["url"], "model": "qwen2.5:7b"})

        on = admin.put(f"{API}/admin/assistant", json={"adapter": "ollama", "scenario": "nominal"})
        assert on.status_code == 200, on.text
        alice = api("alice")
        conv = alice.post(f"{API}/projects/vitrine/conversations", json={}).json()["id"]
        turn = alice.post(f"{API}/conversations/{conv}/messages", json={"message": "Une VM Ubuntu de test"})
        assert turn.status_code == 200, turn.text
        assert turn.json()["status"] == "ok" and turn.json()["adapter"] == "ollama"
        assert srv["chats"] and srv["chats"][0]["model"] == "qwen2.5:7b"

    status = admin.get(f"{API}/platform/status").json()
    assert status["assistant"]["adapter"] == "ollama"
    assert status["assistant"]["ollama_configured"] is True and status["assistant"]["model"] == "qwen2.5:7b"


def test_ollama_refus(api, demo):
    admin = api("admin")
    for url, code in (
        ("ftp://ia.test.invalid", "invalid_config"),
        ("http://user:pw@ia.test.invalid:11434", "invalid_config"),
        ("http://ia.test.invalid:11434/api", "invalid_config"),
        ("https://ollama.com", "cloud_refused"),
    ):
        r = admin.put(f"{API}/admin/ollama", json={"url": url, "model": "llama3.1:8b"})
        assert r.status_code == 422 and r.json()["code"] == code, (url, r.text)
    bad_model = admin.put(f"{API}/admin/ollama", json={"url": "http://ia.test.invalid", "model": "http://x"})
    assert bad_model.status_code == 422 and bad_model.json()["code"] == "invalid_model"
    down = admin.put(f"{API}/admin/ollama", json={"url": "http://127.0.0.1:9", "model": "llama3.1:8b"})
    assert down.status_code == 200
    res = admin.post(f"{API}/admin/ollama/test").json()
    assert res["status"] == "failed" and res["code"] == "unreachable"


def test_liste_du_relais_de_sortie(api, conn, demo, tmp_path: Path, monkeypatch):
    from rackloom.config import get_settings

    allow = tmp_path / "egress" / "allow.json"
    monkeypatch.setenv("RACKLOOM_EGRESS_ALLOW_FILE", str(allow))
    get_settings.cache_clear()
    admin = api("admin")
    saved = admin.put(f"{API}/admin/ollama", json={"url": "http://ia.test.invalid", "model": "llama3.1:8b"})
    assert saved.status_code == 200, saved.text
    entries = json.loads(allow.read_text())["endpoints"]
    assert {"scheme": "http", "host": "ia.test.invalid", "port": 11434} in entries
    checker = egress.Allowlist(allow)
    assert checker.allows("http", "ia.test.invalid", 11434)
    assert checker.allows("connect", "ia.test.invalid", 11434)
    assert not checker.allows("connect", "autre.test.invalid", 443)
    assert not checker.allows("http", "ia.test.invalid", 80)
