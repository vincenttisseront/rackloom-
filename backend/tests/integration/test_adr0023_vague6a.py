"""ADR-0023, vague 6a : recherche globale ⌘K et notifications Teams, Slack, e-mail.

Niveau de preuve : testé localement (PostgreSQL éphémère). Webhooks : transport HTTP de test (aucun appel
extérieur) ; e-mail : relais SMTP fictif local avec STARTTLS et certificat de test. Aucun service réel.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import socket
import socketserver
import ssl
import threading
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
import yaml
from test_adr0023_vague4b import _host

from rackloom import events
from rackloom.channels import send
from rackloom.ids import uuid7
from rackloom.intake import suites

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]
HOOK = "https://hooks.example.invalid/services/T000/B000/abcdefghijklmnop"


@contextmanager
def _as_worker(conn):
    """Transaction validée sous le rôle du worker (droits réels de la faucheuse)."""
    conn.commit()
    with conn.transaction():
        conn.execute("SET LOCAL ROLE rackloom_worker")
        yield conn
    conn.commit()


def _from_now(conn):
    """Les canaux partent du dernier événement : l'historique planté par le profil de démo n'est pas rejoué."""
    conn.execute("UPDATE channel_cursor SET last_event_id = (SELECT COALESCE(max(id), 0) FROM events)")
    conn.commit()


def _change(alice, title="Portail de la vitrine"):
    return alice.post(f"{API}/projects/vitrine/changes", json={"title": title}).json()


def _state(conn, demo, change, to):
    env = demo.env("vitrine", "dev")
    events.emit(conn, type="change.state", source="system", project_id=demo.project("vitrine")["id"],
                correlation_id=change["id"], environment_id=env["id"], data={"from": "x", "to": to},
                dedupe_key=f"change.state:{change['id']}:{to}")
    conn.commit()


# --- Recherche ---------------------------------------------------------------------------------------


def test_recherche_limitee_au_perimetre(api, conn, demo):
    alice = api("alice")
    c = _change(alice, "Portail des partenaires")
    dep_id, change_id = _host(conn, demo, alice)
    dep = conn.execute("SELECT * FROM deployments WHERE id = %s", (dep_id,)).fetchone()
    host_id = uuid7()
    conn.execute(
        "INSERT INTO hosts (id, project_id, environment_id, deployment_id, template_version_id, change_id, stack_id, "
        "vm_stable_id, name) VALUES (%s, %s, %s, %s, %s, %s, %s, 'vm-1', 'vit-dev-portail-01')",
        (host_id, dep["project_id"], dep["environment_id"], dep_id, dep["template_version_id"], change_id,
         dep["stack_id"]),
    )
    conn.commit()
    r = alice.get(f"{API}/search", params={"q": "portail"})
    assert r.status_code == 200, r.text
    groups = {g["key"]: g for g in r.json()["groups"]}
    assert any("Portail des partenaires" in i["label"] for i in groups["changes"]["items"])
    assert groups["hosts"]["items"][0]["href"] == f"/machines/{host_id}"
    seq = conn.execute("SELECT seq FROM changes WHERE id = %s", (c["id"],)).fetchone()["seq"]
    by_ref = alice.get(f"{API}/search", params={"q": f"CHG-{seq:04d}"}).json()
    assert by_ref["groups"][0]["items"][0]["href"] == f"/demandes/{c['id']}"
    assert alice.get(f"{API}/search", params={"q": "vitr"}).json()["groups"][0]["key"] == "projects"
    # Hors périmètre : rien ; administrateur sans rôle projet : rien (D7).
    assert api("chloe").get(f"{API}/search", params={"q": "portail"}).json()["total"] == 0
    assert api("admin").get(f"{API}/search", params={"q": "portail"}).json()["total"] == 0
    assert api("david").get(f"{API}/search", params={"q": "portail"}).json()["total"] >= 2
    # Jokers SQL neutralisés, bornes.
    assert alice.get(f"{API}/search", params={"q": "%"}).json()["total"] == 0
    assert alice.get(f"{API}/search", params={"q": "  "}).status_code == 422
    assert alice.get(f"{API}/search", params={"q": "x" * 81}).status_code == 422
    sentence = alice.get(f"{API}/search", params={"q": "une base postgres pour la recette"}).json()
    assert sentence["compose"]["projects"][0]["href"] == "/projets/vitrine/assemblage"


# --- Canaux (administration) -------------------------------------------------------------------------


def _channel(admin, kind, title, **extra):
    r = admin.post(f"{API}/admin/notification-channels", json={"kind": kind, "title": title, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_canal_teams_secret_scelle_et_relais_de_sortie(api, conn, worker_env):
    admin = api("admin")
    ch = _channel(admin, "teams", "Équipe exploitation")
    assert ch["mode"] == "simulated" and ch["secret"] == "à saisir" and ch["slug"] == "teams-equipe-exploitation"
    r = admin.put(f"{API}/admin/notification-channels/{ch['id']}/secret", json={"value": HOOK})
    assert r.status_code == 200, r.text
    assert r.json() == {"channel": ch["slug"], "secret": "webhook_url", "status": "défini",
                        "destination": "hooks.example.invalid"}
    listing = admin.get(f"{API}/admin/notification-channels").json()
    assert HOOK not in json.dumps(listing) and "abcdefghijklmnop" not in json.dumps(listing)
    assert listing["channels"][0]["secret"] == "défini"
    ep = conn.execute("SELECT e.scheme, e.host, e.port FROM approved_endpoints e JOIN notification_channels n "
                      "ON n.connector_id = e.connector_id").fetchall()
    assert [(e["scheme"], e["host"], e["port"]) for e in ep] == [("https", "hooks.example.invalid", 443)]
    for bad in ("http://hooks.example.invalid/x", "https://user:pw@hooks.example.invalid/x", "pas une adresse"):
        r = admin.put(f"{API}/admin/notification-channels/{ch['id']}/secret", json={"value": bad})
        assert r.status_code == 422 and r.json()["code"] == "invalid_secret"
    assert api("alice").get(f"{API}/admin/notification-channels").status_code == 403
    assert api("alice").post(f"{API}/admin/notification-channels", json={"kind": "slack", "title": "x"}
                             ).status_code == 403
    audit = conn.execute("SELECT targets FROM audit_log WHERE action = 'channel.secret.put'").fetchone()
    assert "abcdefghijklmnop" not in json.dumps(audit["targets"])


def test_canal_email_jamais_en_clair(api, conn):
    admin = api("admin")
    ch = _channel(admin, "email", "Messagerie", mode="real")
    r = admin.put(f"{API}/admin/notification-channels/{ch['id']}", json={
        "smtp_host": "smtp.example.invalid", "smtp_port": 587, "security": "none", "from_address": "rl@x.invalid"})
    assert r.status_code == 422 and r.json()["field"] == "/security"
    r = admin.put(f"{API}/admin/notification-channels/{ch['id']}", json={
        "smtp_host": "smtp.example.invalid", "smtp_port": 587, "security": "starttls",
        "from_address": "rackloom@example.invalid"})
    assert r.status_code == 200 and r.json()["ready"] is True
    ep = conn.execute("SELECT scheme, host, port FROM approved_endpoints WHERE host = 'smtp.example.invalid'"
                      ).fetchone()
    assert (ep["scheme"], ep["port"]) == ("smtp", 587)
    slack = _channel(admin, "slack", "Alertes")
    r = admin.put(f"{API}/admin/notification-channels/{slack['id']}", json={"smtp_host": "x.invalid"})
    assert r.status_code == 422


def test_production_refuse_un_canal_simule(conn, demo, monkeypatch):
    from rackloom import channels
    from rackloom.config import get_settings
    from rackloom.errors import ApiError

    monkeypatch.setattr(get_settings(), "profile", "production")
    with pytest.raises(ApiError) as exc:
        channels.create(conn, demo.principal("admin"), {"kind": "slack", "title": "Alertes", "mode": "simulated"})
    assert exc.value.code == "simulated_in_production"
    # Sans mode précisé, le profil production crée un canal réel.
    assert channels.create(conn, demo.principal("admin"), {"kind": "slack", "title": "Alertes"})["mode"] == "real"


# --- Diffusion d'un projet et e-mail personnel --------------------------------------------------------


def test_diffusion_projet_et_e_mail_personnel_relus_a_l_envoi(api, conn, demo):
    admin, alice, bruno = api("admin"), api("alice"), api("bruno")
    teams = _channel(admin, "teams", "Exploitation")
    # Sans canal e-mail : choix personnel refusé, « non disponible ».
    pref = bruno.get(f"{API}/me/notification-preferences").json()
    assert pref["email"]["available"] is False and "non disponible" in pref["email"]["label"]
    assert bruno.put(f"{API}/me/notification-preferences", json={"categories": ["approvals"]}).status_code == 422
    _channel(admin, "email", "Messagerie")

    r = alice.post(f"{API}/projects/vitrine/notifications/routes",
                   json={"channel": teams["slug"], "categories": ["approvals", "failures"]})
    assert r.status_code == 200, r.text
    assert [c["key"] for c in r.json()["routes"][0]["categories"]] == ["approvals", "failures"]
    assert alice.post(f"{API}/projects/vitrine/notifications/routes",
                      json={"channel": teams["slug"], "categories": ["successes"]}).status_code == 409
    assert bruno.post(f"{API}/projects/vitrine/notifications/routes",
                      json={"channel": teams["slug"], "categories": ["approvals"]}).status_code == 403
    assert api("chloe").get(f"{API}/projects/vitrine/notifications").status_code == 404
    assert alice.post(f"{API}/projects/vitrine/notifications/routes",
                      json={"channel": teams["slug"], "categories": ["tout"]}).status_code == 422

    assert bruno.put(f"{API}/me/notification-preferences", json={"categories": ["approvals"]}).status_code == 200
    assert alice.put(f"{API}/me/notification-preferences",
                     json={"categories": ["approvals", "failures"]}).json()["email"]["categories"] == [
        "approvals", "failures"]
    assert alice.get(f"{API}/me/notification-preferences").json()["email"]["address"] == "a…@demo.invalid"

    c = _change(alice)
    _from_now(conn)
    _state(conn, demo, c, "plan_ready")
    _state(conn, demo, c, "failed")
    _state(conn, demo, c, "executing")  # ni approbation ni échec : rien
    with _as_worker(conn):
        assert send.fan_out(conn) == 4
        rows = conn.execute("SELECT d.category, d.user_id, n.kind, d.payload FROM channel_deliveries d "
                            "JOIN notification_channels n ON n.id = d.channel_id ORDER BY d.created_at").fetchall()
        assert send.fan_out(conn) == 0
    got = sorted((r["kind"], r["category"], r["user_id"]) for r in rows)
    ids = {n: demo.user(n)["id"] for n in ("alice", "bruno")}
    # « À approuver » par e-mail à Bruno (approbateur) seulement ; l'échec à Alice qui l'a choisi.
    assert got == sorted([("teams", "approvals", None), ("teams", "failures", None),
                          ("email", "approvals", ids["bruno"]), ("email", "failures", ids["alice"])])
    payload = rows[0]["payload"]
    assert payload["title"].startswith("CHG-") and "à approuver" in payload["title"]
    assert payload["url"].endswith(f"/demandes/{c['id']}") and payload["project"] == "Vitrine"

    @contextmanager
    def factory():
        with _as_worker(conn):
            yield conn

    assert send.deliver(factory) == {"delivered": 0, "simulated": 4, "failed": 0}
    project = alice.get(f"{API}/projects/vitrine/notifications").json()
    assert {d["status"] for d in project["deliveries"]} == {"simulated"}
    assert all(d["kind"] == "teams" for d in project["deliveries"])  # les e-mails personnels n'y figurent pas

    # Un rôle retiré arrête l'e-mail ; une règle retirée arrête Teams.
    conn.execute("UPDATE role_bindings SET revoked_at = now() WHERE user_id = %s", (ids["bruno"],))
    conn.commit()
    route = project["routes"][0]["id"]
    assert alice.post(f"{API}/projects/vitrine/notifications/routes/{route}/revoke").status_code == 200
    c2 = _change(alice, "Deuxième")
    _state(conn, demo, c2, "plan_ready")
    with _as_worker(conn):
        assert send.fan_out(conn) == 0


def test_rapport_hebdomadaire_par_e_mail(api, conn, demo):
    from rackloom import clock, reports

    admin, alice = api("admin"), api("alice")
    r = alice.put(f"{API}/projects/vitrine/reports/subscription", json={"channel": "email", "enabled": True})
    assert r.status_code == 422 and r.json()["code"] == "channel_unavailable"
    _channel(admin, "email", "Messagerie")
    r = alice.put(f"{API}/projects/vitrine/reports/subscription", json={"channel": "email", "enabled": True})
    assert r.status_code == 200 and r.json()["email"]["enabled"] is True
    _from_now(conn)
    with _as_worker(conn):
        with clock.frozen_at(dt.datetime(2026, 12, 14, 7, 0, tzinfo=dt.UTC)):
            reports.sweep(conn)
        assert send.fan_out(conn) == 1
        d = conn.execute("SELECT * FROM channel_deliveries").fetchone()
    assert d["category"] == "reports" and d["user_id"] == demo.user("alice")["id"]
    assert d["payload"]["url"].endswith("/projets/vitrine/rapports/2026-12-07")


# --- Expédition réelle (transport et relais de test) --------------------------------------------------


def test_webhook_slack_reel_par_transport_de_test(api, conn, demo, monkeypatch, worker_env):
    admin, alice = api("admin"), api("alice")
    slack = _channel(admin, "slack", "Alertes", mode="real")
    r = admin.put(f"{API}/admin/notification-channels/{slack['id']}/secret", json={"value": HOOK})
    assert r.status_code == 200
    alice.post(f"{API}/projects/vitrine/notifications/routes",
               json={"channel": slack["slug"], "categories": ["failures"]})
    posted: list[dict] = []
    status = {"code": 200}

    def handler(request: httpx.Request) -> httpx.Response:
        posted.append({"url": str(request.url), "body": json.loads(request.content)})
        return httpx.Response(status["code"])

    real_client = httpx.Client
    monkeypatch.setattr(send.httpx, "Client",
                        lambda **kw: real_client(transport=httpx.MockTransport(handler), timeout=kw.get("timeout")))

    @contextmanager
    def factory():
        with _as_worker(conn):
            yield conn

    c = _change(alice)
    _from_now(conn)
    status["code"] = 500
    _state(conn, demo, c, "failed")
    with _as_worker(conn):
        send.fan_out(conn)
    assert send.deliver(factory)["failed"] == 1
    row = conn.execute("SELECT status, attempts, last_error FROM channel_deliveries").fetchone()
    assert (row["status"], row["attempts"], row["last_error"]) == ("pending", 1, "RuntimeError : réponse HTTP 500")
    conn.execute("UPDATE channel_deliveries SET next_attempt_at = now() - interval '1 minute'")
    conn.commit()
    status["code"] = 200
    assert send.deliver(factory)["delivered"] == 1
    body = posted[-1]["body"]
    assert posted[-1]["url"] == HOOK
    assert body["blocks"][1]["elements"][0]["url"].endswith(f"/demandes/{c['id']}")
    assert "en échec" in body["text"]


def _self_signed(tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = dt.datetime.now(dt.UTC)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(minutes=1))
            .not_valid_after(now + dt.timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    cert_file, key_file = tmp_path / "smtp.crt", tmp_path / "smtp.key"
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    return cert_file, key_file


def _smtp_server(cert_file, key_file, received):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert_file, key_file)

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            sock, tls = self.connection, False
            f = sock.makefile("rb")

            def say(line):
                sock.sendall(line.encode() + b"\r\n")

            say("220 localhost ESMTP test")
            while True:
                line = f.readline().decode().strip()
                if not line:
                    return
                cmd = line.split(" ", 1)[0].upper()
                if cmd == "EHLO":
                    say("250-localhost")
                    say("250 AUTH PLAIN" if tls else "250 STARTTLS")
                elif cmd == "STARTTLS":
                    say("220 go")
                    sock = ctx.wrap_socket(sock, server_side=True)
                    f, tls = sock.makefile("rb"), True
                elif cmd == "AUTH":
                    received.append({"auth": base64.b64decode(line.split()[2]).split(b"\0")[1:]})
                    say("235 ok")
                elif cmd in ("MAIL", "RCPT"):
                    received.append({cmd.lower(): line})
                    say("250 ok")
                elif cmd == "DATA":
                    say("354 go")
                    data = b""
                    while not data.endswith(b"\r\n.\r\n"):
                        data += f.readline()
                    received.append({"data": data.decode()})
                    say("250 queued")
                elif cmd == "QUIT":
                    say("221 bye")
                    return
                else:
                    say("502 no")

    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_e_mail_reel_starttls_par_relais_local(api, conn, demo, tmp_path, monkeypatch, worker_env):
    cert_file, key_file = _self_signed(tmp_path)
    received: list[dict] = []
    server = _smtp_server(cert_file, key_file, received)
    port = server.server_address[1]
    try:
        admin, bruno = api("admin"), api("bruno")
        ch = _channel(admin, "email", "Messagerie", mode="real")
        r = admin.put(f"{API}/admin/notification-channels/{ch['id']}", json={
            "smtp_host": "localhost", "smtp_port": port, "security": "starttls",
            "from_address": "rackloom@example.invalid", "username": "rackloom"})
        assert r.status_code == 200, r.text
        assert admin.put(f"{API}/admin/notification-channels/{ch['id']}/secret",
                         json={"value": "mot-de-passe-smtp-de-test"}).status_code == 200
        bruno.put(f"{API}/me/notification-preferences", json={"categories": ["approvals"]})
        original = ssl.create_default_context
        monkeypatch.setattr(send.ssl, "create_default_context", lambda: original(cafile=cert_file))
        c = _change(api("alice"))
        _from_now(conn)
        _state(conn, demo, c, "plan_ready")

        @contextmanager
        def factory():
            with _as_worker(conn):
                yield conn

        with _as_worker(conn):
            assert send.fan_out(conn) == 1
        assert send.deliver(factory) == {"delivered": 1, "simulated": 0, "failed": 0}
    finally:
        server.shutdown()
        server.server_close()
    assert {"auth": [b"rackloom", b"mot-de-passe-smtp-de-test"]} in received
    assert any("bruno@demo.invalid" in m.get("rcpt", "") for m in received)
    import email
    from email.header import decode_header, make_header

    mail = email.message_from_string(next(m["data"] for m in received if "data" in m))
    subject = str(make_header(decode_header(mail["Subject"])))
    text = mail.get_payload(decode=True).decode()
    assert subject.startswith("[Rackloom] CHG-") and "à approuver" in subject
    assert f"/demandes/{c['id']}" in text and "n'approuve rien" in text
    assert "mot-de-passe" not in text
    # Rien de tout cela n'a touché le réseau extérieur : relais local seulement.
    assert socket.gethostbyname("localhost") in ("127.0.0.1", "::1")


def test_suite_1_7_0_et_accompagnement(api):
    raw = yaml.safe_load((ROOT / "catalog/prompts/accompagnement-etapes/1.7.0/suite.yaml").read_text())
    ids = {s["id"] for s in suites.check(raw, strict=False)["body"]["steps"]}
    assert {"canal/type", "canal/reglages", "diffusion/regles"} <= ids
    r = api("admin").post(f"{API}/coach/assist", json={"wizard": "canal", "step": "reglages",
                                                        "observed": ["channel_simulated"]})
    assert r.status_code == 200 and any("Simulé" in t or "simulé" in t for t in r.json()["tips"])
    r = api("alice").post(f"{API}/coach/assist", json={"wizard": "diffusion", "step": "regles", "project": "vitrine"})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("kind", ["teams", "slack"])
def test_messages_sans_secret_ni_donnee_technique(kind):
    msg = {"title": "CHG-0001 en échec : Portail <b>", "project": "Vitrine", "category": "Échecs",
           "href": "/demandes/x", "url": "https://rackloom.example.invalid/demandes/x"}
    body = json.dumps(send.teams_payload(msg) if kind == "teams" else send.slack_payload(msg))
    assert "rackloom.example.invalid/demandes/x" in body
    if kind == "slack":
        assert "&lt;b&gt;" in body
