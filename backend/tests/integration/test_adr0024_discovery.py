"""ADR-0024 : découverte automatique des conteneurs Docker et des pods Kubernetes par SSH.

Niveau de preuve : testé localement. Le runner réel (`ssh_discover`) tourne en processus avec un client SSH de
test qui imite OpenSSH (clé d'hôte vérifiée contre `known_hosts`, certificat lu et ses principaux contrôlés).
Un essai manuel contre un vrai sshd (certificat, principaux `restrict,command=`, ForceCommand, sudo restreint,
relais CONNECT) est consigné dans docs/progress.md. Aucune machine réelle d'un parc.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import timedelta
from pathlib import Path
from uuid import UUID

import pytest
import yaml
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from test_adr0023_vague4b import _host

from rackloom import clock, discovery
from rackloom.discovery import parse, scripts
from rackloom.ids import uuid7

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]
ADDR = "192.0.2.10"
TRAEFIK = yaml.safe_load((ROOT / "catalog/ansible/roles/rackloom.traefik/1.0.0/defaults/main.yml").read_text())[
    "rackloom_traefik_image"
]
APP_IMAGE = "registry.demo.invalid/portail@sha256:" + "a" * 64


def _key() -> str:
    pub = Ed25519PrivateKey.generate().public_key()
    return pub.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH).decode()


def _output(*, traefik_image: str = TRAEFIK, pods: bool = True) -> str:
    lines = [
        {"t": "host", "v": 1, "hostname": "vit-dev-ctr-01"},
        {"t": "docker", "version": "27.3.1"},
        {"t": "c", "id": "c1", "name": "portail-web", "image": APP_IMAGE, "state": "running",
         "status": "Up 2 hours", "ports": "0.0.0.0:8080->80/tcp", "project": "portail", "service": "web",
         "env": ["DB_PASSWORD=ne-doit-pas-sortir"]},
        {"t": "c", "id": "c2", "name": "rackloom-traefik", "image": traefik_image, "state": "running",
         "status": "Up 2 hours", "ports": "0.0.0.0:443->443/tcp", "project": "", "service": ""},
        {"t": "ci", "id": "c1full", "restarts": 1, "health": "healthy", "image_id": "sha256:i1"},
        {"t": "ci", "id": "c2full", "restarts": 0, "health": None, "image_id": "sha256:i2"},
        {"t": "img", "id": "sha256:i1", "digests": [APP_IMAGE]},
        {"t": "k8s", "version": {"gitVersion": "v1.30.2+k3s1"}} if pods else {"t": "k8s", "absent": True},
    ]
    text = "".join(json.dumps(x) + "\n" for x in lines)
    if pods:
        text += ("pod\tboutique\tpanier-7d9f\tRunning\tnode-1\tghcr.io/demo/panier:1.2 ghcr.io/demo/proxy:2\t3 0\t"
                 "true true\tdocker-pullable://ghcr.io/demo/panier@sha256:" + "b" * 64 + "\tReplicaSet/panier-7d\n")
        text += "pod\tbad namespace\tx\tRunning\t\t\t\t\t\t/\n"
    return text + "garbage line\n" + json.dumps({"t": "end"}) + "\n"


FAKE_SSH = r'''#!{python}
"""Client SSH de test : imite OpenSSH pour le runner de découverte (aucun réseau)."""
import json, sys
from pathlib import Path
from cryptography.hazmat.primitives.serialization import ssh

cfg = json.loads(Path({cfg!r}).read_text())
args = sys.argv[1:]
opts = {{}}
i = 0
while i < len(args):
    if args[i] == "-o":
        k, _, v = args[i + 1].partition("=")
        opts[k] = v
        i += 2
    elif args[i] in ("-p", "-F"):
        opts[args[i]] = args[i + 1]
        i += 2
    else:
        i += 1
dest = args[-1]
user, _, host = dest.partition("@")
h = cfg.get(host)
calls = Path({calls!r})
calls.write_text(calls.read_text() + json.dumps({{"host": host, "opts": opts}}) + "\n" if calls.exists() else
                 json.dumps({{"host": host, "opts": opts}}) + "\n")
if h is None or h.get("behavior") == "unreachable":
    sys.stderr.write(f"ssh: connect to host {{host}} port 22: Connection timed out\n"); sys.exit(255)
if "ProxyCommand" in opts:
    sys.stderr.write("rackloom-proxy: 403 refusé par le relais\n"); sys.exit(255)
known = Path(opts["UserKnownHostsFile"])
if opts.get("StrictHostKeyChecking") == "accept-new":
    known.write_text(known.read_text() + f"{{host}} {{h['key']}}\n")
    sys.stderr.write("Permission denied (publickey).\n"); sys.exit(255)
assert opts.get("StrictHostKeyChecking") == "yes"
if f"{{host}} {{h['key']}}" not in known.read_text().splitlines():
    sys.stderr.write("Host key verification failed.\n"); sys.exit(255)
if h.get("behavior") == "refused":
    sys.stderr.write("Permission denied (publickey).\n"); sys.exit(255)
cert = ssh.load_ssh_public_identity(Path(opts["CertificateFile"]).read_bytes())
principals = [p.decode() for p in cert.valid_principals]
if f"{{user}}@{{host}}" not in principals:
    sys.stderr.write("Permission denied (publickey).\n"); sys.exit(255)
sys.stdout.write(h["output"])
'''


@pytest.fixture
def fake_ssh(tmp_path, monkeypatch):
    cfg = tmp_path / "fakessh.json"
    calls = tmp_path / "fakessh-calls.jsonl"
    script = tmp_path / "fakessh"
    script.write_text(FAKE_SSH.format(python=sys.executable, cfg=str(cfg), calls=str(calls)))
    script.chmod(0o755)
    monkeypatch.setenv("RACKLOOM_PROCESS_RACKLOOM_SSH_BIN", str(script))
    state: dict = {}

    class Fake:
        def set(self, host: str, **kw) -> None:
            state[host] = {**state.get(host, {}), **kw}
            cfg.write_text(json.dumps(state))

        def calls(self) -> list[dict]:
            return [json.loads(x) for x in calls.read_text().splitlines()] if calls.exists() else []

    return Fake()


def _target(conn, address=ADDR):
    return conn.execute("SELECT * FROM discovery_targets WHERE address = %s", (address,)).fetchone()


def _drain(worker, conn):
    done = worker.drain(kinds=["discovery_run"])
    conn.commit()
    return done


def _secretless(conn, needle: str) -> None:
    for table, column in (("jobs", "result"), ("jobs", "payload"), ("events", "data"), ("audit_log", "targets"),
                          ("job_steps", "summary")):
        dump = json.dumps([r[column] for r in conn.execute(f"SELECT {column} FROM {table}").fetchall()],  # noqa: S608
                          default=str)
        assert needle not in dump, table


# --- Script et compte de service ----------------------------------------------------------------------------


def test_autorite_et_script_d_installation(api, conn, worker_env):
    admin = api("admin")
    view = admin.get(f"{API}/admin/discovery").json()
    assert view["ca"] is None and view["account"] == "rackloom-discover"
    assert admin.get(f"{API}/admin/discovery/setup-script").json()["code"] == "ca_missing"
    assert api("alice").get(f"{API}/admin/discovery").status_code == 403
    assert api("alice").post(f"{API}/admin/discovery/ca").status_code == 403

    view = admin.post(f"{API}/admin/discovery/ca").json()
    assert view["ca"]["fingerprint"].startswith("SHA256:")
    again = admin.post(f"{API}/admin/discovery/ca").json()
    assert again["ca"]["fingerprint"] == view["ca"]["fingerprint"]
    row = conn.execute("SELECT * FROM ssh_cas WHERE purpose = 'discovery'").fetchone()
    assert row["active"] and row["secret_ref"] == "secret://discovery/ssh-ca/signing"

    r = admin.get(f"{API}/admin/discovery/setup-script")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/x-shellscript")
    text = r.text
    assert view["ca"]["public_key"] in text and "PRIVATE KEY" not in text
    for expected in ("DISCOVER=/usr/local/libexec/rackloom-discover", "ForceCommand sudo -n $DISCOVER",
                     "AuthorizedKeysFile none",
                     "PermitTTY no", "AllowTcpForwarding no", 'restrict,command="sudo -n %s"',
                     'NOPASSWD: %s ""', "verbs: [\"get\", \"list\"]", "--remove", "visudo -cf", "sshd -t"):
        assert expected in text, expected
    assert "docker inspect --format" in text and ".Config.Env" not in text and ".Mounts" not in text
    path = Path(conn.info.dbname + ".sh")
    try:
        path.write_text(text)
        assert subprocess.run(["sh", "-n", str(path)], capture_output=True).returncode == 0
        path.write_text(scripts.DISCOVER_SCRIPT)
        assert subprocess.run(["sh", "-n", str(path)], capture_output=True).returncode == 0
    finally:
        path.unlink(missing_ok=True)
    actions = {r["action"] for r in conn.execute("SELECT action FROM audit_log").fetchall()}
    assert "discovery.ssh_ca.create" in actions


def test_machines_validation_et_endpoints(api, conn, worker_env):
    admin = api("admin")
    admin.post(f"{API}/admin/discovery/ca")
    for bad in ("", "127.0.0.1", "::1", "fe80::1", "a b", "x" * 300, "localhost", "-oProxyCommand=x"):
        r = admin.post(f"{API}/admin/discovery/targets", json={"address": bad})
        assert r.status_code == 422 and r.json()["field"] == "/address", (bad, r.text)
    assert admin.post(f"{API}/admin/discovery/targets", json={"address": ADDR, "port": 2222}).json()["code"] == \
        "unknown_field"
    view = admin.post(f"{API}/admin/discovery/targets", json={"address": ADDR, "name": "Hôte vitrine"}).json()
    t = next(x for x in view["targets"] if x["address"] == ADDR)
    assert t["status"] == "new" and t["name"] == "Hôte vitrine" and t["source"] == "manual"
    assert admin.post(f"{API}/admin/discovery/targets", json={"address": ADDR}).json()["code"] == "already_listed"
    ep = conn.execute("SELECT e.* FROM approved_endpoints e JOIN connectors c ON c.id = e.connector_id "
                      "WHERE c.slug = 'decouverte'").fetchall()
    assert [(e["scheme"], e["host"], e["port"]) for e in ep] == [("ssh", ADDR, 22)]
    # Désactivée : l'endpoint est retiré du relais.
    admin.patch(f"{API}/admin/discovery/targets/{t['id']}", json={"enabled": False})
    assert not conn.execute("SELECT 1 FROM approved_endpoints WHERE scheme = 'ssh'").fetchone()
    admin.patch(f"{API}/admin/discovery/targets/{t['id']}", json={"enabled": True})
    view = admin.put(f"{API}/admin/discovery/settings", json={"interval_minutes": 15}).json()
    assert view["settings"]["interval_minutes"] == 15 and view["next_run_at"] is not None
    assert admin.put(f"{API}/admin/discovery/settings", json={"interval_minutes": 5}).status_code == 422
    assert admin.delete(f"{API}/admin/discovery/targets/{t['id']}").status_code == 200
    assert not conn.execute("SELECT 1 FROM approved_endpoints WHERE scheme = 'ssh'").fetchone()
    assert admin.get(f"{API}/admin/discovery").json()["next_run_at"] is None


# --- Parcours complet ---------------------------------------------------------------------------------------


def test_releve_confirmation_puis_lecture(api, conn, demo, worker, fake_ssh):
    admin = api("admin")
    key = _key()
    fake_ssh.set(ADDR, key=key, output=_output())
    admin.post(f"{API}/admin/discovery/ca")
    admin.post(f"{API}/admin/discovery/targets", json={"address": ADDR, "name": "vit-dev-ctr-01"})

    admin.post(f"{API}/admin/discovery/run")
    assert admin.post(f"{API}/admin/discovery/run").json()["code"] == "already_running"
    assert _drain(worker, conn) == ["discovery_run"]
    t = _target(conn)
    assert t["status"] == "key_to_confirm" and t["seen_key"] == " ".join(key.split()[:2])
    # Le relevé ne s'authentifie jamais et n'approuve rien.
    call = fake_ssh.calls()[-1]
    assert call["opts"]["StrictHostKeyChecking"] == "accept-new" and call["opts"]["PubkeyAuthentication"] == "no"
    assert "CertificateFile" not in call["opts"]
    assert not conn.execute("SELECT 1 FROM trust_anchors WHERE address = %s", (ADDR,)).fetchone()
    view = admin.get(f"{API}/admin/discovery").json()
    tv = next(x for x in view["targets"] if x["address"] == ADDR)
    assert tv["seen_fingerprint"].startswith("SHA256:") and tv["confirmed_fingerprint"] is None

    # La confirmation pose l'ancre et lance une lecture tout de suite.
    r = admin.post(f"{API}/admin/discovery/keys/confirm", json={"target_ids": [tv["id"]]})
    assert r.status_code == 200 and r.json()["confirmed"] == 1, r.text
    anchor = conn.execute("SELECT * FROM trust_anchors WHERE address = %s", (ADDR,)).fetchone()
    assert anchor["source"] == "discovery" and anchor["fingerprint"] == tv["seen_fingerprint"]
    assert _drain(worker, conn) == ["discovery_run"]
    t = _target(conn)
    assert t["status"] == "ok", t["status_detail"]
    assert t["docker"] == {"present": True, "version": "27.3.1", "containers": 2, "running": 2}
    assert t["kubernetes"]["version"] == "v1.30.2+k3s1" and t["kubernetes"]["pods"] == 1
    call = fake_ssh.calls()[-1]
    assert call["opts"]["StrictHostKeyChecking"] == "yes" and call["opts"]["HostKeyAlgorithms"] == "ssh-ed25519"
    assert call["opts"]["BatchMode"] == "yes" and call["opts"]["IdentitiesOnly"] == "yes"
    issue = conn.execute("SELECT * FROM ssh_certificate_issues ORDER BY serial DESC LIMIT 1").fetchone()
    assert issue["identity"] == "rackloom-discover" and issue["principals"] == [f"rackloom-discover@{ADDR}"]
    assert issue["valid_before"] - issue["valid_after"] <= timedelta(minutes=17)

    detail = admin.get(f"{API}/admin/discovery/targets/{tv['id']}").json()
    by_name = {w["name"]: w for w in detail["workloads"]}
    assert set(by_name) == {"portail-web", "rackloom-traefik", "panier-7d9f"}
    web = by_name["portail-web"]
    assert web["image_digest"] == APP_IMAGE and web["restarts"] == 1 and web["health"] == "healthy"
    assert web["import"] == {"slug": "web", "title": "web", "image": APP_IMAGE, "container_port": 80}
    pod = by_name["panier-7d9f"]
    assert pod["runtime"] == "kubernetes" and pod["namespace"] == "boutique" and pod["restarts"] == 3
    assert pod["owner"] == "ReplicaSet/panier-7d" and pod["status_text"] == "2/2 prêts" and pod["import"] is None
    assert by_name["rackloom-traefik"]["import"]["image"] == TRAEFIK
    dump = json.dumps(detail)
    assert "ne-doit-pas-sortir" not in dump and "DB_PASSWORD" not in dump

    # Test de connexion : contrôles lisibles.
    admin.post(f"{API}/admin/discovery/test", json={"target_id": tv["id"]})
    _drain(worker, conn)
    last = admin.get(f"{API}/admin/discovery").json()["last_test"]
    assert last["state"] == "succeeded" and last["target"]["status"] == "ok"
    assert [c["label"] for c in last["checks"]] == [
        "Relais de sortie et clé d'hôte confirmée", "Certificat accepté, script de lecture", "Docker", "Kubernetes"]
    assert all(c["ok"] for c in last["checks"])
    job = conn.execute("SELECT * FROM jobs WHERE kind = 'discovery_run' ORDER BY created_at DESC LIMIT 1").fetchone()
    assert job["class"] == "read" and job["result"]["write"] is False
    priv = conn.execute("SELECT count(*) AS n FROM ssh_certificate_issues").fetchone()["n"]
    assert priv >= 2
    _secretless(conn, "PRIVATE KEY")
    actions = {r["action"] for r in conn.execute("SELECT action FROM audit_log").fetchall()}
    assert {"discovery.target.add", "discovery.run_queued", "discovery.key.confirm", "discovery.run",
            "ssh.certificate.issue"} <= actions


def test_cle_changee_bloque_puis_nouvelle_confirmation(api, conn, worker, fake_ssh):
    admin = api("admin")
    fake_ssh.set(ADDR, key=_key(), output=_output())
    admin.post(f"{API}/admin/discovery/ca")
    admin.post(f"{API}/admin/discovery/targets", json={"address": ADDR})
    admin.post(f"{API}/admin/discovery/run")
    _drain(worker, conn)
    tid = str(_target(conn)["id"])
    admin.post(f"{API}/admin/discovery/keys/confirm", json={"target_ids": [tid]})
    _drain(worker, conn)
    assert _target(conn)["status"] == "ok"
    before = conn.execute("SELECT count(*) AS n FROM discovered_workloads").fetchone()["n"]

    # La machine présente une autre clé : connexion refusée, rien n'est accepté en silence.
    new_key = _key()
    fake_ssh.set(ADDR, key=new_key)
    admin.post(f"{API}/admin/discovery/run")
    _drain(worker, conn)
    t = _target(conn)
    assert t["status"] == "key_changed"
    assert conn.execute("SELECT count(*) AS n FROM discovered_workloads").fetchone()["n"] == before
    admin.post(f"{API}/admin/discovery/run")
    _drain(worker, conn)
    t = _target(conn)
    assert t["status"] == "key_changed" and t["seen_key"] == " ".join(new_key.split()[:2])
    assert "diffère de la clé confirmée" in t["status_detail"]
    anchor = conn.execute("SELECT * FROM trust_anchors WHERE address = %s", (ADDR,)).fetchone()
    assert anchor["public_key"] != t["seen_key"]
    assert api("alice").post(f"{API}/admin/discovery/keys/confirm", json={"target_ids": [tid]}).status_code == 403

    admin.post(f"{API}/admin/discovery/keys/confirm", json={"target_ids": [tid]})
    _drain(worker, conn)
    assert _target(conn)["status"] == "ok"
    replaced = conn.execute("SELECT targets FROM audit_log WHERE action = 'discovery.key.replace'").fetchone()
    assert replaced["targets"]["previous"] == anchor["fingerprint"]


def test_refus_injoignable_et_sans_compte(api, conn, worker, fake_ssh):
    admin = api("admin")
    admin.post(f"{API}/admin/discovery/ca")
    other = "192.0.2.11"
    fake_ssh.set(ADDR, key=_key(), output=_output(), behavior="refused")
    for a in (ADDR, other):
        admin.post(f"{API}/admin/discovery/targets", json={"address": a})
    admin.post(f"{API}/admin/discovery/run")
    _drain(worker, conn)
    assert _target(conn, other)["status"] == "unreachable"
    admin.post(f"{API}/admin/discovery/keys/confirm", json={"target_ids": [str(_target(conn)["id"])]})
    _drain(worker, conn)
    t = _target(conn)
    assert t["status"] == "not_installed" and "script d'installation" in t["status_detail"]
    assert not conn.execute("SELECT 1 FROM discovered_workloads").fetchone()
    view = admin.get(f"{API}/admin/discovery").json()
    assert view["counts"] == {"not_installed": 1, "unreachable": 1}


def test_vm_linux_du_vcenter_et_planification(api, conn, demo, worker_env):
    admin = api("admin")
    admin.post(f"{API}/admin/discovery/ca")
    cid = uuid7()
    conn.execute("INSERT INTO connectors (id, slug, kind, mode) VALUES (%s, 'vcenter', 'vsphere', 'real')", (cid,))
    snap = uuid7()
    conn.execute("INSERT INTO inventory_snapshots (id, connector_id, observed_at, status) VALUES (%s, %s, now(), 'ok')",
                 (snap, cid))
    vms = [
        ("vm-1", "web-01", {"power": "poweredOn", "guest_family": "LINUX", "guest_ip": "192.0.2.21",
                            "guest_os": "Ubuntu Linux (64-bit)"}),
        ("vm-2", "ad-01", {"power": "poweredOn", "guest_family": "WINDOWS", "guest_ip": "192.0.2.22"}),
        ("vm-3", "old-01", {"power": "poweredOff", "guest_family": "LINUX", "guest_ip": "192.0.2.23"}),
        ("vm-4", "notools", {"power": "poweredOn", "guest_family": "LINUX"}),
    ]
    for sid, name, attrs in vms:
        conn.execute("INSERT INTO inventory_items (id, snapshot_id, connector_id, kind, stable_id, name, attributes, "
                     "observed_at) VALUES (%s, %s, %s, 'vm', %s, %s, %s, now())",
                     (uuid7(), snap, cid, sid, name, json.dumps(attrs)))
    conn.commit()
    with conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL ROLE rackloom_worker")
        assert discovery.sync_vcenter(conn) == 1
        discovery.approve_endpoints(conn)
        t = _target(conn, "192.0.2.21")
        assert t["source"] == "vcenter" and t["name"] == "web-01" and t["vm_stable_id"] == "vm-1"
        assert t["guest_os"] == "Ubuntu Linux (64-bit)"
        assert conn.execute("SELECT 1 FROM approved_endpoints WHERE scheme = 'ssh' AND host = '192.0.2.21'").fetchone()
        job = discovery.ensure_schedule(conn)
        assert job is not None and job["payload"] == {"mode": "cycle", "scheduled": True}
        assert discovery.ensure_schedule(conn)["id"] == job["id"]
        # La VM change d'adresse : nouvelle clé à relever, jamais reprise de l'ancienne.
        conn.execute("UPDATE inventory_items SET attributes = attributes || '{\"guest_ip\": \"192.0.2.31\"}' "
                     "WHERE stable_id = 'vm-1'")
        discovery.sync_vcenter(conn)
        moved = conn.execute("SELECT * FROM discovery_targets WHERE vm_stable_id = 'vm-1'").fetchone()
        assert moved["address"] == "192.0.2.31" and moved["status"] == "new"
    # Une machine du vCenter se désactive, elle ne se supprime pas.
    discovery.sync_vcenter(conn)
    conn.commit()
    tid = _target(conn, "192.0.2.21")["id"]
    assert admin.delete(f"{API}/admin/discovery/targets/{tid}").json()["code"] == "vcenter_target"
    view = admin.put(f"{API}/admin/discovery/settings", json={"include_vcenter_linux": False}).json()
    assert all(not t["enabled"] for t in view["targets"] if t["source"] == "vcenter")


# --- Suivi des applications et des conteneurs d'infrastructure ---------------------------------------------


def _plant_target(conn, address: str, output: str) -> dict:
    tid = uuid7()
    conn.execute("INSERT INTO discovery_targets (id, address, name, source) VALUES (%s, %s, %s, 'manual')",
                 (tid, address, address))
    target = discovery.get_target(conn, tid)
    run = conn.execute("INSERT INTO discovery_runs (id, mode) VALUES (%s, 'cycle') RETURNING id", (uuid7(),)).fetchone()
    discovery.record_result(conn, target, run["id"], parse.parse(output.encode()))
    return discovery.get_target(conn, tid)


def test_conteneurs_d_infrastructure_lus_par_la_decouverte(api, conn, demo, worker):
    alice = api("alice")
    dep_id, change_id = _host(conn, demo, alice)
    dep = conn.execute("SELECT * FROM deployments WHERE id = %s", (dep_id,)).fetchone()
    conn.execute(
        "INSERT INTO hosts (id, project_id, environment_id, deployment_id, template_version_id, change_id, stack_id, "
        "vm_stable_id, name, address, deployment_state) VALUES (%s, %s, %s, %s, %s, %s, %s, 'vm-t', "
        "'vit-dev-ctr-01', %s, 'verified')",
        (uuid7(), dep["project_id"], dep["environment_id"], dep_id, dep["template_version_id"], change_id,
         dep["stack_id"], ADDR),
    )
    _plant_target(conn, ADDR, _output())
    conn.commit()
    alice.post(f"{API}/projects/vitrine/fleet/hosts/{dep_id}/observe")
    worker.drain(kinds=["infra_observe"])
    host = next(i for i in alice.get(f"{API}/projects/vitrine/fleet").json()["infra"]
                if i["deployment_id"] == str(dep_id))
    comps = {c["slug"]: c for c in host["components"]}
    assert comps["traefik"]["status"] == "conform" and comps["traefik"]["simulated"] is False
    assert comps["docker"]["status"] == "conform"
    obs = conn.execute("SELECT * FROM infra_observations WHERE deployment_id = %s ORDER BY observed_at DESC",
                       (dep_id,)).fetchone()
    assert obs["source"] == "ssh-discovery" and obs["observed"]["machine"] == ADDR

    # Image remplacée à la main sur la machine : écart, sans correction.
    conn.execute("DELETE FROM discovery_targets")
    _plant_target(conn, ADDR, _output(traefik_image="docker.io/library/traefik:latest"))
    conn.commit()
    alice.post(f"{API}/projects/vitrine/fleet/hosts/{dep_id}/observe")
    worker.drain(kinds=["infra_observe"])
    host = next(i for i in alice.get(f"{API}/projects/vitrine/fleet").json()["infra"]
                if i["deployment_id"] == str(dep_id))
    traefik = next(c for c in host["components"] if c["slug"] == "traefik")
    assert traefik["status"] == "drift" and traefik["simulated"] is False

    # T04 : découverte arrêtée depuis plus de 26 heures : « Lecture périmée », datée de la dernière lecture
    # réelle, jamais remplacée par une lecture simulée ; l'écart n'est plus compté.
    old = clock.now() - timedelta(days=3)
    conn.execute("UPDATE discovery_targets SET last_ok_at = %s", (old,))
    conn.commit()
    alice.post(f"{API}/projects/vitrine/fleet/hosts/{dep_id}/observe")
    worker.drain(kinds=["infra_observe"])
    body = alice.get(f"{API}/projects/vitrine/fleet").json()
    host = next(i for i in body["infra"] if i["deployment_id"] == str(dep_id))
    assert not any(c["simulated"] for c in host["components"])
    assert {c["status"] for c in host["components"]} == {"stale_read"} and host["drift"] is False
    assert all(c["reading"]["read_at"].startswith(old.date().isoformat()) for c in host["components"])
    assert all(c["reading"]["source_label"] == "Découverte SSH" for c in host["components"])

    # Machine déclarée mais jamais lue : « Observation indisponible », pas de lecture simulée.
    conn.execute("UPDATE discovery_targets SET last_ok_at = NULL")
    conn.commit()
    alice.post(f"{API}/projects/vitrine/fleet/hosts/{dep_id}/observe")
    worker.drain(kinds=["infra_observe"])
    host = next(i for i in alice.get(f"{API}/projects/vitrine/fleet").json()["infra"]
                if i["deployment_id"] == str(dep_id))
    assert {c["status"] for c in host["components"]} == {"unavailable"}
    assert not any(c["simulated"] for c in host["components"])

    # Machine retirée de la découverte : la lecture redevient simulée, affichée « Simulé ».
    conn.execute("UPDATE discovery_targets SET enabled = false")
    conn.commit()
    alice.post(f"{API}/projects/vitrine/fleet/hosts/{dep_id}/observe")
    worker.drain(kinds=["infra_observe"])
    host = next(i for i in alice.get(f"{API}/projects/vitrine/fleet").json()["infra"]
                if i["deployment_id"] == str(dep_id))
    assert {c["status"] for c in host["components"]} == {"simulated"}


def test_observation_d_un_conteneur(conn):
    target = _plant_target(conn, ADDR, _output())
    seen = discovery.observed_container(conn, target, "portail-web", "portail.demo.invalid")
    assert seen["state"] == "running" and seen["image"] == APP_IMAGE and seen["restarts"] == 1
    assert seen["health"] == "healthy" and seen["machine"] == ADDR
    missing = discovery.observed_container(conn, target, "absent", None)
    assert missing["state"] == "absent" and missing["image"] is None


# --- Lecture stricte de la sortie -----------------------------------------------------------------------------


def test_lecture_stricte_de_la_sortie():
    out = parse.parse(_output().encode())
    assert out["hostname"] == "vit-dev-ctr-01" and out["ignored"] == 2
    assert {w["name"] for w in out["workloads"]} == {"portail-web", "rackloom-traefik", "panier-7d9f"}
    assert all("env" not in w for w in out["workloads"])
    with pytest.raises(parse.ParseError) as exc:
        parse.parse(b"Welcome!\n")
    assert exc.value.code == "script_missing"
    with pytest.raises(parse.ParseError) as exc:
        parse.parse(b'{"t":"host","v":1,"hostname":"x"}\n')
    assert exc.value.code == "output_truncated"
    with pytest.raises(parse.ParseError) as exc:
        parse.parse(b'{"t":"host","v":2,"hostname":"x"}\n{"t":"end"}\n')
    assert exc.value.code == "script_version"
    hostile = (b'{"t":"host","v":1,"hostname":"x\\u001b[31m"}\n'
               b'{"t":"c","id":"z","name":"../../etc","image":"$(rm -rf /)","state":"pwned"}\n'
               b'{"t":"c","id":"y","name":"ok","image":"nginx:1","state":"pwned"}\n{"t":"end"}\n')
    out = parse.parse(hostile)
    assert [w["name"] for w in out["workloads"]] == ["ok"]
    assert out["workloads"][0]["state"] == "unknown" and out["hostname"] == "x[31m"
    with pytest.raises(parse.ParseError):
        parse.parse(b"x" * (parse.MAX_BYTES + 1))


def test_ancre_et_identite_du_certificat(conn, worker_env):
    from rackloom import sshca

    with pytest.raises(ValueError):
        sshca.issue_for_job(conn, job_id=None, identity="rackloom-discover", host_names=[ADDR])  # CA de labo
    sshca.ensure_discovery_ca(conn)
    with pytest.raises(ValueError):
        sshca.issue_for_job(conn, job_id=None, identity="rackloom-collect", host_names=[ADDR], purpose="discovery")
    issued = sshca.issue_for_job(conn, job_id=None, identity="rackloom-discover", host_names=[ADDR],
                                 purpose="discovery", ttl_seconds=900)
    cert = sshca.parse_certificate(issued.certificate)
    assert cert.extensions == {} and cert.critical_options == {}
    assert [p.decode() for p in cert.valid_principals] == [f"rackloom-discover@{ADDR}"]
    assert UUID(str(discovery.connector(conn)["id"]))
