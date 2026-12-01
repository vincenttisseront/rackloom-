"""Faux vCenter HTTPS (API REST /api, vCenter 7.0 U2+) et faux Ollama HTTP, jetables, sur 127.0.0.1.

Aucun vCenter ni modèle réel : le niveau de preuve des tests qui les utilisent est « testé localement ».
Tous les noms et identifiants sont fictifs.
"""

from __future__ import annotations

import base64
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

INVENTORY: dict[str, list[dict[str, Any]]] = {
    "/api/vcenter/datacenter": [{"datacenter": "datacenter-3", "name": "dc-test"}],
    "/api/vcenter/cluster": [{"cluster": "domain-c8", "name": "cl-test", "ha_enabled": True, "drs_enabled": False}],
    "/api/vcenter/host": [
        {"host": "host-12", "name": "esx-01.test.invalid", "connection_state": "CONNECTED", "power_state": "POWERED_ON"}
    ],
    "/api/vcenter/datastore": [
        {
            "datastore": "datastore-14",
            "name": "ds-test",
            "type": "VMFS",
            "capacity": 500 * 1024**3,
            "free_space": 200 * 1024**3,
        }
    ],
    "/api/vcenter/network": [{"network": "network-15", "name": "VM Network", "type": "STANDARD_PORTGROUP"}],
    "/api/vcenter/folder": [{"folder": "group-v4", "name": "vm", "type": "VIRTUAL_MACHINE"}],
    "/api/vcenter/vm": [
        {
            "vm": "vm-20",
            "name": "<script>vm-test</script>",
            "power_state": "POWERED_ON",
            "cpu_count": 2,
            "memory_size_MiB": 4096,
        }
    ],
}


def _free_port() -> int:
    sock = socket.create_server(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


class _VcenterHandler(BaseHTTPRequestHandler):
    username = "lecteur@vsphere.test.invalid"
    password = "vc-secret-fixture-42"  # noqa: S105 — fixture locale
    token = "session-de-test"  # noqa: S105
    calls: list[str] = []

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _send(self, code: int, payload: Any) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        self.calls.append(f"POST {self.path}")
        if self.path != "/api/session":
            self._send(404, {"error_type": "NOT_FOUND"})
            return
        expected = base64.b64encode(f"{self.username}:{self.password}".encode()).decode()
        if self.headers.get("Authorization") != f"Basic {expected}":
            self._send(401, {"error_type": "UNAUTHENTICATED"})
            return
        self._send(201, self.token)

    def do_DELETE(self) -> None:  # noqa: N802
        self.calls.append(f"DELETE {self.path}")
        self.send_response(204)
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        self.calls.append(f"GET {self.path}")
        if self.headers.get("vmware-api-session-id") != self.token:
            self._send(401, {"error_type": "UNAUTHENTICATED"})
            return
        path = self.path.split("?", 1)[0]
        if path not in INVENTORY:
            self._send(404, {"error_type": "NOT_FOUND"})
            return
        self._send(200, INVENTORY[path])


@contextmanager
def vcenter_https_server(tmp_path: Path) -> Iterator[dict[str, Any]]:
    ca = make_ca("Rackloom vCenter Test CA")
    leaf = make_leaf(ca, HOST)
    chain = tmp_path / "vcenter-srv.pem"
    chain.write_bytes(
        leaf[0].private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        + pem_of(leaf[1]).encode()
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(chain)
    calls: list[str] = []
    handler = type("BoundVcenterHandler", (_VcenterHandler,), {"calls": calls})
    port = _free_port()
    httpd = HTTPServer(("127.0.0.1", port), handler)
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield {
            "url": f"https://{HOST}:{port}",
            "ca_pem": pem_of(ca[1]),
            "username": _VcenterHandler.username,
            "password": _VcenterHandler.password,
            "calls": calls,
        }
    finally:
        httpd.shutdown()
        thread.join(2)


class _OllamaHandler(BaseHTTPRequestHandler):
    models: list[str] = ["llama3.1:8b", "qwen2.5:7b"]
    chats: list[dict[str, Any]] = []
    content: str = "{}"
    token: str | None = None  # proxy à jeton (ADR-0015) : 401 sans « Authorization: Bearer <token> »
    auths: list[str | None] = []

    def _authorized(self) -> bool:
        self.auths.append(self.headers.get("Authorization"))
        if self.token is None or self.headers.get("Authorization") == f"Bearer {self.token}":
            return True
        self._send(401, {"error": "unauthorized"})
        return False

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _send(self, code: int, payload: Any) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if not self._authorized():
            return
        if self.path == "/api/tags":
            self._send(200, {"models": [{"name": m, "model": m} for m in self.models]})
            return
        self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if not self._authorized():
            return
        if self.path != "/api/chat":
            self._send(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        self.chats.append(json.loads(self.rfile.read(length) or b"{}"))
        self._send(200, {"message": {"role": "assistant", "content": self.content}})


@contextmanager
def ollama_http_server(
    content: str = "{}",
    *,
    tls_dir: Path | None = None,
    models: list[str] | None = None,
    token: str | None = None,
) -> Iterator[dict[str, Any]]:
    """`tls_dir` : sert en HTTPS avec un certificat signé par une CA de test jetable (renvoyée en `ca_pem`)."""
    chats: list[dict[str, Any]] = []
    auths: list[str | None] = []
    attrs: dict[str, Any] = {"chats": chats, "content": content, "token": token, "auths": auths}
    if models is not None:
        attrs["models"] = models
    handler = type("BoundOllamaHandler", (_OllamaHandler,), attrs)
    port = _free_port()
    httpd = HTTPServer(("127.0.0.1", port), handler)
    extra: dict[str, Any] = {"url": f"http://127.0.0.1:{port}"}
    if tls_dir is not None:
        ca = make_ca("Rackloom Ollama Test CA")
        leaf = make_leaf(ca, HOST)
        chain = tls_dir / "ollama-srv.pem"
        chain.write_bytes(
            leaf[0].private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
            + pem_of(leaf[1]).encode()
        )
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(chain)
        httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
        extra = {"url": f"https://{HOST}:{port}", "ca_pem": pem_of(ca[1])}
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield {**extra, "chats": chats, "auths": auths}
    finally:
        httpd.shutdown()
        thread.join(2)
