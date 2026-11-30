"""Relais de sortie de l'appliance (ADR-0013).

L'API et le worker restent sur des réseaux internes, sans route vers l'extérieur. Leurs appels
vers vCenter, Ollama ou Rudder passent par ce relais, seul service attaché au réseau `egress`.
Il n'autorise que les endpoints approuvés par un administrateur (`approved_endpoints`), lus dans
un fichier que l'API réécrit à chaque approbation : le relais n'a ni accès à la base, ni secret.

- `CONNECT hôte:port` (HTTPS de bout en bout : le relais ne voit pas le contenu) ;
- requête HTTP en forme absolue (`http://hôte:port/…`) pour un endpoint approuvé en `http`.

Tout le reste reçoit 403. Le journal ne porte que l'hôte, le port et la décision.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .config import get_settings
from .db import Conn

log = logging.getLogger("rackloom.egress")

MAX_HEAD = 16 * 1024
IDLE_SECONDS = 300


def allowlist(conn: Conn) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT DISTINCT e.scheme, e.host, e.port FROM approved_endpoints e "
        "JOIN connectors c ON c.id = e.connector_id ORDER BY e.host, e.port, e.scheme"
    ).fetchall()
    return [{"scheme": r["scheme"], "host": r["host"].lower(), "port": int(r["port"])} for r in rows]


def sync_allowlist(conn: Conn) -> None:
    """Réécrit la liste lue par le relais. Sans fichier configuré (tests, développement natif) : rien."""
    target = get_settings().egress_allow_file
    if target is None:
        return
    data = json.dumps({"endpoints": allowlist(conn)}, sort_keys=True).encode()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, target)
    except OSError:
        log.exception("liste des endpoints du relais non écrite")


class Allowlist:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.mtime = -1.0
        self.entries: set[tuple[str, str, int]] = set()

    def load(self) -> set[tuple[str, str, int]]:
        try:
            mtime = self.path.stat().st_mtime
        except OSError:
            self.entries = set()
            return self.entries
        if mtime != self.mtime:
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                self.entries = {
                    (str(e["scheme"]), str(e["host"]).lower(), int(e["port"])) for e in raw.get("endpoints", [])
                }
                self.mtime = mtime
            except (OSError, ValueError, KeyError, TypeError):
                log.error("liste des endpoints illisible : tout est refusé")
                self.entries = set()
        return self.entries

    def allows(self, scheme: str, host: str, port: int) -> bool:
        entries = self.load()
        host = host.lower()
        if scheme == "connect":
            return any(h == host and p == port for _, h, p in entries)
        return (scheme, host, port) in entries


def _split_hostport(value: str, default_port: int) -> tuple[str, int] | None:
    value = value.strip()
    if value.startswith("["):
        return None  # IPv6 littéral : non pris en charge
    host, sep, port = value.rpartition(":")
    if not sep:
        host, port = value, str(default_port)
    if not host or not port.isdigit() or not 0 < int(port) < 65536:
        return None
    return host, int(port)


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while True:
            chunk = await asyncio.wait_for(reader.read(65536), IDLE_SECONDS)
            if not chunk:
                break
            writer.write(chunk)
            await writer.drain()
    except (TimeoutError, ConnectionError, OSError):
        pass
    finally:
        try:
            writer.close()
        except OSError:
            pass


async def _refuse(writer: asyncio.StreamWriter, code: int, reason: str) -> None:
    body = reason.encode()
    writer.write(
        f"HTTP/1.1 {code} {reason}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body
    )
    try:
        await writer.drain()
    finally:
        writer.close()


async def handle(allow: Allowlist, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 30)
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, TimeoutError, ConnectionError):
        writer.close()
        return
    lines = head.decode("latin-1").split("\r\n")
    parts = lines[0].split(" ")
    if len(parts) != 3:
        await _refuse(writer, 400, "Bad Request")
        return
    method, target, version = parts
    if method == "CONNECT":
        hp = _split_hostport(target, 443)
        if hp is None or not allow.allows("connect", *hp):
            log.warning("refusé CONNECT %s", target[:200])
            await _refuse(writer, 403, "Forbidden")
            return
        try:
            up_r, up_w = await asyncio.wait_for(asyncio.open_connection(*hp), 15)
        except (OSError, TimeoutError):
            await _refuse(writer, 502, "Bad Gateway")
            return
        log.info("autorisé CONNECT %s:%s", *hp)
        writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        await writer.drain()
        await asyncio.gather(_pipe(reader, up_w), _pipe(up_r, writer))
        return
    url = urlsplit(target)
    if url.scheme != "http" or not url.hostname or url.username or url.password:
        await _refuse(writer, 403, "Forbidden")
        return
    port = url.port or 80
    if not allow.allows("http", url.hostname, port):
        log.warning("refusé HTTP %s:%s", url.hostname, port)
        await _refuse(writer, 403, "Forbidden")
        return
    try:
        up_r, up_w = await asyncio.wait_for(asyncio.open_connection(url.hostname, port), 15)
    except (OSError, TimeoutError):
        await _refuse(writer, 502, "Bad Gateway")
        return
    log.info("autorisé HTTP %s:%s", url.hostname, port)
    path = url.path or "/"
    if url.query:
        path += f"?{url.query}"
    kept = [
        line
        for line in lines[1:]
        if line and line.split(":", 1)[0].strip().lower() not in ("proxy-connection", "connection", "keep-alive")
    ]
    request = "\r\n".join([f"{method} {path} {version}", *kept, "Connection: close", "", ""])
    up_w.write(request.encode("latin-1"))
    await up_w.drain()
    await asyncio.gather(_pipe(reader, up_w), _pipe(up_r, writer))


async def serve(host: str, port: int, allow_file: Path) -> None:
    allow = Allowlist(allow_file)
    server = await asyncio.start_server(lambda r, w: handle(allow, r, w), host, port, limit=MAX_HEAD)
    log.info("relais de sortie à l'écoute sur %s:%s", host, port)
    async with server:
        await server.serve_forever()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    settings = get_settings()
    allow_file = settings.egress_allow_file or Path("/var/lib/rackloom/egress/allow.json")
    asyncio.run(serve("0.0.0.0", int(os.environ.get("RACKLOOM_EGRESS_PORT", "3128")), allow_file))  # noqa: S104


if __name__ == "__main__":
    main()
