"""Faux Ipnoria HTTPS (API d'intégration `/api/integration/v1`), jetable, sur 127.0.0.1.

Il reproduit le CONTRAT documenté par Ipnoria (idempotence par référence, conflits, états, forme des
réponses) et sait tomber en panne à la demande (réponse perdue après écriture, 5xx après écriture,
corps illisible) pour exercer le statut « incertain ». Aucun Ipnoria réel : niveau de preuve « testé
localement ». Tous les noms sont fictifs (`*.example.test`).
"""

from __future__ import annotations

import hashlib
import json
import socket
import ssl
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization

from .rudder_http import HOST, make_ca, make_leaf, pem_of

API = "/api/integration/v1"
SPEC_KEYS = {"hostname", "zone", "subnet", "ip", "aliases", "ttl", "comment", "confirm"}


class FakeIpnoria:
    """État et règles du faux serveur (indépendant de HTTP, donc testable seul)."""

    def __init__(self, *, token: str, zones: tuple[str, ...], rate_limit: int | None = None) -> None:
        self.token = token
        self.zones = zones
        self.rate_limit = rate_limit
        self.refs: dict[str, dict[str, Any]] = {}
        self.taken_names: set[str] = set()  # noms déjà portés par un A/AAAA dans une zone
        self.used_ips: set[str] = set()
        self.log: list[dict[str, Any]] = []
        self.fail_mode: str | None = None  # voir `handle`
        self.hits = 0
        self.lock = threading.Lock()

    # -- aides ---------------------------------------------------------------------------
    @staticmethod
    def _hash(spec: dict[str, Any]) -> str:
        norm = {k: spec.get(k) for k in sorted(SPEC_KEYS - {"confirm"})}
        norm["aliases"] = sorted(
            ({"name": a["name"].lower().rstrip("."), "ttl": a.get("ttl")} for a in spec.get("aliases", [])),
            key=lambda a: a["name"],
        )
        return hashlib.sha256(json.dumps(norm, sort_keys=True).encode()).hexdigest()

    @staticmethod
    def _err(status: int, code: str, problems: list[dict[str, Any]] | None = None) -> tuple[int, dict[str, Any]]:
        return status, {"statusCode": status, "statusMessage": code, "data": {"code": code, "problems": problems or []}}

    def _view(self, ref: str, reg: dict[str, Any], *, replayed: bool) -> dict[str, Any]:
        fqdn = f"{reg['hostname']}.{reg['zone']}"
        confirmed = reg["state"] == "confirmed"
        aliases = [
            {
                "fqdn": a["name"] if "." in a["name"] else f"{a['name']}.{reg['zone']}",
                "ttl": a.get("ttl"),
                "state": "created" if confirmed else "planned",
            }
            for a in reg["aliases"]
        ]
        records: list[dict[str, Any]] = []
        if confirmed:
            records = [{"type": "A", "fqdn": fqdn, "value": reg["ip"], "ttl": reg.get("ttl"), "zone": reg["zone"]}]
            records += [
                {"type": "CNAME", "fqdn": a["fqdn"], "value": fqdn, "ttl": a["ttl"], "zone": reg["zone"]}
                for a in aliases
            ]
        return {
            "ref": ref,
            "state": reg["state"],
            "replayed": replayed,
            "host": {"fqdn": fqdn, "ip": reg["ip"], "zone": reg["zone"], "subnet": None},
            "records": records,
            "aliases": aliases,
            "ptr": "created" if confirmed else None,
            "dns": {
                "state": "pending_deploy" if confirmed else "not_published",
                "zones": [reg["zone"]] if confirmed else [],
            },
        }

    def _validate(self, spec: Any) -> tuple[int, dict[str, Any]] | None:
        if not isinstance(spec, dict) or set(spec) - SPEC_KEYS:
            return self._err(400, "validation", [{"code": "unknown_field"}])
        if "ip" not in spec and "subnet" not in spec:
            return self._err(400, "validation", [{"code": "ip_or_subnet"}])
        if str(spec.get("zone", "")).lower().rstrip(".") not in self.zones:
            return self._err(403, "zone_not_allowed", [{"code": "zone_not_allowed", "field": "zone"}])
        return None

    # -- routes --------------------------------------------------------------------------
    def handle(
        self, method: str, path: str, body: Any, auth: str | None
    ) -> tuple[int, dict[str, Any] | None, dict[str, str]]:
        with self.lock:
            self.hits += 1
            self.log.append({"method": method, "path": path, "body": body, "auth": auth})
            if auth != f"Bearer {self.token}":
                return (*self._err(401, "invalid_token"), {})
            if self.rate_limit is not None and self.hits > self.rate_limit:
                return (*self._err(429, "rate_limited"), {"Retry-After": "7"})
            status, payload = self._route(method, path, body)
            return status, payload, {}

    def _route(self, method: str, path: str, body: Any) -> tuple[int, dict[str, Any]]:
        if not path.startswith(API + "/"):
            return self._err(404, "not_found")
        rest = path[len(API) :]
        if method == "GET" and rest == "/capabilities":
            return 200, {
                "api": "ipnoria-integration",
                "apiVersion": 1,
                "scope": {"zones": [{"name": z} for z in self.zones]},
            }
        if method == "POST" and rest == "/preview":
            bad = self._validate(body)
            if bad:
                return bad
            return 200, {"ok": True, "written": False, "problems": [], "plan": {"ip": body.get("ip")}}
        if not rest.startswith("/registrations/"):
            return self._err(404, "not_found")
        tail = rest[len("/registrations/") :].split("/")
        ref, action = tail[0], (tail[1] if len(tail) > 1 else "")
        reg = self.refs.get(ref)
        if method == "GET" and not action:
            return (200, self._view(ref, reg, replayed=False)) if reg else self._err(404, "not_found")
        if method == "PUT" and not action:
            return self._put(ref, body)
        if reg is None:
            return self._err(404, "not_found")
        if method == "POST" and action == "confirm":
            if reg["state"] == "released":
                return self._err(409, "ref_released")
            replay = reg["state"] == "confirmed"
            reg["state"] = "confirmed"
            return 200, self._view(ref, reg, replayed=replay)
        if method == "POST" and action == "aliases":
            have = {a["name"] for a in reg["aliases"]}
            new = [a for a in body.get("aliases", []) if a["name"] not in have]
            reg["aliases"] += new
            return 200, {**self._view(ref, reg, replayed=not new), "added": len(new)}
        if method == "DELETE" and not action:
            if reg["state"] == "confirmed":
                return self._err(409, "registration_confirmed")
            reg["state"] = "released"
            self.used_ips.discard(reg["ip"])
            return 200, self._view(ref, reg, replayed=False)
        return self._err(404, "not_found")

    def _put(self, ref: str, spec: Any) -> tuple[int, dict[str, Any]]:
        bad = self._validate(spec)
        if bad:
            return bad
        cur = self.refs.get(ref)
        if cur is not None:
            if cur["hash"] != self._hash(spec):
                return self._err(409, "ref_conflict")
            if cur["state"] == "released":
                return self._err(409, "ref_released")
            if spec.get("confirm"):
                cur["state"] = "confirmed"
            return 200, self._view(ref, cur, replayed=True)
        zone = spec["zone"].lower().rstrip(".")
        fqdn = f"{spec['hostname']}.{zone}"
        if fqdn in self.taken_names:
            return self._err(409, "name_taken", [{"code": "name_taken", "field": "hostname"}])
        if spec["ip"] in self.used_ips:
            return self._err(409, "ip_in_use", [{"code": "ip_in_use", "field": "ip"}])
        reg = {
            "hostname": spec["hostname"], "zone": zone, "ip": spec["ip"], "ttl": spec.get("ttl"),
            "aliases": [{"name": a["name"], "ttl": a.get("ttl", spec.get("ttl"))} for a in spec.get("aliases", [])],
            "state": "confirmed" if spec.get("confirm") else "reserved", "hash": self._hash(spec),
        }  # fmt: skip
        self.refs[ref] = reg
        self.taken_names.add(fqdn)
        self.used_ips.add(reg["ip"])
        return 201, self._view(ref, reg, replayed=False)


class _Handler(BaseHTTPRequestHandler):
    fake: FakeIpnoria

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _serve(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            body = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            body = None
        mode = self.fake.fail_mode
        if mode == "drop_before_store":  # la requête se perd avant tout effet
            self.connection.close()
            return
        status, payload, headers = self.fake.handle(self.command, self.path, body, self.headers.get("Authorization"))
        if mode == "drop_after_store":  # écrit, mais la réponse est perdue
            self.connection.close()
            return
        if mode == "http500_after_store":
            status, payload = 500, {"statusMessage": "boom"}
        if mode == "wrong_ip" and isinstance(payload, dict) and isinstance(payload.get("host"), dict):
            payload["host"]["ip"] = "192.0.2.250"  # le serveur décrit autre chose que la demande
        if mode == "bad_json":
            out = b"<html>pas du json</html>"
        else:
            out = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(out)

    do_GET = do_PUT = do_POST = do_DELETE = _serve  # noqa: N815


@contextmanager
def ipnoria_https_server(
    tmp_path: Path,
    *,
    token: str = "ddi_" + "A1b2C3d4E5f6G7h8I9j0KlMnOpQr",  # noqa: S107 — jeton de fixture local
    zones: tuple[str, ...] = ("lab.example.test", "apps.example.test"),
    rate_limit: int | None = None,
) -> Iterator[dict[str, Any]]:
    """Serveur HTTPS jetable ; `srv["fake"]` donne accès à l'état et aux pannes injectables."""
    ca = make_ca("Rackloom Ipnoria Test CA")
    leaf = make_leaf(ca, HOST)
    chain = tmp_path / "ipnoria-srv.pem"
    chain.write_bytes(
        leaf[0].private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        + pem_of(leaf[1]).encode()
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(chain)
    fake = FakeIpnoria(token=token, zones=zones, rate_limit=rate_limit)
    handler = type("BoundIpnoriaHandler", (_Handler,), {"fake": fake})
    sock = socket.create_server(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    httpd = HTTPServer(("127.0.0.1", port), handler)
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield {
            "url": f"https://{HOST}:{port}",
            "host": HOST,
            "port": port,
            "ca_pem": pem_of(ca[1]),
            "token": token,
            "fake": fake,
        }
    finally:
        httpd.shutdown()
        thread.join(2)
