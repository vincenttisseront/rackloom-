"""Préparation et expédition des messages (ADR-0023, vague 6a).

La faucheuse du worker lit les événements nouveaux, en déduit des envois (`channel_deliveries`, un par canal
et par événement, un par personne pour l'e-mail), puis les expédie : chaque envoi est réservé et validé
avant l'appel au service extérieur, le résultat est écrit dans une nouvelle transaction (invariant 15).
Canal simulé : aucun appel, l'envoi est marqué « simulé ». Les droits d'une personne sont relus à chaque
préparation : un rôle retiré arrête ses e-mails.
"""

from __future__ import annotations

import json
import logging
import smtplib
import socket
import ssl
from datetime import timedelta
from email.message import EmailMessage
from typing import Any
from urllib.parse import urlsplit
from urllib.request import getproxies, proxy_bypass
from uuid import UUID

import httpx

from .. import clock, outcome, secrets, wording
from ..db import Conn, Jsonb
from ..identity.authz import Principal, load_bindings
from ..ids import uuid7
from ..notifications import absolute_url
from . import CATEGORIES, PERSONAL, _ready, _rows

log = logging.getLogger("rackloom.channels")

BATCH = 200
MAX_ATTEMPTS = 5
TIMEOUT = 10.0
FAILURE_STATES = {"failed", "uncertain", "partially_succeeded", "blocked"}
STATE_WORDS = {"plan_ready": "à approuver", "succeeded": "réussie", "failed": "en échec", "uncertain": "incertaine",
               "partially_succeeded": "partiellement réussie", "blocked": "bloquée"}
REAL_CATEGORY = "Demandes réussies"
SIMULATED_CATEGORY = "Demandes terminées en simulation"


# --- Classement des événements ------------------------------------------------------------------------


def category(event: dict[str, Any]) -> str | None:
    t, data = event["type"], event.get("data") or {}
    if t == "change.state":
        to = data.get("to")
        if to == "plan_ready":
            return "approvals"
        if to == "succeeded":
            return "successes"
        if to in FAILURE_STATES:
            return "failures"
        return None
    if t in ("calendar.freeze_added", "environment.frozen", "environment.unfrozen") and event["correlation_id"] is None:
        return "calendar"
    if t == "drift.scanned" and data.get("status") == "drift":
        return "fleet"
    if t in ("lease.reminded", "lease.expired"):
        return "fleet"
    if t == "report.weekly":
        return "reports"
    if t == "secret.rotation_due":
        return "secrets"
    return None


def _message(conn: Conn, event: dict[str, Any], cat: str, project: dict[str, Any]) -> dict[str, Any]:
    data = event.get("data") or {}
    href = f"/projets/{project['slug']}"
    category_label = CATEGORIES[cat]
    nature: str | None = None
    if event["type"] == "change.state" and event["correlation_id"]:
        c = conn.execute("SELECT id, seq, title, kind FROM changes WHERE id = %s",
                         (event["correlation_id"],)).fetchone()
        # T06 : la nature de la demande accompagne la catégorie, en clair.
        nature = wording.kind_label(c["kind"]) if c else None
        word = STATE_WORDS.get(str(data.get("to")), str(data.get("label") or ""))
        # T02 : une demande dont une étape a été simulée n'est jamais annoncée « réussie ».
        if data.get("to") == "succeeded":
            category_label = REAL_CATEGORY
            if data.get("simulated") or (c and outcome.is_simulated(conn, c["id"])):
                word, category_label = outcome.WORDS["simulated"], SIMULATED_CATEGORY
        title = f"CHG-{c['seq']:04d} {word} : {c['title']}" if c else f"Demande {word}"
        href = f"/demandes/{c['id']}" if c else href
    elif event["type"] == "report.weekly":
        title = f"Rapport de la semaine du {data.get('week_label', '')}".strip()
        href = f"/projets/{project['slug']}/rapports/{data.get('week_start')}" if data.get("week_start") else href
    elif event["type"] == "secret.rotation_due":
        title = f"Secret à renouveler : {data.get('label', '')}".strip()
        href = f"/projets/{project['slug']}/secrets"
    elif cat == "calendar":
        title = {"calendar.freeze_added": "Gel planifié", "environment.frozen": "Environnement gelé",
                 "environment.unfrozen": "Gel levé"}[event["type"]]
        href = f"/projets/{project['slug']}/calendrier"
    elif event["type"] == "drift.scanned":
        title = "Écart de configuration lu sur une machine"
        href = f"/projets/{project['slug']}/etat"
    else:
        title = "Bail à échéance" if event["type"] == "lease.reminded" else "Bail expiré"
    if nature:
        category_label = f"{category_label} · {nature}"
    return {"title": title[:200], "project": project["name"], "category": category_label, "href": href,
            "url": absolute_url(href)}


def _can_receive(conn: Conn, user_id: UUID, project_id: UUID, environment_id: UUID | None, cat: str,
                 bindings_cache: dict[UUID, list[Any]]) -> bool:
    user = conn.execute("SELECT status FROM users WHERE id = %s", (user_id,)).fetchone()
    if user is None or user["status"] != "active":
        return False
    if user_id not in bindings_cache:
        bindings_cache[user_id] = load_bindings(conn, user_id)
    p = Principal(user_id=user_id, email="", display_name="", session_id=uuid7(), auth_method="system",
                  auth_time=clock.now(), bindings=bindings_cache[user_id])
    if not p.can_see_project(project_id):
        return False
    if cat == "approvals":
        return p.has_role("approver", project_id, environment_id)
    if cat == "secrets":
        referent = conn.execute("SELECT 1 FROM projects WHERE id = %s AND referent_user_id = %s",
                                (project_id, user_id)).fetchone()
        return referent is not None or any(p.has_role(r, project_id, None) for r in ("project_admin", "operator"))
    return True


def fan_out(conn: Conn) -> int:
    """Événements nouveaux → envois. Le curseur avance dans la même transaction que les envois créés."""
    # Deux workers : un seul prépare à la fois (verrou consultatif, pas de FOR UPDATE sur le curseur).
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('channels:cursor'))")
    cursor = conn.execute("SELECT last_event_id FROM channel_cursor WHERE id = 1").fetchone()
    last = int(cursor["last_event_id"]) if cursor else 0
    events = conn.execute(
        "SELECT id, type, project_id, environment_id, correlation_id, data, dedupe_key FROM events "
        "WHERE id > %s ORDER BY id LIMIT %s",
        (last, BATCH),
    ).fetchall()
    if not events:
        return 0
    channels = {r["id"]: r for r in _rows(conn) if _ready(r)}
    email = next((r for r in channels.values() if r["kind"] == "email"), None)
    routes = conn.execute(
        "SELECT project_id, channel_id, categories FROM notification_routes WHERE revoked_at IS NULL"
    ).fetchall()
    personal = {
        r["user_id"]: list(r["categories"]) for r in conn.execute(
            "SELECT DISTINCT ON (user_id) user_id, categories FROM email_preferences "
            "ORDER BY user_id, created_at DESC, id DESC"
        ).fetchall() if r["categories"]
    }
    cache: dict[UUID, list[Any]] = {}
    made = 0
    for ev in events:
        cat = category(ev)
        if cat is None or ev["project_id"] is None:
            continue
        project = conn.execute("SELECT id, slug, name FROM projects WHERE id = %s", (ev["project_id"],)).fetchone()
        if project is None:
            continue
        msg = _message(conn, ev, cat, project)
        for r in routes:
            if r["project_id"] == ev["project_id"] and cat in r["categories"] and r["channel_id"] in channels:
                made += _enqueue(conn, r["channel_id"], project["id"], None, ev, cat, msg)
        if email is None:
            continue
        if cat == "reports":
            users = [r["user_id"] for r in conn.execute(
                "SELECT DISTINCT ON (user_id) user_id, enabled FROM report_subscriptions WHERE project_id = %s "
                "AND channel = 'email' ORDER BY user_id, created_at DESC, id DESC", (project["id"],)
            ).fetchall() if r["enabled"]]
        else:
            users = [u for u, cats in personal.items() if cat in cats and cat in PERSONAL]
        for user_id in users:
            if _can_receive(conn, user_id, project["id"], ev["environment_id"], cat, cache):
                made += _enqueue(conn, email["id"], project["id"], user_id, ev, cat, msg)
    conn.execute("UPDATE channel_cursor SET last_event_id = %s, updated_at = now() WHERE id = 1", (events[-1]["id"],))
    return made


def _enqueue(conn: Conn, channel_id: UUID, project_id: UUID, user_id: UUID | None, ev: dict[str, Any], cat: str,
             msg: dict[str, Any]) -> int:
    key = f"{ev['dedupe_key']}:{user_id}" if user_id else ev["dedupe_key"]
    row = conn.execute(
        "INSERT INTO channel_deliveries (id, channel_id, project_id, user_id, event_id, category, dedupe_key, payload) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (channel_id, dedupe_key) DO NOTHING RETURNING id",
        (uuid7(), channel_id, project_id, user_id, ev["id"], cat, key[:200], Jsonb(msg)),
    ).fetchone()
    return 1 if row else 0


def enqueue_test(conn: Conn, channel_id: UUID, user_id: UUID) -> UUID:
    msg = {"title": "Message d'essai de Rackloom", "project": "—", "category": "Essai", "href": "/admin/notifications",
           "url": absolute_url("/admin/notifications")}
    row = conn.execute(
        "INSERT INTO channel_deliveries (id, channel_id, user_id, category, dedupe_key, payload) "
        "VALUES (%s, %s, %s, 'test', %s, %s) RETURNING id",
        (uuid7(), channel_id, user_id, f"test:{uuid7()}", Jsonb(msg)),
    ).fetchone()
    assert row is not None
    return UUID(str(row["id"]))


# --- Expédition ---------------------------------------------------------------------------------------


def teams_payload(msg: dict[str, Any]) -> dict[str, Any]:
    """Carte adaptative pour un flux Workflows « webhook → publier dans un canal »."""
    return {"type": "message", "attachments": [{
        "contentType": "application/vnd.microsoft.card.adaptive",
        "content": {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json", "type": "AdaptiveCard", "version": "1.4",
            "body": [
                {"type": "TextBlock", "text": msg["title"], "weight": "Bolder", "wrap": True},
                {"type": "TextBlock", "text": f"{msg['project']} · {msg['category']}", "isSubtle": True, "wrap": True},
            ],
            "actions": [{"type": "Action.OpenUrl", "title": "Ouvrir dans Rackloom", "url": msg["url"]}],
        },
    }]}


def slack_payload(msg: dict[str, Any]) -> dict[str, Any]:
    text = f"*{_slack_escape(msg['title'])}*\n{_slack_escape(msg['project'])} · {msg['category']}"
    return {"text": f"{msg['title']} ({msg['project']})", "blocks": [
        {"type": "section", "text": {"type": "mrkdwn", "text": text}},
        {"type": "actions", "elements": [
            {"type": "button", "text": {"type": "plain_text", "text": "Ouvrir dans Rackloom"}, "url": msg["url"]}]},
    ]}


def _slack_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def email_message(msg: dict[str, Any], sender: str, to: str) -> EmailMessage:
    m = EmailMessage()
    m["Subject"] = f"[Rackloom] {msg['title']}"[:250]
    m["From"] = sender
    m["To"] = to
    m.set_content(
        f"{msg['title']}\n\nProjet : {msg['project']}\nCatégorie : {msg['category']}\n\n"
        f"Ouvrir dans Rackloom : {msg['url']}\n\n"
        "Répondre à ce message n'approuve rien : toute décision se prend dans Rackloom.\n"
        "Vos préférences d'envoi se règlent dans Rackloom, « Mes notifications ».\n"
    )
    return m


def _proxy_for(host: str) -> str | None:
    if host in ("localhost", "127.0.0.1", "::1") or proxy_bypass(host):
        return None
    proxies = getproxies()
    return proxies.get("https") or proxies.get("http") or None


def _tunnel(proxy: str, host: str, port: int) -> socket.socket:
    """Tunnel CONNECT par le relais de sortie (ADR-0013) pour joindre le relais SMTP."""
    p = urlsplit(proxy)
    sock = socket.create_connection((p.hostname or "", p.port or 3128), timeout=TIMEOUT)
    sock.sendall(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode())
    head = b""
    while b"\r\n\r\n" not in head and len(head) < 8192:
        chunk = sock.recv(1024)
        if not chunk:
            break
        head += chunk
    status = head.split(b"\r\n", 1)[0]
    if b" 200" not in status:
        sock.close()
        raise OSError(f"relais de sortie : {status.decode(errors='replace')[:80]}")
    return sock


class _SMTP(smtplib.SMTP):
    def __init__(self, host: str, port: int, proxy: str | None) -> None:
        self._proxy = proxy
        super().__init__(host, port, timeout=TIMEOUT)

    def _get_socket(self, host: str, port: int, timeout: float) -> socket.socket:
        if self._proxy:
            return _tunnel(self._proxy, host, port)
        return socket.create_connection((host, port), timeout)


class _SMTPS(_SMTP):
    def _get_socket(self, host: str, port: int, timeout: float) -> socket.socket:
        raw = super()._get_socket(host, port, timeout)
        return ssl.create_default_context().wrap_socket(raw, server_hostname=host)


def _send_email(channel: dict[str, Any], password: str | None, to: str, msg: dict[str, Any]) -> None:
    cfg = channel["config"]
    host, port = cfg["smtp_host"], int(cfg["smtp_port"])
    proxy = _proxy_for(host)
    cls = _SMTPS if cfg.get("security") == "tls" else _SMTP
    with cls(host, port, proxy) as smtp:
        if cfg.get("security") != "tls":
            smtp.starttls(context=ssl.create_default_context())
        if cfg.get("username") and password:
            smtp.login(cfg["username"], password)
        smtp.send_message(email_message(msg, cfg["from_address"], to))


def _send_webhook(kind: str, url: str, msg: dict[str, Any]) -> None:
    body = teams_payload(msg) if kind == "teams" else slack_payload(msg)
    host = urlsplit(url).hostname or ""
    with httpx.Client(timeout=TIMEOUT, trust_env=False, proxy=_proxy_for(host)) as client:
        r = client.post(url, content=json.dumps(body), headers={"Content-Type": "application/json"})
    if r.status_code >= 300:
        raise RuntimeError(f"réponse HTTP {r.status_code}")


def _claim(conn: Conn) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT d.id FROM channel_deliveries d WHERE d.status = 'pending' AND d.next_attempt_at <= %s "
        "ORDER BY d.created_at LIMIT 20 FOR UPDATE SKIP LOCKED",
        (clock.now(),),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        row = conn.execute(
            "UPDATE channel_deliveries SET status = 'sending', attempts = attempts + 1, next_attempt_at = %s "
            "WHERE id = %s RETURNING *",
            (clock.now(), r["id"]),
        ).fetchone()
        if row is not None:
            out.append(row)
    return out


def deliver(conn_factory: Any) -> dict[str, int]:
    """Réserve des envois (transaction courte), les expédie sans transaction, écrit chaque résultat."""
    with conn_factory() as conn:
        claimed = _claim(conn)
        work = []
        for d in claimed:
            ch = next(iter(_rows(conn, "WHERE n.id = %s", (d["channel_id"],))), None)
            to = None
            if d["user_id"] is not None:
                u = conn.execute("SELECT email FROM users WHERE id = %s", (d["user_id"],)).fetchone()
                to = u["email"] if u else None
            secret = None
            if ch is not None and ch["mode"] == "real":
                ref = (ch["secret_refs"] or {}).get("password" if ch["kind"] == "email" else "webhook_url")
                if ref:
                    try:
                        secret = secrets.reveal(conn, ref).decode()
                    except KeyError:
                        secret = None
            work.append((d, ch, to, secret))
    stats = {"delivered": 0, "simulated": 0, "failed": 0}
    for d, ch, to, secret in work:
        status, error = "delivered", None
        try:
            if ch is None or not ch["enabled"]:
                status, error = "abandoned", "canal retiré ou désactivé"
            elif ch["kind"] == "email" and not to:
                status, error = "abandoned", "aucune adresse pour ce destinataire"
            elif ch["mode"] == "simulated":
                status = "simulated"
            elif ch["kind"] == "email":
                _send_email(ch, secret, str(to), d["payload"])
            elif not secret:
                status, error = "failed", "adresse du webhook non définie"
            else:
                _send_webhook(ch["kind"], secret, d["payload"])
        except Exception as exc:  # noqa: BLE001
            status, error = "failed", type(exc).__name__ + (f" : {exc}" if str(exc) else "")
            log.warning("envoi %s en échec : %s", d["id"], type(exc).__name__)
        with conn_factory() as conn:
            _record(conn, d, status, error)
        stats[status if status in stats else "failed"] += 1
    return stats


def _record(conn: Conn, d: dict[str, Any], status: str, error: str | None) -> None:
    if status == "failed" and d["attempts"] < MAX_ATTEMPTS:
        delay = timedelta(minutes=2 ** d["attempts"])
        conn.execute(
            "UPDATE channel_deliveries SET status = 'pending', next_attempt_at = %s, last_error = %s WHERE id = %s",
            (clock.now() + delay, (error or "")[:300], d["id"]),
        )
        return
    conn.execute(
        "UPDATE channel_deliveries SET status = %s, last_error = %s, delivered_at = %s WHERE id = %s",
        (status, (error or None) and error[:300], clock.now() if status in ("delivered", "simulated") else None,
         d["id"]),
    )


def recover(conn: Conn) -> None:
    """Un envoi resté « en cours » (worker arrêté pendant l'appel) : résultat inconnu, relancé une fois de plus."""
    conn.execute(
        "UPDATE channel_deliveries SET status = 'pending', last_error = 'interrompu : résultat inconnu' "
        "WHERE status = 'sending' AND next_attempt_at < %s",
        (clock.now() - timedelta(minutes=10),),
    )
