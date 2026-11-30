"""ADR-0013 : le relais de sortie n'ouvre que les endpoints approuvés (CONNECT et HTTP en forme absolue)."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest

from rackloom import egress
from rackloom.connectors import vsphere
from support.vcenter_http import ollama_http_server, vcenter_https_server


@contextmanager
def relay(allow_file: Path) -> Iterator[str]:
    sock = socket.create_server(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    loop = asyncio.new_event_loop()
    allow = egress.Allowlist(allow_file)
    server = loop.run_until_complete(
        asyncio.start_server(lambda r, w: egress.handle(allow, r, w), "127.0.0.1", port)
    )
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        loop.call_soon_threadsafe(server.close)
        loop.call_soon_threadsafe(loop.stop)
        thread.join(2)


def _allow(path: Path, *entries: tuple[str, str, int]) -> None:
    path.write_text(json.dumps({"endpoints": [{"scheme": s, "host": h, "port": p} for s, h, p in entries]}))


def test_relais_autorise_vcenter_approuve(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    allow = tmp_path / "allow.json"
    with vcenter_https_server(tmp_path) as srv, relay(allow) as proxy:
        port = int(srv["url"].rsplit(":", 1)[1])
        for name in ("NO_PROXY", "no_proxy", "https_proxy", "http_proxy", "HTTP_PROXY"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv("HTTPS_PROXY", proxy)

        _allow(allow)  # liste vide : tout est refusé
        assert vsphere.test_connection("localhost", port, srv["ca_pem"])["code"] == "proxy_refused"
        with pytest.raises(vsphere.VsphereError) as refused:
            vsphere.collect_inventory(srv["url"], srv["username"], srv["password"], srv["ca_pem"])
        assert refused.value.code == "proxy_refused"
        assert srv["calls"] == []

        _allow(allow, ("https", "localhost", port))
        assert vsphere.test_connection("localhost", port, srv["ca_pem"])["status"] == "ok"
        items = vsphere.collect_inventory(srv["url"], srv["username"], srv["password"], srv["ca_pem"])
        assert {i["kind"] for i in items} == {"datacenter", "cluster", "host", "datastore", "network", "folder", "vm"}


def test_relais_http_forme_absolue(tmp_path: Path) -> None:
    allow = tmp_path / "allow.json"
    with ollama_http_server() as srv, relay(allow) as proxy:
        port = int(srv["url"].rsplit(":", 1)[1])
        _allow(allow, ("http", "127.0.0.1", port))
        with httpx.Client(proxy=proxy) as client:
            ok = client.get(f"{srv['url']}/api/tags")
            assert ok.status_code == 200 and ok.json()["models"]
            denied = client.get(f"http://127.0.0.1:{port + 1}/api/tags")
            assert denied.status_code == 403
