"""ADR-0015 : jeton d'accès facultatif de l'Ollama externe derrière un proxy (Authorization: Bearer).

Faux Ollama HTTPS sur 127.0.0.1 qui exige un jeton, CA de test jetable : aucun serveur réel.
Niveau de preuve : testé localement.
"""

from __future__ import annotations

import json
from pathlib import Path

from support.vcenter_http import ollama_http_server

API = "/api/v1"
TOKEN = "tok-canary-ollama-7f3a91"  # noqa: S105 — valeur de test générée, aucun service réel


def _audit(conn, action: str) -> list[dict]:
    return conn.execute("SELECT * FROM audit_log WHERE action = %s ORDER BY id", (action,)).fetchall()


def _dump(conn) -> str:
    rows = []
    for table, column in (
        ("audit_log", "targets"),
        ("events", "data"),
        ("connectors", "config"),
        ("connectors", "last_test_result"),
        ("jobs", "result"),
    ):
        rows += [r[column] for r in conn.execute(f"SELECT {column} FROM {table}").fetchall()]  # noqa: S608
    return json.dumps(rows, default=str)


def test_jeton_enregistre_utilise_et_jamais_renvoye(worker_env, api, conn, demo, tmp_path: Path, caplog):
    from rackloom import chat

    admin = api("admin")
    content = chat._turn("Je propose le serveur web.", patch=[{"path": "/service/template", "value": "ubuntu-web"}])
    with ollama_http_server(content, tls_dir=tmp_path, token=TOKEN) as srv:
        base = {"url": srv["url"], "model": "qwen2.5:7b", "ca_pem": srv["ca_pem"]}
        saved = admin.put(f"{API}/admin/ollama", json=base)
        assert saved.status_code == 200, saved.text
        assert saved.json()["api_token"] is None
        res = admin.post(f"{API}/admin/ollama/test").json()
        assert (res["status"], res["code"]) == ("failed", "unauthorized") and "jeton" in res["message"]

        saved = admin.put(f"{API}/admin/ollama", json={**base, "api_token": f"  {TOKEN}  "})
        assert saved.status_code == 200, saved.text
        body = saved.json()
        assert body["api_token"] == "défini" and body["api_token_set_at"]
        assert TOKEN not in saved.text
        assert TOKEN not in admin.get(f"{API}/admin/ollama").text
        assert TOKEN not in admin.get(f"{API}/platform/status").text
        row = conn.execute("SELECT token_enc FROM model_tokens").fetchone()
        assert TOKEN.encode() not in bytes(row["token_enc"])

        res = admin.post(f"{API}/admin/ollama/test").json()
        assert res["status"] == "ok", res
        listed = admin.post(f"{API}/admin/ollama/models").json()
        assert listed["status"] == "ok" and "qwen2.5:7b" in listed["models"]

        assert admin.put(f"{API}/admin/assistant", json={"adapter": "ollama", "scenario": "nominal"}).status_code == 200
        alice = api("alice")
        conv = alice.post(f"{API}/projects/vitrine/conversations", json={}).json()["id"]
        turn = alice.post(f"{API}/conversations/{conv}/messages", json={"message": "Une VM Ubuntu de test"})
        assert turn.status_code == 200 and turn.json()["adapter"] == "ollama", turn.text
        # Le jeton part dans l'en-tête, jamais dans ce que lit le modèle.
        assert srv["chats"] and TOKEN not in json.dumps(srv["chats"])

        # Sans `api_token`, l'enregistrement suivant conserve le jeton.
        kept = admin.put(f"{API}/admin/ollama", json=base)
        assert kept.json()["api_token"] == "défini"
        assert admin.post(f"{API}/admin/ollama/test").json()["status"] == "ok"
        assert srv["auths"][-1] == f"Bearer {TOKEN}"

        wrong = admin.put(f"{API}/admin/ollama", json={**base, "api_token": "autre-jeton"})
        assert wrong.status_code == 200
        res = admin.post(f"{API}/admin/ollama/test").json()
        assert (res["status"], res["code"]) == ("failed", "unauthorized") and "jeton refusé" in res["message"]

    updates = _audit(conn, "connector.update")
    assert any(a["targets"].get("token_changed") is True for a in updates)
    assert TOKEN not in _dump(conn)
    assert TOKEN not in caplog.text


def test_jeton_refus_et_droits(api, demo):
    admin = api("admin")
    https = "https://ia.test.invalid"
    cases = [
        ({"url": "http://ia.test.invalid", "api_token": "abc"}, "token_requires_https", "/api_token"),
        ({"url": https, "api_token": "deux mots"}, "invalid_secret", "/api_token"),
        ({"url": https, "api_token": "abc\r\nX-Injecte: 1"}, "invalid_secret", "/api_token"),
        ({"url": https, "api_token": "Bearer abc"}, "invalid_secret", "/api_token"),
        ({"url": https, "api_token": 12}, "invalid_secret", "/api_token"),
        ({"url": https, "api_token": "x" * 4097}, "invalid_secret", "/api_token"),
        ({"url": https, "api_token": "abc", "clear_api_token": True}, "invalid_config", "/clear_api_token"),
        ({"url": https, "clear_api_token": "oui"}, "invalid_config", "/clear_api_token"),
    ]
    for body, code, field in cases:
        r = admin.put(f"{API}/admin/ollama", json=body)
        assert (r.status_code, r.json()["code"], r.json()["field"]) == (422, code, field), (body, r.text)
    assert api("alice").put(f"{API}/admin/ollama", json={"url": https, "api_token": "abc"}).status_code == 403


def test_jeton_efface_sur_demande_ou_si_l_adresse_change(worker_env, api, conn, demo):
    admin = api("admin")
    first = "https://ia.test.invalid"
    assert admin.put(f"{API}/admin/ollama", json={"url": first, "api_token": TOKEN}).json()["api_token"] == "défini"
    cleared = admin.put(f"{API}/admin/ollama", json={"url": first, "clear_api_token": True}).json()
    assert cleared["api_token"] is None
    assert conn.execute("SELECT count(*) AS n FROM model_tokens").fetchone()["n"] == 0

    admin.put(f"{API}/admin/ollama", json={"url": first, "api_token": TOKEN})
    # Une autre adresse ne reçoit pas le jeton de la précédente : il faut le ressaisir.
    moved = admin.put(f"{API}/admin/ollama", json={"url": "https://ia2.test.invalid"}).json()
    assert moved["api_token"] is None
    updates = _audit(conn, "connector.update")
    assert [a["targets"]["token_cleared"] for a in updates] == [False, True, False, True]
    # Passer en http efface aussi le jeton (changement d'adresse) au lieu de l'envoyer en clair.
    admin.put(f"{API}/admin/ollama", json={"url": first, "api_token": TOKEN})
    assert admin.put(f"{API}/admin/ollama", json={"url": "http://ia.test.invalid"}).json()["api_token"] is None
