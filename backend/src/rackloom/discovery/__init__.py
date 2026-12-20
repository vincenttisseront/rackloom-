"""Découverte automatique des conteneurs Docker et des pods Kubernetes par SSH (ADR-0024).

Lecture seule de bout en bout :

- chaque machine porte un compte `rackloom-discover` posé une fois par `scripts.setup_script` : pas de mot de
  passe, pas de clé fixe, connexion acceptée seulement avec un certificat de 15 minutes signé par la CA de
  découverte, et forcée sur un script qui ne renvoie que des noms, images, états, ports et propriétaires ;
- les machines viennent des VM Linux du vCenter (adresse lue par les VMware Tools) et des adresses ajoutées par
  un administrateur ; chacune devient un endpoint approuvé `ssh` du relais de sortie ;
- la clé d'hôte est relevée sans authentification puis confirmée par un administrateur réauthentifié ; une clé
  qui change bloque la machine jusqu'à une nouvelle confirmation (invariant 25) ;
- le worker lance un runner éphémère (profil `discover`) qui ne joint les machines que par le relais ; la sortie
  est relue strictement (`parse`), jamais exécutée ni interprétée.

Les résultats alimentent l'observation des applications et des conteneurs d'infrastructure (une machine déclarée
n'est jamais lue en simulé : sa lecture est récente, périmée ou indisponible) et proposent l'import d'un conteneur
comme application.
"""

from __future__ import annotations

import ipaddress
import re
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from .. import audit, clock, observation, sshca
from ..connectors import capabilities_for
from ..db import Conn, Jsonb
from ..errors import ApiError, not_found
from ..executions import queue
from ..hosts import fingerprint as key_fingerprint
from ..ids import uuid7

IDENTITY = sshca.DISCOVERY_IDENTITY
CONNECTOR_SLUG = "decouverte"
CONNECTOR_KIND = "discovery"
CHOICES = (0, 15, 30, 60, 120, 240, 720, 1440)
DEFAULT_MINUTES = 60
MAX_TARGETS = 500
# Une lecture plus ancienne que ce délai est « Lecture périmée » (T04) : jamais remplacée par une lecture simulée.
FRESH_FOR = observation.FRESH_FOR
ANCHOR_SOURCE = "discovery"
KEY_TYPE = "ssh-ed25519"

STATUS_LABELS = {
    "new": "Clé d'hôte à relever",
    "key_to_confirm": "Clé d'hôte à confirmer",
    "key_changed": "Clé d'hôte changée : connexion bloquée",
    "ready": "Prête : première lecture au prochain passage",
    "ok": "Lue",
    "not_installed": "Compte de découverte absent ou certificat refusé",
    "auth_failed": "Identifiants refusés par la machine",
    "no_account": "Aucun compte de connexion : choisissez un compte par défaut",
    "unreachable": "Injoignable",
    "refused": "Refusée par le relais de sortie",
    "error": "Erreur de lecture",
}
STATUS_TONES = {
    "new": "neutral",
    "key_to_confirm": "warn",
    "key_changed": "bad",
    "ready": "info",
    "ok": "ok",
    "not_installed": "warn",
    "auth_failed": "bad",
    "no_account": "warn",
    "unreachable": "bad",
    "refused": "bad",
    "error": "bad",
}
FAILURES = {
    "host_key": ("key_changed", "la clé présentée par la machine n'est pas celle confirmée : connexion refusée"),
    "auth_refused": ("not_installed", "certificat refusé : lancez le script d'installation sur la machine"),
    "sudo_refused": ("not_installed", "le compte existe mais la règle sudo du script manque : relancez l'installation"),
    "proxy_refused": ("refused", "le relais de sortie refuse cette adresse"),
    "unreachable": ("unreachable", "la machine ne répond pas sur le port SSH"),
    "timeout": ("unreachable", "délai dépassé"),
    "ssh_error": ("error", "connexion SSH en échec"),
    "no_key": ("unreachable", "aucune clé d'hôte ed25519 présentée"),
    "ca_missing": ("error", "CA de découverte absente : ouvrez l'écran Découverte"),
    "no_account": ("no_account", "aucun compte par défaut ni compte affecté à cette machine"),
    "vault_auth_refused": ("auth_failed", "identifiant, mot de passe ou clé refusé par la machine"),
    "vault_sudo_refused": ("auth_failed", "connexion acceptée mais sudo refusé pour ce compte : ajustez l'élévation"),
    "secret_missing": ("error", "secret du compte absent ou retiré : renouvelez-le dans l'écran Secrets"),
}
_HOST = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,62})(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}))*$")


def _iso(value: Any) -> str | None:
    return value.isoformat() if isinstance(value, datetime) else None


# ── Réglages ────────────────────────────────────────────────────────────────────────────────────────────────


def settings(conn: Conn) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM discovery_settings WHERE id = 1").fetchone()
    if row is None:
        return {"interval_minutes": DEFAULT_MINUTES, "include_vcenter_linux": True, "default_account_id": None,
                "updated_at": None}
    return dict(row)


def set_settings(conn: Conn, actor: UUID, body: dict[str, Any], request_id: str | None) -> dict[str, Any]:
    current = settings(conn)
    minutes = body.get("interval_minutes", current["interval_minutes"])
    include = body.get("include_vcenter_linux", current["include_vcenter_linux"])
    if not isinstance(minutes, int) or isinstance(minutes, bool) or minutes not in CHOICES:
        raise ApiError(
            422,
            "invalid_config",
            "fréquence attendue : " + ", ".join(map(str, CHOICES)) + " minutes",
            field="/interval_minutes",
        )
    if not isinstance(include, bool):
        raise ApiError(
            422, "invalid_config", "include_vcenter_linux attendu : true ou false", field="/include_vcenter_linux"
        )
    conn.execute(
        "INSERT INTO discovery_settings (id, interval_minutes, include_vcenter_linux, updated_by, updated_at) "
        "VALUES (1, %s, %s, %s, now()) ON CONFLICT (id) DO UPDATE SET interval_minutes = EXCLUDED.interval_minutes, "
        "include_vcenter_linux = EXCLUDED.include_vcenter_linux, updated_by = EXCLUDED.updated_by, updated_at = now()",
        (minutes, include, actor),
    )
    if not include:
        conn.execute("UPDATE discovery_targets SET enabled = false, updated_at = now() WHERE source = 'vcenter'")
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(actor),
        action="discovery.settings",
        outcome="ok",
        targets={"interval_minutes": minutes, "include_vcenter_linux": include},
        request_id=request_id,
    )
    return settings(conn)


# ── Machines ────────────────────────────────────────────────────────────────────────────────────────────────


def check_address(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ApiError(422, "invalid_address", "adresse IP ou nom de machine attendu", field="/address")
    text = value.strip().lower()
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        ip = None
    if ip is not None:
        if ip.version != 4:
            raise ApiError(422, "invalid_address", "IPv6 non prise en charge par le relais", field="/address")
        if ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip.is_link_local:
            raise ApiError(422, "invalid_address", "adresse réservée refusée", field="/address")
        return text
    if not _HOST.match(text) or text in ("localhost",) or text.endswith(".localhost"):
        raise ApiError(422, "invalid_address", "adresse IP ou nom de machine attendu", field="/address")
    return text


def _count(conn: Conn) -> int:
    row = conn.execute("SELECT count(*) AS n FROM discovery_targets").fetchone()
    return int(row["n"]) if row else 0


def _anchor(conn: Conn, address: str) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM trust_anchors WHERE address = %s AND key_type = %s", (address, KEY_TYPE)
    ).fetchone()


def get_target(conn: Conn, target_id: UUID) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM discovery_targets WHERE id = %s", (target_id,)).fetchone()
    if row is None:
        raise not_found("machine")
    return row


def add_manual(conn: Conn, actor: UUID, address: Any, name: Any, request_id: str | None) -> dict[str, Any]:
    addr = check_address(address)
    label = name.strip() if isinstance(name, str) and name.strip() else addr
    if len(label) > 120:
        raise ApiError(422, "invalid_name", "nom de 120 caractères au plus", field="/name")
    if conn.execute("SELECT 1 FROM discovery_targets WHERE address = %s", (addr,)).fetchone():
        raise ApiError(409, "already_listed", "cette adresse est déjà dans la liste")
    if _count(conn) >= MAX_TARGETS:
        raise ApiError(409, "too_many_targets", f"{MAX_TARGETS} machines au plus")
    row = conn.execute(
        "INSERT INTO discovery_targets (id, address, name, source, created_by) VALUES (%s, %s, %s, 'manual', %s) "
        "RETURNING *",
        (uuid7(), addr, label, actor),
    ).fetchone()
    assert row is not None
    approve_endpoints(conn)
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(actor),
        action="discovery.target.add",
        outcome="ok",
        targets={"address": addr},
        request_id=request_id,
    )
    return row


def set_enabled(conn: Conn, actor: UUID, target_id: UUID, enabled: Any, request_id: str | None) -> None:
    if not isinstance(enabled, bool):
        raise ApiError(422, "invalid_config", "enabled attendu : true ou false", field="/enabled")
    target = get_target(conn, target_id)
    conn.execute("UPDATE discovery_targets SET enabled = %s, updated_at = now() WHERE id = %s", (enabled, target_id))
    approve_endpoints(conn, prune=True)
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(actor),
        action="discovery.target.enable" if enabled else "discovery.target.disable",
        outcome="ok",
        targets={"address": target["address"]},
        request_id=request_id,
    )


def remove(conn: Conn, actor: UUID, target_id: UUID, request_id: str | None) -> None:
    target = get_target(conn, target_id)
    if target["source"] == "vcenter":
        raise ApiError(409, "vcenter_target", "machine issue du vCenter : désactivez-la plutôt (elle reviendrait)")
    conn.execute("DELETE FROM discovery_targets WHERE id = %s", (target_id,))
    approve_endpoints(conn, prune=True)
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(actor),
        action="discovery.target.remove",
        outcome="ok",
        targets={"address": target["address"]},
        request_id=request_id,
    )


def confirm_keys(conn: Conn, actor: UUID, target_ids: list[UUID], request_id: str | None) -> int:
    """Confirme la clé relevée de chaque machine : elle devient l'ancre de confiance de son adresse."""
    done = 0
    for tid in target_ids:
        target = get_target(conn, tid)
        if not target["seen_key"] or target["status"] not in ("key_to_confirm", "key_changed"):
            continue
        before = _anchor(conn, target["address"])
        conn.execute(
            "INSERT INTO trust_anchors (id, address, key_type, public_key, fingerprint, source, imported_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (address, key_type) DO UPDATE SET "
            "public_key = EXCLUDED.public_key, fingerprint = EXCLUDED.fingerprint, source = EXCLUDED.source, "
            "imported_by = EXCLUDED.imported_by, imported_at = now()",
            (
                uuid7(),
                target["address"],
                KEY_TYPE,
                target["seen_key"],
                target["seen_fingerprint"],
                ANCHOR_SOURCE,
                actor,
            ),
        )
        conn.execute(
            "UPDATE discovery_targets SET status = 'ready', status_detail = NULL, key_confirmed_by = %s, "
            "key_confirmed_at = now(), updated_at = now() WHERE id = %s",
            (actor, tid),
        )
        audit.record(
            conn,
            actor_type="user",
            actor_id=str(actor),
            action="discovery.key.replace" if before else "discovery.key.confirm",
            outcome="ok",
            targets={
                "address": target["address"],
                "fingerprint": target["seen_fingerprint"],
                "previous": before["fingerprint"] if before else None,
            },
            request_id=request_id,
        )
        done += 1
    return done


def connector(conn: Conn) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM connectors WHERE slug = %s", (CONNECTOR_SLUG,)).fetchone()
    if row is not None:
        return row
    created = conn.execute(
        "INSERT INTO connectors (id, slug, kind, mode, capabilities) VALUES (%s, %s, %s, 'real', %s) RETURNING *",
        (uuid7(), CONNECTOR_SLUG, CONNECTOR_KIND, Jsonb(capabilities_for(CONNECTOR_KIND, "real"))),
    ).fetchone()
    assert created is not None
    return created


def approve_endpoints(conn: Conn, *, prune: bool = False) -> None:
    """Chaque machine active devient un endpoint `ssh` approuvé du relais ; `prune` (API) retire les autres."""
    from .. import egress

    row = connector(conn)
    targets = conn.execute("SELECT address, port FROM discovery_targets WHERE enabled").fetchall()
    for t in targets:
        conn.execute(
            "INSERT INTO approved_endpoints (id, connector_id, scheme, host, port) VALUES (%s, %s, 'ssh', %s, %s) "
            "ON CONFLICT (connector_id, scheme, host, port) DO NOTHING",
            (uuid7(), row["id"], t["address"], t["port"]),
        )
    if prune:
        conn.execute(
            "DELETE FROM approved_endpoints e WHERE e.connector_id = %s AND e.scheme = 'ssh' AND NOT EXISTS ("
            "SELECT 1 FROM discovery_targets t WHERE t.enabled AND t.address = e.host AND t.port = e.port)",
            (row["id"],),
        )
    egress.sync_allowlist(conn)


def sync_vcenter(conn: Conn) -> int:
    """Machines Linux allumées du dernier inventaire vCenter réel ayant une adresse IPv4 lue par les VMware Tools."""
    if not settings(conn)["include_vcenter_linux"]:
        return 0
    rows = conn.execute(
        """
        SELECT DISTINCT ON (i.stable_id) i.stable_id, i.name, i.attributes FROM inventory_items i
        JOIN connectors c ON c.id = i.connector_id AND c.kind = 'vsphere' AND c.mode = 'real'
        JOIN inventory_snapshots s ON s.id = i.snapshot_id AND s.status = 'ok'
        WHERE i.kind = 'vm' ORDER BY i.stable_id, s.observed_at DESC
        """
    ).fetchall()
    count = 0
    for r in rows:
        attrs = r["attributes"] or {}
        linux = str(attrs.get("guest_family") or "").upper() in ("LINUX", "LINUX_GUEST")
        if not linux or attrs.get("power") != "poweredOn":
            continue
        try:
            addr = check_address(attrs.get("guest_ip"))
        except ApiError:
            continue
        existing = conn.execute(
            "SELECT * FROM discovery_targets WHERE vm_stable_id = %s OR address = %s ORDER BY (vm_stable_id = %s) DESC "
            "LIMIT 1",
            (r["stable_id"], addr, r["stable_id"]),
        ).fetchone()
        name = str(r["name"])[:120] or addr
        guest_os = str(attrs.get("guest_os") or "")[:200] or None
        if existing is None:
            if _count(conn) >= MAX_TARGETS:
                break
            conn.execute(
                "INSERT INTO discovery_targets (id, address, name, source, vm_stable_id, guest_os) "
                "VALUES (%s, %s, %s, 'vcenter', %s, %s) ON CONFLICT (address) DO NOTHING",
                (uuid7(), addr, name, r["stable_id"], guest_os),
            )
        elif existing["source"] == "vcenter" and existing["address"] != addr:
            # Adresse changée : une nouvelle adresse a sa propre clé d'hôte à confirmer.
            if not conn.execute("SELECT 1 FROM discovery_targets WHERE address = %s", (addr,)).fetchone():
                conn.execute(
                    "UPDATE discovery_targets SET address = %s, name = %s, guest_os = %s, status = 'new', "
                    "seen_key = NULL, seen_fingerprint = NULL, updated_at = now() WHERE id = %s",
                    (addr, name, guest_os, existing["id"]),
                )
        else:
            conn.execute(
                "UPDATE discovery_targets SET name = CASE WHEN source = 'vcenter' THEN %s ELSE name END, "
                "vm_stable_id = coalesce(vm_stable_id, %s), guest_os = %s, updated_at = now() WHERE id = %s",
                (name, r["stable_id"], guest_os, existing["id"]),
            )
        count += 1
    return count


# ── Passages ────────────────────────────────────────────────────────────────────────────────────────────────


def pending_job(conn: Conn) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM jobs WHERE kind = 'discovery_run' AND (state IN ('leased', 'running') OR (state = 'queued' "
        "AND coalesce(payload->>'scheduled', 'false') = 'false')) ORDER BY created_at DESC LIMIT 1"
    ).fetchone()


def request_run(
    conn: Conn, actor: UUID | None, *, mode: str, target_id: UUID | None = None, request_id: str | None = None
) -> dict[str, Any]:
    if mode not in ("cycle", "test"):
        raise ApiError(422, "invalid_mode", "mode attendu : cycle ou test")
    payload: dict[str, Any] = {"mode": mode, "scheduled": False, "requested_by": str(actor) if actor else None}
    if mode == "test":
        if target_id is None:
            raise ApiError(422, "target_required", "choisissez la machine à tester", field="/target_id")
        target = get_target(conn, target_id)
        if not target["enabled"]:
            raise ApiError(409, "target_disabled", "machine désactivée")
        payload["target_ids"] = [str(target_id)]
    elif pending_job(conn) is not None:
        raise ApiError(409, "already_running", "une découverte est déjà en cours")
    sshca.ensure_discovery_ca(conn)
    from . import accounts

    if accounts.default_id(conn) is None and not conn.execute(
        "SELECT 1 FROM discovery_accounts WHERE auth <> 'certificate' LIMIT 1"
    ).fetchone():
        # Seul compte possible : le certificat de l'ADR-0024 (comportement de la 0.22).
        accounts.set_default(conn, actor, accounts.certificate_account(conn)["id"], request_id)
    job = queue.enqueue(
        conn, kind="discovery_run", payload=payload, idempotency_key=f"discovery_run:{mode}:{uuid7()}", max_attempts=1
    )
    audit.record(
        conn,
        actor_type="user" if actor else "system",
        actor_id=str(actor) if actor else "discovery",
        action="discovery.run_queued",
        outcome="ok",
        targets={"mode": mode, "job_id": str(job["id"]), "target_id": str(target_id) if target_id else None},
        request_id=request_id,
    )
    return job


def planned(conn: Conn) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM jobs WHERE kind = 'discovery_run' AND state = 'queued' AND payload->>'scheduled' = 'true' "
        "ORDER BY run_after LIMIT 1"
    ).fetchone()


def ensure_schedule(conn: Conn) -> dict[str, Any] | None:
    """Un seul passage planifié ; recalé sur la fin du dernier passage. Idempotent (faucheuse du worker)."""
    minutes = settings(conn)["interval_minutes"]
    has_targets = conn.execute("SELECT 1 FROM discovery_targets WHERE enabled LIMIT 1").fetchone() is not None
    wants_vcenter = (
        settings(conn)["include_vcenter_linux"]
        and conn.execute("SELECT 1 FROM connectors WHERE kind = 'vsphere' AND mode = 'real' LIMIT 1").fetchone()
        is not None
    )
    if not minutes or not has_account(conn) or not (has_targets or wants_vcenter):
        conn.execute(
            "UPDATE jobs SET state = 'cancelled', finished_at = now(), updated_at = now() WHERE kind = 'discovery_run' "
            "AND state = 'queued' AND payload->>'scheduled' = 'true'"
        )
        return None
    busy = conn.execute(
        "SELECT 1 FROM jobs WHERE kind = 'discovery_run' AND payload->>'mode' = 'cycle' AND (state IN ('leased', "
        "'running') OR (state = 'queued' AND coalesce(payload->>'scheduled', 'false') = 'false'))"
    ).fetchone()
    current = planned(conn)
    if busy is not None:
        return current
    last = conn.execute(
        "SELECT max(finished_at) AS at FROM jobs WHERE kind = 'discovery_run' AND payload->>'mode' = 'cycle' "
        "AND finished_at IS NOT NULL"
    ).fetchone()
    base = (last or {}).get("at") or clock.now()
    at = max(base + timedelta(minutes=minutes), clock.now())
    if current is not None:
        if abs((current["run_after"] - at).total_seconds()) > 60:
            current = conn.execute(
                "UPDATE jobs SET run_after = %s, updated_at = now() WHERE id = %s RETURNING *", (at, current["id"])
            ).fetchone()
        return current
    return queue.enqueue(
        conn,
        kind="discovery_run",
        payload={"mode": "cycle", "scheduled": True},
        idempotency_key=f"discovery_run:scheduled:{uuid7()}",
        run_after=at,
        max_attempts=1,
    )


def has_account(conn: Conn) -> bool:
    """Un compte utilisable par défaut, ou affecté à une machine active : sans lui, aucun passage planifié."""
    from . import accounts

    cache: dict[Any, Any] = {}
    if accounts.usable(conn, accounts.effective(conn, {}, cache)):
        return True
    for r in conn.execute(
        "SELECT DISTINCT account_id FROM discovery_targets WHERE enabled AND account_id IS NOT NULL"
    ).fetchall():
        if accounts.usable(conn, accounts.effective(conn, {"account_id": r["account_id"]}, cache)):
            return True
    return False


def plan(conn: Conn, target_ids: list[str] | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(à relever, à lire) : sans ancre ed25519 confirmée ou clé changée → relevé de clé seulement."""
    rows = conn.execute("SELECT * FROM discovery_targets WHERE enabled ORDER BY address").fetchall()
    if target_ids is not None:
        wanted = set(target_ids)
        rows = [r for r in rows if str(r["id"]) in wanted]
    keyscan, discover = [], []
    for r in rows:
        if r["status"] == "key_changed" or _anchor(conn, r["address"]) is None:
            keyscan.append(r)
        else:
            discover.append(r)
    return keyscan, discover


def known_hosts(conn: Conn, targets: list[dict[str, Any]]) -> str:
    lines = []
    for t in targets:
        a = _anchor(conn, t["address"])
        if a is None:
            continue
        host = t["address"] if t["port"] == 22 else f"[{t['address']}]:{t['port']}"
        lines.append(f"{host} {a['public_key']}\n")
    return "".join(lines)


def record_key(conn: Conn, target: dict[str, Any], key_line: str | None) -> str:
    """Relevé de clé : rien n'est approuvé ici, la machine attend la confirmation d'un administrateur."""
    parts = (key_line or "").split()
    if len(parts) < 2 or parts[0] != KEY_TYPE or not re.fullmatch(r"[A-Za-z0-9+/=]{40,200}", parts[1]):
        record_failure(conn, target, "no_key")
        return "no_key"
    line = f"{parts[0]} {parts[1]}"
    fp = key_fingerprint(line)
    anchor = _anchor(conn, target["address"])
    if anchor is not None and anchor["public_key"] == line:
        status, detail = "ready", None
    elif anchor is not None:
        status, detail = (
            "key_changed",
            "la clé présentée diffère de la clé confirmée le "
            + (anchor["imported_at"].strftime("%d/%m/%Y") if anchor.get("imported_at") else "?"),
        )
    else:
        status, detail = "key_to_confirm", None
    conn.execute(
        "UPDATE discovery_targets SET seen_key = %s, seen_fingerprint = %s, seen_at = now(), status = %s, "
        "status_detail = %s, last_run_at = now(), updated_at = now() WHERE id = %s",
        (line, fp, status, detail, target["id"]),
    )
    return status


def record_failure(conn: Conn, target: dict[str, Any], code: str, detail: str | None = None) -> str:
    status, message = FAILURES.get(code, FAILURES["ssh_error"])
    conn.execute(
        "UPDATE discovery_targets SET status = %s, status_detail = %s, last_run_at = now(), updated_at = now() "
        "WHERE id = %s",
        (status, (detail or message)[:500], target["id"]),
    )
    return status


def record_result(conn: Conn, target: dict[str, Any], run_id: UUID, parsed: dict[str, Any]) -> None:
    conn.execute("DELETE FROM discovered_workloads WHERE target_id = %s", (target["id"],))
    for w in parsed["workloads"]:
        conn.execute(
            "INSERT INTO discovered_workloads (id, target_id, run_id, runtime, namespace, name, image, image_digest, "
            "state, status_text, restarts, health, ports, owner, node, compose_project, compose_service) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                uuid7(),
                target["id"],
                run_id,
                w["runtime"],
                w["namespace"],
                w["name"],
                w["image"],
                w["image_digest"],
                w["state"],
                w["status_text"],
                w["restarts"],
                w["health"],
                w["ports"],
                w["owner"],
                w["node"],
                w["compose_project"],
                w["compose_service"],
            ),
        )
    detail = f"{parsed['ignored']} ligne(s) ignorée(s)" if parsed["ignored"] else None
    conn.execute(
        "UPDATE discovery_targets SET status = 'ok', status_detail = %s, hostname = %s, docker = %s, kubernetes = %s, "
        "last_run_at = now(), last_ok_at = now(), updated_at = now() WHERE id = %s",
        (detail, parsed["hostname"], Jsonb(parsed["docker"]), Jsonb(parsed["kubernetes"]), target["id"]),
    )


def record_run(
    conn: Conn, job: dict[str, Any], mode: str, scheduled: bool, counts: dict[str, int], summary: dict[str, Any]
) -> UUID:
    run_id = uuid7()
    conn.execute(
        "INSERT INTO discovery_runs (id, job_id, mode, scheduled, targets, ok, failed, keys_seen, summary) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            run_id,
            job["id"],
            mode,
            scheduled,
            counts.get("targets", 0),
            counts.get("ok", 0),
            counts.get("failed", 0),
            counts.get("keys", 0),
            Jsonb(summary),
        ),
    )
    return run_id


# ── Lecture par les autres écrans ───────────────────────────────────────────────────────────────────────────


def fresh_target(conn: Conn, address: str | None) -> dict[str, Any] | None:
    """Machine lue récemment à cette adresse, sinon None (l'appelant garde alors la lecture simulée)."""
    if not address:
        return None
    row = conn.execute(
        "SELECT * FROM discovery_targets WHERE address = %s AND enabled AND last_ok_at IS NOT NULL", (address,)
    ).fetchone()
    if row is None or clock.now() - row["last_ok_at"] > FRESH_FOR:
        return None
    return row


def workloads(conn: Conn, target_id: UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT * FROM discovered_workloads WHERE target_id = %s ORDER BY runtime, namespace NULLS FIRST, name",
        (target_id,),
    ).fetchall()


def container(conn: Conn, target: dict[str, Any], name: str | None) -> dict[str, Any] | None:
    if not name:
        return None
    return conn.execute(
        "SELECT * FROM discovered_workloads WHERE target_id = %s AND runtime = 'docker' AND name = %s",
        (target["id"], name),
    ).fetchone()


def _container_port(ports: str | None) -> int | None:
    """Port du conteneur publié en premier (« 0.0.0.0:8080->80/tcp » → 80), pour préremplir une application."""
    m = re.search(r"->(\d{1,5})/tcp", ports or "") or re.match(r"^(\d{1,5})/tcp", ports or "")
    if not m:
        return None
    port = int(m.group(1))
    return port if 1 <= port <= 65535 else None


def import_suggestion(w: dict[str, Any]) -> dict[str, Any] | None:
    """Point de départ pour l'assistant d'application ; l'assistant revalide tout (image par empreinte)."""
    if w["runtime"] != "docker":
        return None
    image = w["image_digest"] if w["image_digest"] and "@sha256:" in w["image_digest"] else None
    base = (w["compose_service"] or w["name"]).lower()
    slug = re.sub(r"[^a-z0-9-]+", "-", base).strip("-")[:40] or "application"
    if not slug[0].isalpha():
        slug = f"app-{slug}"[:40]
    return {
        "slug": slug,
        "title": (w["compose_service"] or w["name"])[:80],
        "image": image,
        "container_port": _container_port(w["ports"]),
    }


def workload_view(w: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(w["id"]),
        "runtime": w["runtime"],
        "namespace": w["namespace"],
        "name": w["name"],
        "image": w["image"],
        "image_digest": w["image_digest"],
        "state": w["state"],
        "status_text": w["status_text"],
        "restarts": w["restarts"],
        "health": w["health"],
        "ports": w["ports"],
        "owner": w["owner"],
        "node": w["node"],
        "compose_project": w["compose_project"],
        "compose_service": w["compose_service"],
        "observed_at": _iso(w["observed_at"]),
        "import": import_suggestion(w),
    }


def _projects_by_address(conn: Conn, addresses: list[str]) -> dict[str, list[dict[str, str]]]:
    rows = conn.execute(
        "SELECT DISTINCT h.address, p.slug, p.name FROM hosts h JOIN projects p ON p.id = h.project_id "
        "WHERE h.address = ANY(%s)",
        (addresses,),
    ).fetchall()
    out: dict[str, list[dict[str, str]]] = {}
    for r in rows:
        out.setdefault(r["address"], []).append({"slug": r["slug"], "name": r["name"]})
    return out


def target_view(
    conn: Conn,
    t: dict[str, Any],
    projects: list[dict[str, str]] | None = None,
    names: dict[Any, str] | None = None,
) -> dict[str, Any]:
    anchor = _anchor(conn, t["address"])
    if names is None:
        names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM discovery_accounts").fetchall()}
    return {
        "id": str(t["id"]),
        "address": t["address"],
        "port": t["port"],
        "name": t["name"],
        "source": t["source"],
        "guest_os": t["guest_os"],
        "enabled": t["enabled"],
        "status": t["status"],
        "status_label": STATUS_LABELS[t["status"]],
        "status_tone": STATUS_TONES[t["status"]],
        "status_detail": t["status_detail"],
        "confirmed_fingerprint": anchor["fingerprint"] if anchor else None,
        "seen_fingerprint": t["seen_fingerprint"] if t["status"] in ("key_to_confirm", "key_changed") else None,
        "key_confirmed_at": _iso(t["key_confirmed_at"]),
        "hostname": t["hostname"],
        "docker": t["docker"],
        "kubernetes": t["kubernetes"],
        "last_run_at": _iso(t["last_run_at"]),
        "last_ok_at": _iso(t["last_ok_at"]),
        "projects": projects or [],
        "account_id": str(t["account_id"]) if t.get("account_id") else None,
        "account_name": names.get(t.get("account_id")) if t.get("account_id") else None,
    }


def job_view(job: dict[str, Any] | None) -> dict[str, Any] | None:
    if job is None:
        return None
    result = job["result"] or {}
    payload = job["payload"] or {}
    return {
        "id": str(job["id"]),
        "state": job["state"],
        "mode": payload.get("mode"),
        "scheduled": bool(payload.get("scheduled")),
        "created_at": _iso(job["created_at"]),
        "finished_at": _iso(job["finished_at"]),
        "message": result.get("message"),
        "counts": result.get("counts"),
        "checks": result.get("checks"),
        "target": result.get("target"),
    }


def view(conn: Conn) -> dict[str, Any]:
    from ..config import get_settings
    from . import accounts as vault

    account_list = vault.view(conn)
    names = {UUID(a["id"]): a["name"] for a in account_list}
    cfg = settings(conn)
    ca = sshca.discovery_ca(conn)
    targets = conn.execute("SELECT * FROM discovery_targets ORDER BY enabled DESC, name, address").fetchall()
    projects = _projects_by_address(conn, [t["address"] for t in targets])
    counts: dict[str, int] = {}
    for t in targets:
        if t["enabled"]:
            counts[t["status"]] = counts.get(t["status"], 0) + 1
    totals = conn.execute(
        "SELECT runtime, count(*) AS n, count(*) FILTER (WHERE state = 'running') AS running "
        "FROM discovered_workloads w JOIN discovery_targets t ON t.id = w.target_id AND t.enabled GROUP BY runtime"
    ).fetchall()
    last_cycle = conn.execute(
        "SELECT * FROM jobs WHERE kind = 'discovery_run' AND payload->>'mode' = 'cycle' AND finished_at IS NOT NULL "
        "ORDER BY finished_at DESC LIMIT 1"
    ).fetchone()
    last_test = conn.execute(
        "SELECT * FROM jobs WHERE kind = 'discovery_run' AND payload->>'mode' = 'test' ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    nxt = planned(conn)
    vcenter = conn.execute("SELECT 1 FROM connectors WHERE kind = 'vsphere' AND mode = 'real' LIMIT 1").fetchone()
    return {
        "account": IDENTITY,
        "accounts": account_list,
        "default_account_id": str(cfg["default_account_id"]) if cfg.get("default_account_id") else None,
        "has_account": has_account(conn),
        "auth_labels": vault.AUTH_LABELS,
        "elevation_labels": vault.ELEVATION_LABELS,
        "ca": {"public_key": ca["public_key"], "fingerprint": ca["fingerprint"]} if ca else None,
        "settings": {
            "interval_minutes": cfg["interval_minutes"],
            "include_vcenter_linux": cfg["include_vcenter_linux"],
            "choices": list(CHOICES),
        },
        "relay": bool(get_settings().discovery_proxy),
        "vcenter_configured": vcenter is not None,
        "targets": [target_view(conn, t, projects.get(t["address"]), names) for t in targets],
        "counts": counts,
        "totals": {r["runtime"]: {"total": r["n"], "running": r["running"]} for r in totals},
        "running": job_view(pending_job(conn)),
        "last_cycle": job_view(last_cycle),
        "last_test": job_view(last_test),
        "next_run_at": _iso(nxt["run_after"]) if nxt else None,
        "status_labels": STATUS_LABELS,
    }


def reading_for_deployment(conn: Conn, deployment_id: UUID | None) -> tuple[str, dict[str, Any] | None]:
    """Ce que la découverte sait des machines de ce déploiement (par l'adresse de leurs fiches machine).

    `fresh` : lue il y a moins de `FRESH_FOR` ; `stale` : dernière lecture réussie plus ancienne ; `unavailable` :
    machine déclarée à la découverte mais jamais lue ; `none` : aucune machine déclarée (seul cas où une lecture
    simulée reste possible, badge « Simulé »).
    """
    if deployment_id is None:
        return "none", None
    rows = conn.execute(
        "SELECT t.* FROM discovery_targets t JOIN hosts h ON h.address = t.address WHERE h.deployment_id = %s "
        "AND t.enabled ORDER BY t.last_ok_at DESC NULLS LAST, h.name",
        (deployment_id,),
    ).fetchall()
    if not rows:
        return "none", None
    best = rows[0]
    if best["last_ok_at"] is None:
        return "unavailable", best
    if clock.now() - best["last_ok_at"] > FRESH_FOR:
        return "stale", best
    return "fresh", best


def target_for_deployment(conn: Conn, deployment_id: UUID | None) -> dict[str, Any] | None:
    """Machine découverte récemment qui porte ce déploiement, sinon None."""
    kind, target = reading_for_deployment(conn, deployment_id)
    return target if kind == "fresh" else None


def unavailable_reading(target: dict[str, Any]) -> dict[str, Any]:
    """Machine déclarée à la découverte mais jamais lue : l'observation est indisponible, pas simulée."""
    detail = STATUS_LABELS.get(str(target.get("status")), str(target.get("status") or ""))
    return {
        "unavailable": f"la découverte SSH n'a encore jamais lu cette machine ({detail})" if detail
        else "la découverte SSH n'a encore jamais lu cette machine",
        "machine": target["address"],
        "read_at": None,
    }


def observed_container(
    conn: Conn, target: dict[str, Any], name: str | None, hostname: str | None = None
) -> dict[str, Any]:
    """Observation d'un conteneur au format de `apps.observe` (lecture réelle, aucune correction)."""
    w = container(conn, target, name)
    if w is None:
        return {
            "container": name,
            "state": "absent",
            "image": None,
            "restarts": None,
            "health": "conteneur introuvable sur la machine",
            "hostname": hostname,
            "observed_at": _iso(target["last_ok_at"]),
            "read_at": _iso(target["last_ok_at"]),
            "machine": target["address"],
        }
    return {
        "container": w["name"],
        "state": w["state"],
        "image": w["image_digest"] or w["image"],
        "restarts": w["restarts"],
        "health": w["health"] or "aucun contrôle de santé déclaré",
        "hostname": hostname,
        "observed_at": _iso(w["observed_at"]),
        "read_at": _iso(target["last_ok_at"]),
        "machine": target["address"],
    }
