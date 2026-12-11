"""Profils d'exposition versionnés (ADR-0022, DP18).

Un profil traduit un niveau d'exposition du besoin (interne, partenaires, Internet) en règles
techniques : point d'entrée, certificat, sources autorisées, en-têtes, limitation de débit, nom
d'hôte. Il vit dans `catalog/exposure/<slug>/<version>/profile.yaml` ; une version chargée est
immuable. Le résolveur lit la dernière version chargée de chaque niveau.
"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path
from typing import Any

import yaml

from ..canonical import digest
from ..db import Conn, Jsonb
from ..ids import uuid7

SCHEMA = "rackloom.exposure-profile/v1"
LEVELS = {"internal": "Interne", "partner": "Partenaires", "public": "Internet"}
SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,40}$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
DOMAIN_RE = re.compile(r"^(?=.{1,200}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$")
KEYS = {
    "schema",
    "slug",
    "version",
    "title",
    "description",
    "exposure",
    "entrypoint",
    "tls",
    "hostname",
    "domains",
    "source_ranges",
    "source_ranges_from_policy",
    "requires_policy",
    "headers",
    "rate_limit",
}
POLICY_SOURCES = {"partner_ranges"}
POLICY_FLAGS = {"public_exposure"}


class ProfileInvalid(Exception):
    pass


def check(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise ProfileInvalid(f"schéma {SCHEMA} attendu")
    unknown = sorted(set(raw) - KEYS)
    if unknown:
        raise ProfileInvalid(f"clé inconnue : {unknown[0]}")
    for key in ("slug", "version", "title", "exposure", "entrypoint", "domains", "headers"):
        if raw.get(key) in (None, "", {}):
            raise ProfileInvalid(f"clé « {key} » requise")
    if not SLUG_RE.match(str(raw["slug"])) or not VERSION_RE.match(str(raw["version"])):
        raise ProfileInvalid("slug ou version invalide")
    if raw["exposure"] not in LEVELS:
        raise ProfileInvalid(f"niveau d'exposition inconnu : {raw['exposure']}")
    if raw["entrypoint"] not in ("websecure",):
        raise ProfileInvalid("seul le point d'entrée HTTPS « websecure » est pris en charge")
    if (raw.get("tls") or {}).get("issuer") != "appliance_ca":
        raise ProfileInvalid("seule l'AC interne de l'appliance émet les certificats au lot 1")
    pattern = str(raw.get("hostname") or "{app}.{project}.{domain}")
    if "{app}" not in pattern or "{domain}" not in pattern:
        raise ProfileInvalid("le motif de nom d'hôte doit contenir {app} et {domain}")
    for kind, domain in (raw["domains"] or {}).items():
        if kind not in ("dev", "test", "preprod", "prod") or not DOMAIN_RE.match(str(domain)):
            raise ProfileInvalid(f"domaine invalide pour {kind}")
    if raw.get("source_ranges_from_policy"):
        if raw["source_ranges_from_policy"] not in POLICY_SOURCES:
            raise ProfileInvalid("source de plages inconnue")
        if raw.get("source_ranges"):
            raise ProfileInvalid("plages fixes et plages de la politique sont exclusives")
    for cidr in raw.get("source_ranges") or []:
        try:
            ipaddress.ip_network(str(cidr), strict=True)
        except ValueError as exc:
            raise ProfileInvalid(f"plage invalide : {cidr}") from exc
    if raw["exposure"] == "public" and raw.get("requires_policy") != "public_exposure":
        raise ProfileInvalid("un profil Internet exige l'autorisation explicite de la politique")
    if raw.get("requires_policy") and raw["requires_policy"] not in POLICY_FLAGS:
        raise ProfileInvalid("autorisation de politique inconnue")
    rate = raw.get("rate_limit")
    if rate is not None:
        if not isinstance(rate, dict) or set(rate) != {"average", "burst"}:
            raise ProfileInvalid("rate_limit attend average et burst")
        if not all(isinstance(rate[k], int) and 1 <= rate[k] <= 10000 for k in rate):
            raise ProfileInvalid("rate_limit hors bornes")
    return dict(raw)


def load_catalog(conn: Conn, catalog_dir: Path) -> dict[str, int]:
    """Charge `catalog/exposure`. Idempotent ; refuse une version déjà chargée dont le contenu a changé."""
    root = catalog_dir / "exposure"
    counts = {"loaded": 0, "unchanged": 0}
    if not root.is_dir():
        return counts
    for path in sorted(root.glob("*/*/profile.yaml")):
        with path.open(encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)
        try:
            body = check(raw)
        except ProfileInvalid as exc:
            raise ProfileInvalid(f"{path.parent.parent.name}/{path.parent.name} : {exc}") from exc
        if body["slug"] != path.parent.parent.name or body["version"] != path.parent.name:
            raise ProfileInvalid(f"{path} : slug ou version incohérents avec le chemin")
        dig = digest(body)
        row = conn.execute(
            "SELECT digest FROM exposure_profiles WHERE slug = %s AND version = %s", (body["slug"], body["version"])
        ).fetchone()
        if row is not None:
            if row["digest"] != dig:
                raise ProfileInvalid(
                    f"{body['slug']}@{body['version']} : version déjà chargée avec un autre contenu "
                    "(un profil publié est immuable : créez une nouvelle version)"
                )
            counts["unchanged"] += 1
            continue
        conn.execute(
            "INSERT INTO exposure_profiles (id, slug, version, exposure, title, body, digest) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (uuid7(), body["slug"], body["version"], body["exposure"], body["title"], Jsonb(body), dig),
        )
        counts["loaded"] += 1
    return counts


def _semver(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in version.split("."))


def list_all(conn: Conn) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM exposure_profiles").fetchall()
    return sorted(rows, key=lambda r: (list(LEVELS).index(r["exposure"]), r["slug"], _semver(r["version"])))


def for_level(conn: Conn, level: str) -> dict[str, Any] | None:
    """Dernière version chargée pour un niveau d'exposition."""
    rows = [r for r in list_all(conn) if r["exposure"] == level]
    if not rows:
        return None
    return max(rows, key=lambda r: _semver(r["version"]))


def get(conn: Conn, slug: str, version: str) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM exposure_profiles WHERE slug = %s AND version = %s", (slug, version)).fetchone()


def view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    body = row["body"]
    headers = body.get("headers") or {}
    rate = body.get("rate_limit")
    if body.get("source_ranges_from_policy"):
        sources = "Réseaux partenaires déclarés par la politique de l'environnement"
    elif body.get("source_ranges"):
        sources = ", ".join(body["source_ranges"])
    else:
        sources = "Toutes (Internet)"
    return {
        "slug": row["slug"],
        "version": row["version"],
        "exposure": row["exposure"],
        "exposure_label": LEVELS[row["exposure"]],
        "title": row["title"],
        "description": body.get("description"),
        "digest": row["digest"],
        "loaded_at": row["loaded_at"].isoformat(timespec="seconds"),
        "rules": [
            {"label": "Point d'entrée", "value": "HTTPS (443)"},
            {"label": "Certificat", "value": "AC interne de l'appliance"},
            {"label": "Nom d'hôte", "value": str(body.get("hostname") or "{app}.{project}.{domain}")},
            {
                "label": "Domaines",
                "value": ", ".join(f"{k} : {v}" for k, v in (body.get("domains") or {}).items()),
            },
            {"label": "Sources autorisées", "value": sources},
            {
                "label": "En-têtes",
                "value": ", ".join(
                    part
                    for part in (
                        f"HSTS {headers['sts_seconds']} s" if headers.get("sts_seconds") else None,
                        "anti-iframe" if headers.get("frame_deny") else None,
                        "nosniff" if headers.get("content_type_nosniff") else None,
                        f"referrer {headers['referrer_policy']}" if headers.get("referrer_policy") else None,
                    )
                    if part
                ),
            },
            {
                "label": "Limitation de débit",
                "value": f"{rate['average']} req/s (pointe {rate['burst']})" if rate else "Aucune",
            },
            {
                "label": "Autorisation requise",
                "value": "Politique de l'environnement (exposition Internet)"
                if body.get("requires_policy") == "public_exposure"
                else "Aucune",
            },
        ],
    }
