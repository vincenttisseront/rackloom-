"""ADR-0025 : coffre des comptes de service SSH de la découverte (mot de passe ou clé privée).

Niveau de preuve : testé localement. Le runner réel (`ssh_discover`) tourne en processus avec un client SSH de
test qui imite OpenSSH : clé d'hôte vérifiée contre `known_hosts`, mot de passe lu par SSH_ASKPASS, clé lue dans
l'agent (`ssh-add -L`), sudo -S lu sur l'entrée standard. Un essai contre un vrai sshd est consigné dans
docs/progress.md.
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from test_adr0024_discovery import _key, _output

from rackloom import discovery
from rackloom.discovery import scripts
from rackloom.ids import uuid7

API = "/api/v1"
A1, A2 = "192.0.2.41", "192.0.2.42"
PASSWORD = "Mot-de-passe-du-coffre-42!"  # noqa: S105


def _private_key() -> tuple[str, str]:
    key = Ed25519PrivateKey.generate()
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH,
                                serialization.NoEncryption()).decode()
    public = key.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH).decode()
    return private, public


FAKE_SSH = r'''#!{python}
"""Client SSH de test, comptes du coffre (aucun réseau)."""
import base64, json, os, subprocess, sys
from pathlib import Path

cfg = json.loads(Path({cfg!r}).read_text())
args = sys.argv[1:]
opts, pos = {{}}, []
i = 0
while i < len(args):
    if args[i] == "-o":
        k, _, v = args[i + 1].partition("=")
        opts.setdefault(k, v)  # comme OpenSSH : la première valeur d'une option l'emporte
        i += 2
    elif args[i] in ("-p", "-F"):
        i += 2
    elif args[i].startswith("-"):
        i += 1
    else:
        pos.append(args[i])
        i += 1
dest, command = pos[0], (pos[1] if len(pos) > 1 else None)
user, _, host = dest.rpartition("@")
h = cfg.get(host)
stdin = "" if "-n" in args else sys.stdin.read()
rec = {{"host": host, "user": user, "opts": opts, "command": command, "stdin_len": len(stdin),
       "env": sorted(k for k in os.environ if k.startswith(("SSH_", "RACKLOOM_")))}}
calls = Path({calls!r})
calls.write_text((calls.read_text() if calls.exists() else "") + json.dumps(rec) + "\n")
if h is None:
    sys.stderr.write(f"ssh: connect to host {{host}} port 22: Connection timed out\n"); sys.exit(255)
known = Path(opts["UserKnownHostsFile"])
if opts.get("StrictHostKeyChecking") == "accept-new":
    known.write_text(known.read_text() + f"{{host}} {{h['key']}}\n")
    sys.stderr.write("Permission denied (publickey).\n"); sys.exit(255)
assert opts.get("StrictHostKeyChecking") == "yes"
if f"{{host}} {{h['key']}}" not in known.read_text().splitlines():
    sys.stderr.write("Host key verification failed.\n"); sys.exit(255)
if user != h.get("user"):
    sys.stderr.write("Permission denied (publickey,password).\n"); sys.exit(255)
if opts.get("PasswordAuthentication") == "yes":
    assert opts.get("BatchMode") == "no" and os.environ.get("SSH_ASKPASS_REQUIRE") == "force"
    given = subprocess.run([os.environ["SSH_ASKPASS"], "Password:"], capture_output=True, text=True).stdout
    if given != h.get("password"):
        sys.stderr.write("Permission denied (publickey,password).\n"); sys.exit(255)
else:
    listed = subprocess.run(["ssh-add", "-L"], capture_output=True, text=True).stdout
    if h.get("pubkey", "").split()[1] not in listed:
        sys.stderr.write("Permission denied (publickey).\n"); sys.exit(255)
assert command, "commande attendue pour un compte du coffre"
payload = command.split("printf %s ", 1)[1].split(" ", 1)[0]
script = base64.b64decode(payload).decode()
assert script.startswith("#!/bin/sh") and "Envoyé par Rackloom" in script
if command.startswith("sudo -S"):
    if stdin != h.get("password", "") + "\n":
        sys.stderr.write("Sorry, try again.\nsudo: 1 incorrect password attempt\n"); sys.exit(1)
elif command.startswith("sudo -n") and h.get("sudo") == "password":
    sys.stderr.write("sudo: a password is required\n"); sys.exit(1)
sys.stdout.write(h["output"])
'''

ASKPASS = Path(__file__).resolve().parents[3] / "runners/common/rackloom-askpass"


@pytest.fixture
def fake_ssh(tmp_path, monkeypatch):
    cfg = tmp_path / "fakessh.json"
    calls = tmp_path / "fakessh-calls.jsonl"
    script = tmp_path / "fakessh"
    script.write_text(FAKE_SSH.format(python=sys.executable, cfg=str(cfg), calls=str(calls)))
    script.chmod(0o755)
    monkeypatch.setenv("RACKLOOM_PROCESS_RACKLOOM_SSH_BIN", str(script))
    monkeypatch.setenv("RACKLOOM_PROCESS_RACKLOOM_ASKPASS_BIN", str(ASKPASS))
    monkeypatch.setenv("RACKLOOM_ASKPASS_BIN", str(ASKPASS))
    state: dict = {}

    class Fake:
        def set(self, host: str, **kw) -> None:
            state[host] = {**state.get(host, {}), **kw}
            cfg.write_text(json.dumps(state))

        def calls(self) -> list[dict]:
            return [json.loads(x) for x in calls.read_text().splitlines()] if calls.exists() else []

    return Fake()


def _target(conn, address):
    return conn.execute("SELECT * FROM discovery_targets WHERE address = %s", (address,)).fetchone()


def _drain(worker, conn):
    done = worker.drain(kinds=["discovery_run"])
    conn.commit()
    return done


def _nowhere(conn, *needles: str) -> None:
    """Aucun secret dans les tables lisibles, les journaux d'audit ni la vue."""
    for table, column in (("jobs", "result"), ("jobs", "payload"), ("events", "data"), ("audit_log", "targets"),
                          ("job_steps", "summary"), ("connectors", "config"), ("discovery_accounts", "name"),
                          ("connector_credential_rotations", "test_result")):
        dump = json.dumps([r[column] for r in conn.execute(f"SELECT {column} FROM {table}").fetchall()],  # noqa: S608
                          default=str)
        for needle in needles:
            assert needle not in dump, table


def _account(view: dict, name: str) -> dict:
    return next(a for a in view["accounts"] if a["name"] == name)


def test_coffre_validation_scellement_et_droits(api, conn, worker_env):
    admin = api("admin")
    view = admin.get(f"{API}/admin/discovery").json()
    cert = _account(view, "Certificats Rackloom")
    assert cert["auth"] == "certificate" and not cert["is_default"] and view["default_account_id"] is None
    assert not view["has_account"]
    body = {"name": "Admin Linux", "username": "svc-rackloom", "auth": "password", "elevation": "sudo_password",
            "secret": PASSWORD}
    assert api("alice").post(f"{API}/admin/discovery/accounts", json=body).status_code == 403
    cases = (
        ({"username": "-oProxyCommand=x"}, "/username"), ({"username": "a b"}, "/username"),
        ({"auth": "certificate"}, "/auth"), ({"secret": "a\nb"}, "/secret"), ({"secret": ""}, "/secret"),
        ({"auth": "key", "elevation": "sudo_password", "secret": _private_key()[0]}, "/elevation"),
        ({"auth": "key", "elevation": "sudo", "secret": "pas une clé"}, "/secret"), ({"name": " "}, "/name"),
    )
    for patch, field in cases:
        r = admin.post(f"{API}/admin/discovery/accounts", json={**body, **patch})
        assert r.status_code == 422 and r.json()["field"] == field, (patch, r.text)
    assert admin.post(f"{API}/admin/discovery/accounts", json={**body, "port": 22}).json()["code"] == "unknown_field"

    # Clé chiffrée ou trop faible : refusée avec un motif lisible.
    weak = rsa.generate_private_key(public_exponent=65537, key_size=1024).private_bytes(  # noqa: S505
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    locked = Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(b"phrase")).decode()
    assert admin.post(f"{API}/admin/discovery/accounts",
                      json={**body, "auth": "key", "elevation": "sudo", "secret": weak}).json()["code"] == "weak_key"
    assert admin.post(f"{API}/admin/discovery/accounts",
                      json={**body, "auth": "key", "elevation": "sudo", "secret": locked}).json()["code"] == \
        "encrypted_key"

    # Le premier compte devient le compte par défaut ; le secret est scellé et jamais renvoyé.
    view = admin.post(f"{API}/admin/discovery/accounts", json=body).json()
    acc = _account(view, "Admin Linux")
    assert acc["is_default"] and acc["usable"] and acc["secret_sealed_at"] and view["has_account"]
    assert PASSWORD not in json.dumps(view)
    private, public = _private_key()
    pem_rsa = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption()).decode()
    view = admin.post(f"{API}/admin/discovery/accounts", json={"name": "Clé déploiement", "username": "deploy",
                                                                "auth": "key", "elevation": "none",
                                                                "secret": private}).json()
    key_acc = _account(view, "Clé déploiement")
    assert key_acc["public_key"] == public and key_acc["public_fingerprint"].startswith("SHA256:")
    assert not key_acc["is_default"] and private not in json.dumps(view)
    view = admin.post(f"{API}/admin/discovery/accounts", json={"name": "RSA PEM", "username": "ops", "auth": "key",
                                                                "secret": pem_rsa}).json()
    assert _account(view, "RSA PEM")["public_key"].startswith("ssh-rsa ")
    assert admin.post(f"{API}/admin/discovery/accounts", json={**body, "name": "admin linux"}).json()["code"] == \
        "already_listed"
    row = conn.execute(
        "SELECT s.ciphertext, s.ref FROM secrets s JOIN connectors c ON c.secret_refs->>'password' = s.ref "
        "JOIN discovery_accounts a ON a.connector_id = c.id WHERE a.name = 'Admin Linux'"
    ).fetchone()
    assert row["ref"].startswith("secret://connectors/ssh-account-")
    assert PASSWORD.encode() not in bytes(row["ciphertext"])
    _nowhere(conn, PASSWORD, private.splitlines()[1])

    # Écran Secrets : âge et rotation guidée ; écran Connecteurs : les comptes n'y figurent pas.
    secrets_view = admin.get(f"{API}/admin/secrets").json()
    items = [i for i in secrets_view["items"] if i["domain"] == "Compte SSH de découverte"]
    assert {i["title"] for i in items} == {"Admin Linux", "Clé déploiement", "RSA PEM"}
    assert {i["secret_label"] for i in items} == {"Mot de passe", "Clé privée SSH"}
    assert all(i["verify"]["href"] == "/admin/decouverte" for i in items)
    assert all(c["kind"] != "ssh_account" for c in admin.get(f"{API}/connectors").json())

    # Modification sans secret ; suppression refusée tant qu'il sert.
    view = admin.patch(f"{API}/admin/discovery/accounts/{acc['id']}", json={"elevation": "sudo"}).json()
    assert _account(view, "Admin Linux")["elevation"] == "sudo"
    assert admin.patch(f"{API}/admin/discovery/accounts/{acc['id']}", json={"secret": "x"}).json()["code"] == \
        "unknown_field"
    assert admin.patch(f"{API}/admin/discovery/accounts/{cert['id']}", json={"name": "x"}).json()["code"] == \
        "certificate_account"
    assert admin.delete(f"{API}/admin/discovery/accounts/{acc['id']}").json()["code"] == "default_account"
    assert admin.delete(f"{API}/admin/discovery/accounts/{cert['id']}").json()["code"] == "certificate_account"
    admin.post(f"{API}/admin/discovery/targets", json={"address": A1})
    tid = _target(conn, A1)["id"]
    view = admin.post(f"{API}/admin/discovery/targets/account",
                      json={"target_ids": [str(tid)], "account_id": key_acc["id"]}).json()
    assert view["assigned"] == 1
    assert next(t for t in view["targets"] if t["address"] == A1)["account_name"] == "Clé déploiement"
    assert admin.delete(f"{API}/admin/discovery/accounts/{key_acc['id']}").json()["code"] == "account_in_use"
    admin.post(f"{API}/admin/discovery/targets/account", json={"target_ids": [str(tid)], "account_id": None})
    view = admin.delete(f"{API}/admin/discovery/accounts/{key_acc['id']}").json()
    assert all(a["name"] != "Clé déploiement" for a in view["accounts"])
    gone = conn.execute("SELECT secret_refs, config FROM connectors WHERE config->>'account_name' = 'Clé déploiement'"
                        ).fetchone()
    assert gone["secret_refs"] == {} and gone["config"]["deleted"] is True
    assert not any(i["title"] == "Clé déploiement" for i in admin.get(f"{API}/admin/secrets").json()["items"])
    actions = [r["action"] for r in conn.execute("SELECT action FROM audit_log ORDER BY id").fetchall()]
    for a in ("discovery.account.create", "discovery.account.default", "discovery.account.update",
              "discovery.account.assign", "discovery.account.delete"):
        assert a in actions, a


def test_compte_par_defaut_et_compte_par_machine(api, conn, demo, worker, fake_ssh):
    admin = api("admin")
    private, public = _private_key()
    k1, k2 = _key(), _key()
    fake_ssh.set(A1, key=k1, user="svc-rackloom", password=PASSWORD, output=_output())
    fake_ssh.set(A2, key=k2, user="deploy", pubkey=public, output=_output(pods=False))
    for a in (A1, A2):
        admin.post(f"{API}/admin/discovery/targets", json={"address": a})
    # Aucun compte : rien n'est planifié.
    assert discovery.ensure_schedule(conn) is None
    conn.commit()

    view = admin.post(f"{API}/admin/discovery/accounts", json={
        "name": "Admin Linux", "username": "svc-rackloom", "auth": "password", "elevation": "sudo_password",
        "secret": PASSWORD}).json()
    # Le compte par défaut configuré lance la découverte tout de suite.
    assert view["running"] is not None and view["running"]["mode"] == "cycle"
    view = admin.post(f"{API}/admin/discovery/accounts", json={
        "name": "Clé déploiement", "username": "deploy", "auth": "key", "elevation": "none", "secret": private}).json()
    key_acc = _account(view, "Clé déploiement")
    admin.post(f"{API}/admin/discovery/targets/account",
               json={"target_ids": [str(_target(conn, A2)["id"])], "account_id": key_acc["id"]})
    assert _drain(worker, conn) == ["discovery_run"]
    assert {_target(conn, a)["status"] for a in (A1, A2)} == {"key_to_confirm"}
    ids = [str(_target(conn, a)["id"]) for a in (A1, A2)]
    admin.post(f"{API}/admin/discovery/keys/confirm", json={"target_ids": ids})
    assert _drain(worker, conn) == ["discovery_run"]
    t1, t2 = _target(conn, A1), _target(conn, A2)
    assert t1["status"] == "ok" and t2["status"] == "ok", (t1["status_detail"], t2["status_detail"])
    assert t1["kubernetes"]["pods"] == 1 and t2["docker"]["containers"] == 2

    reads = [c for c in fake_ssh.calls() if c["command"]]
    by_host = {c["host"]: c for c in reads}
    pw, key = by_host[A1], by_host[A2]
    assert pw["user"] == "svc-rackloom" and pw["opts"]["PasswordAuthentication"] == "yes"
    assert pw["opts"]["PubkeyAuthentication"] == "no" and pw["command"].startswith("sudo -S -p '' sh -c")
    assert pw["stdin_len"] == len(PASSWORD) + 1 and "RACKLOOM_ASKPASS_FILE" in pw["env"]
    assert key["user"] == "deploy" and key["opts"]["PubkeyAuthentication"] == "yes"
    assert key["opts"]["PasswordAuthentication"] == "no" and key["command"].startswith('sh -c "$(printf %s ')
    assert "CertificateFile" not in key["opts"] and key["stdin_len"] == 0
    for c in reads:
        assert c["opts"]["StrictHostKeyChecking"] == "yes" and "SSH_ASKPASS" not in json.dumps(c["opts"])
        assert PASSWORD not in json.dumps(c)
    # Le script envoyé est celui de Rackloom, sans valeur saisie.
    payload = pw["command"].split("printf %s ", 1)[1].split(" ", 1)[0]
    assert base64.b64decode(payload).decode() == scripts.VAULT_DISCOVER_SCRIPT
    _nowhere(conn, PASSWORD, private.splitlines()[1])
    job = conn.execute("SELECT * FROM jobs WHERE kind = 'discovery_run' ORDER BY created_at DESC LIMIT 1").fetchone()
    assert PASSWORD not in json.dumps(job["payload"]) and job["result"]["write"] is False

    # Mot de passe refusé par la machine : « identifiants refusés », rien d'autre ne change.
    fake_ssh.set(A1, password="un autre")
    admin.post(f"{API}/admin/discovery/run")
    _drain(worker, conn)
    t1 = _target(conn, A1)
    assert t1["status"] == "auth_failed" and "refusé" in t1["status_detail"]
    assert _target(conn, A2)["status"] == "ok"
    # Test de connexion : le contrôle nomme le compte.
    admin.post(f"{API}/admin/discovery/test", json={"target_id": ids[0]})
    _drain(worker, conn)
    test = admin.get(f"{API}/admin/discovery").json()["last_test"]
    assert test["target"]["status"] == "auth_failed"
    assert any("Admin Linux" in c["label"] and not c["ok"] for c in test["checks"])


def test_sudo_sans_mot_de_passe_refuse(api, conn, worker, fake_ssh):
    admin = api("admin")
    k1 = _key()
    fake_ssh.set(A1, key=k1, user="svc", password=PASSWORD, sudo="password", output=_output())
    admin.post(f"{API}/admin/discovery/targets", json={"address": A1})
    admin.post(f"{API}/admin/discovery/accounts", json={"name": "svc", "username": "svc", "auth": "password",
                                                        "elevation": "sudo", "secret": PASSWORD})
    _drain(worker, conn)
    admin.post(f"{API}/admin/discovery/keys/confirm", json={"target_ids": [str(_target(conn, A1)["id"])]})
    _drain(worker, conn)
    t = _target(conn, A1)
    assert t["status"] == "auth_failed" and "sudo" in t["status_detail"]


def test_vcenter_decouverte_auto_des_que_le_compte_par_defaut_est_pret(api, conn, demo, worker_env):
    admin = api("admin")
    cid = uuid7()
    conn.execute("INSERT INTO connectors (id, slug, kind, mode) VALUES (%s, 'vcenter', 'vsphere', 'real')", (cid,))
    conn.commit()
    # vCenter configuré, aucun compte : pas de passage planifié.
    assert admin.get(f"{API}/admin/discovery").json()["next_run_at"] is None
    view = admin.post(f"{API}/admin/discovery/accounts", json={
        "name": "Admin Linux", "username": "svc", "auth": "password", "elevation": "sudo", "secret": PASSWORD}).json()
    assert view["has_account"] and view["running"]["mode"] == "cycle"
    # Sans compte par défaut, plus de passage planifié ; un compte affecté à une machine suffit.
    view = admin.put(f"{API}/admin/discovery/default-account", json={"account_id": None}).json()
    assert view["default_account_id"] is None and not view["has_account"]
    admin.post(f"{API}/admin/discovery/targets", json={"address": A1})
    acc = _account(view, "Admin Linux")
    view = admin.post(f"{API}/admin/discovery/targets/account",
                      json={"target_ids": [str(_target(conn, A1)["id"])], "account_id": acc["id"]}).json()
    assert view["has_account"]
    # Choisir le certificat comme compte par défaut crée l'autorité de découverte.
    cert = _account(view, "Certificats Rackloom")
    view = admin.put(f"{API}/admin/discovery/default-account", json={"account_id": cert["id"]}).json()
    assert view["default_account_id"] == cert["id"] and view["ca"] is not None


def test_rotation_guidee_d_un_compte(api, conn, worker_env):
    admin = api("admin")
    private, public = _private_key()
    view = admin.post(f"{API}/admin/discovery/accounts", json={"name": "Clé", "username": "deploy", "auth": "key",
                                                                "secret": private}).json()
    acc = _account(view, "Clé")
    item = next(i for i in admin.get(f"{API}/admin/secrets").json()["items"] if i["title"] == "Clé")
    # Chemin générique F43 refusé : la valeur ne serait pas contrôlée.
    r = admin.post(f"{API}/connectors/{item['connector_id']}/rotations",
                   json={"secret_name": "private_key", "value": "n'importe quoi"})
    assert r.json()["code"] == "use_secrets_screen", r.text
    bad = admin.post(f"{API}/admin/secrets/rotations", json={"connector_id": item["connector_id"],
                                                             "secret_name": "private_key", "value": "pas une clé"})
    assert bad.status_code == 422
    new_private, new_public = _private_key()
    rot = admin.post(f"{API}/admin/secrets/rotations", json={"connector_id": item["connector_id"],
                                                             "secret_name": "private_key", "value": new_private})
    assert rot.status_code == 200, rot.text
    rid = rot.json()["id"]
    admin.post(f"{API}/admin/secrets/rotations/{rid}/cutover")
    view = admin.get(f"{API}/admin/discovery").json()
    assert _account(view, "Clé")["public_key"] == new_public
    admin.post(f"{API}/admin/secrets/rotations/{rid}/revert")
    assert _account(admin.get(f"{API}/admin/discovery").json(), "Clé")["public_key"] == public
    _nowhere(conn, private.splitlines()[1], new_private.splitlines()[1])
    assert acc["id"]
