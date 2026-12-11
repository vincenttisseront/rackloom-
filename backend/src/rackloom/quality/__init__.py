"""DP16 (ADR-0022) : porte de qualité des images, alimentée par une source d'analyse (Scanoria).

La source dépose un verdict par empreinte d'image avec un jeton dédié ; le verdict est une donnée
non fiable (invariant 14) : schéma strict, aucune URL, affichage échappé. La politique de
l'environnement peut exiger un verdict récent et conforme ; la règle d'admission R150 le revérifie
au démarrage effectif de chaque livraison (invariant 10).
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from .. import audit, clock
from ..apps import IMAGE_RE
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..identity.authz import Principal, require_admin
from ..ids import uuid7
from ..security import new_token, token_hash

TOKEN_PREFIX = "rlq_"  # noqa: S105 (préfixe, pas un secret)
SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
REPORT_RE = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")
COUNT_KEYS = ("critical", "high", "medium", "low")
VERDICTS = {"pass": "Conforme", "warn": "Avertissements", "fail": "Non conforme"}
DEFAULT_GATE = {"required": False, "max_critical": 0, "max_high": 0, "max_age_days": 7}
STATUS_LABELS = {
    "pass": "Analyse conforme",
    "missing": "Aucune analyse reçue pour cette empreinte",
    "stale": "Analyse trop ancienne",
    "failed": "Analyse non conforme",
    "simulated": "Verdict simulé : refusé en production",
}
BLOCK_CODES = {
    "missing": "quality_verdict_missing",
    "stale": "quality_verdict_stale",
    "failed": "quality_gate_failed",
    "simulated": "quality_verdict_simulated",
}


def _bad(field: str, message: str, code: str = "invalid_value") -> ApiError:
    return ApiError(422, code, message, field=field)


def split_image(image: str) -> tuple[str, str]:
    """`registre/chemin[:étiquette]@sha256:…` → (registre/chemin, sha256:…)."""
    m = IMAGE_RE.match(image or "")
    if m is None:
        raise _bad("/image", "référence attendue : registre/chemin[:étiquette]@sha256:<64 hex>", "image_not_pinned")
    return f"{m.group('registry')}/{m.group('path')}", f"sha256:{m.group('sha')}"


# --- Politique ----------------------------------------------------------------------------------


def gate_rules(rules: dict[str, Any] | None) -> dict[str, Any]:
    raw = (rules or {}).get("quality_gate") or {}
    return {**DEFAULT_GATE, **{k: raw[k] for k in DEFAULT_GATE if k in raw}}


def validate_gate(raw: Any) -> dict[str, Any]:
    if raw is None:
        return dict(DEFAULT_GATE)
    if not isinstance(raw, dict):
        raise _bad("/quality_gate", "objet attendu")
    extra = set(raw) - set(DEFAULT_GATE)
    if extra:
        key = sorted(extra)[0]
        raise _bad(f"/quality_gate/{key}", f"champ « {key} » refusé", "unknown_field")
    out = dict(DEFAULT_GATE)
    if "required" in raw:
        if not isinstance(raw["required"], bool):
            raise _bad("/quality_gate/required", "vrai ou faux")
        out["required"] = raw["required"]
    for key, low, high in (("max_critical", 0, 1000), ("max_high", 0, 1000), ("max_age_days", 1, 90)):
        if key in raw:
            value = raw[key]
            if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
                raise _bad(f"/quality_gate/{key}", f"entier entre {low} et {high}")
            out[key] = value
    return out


# --- Sources ------------------------------------------------------------------------------------


def source_view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "slug": row["slug"],
        "title": row["title"],
        "simulated": row["simulated"],
        "created_at": row["created_at"].isoformat(timespec="seconds"),
        "revoked_at": row["revoked_at"].isoformat(timespec="seconds") if row["revoked_at"] else None,
        "verdicts": row.get("verdicts", 0),
        "last_received_at": row["last_received_at"].isoformat(timespec="seconds")
        if row.get("last_received_at")
        else None,
    }


def list_sources(conn: Conn) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT s.*, (SELECT count(*) FROM quality_verdicts v WHERE v.source_id = s.id) AS verdicts, "
        "(SELECT max(received_at) FROM quality_verdicts v WHERE v.source_id = s.id) AS last_received_at "
        "FROM quality_sources s ORDER BY s.created_at"
    ).fetchall()
    return [source_view(r) for r in rows]


def create_source(
    conn: Conn, principal: Principal, *, slug: Any, title: Any, reason: Any, simulated: bool = False
) -> dict[str, Any]:
    """Déclare une source et renvoie son jeton en clair une seule fois."""
    require_admin(principal)
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        raise _bad("/slug", "identifiant attendu : lettres minuscules, chiffres et tirets")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 80:
        raise _bad("/title", "titre requis (80 caractères au plus)")
    reason_s = str(reason or "").strip()
    if not reason_s or len(reason_s) > 500:
        raise _bad("/reason", "motif requis (500 caractères au plus)", "invalid_reason")
    if conn.execute("SELECT 1 FROM quality_sources WHERE slug = %s", (slug,)).fetchone():
        raise ApiError(409, "already_exists", "source d'analyse déjà déclarée", field="/slug")
    token = TOKEN_PREFIX + new_token(32)
    row = conn.execute(
        "INSERT INTO quality_sources (id, slug, title, token_hash, simulated, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s) RETURNING *",
        (uuid7(), slug, title.strip(), token_hash(token), simulated, principal.user_id),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="quality.source.create",
        outcome="ok",
        targets={"source": slug, "simulated": simulated},
        policy_decision={"reason": reason_s},
    )
    return {**source_view(row), "token": token}


def revoke_source(conn: Conn, principal: Principal, slug: str, *, reason: Any) -> dict[str, Any]:
    require_admin(principal)
    reason_s = str(reason or "").strip()
    if not reason_s or len(reason_s) > 500:
        raise _bad("/reason", "motif requis (500 caractères au plus)", "invalid_reason")
    row = conn.execute(
        "UPDATE quality_sources SET revoked_at = now(), revoked_by = %s WHERE slug = %s AND revoked_at IS NULL "
        "RETURNING *",
        (principal.user_id, slug),
    ).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "source d'analyse introuvable ou déjà révoquée")
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="quality.source.revoke",
        outcome="ok",
        targets={"source": slug},
        policy_decision={"reason": reason_s},
    )
    return source_view(row)


def resolve_source(conn: Conn, token: str | None) -> dict[str, Any] | None:
    if not token or not token.startswith(TOKEN_PREFIX):
        return None
    row = conn.execute(
        "SELECT * FROM quality_sources WHERE token_hash = %s AND revoked_at IS NULL", (token_hash(token),)
    ).fetchone()
    return row


# --- Verdicts -----------------------------------------------------------------------------------


def ingest(conn: Conn, source: dict[str, Any], body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise _bad("/", "objet attendu")
    allowed = {"image", "verdict", "counts", "scanned_at", "report_ref"}
    extra = set(body) - allowed
    if extra:
        key = sorted(extra)[0]
        raise _bad(f"/{key}", f"champ « {key} » refusé", "unknown_field")
    repository, digest = split_image(str(body.get("image") or ""))
    verdict = body.get("verdict")
    if verdict not in VERDICTS:
        raise _bad("/verdict", "verdict attendu : pass, warn ou fail")
    counts_raw = body.get("counts")
    if not isinstance(counts_raw, dict) or set(counts_raw) - set(COUNT_KEYS):
        raise _bad("/counts", "compteurs attendus : critical, high, medium, low")
    counts: dict[str, int] = {}
    for key in COUNT_KEYS:
        value = counts_raw.get(key, 0)
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100000:
            raise _bad(f"/counts/{key}", "entier positif attendu")
        counts[key] = value
    try:
        scanned_at = datetime.fromisoformat(str(body.get("scanned_at") or ""))
    except ValueError as exc:
        raise _bad("/scanned_at", "date ISO 8601 attendue") from exc
    if scanned_at.tzinfo is None:
        raise _bad("/scanned_at", "fuseau horaire requis")
    now = clock.now()
    if scanned_at > now + timedelta(minutes=5):
        raise _bad("/scanned_at", "date d'analyse dans le futur")
    report_ref = body.get("report_ref")
    if report_ref is not None and (not isinstance(report_ref, str) or not REPORT_RE.match(report_ref)):
        raise _bad("/report_ref", "référence de rapport : 80 caractères, lettres, chiffres, . _ : -")
    row = conn.execute(
        "INSERT INTO quality_verdicts (id, source_id, repository, digest, verdict, counts, report_ref, scanned_at, "
        "simulated) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            source["id"],
            repository,
            digest,
            verdict,
            Jsonb(counts),
            report_ref,
            scanned_at,
            source["simulated"],
        ),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="system",
        actor_id=f"quality:{source['slug']}",
        action="quality.verdict.ingest",
        outcome="ok",
        targets={"digest": digest, "verdict": verdict, "source": source["slug"]},
    )
    return verdict_view({**row, "source_slug": source["slug"], "source_title": source["title"]})


def verdict_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "id": str(row["id"]),
        "source": row.get("source_slug"),
        "source_title": row.get("source_title"),
        "repository": row["repository"],
        "digest": row["digest"],
        "verdict": row["verdict"],
        "verdict_label": VERDICTS[row["verdict"]],
        "counts": row["counts"],
        "report_ref": row["report_ref"],
        "scanned_at": row["scanned_at"].isoformat(timespec="seconds"),
        "received_at": row["received_at"].isoformat(timespec="seconds"),
        "simulated": row["simulated"],
    }


_LATEST_SQL = (
    "SELECT v.*, s.slug AS source_slug, s.title AS source_title FROM quality_verdicts v "
    "JOIN quality_sources s ON s.id = v.source_id WHERE s.revoked_at IS NULL AND v.digest = %s "
    "ORDER BY v.received_at DESC LIMIT 1"
)


def latest(conn: Conn, digest: str) -> dict[str, Any] | None:
    return conn.execute(_LATEST_SQL, (digest,)).fetchone()


def history(conn: Conn, digests: list[str], limit: int = 50) -> list[dict[str, Any]]:
    if not digests:
        return []
    rows = conn.execute(
        "SELECT v.*, s.slug AS source_slug, s.title AS source_title FROM quality_verdicts v "
        "JOIN quality_sources s ON s.id = v.source_id WHERE v.digest = ANY(%s) "
        "ORDER BY v.received_at DESC LIMIT %s",
        (digests, limit),
    ).fetchall()
    return [v for v in (verdict_view(r) for r in rows) if v is not None]


def judge(row: dict[str, Any] | None, gate: dict[str, Any], *, production: bool) -> tuple[str, str]:
    """Fonction pure : (statut, motif lisible) d'un verdict face aux seuils de la politique."""
    if row is None:
        return "missing", STATUS_LABELS["missing"]
    if production and row["simulated"]:
        return "simulated", STATUS_LABELS["simulated"]
    age = clock.now() - row["received_at"]
    if age > timedelta(days=gate["max_age_days"]):
        return "stale", f"Analyse reçue il y a {age.days} jour(s) : plus de {gate['max_age_days']} jour(s)"
    counts = row["counts"] or {}
    over = []
    if int(counts.get("critical", 0)) > gate["max_critical"]:
        over.append(f"{counts.get('critical')} critique(s) pour {gate['max_critical']} admise(s)")
    if int(counts.get("high", 0)) > gate["max_high"]:
        over.append(f"{counts.get('high')} haute(s) pour {gate['max_high']} admise(s)")
    if row["verdict"] == "fail" or over:
        return "failed", "Analyse non conforme" + (f" : {', '.join(over)}" if over else " (verdict de la source)")
    return "pass", STATUS_LABELS["pass"]


def evaluate(conn: Conn, rules: dict[str, Any] | None, image: str, *, production: bool) -> dict[str, Any]:
    gate = gate_rules(rules)
    try:
        _repo, digest = split_image(image)
    except ApiError:
        return {
            "required": gate["required"],
            "gate": gate,
            "status": "missing",
            "label": "Image non épinglée : aucune analyse possible",
            "blocking": gate["required"],
            "code": BLOCK_CODES["missing"],
            "verdict": None,
        }
    row = latest(conn, digest)
    status, label = judge(row, gate, production=production)
    blocking = gate["required"] and status != "pass"
    return {
        "required": gate["required"],
        "gate": gate,
        "digest": digest,
        "status": status,
        "label": label if gate["required"] else f"{label} (porte non exigée dans cet environnement)",
        "blocking": blocking,
        "code": BLOCK_CODES.get(status, ""),
        "verdict": verdict_view(row),
    }
