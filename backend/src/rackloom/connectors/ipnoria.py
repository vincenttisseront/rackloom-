"""Connecteur Ipnoria : enregistrement d'un hôte (nom, adresse, PTR, alias CNAME) après un déploiement.

Rackloom ne réimplémente ni DNS ni IPAM : il demande à Ipnoria, par son API d'intégration
(`/api/integration/v1`), de consigner le résultat d'un déploiement. Ce module contient tout ce qui est
propre à ce fournisseur et rien qui touche la base : configuration, client HTTPS, construction et
validation des demandes, lecture des réponses.

Garanties portées ici (invariants de `CLAUDE.md`) :

* aucune valeur technique n'est inventée : le nom de zone, les alias et l'adresse arrivent déjà résolus
  (révision approuvée) ; ce module les valide, il ne les choisit pas (inv. 3, 21) ;
* TLS toujours vérifié, aucune option pour l'ignorer (inv. 25) ; l'URL vient d'un endpoint approuvé ;
* le jeton passe par `secret_refs` et n'est lu que par le worker ; il n'apparaît dans aucun message,
  aucune erreur, aucun argument (inv. 24) ;
* un résultat inconnu (délai dépassé, coupure après l'envoi, 5xx) est `uncertain` : jamais un succès,
  jamais un échec, et la relance d'une écriture n'est pas automatique (inv. 18). La lecture de la
  référence (`get`) sert à réconcilier ;
* aucune suppression d'enregistrement n'existe : l'API d'Ipnoria n'en offre pas, ce client non plus (inv. 17).

Niveau de preuve : testé localement contre un faux serveur HTTPS. Ipnoria réel : non vérifié.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import re
import ssl
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import quote, urlsplit

from pydantic import BaseModel, ConfigDict, field_validator

from ..db import Conn
from ..errors import ApiError, forbidden
from ..identity.authz import Principal
from . import vsphere
from .sdk import (
    AdapterDescriptor,
    NetworkConstraint,
    capability,
    reject_secrets_in_config,
)

KIND = "ipnoria"
TOKEN_SECRET_NAME = "token"  # noqa: S105 — nom de référence, pas une valeur secrète
API_PREFIX = "/api/integration/v1"
MAX_ALIASES = 32
MAX_BODY_BYTES = 256 * 1024

DESCRIPTOR = AdapterDescriptor(
    kind=KIND,
    title="Ipnoria (DNS et IPAM : enregistrement d'hôtes)",
    capabilities={
        "configure": capability("real", "URL, autorité de certification et jeton d'intégration (référence de secret)"),
        "test_connection": capability("real", "TLS : CA importée, nom d'hôte vérifié ; jeton testé par le worker"),
        "inventory": capability(None, "Rackloom ne copie pas l'inventaire d'Ipnoria"),
        "plan": capability("real", "aperçu sans écriture côté Ipnoria (le worker seul lit le jeton)"),
        "execute": capability("real", "réserver, confirmer, ajouter des alias ; jamais de suppression"),
        "track": capability("real", "relecture de la référence et état de publication DNS"),
        "cancel": capability(None, "pas d'annulation : une réservation non confirmée se libère par une action humaine"),
    },
    network=NetworkConstraint(),
    event_sources=frozenset({"system", "job"}),
    enforces_scope=True,
    enforces_audit=True,
    requires_install_approval=False,
    notes=(
        "Écriture DNS et IPAM par l'API d'intégration d'Ipnoria, jeton confiné à des espaces et des zones. "
        "Ipnoria réel : non vérifié."
    ),
)

# ---------------------------------------------------------------------------------------------
# Configuration (API) — l'URL et la CA seulement ; le jeton est un secret.
# ---------------------------------------------------------------------------------------------


class IpnoriaConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    url: str | None = None
    ca_pem: str | None = None

    @field_validator("url")
    @classmethod
    def _url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parts = urlsplit(value)
        if parts.scheme != "https":
            raise ValueError("https obligatoire")
        if not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError("URL attendue sous la forme https://hôte[:port]")
        if parts.path not in ("", "/"):
            raise ValueError("URL attendue sous la forme https://hôte[:port]")
        _ = parts.port
        return f"https://{parts.netloc}"

    @field_validator("ca_pem")
    @classmethod
    def _ca(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return vsphere.VsphereConfig.model_validate({"ca_pem": value}).ca_pem


def endpoint(url: str) -> tuple[str, int]:
    return vsphere.endpoint(url)


REASONS = {
    **vsphere.REASONS,
    "unauthorized": "jeton Ipnoria refusé, absent, révoqué ou expiré",
    "secret_missing": "référence de secret « token » absente",
    "ip_not_allowed": "adresse source de Rackloom non autorisée pour ce jeton",
}


def failure(code: str, message: str | None = None) -> dict[str, Any]:
    return {
        "status": "failed",
        "simulated": False,
        "code": code,
        "message": message or REASONS.get(code, code),
    }


class IpnoriaAdapter:
    """Adaptateur Ipnoria (protocole Adapter F30)."""

    kind = KIND

    def descriptor(self) -> AdapterDescriptor:
        return DESCRIPTOR

    def check_scope(self, principal: Principal, action: str) -> None:
        if principal.is_platform_admin:
            return
        if any(b.role in ("connector_admin", "project_admin") and b.project_id for b in principal.bindings):
            return
        raise forbidden(
            f"rôle connector_admin, project_admin ou administrateur requis pour {action}",
            code="scope_denied",
        )

    def validate_config(self, config: dict[str, Any]) -> dict[str, Any]:
        reject_secrets_in_config(config)
        from pydantic import ValidationError

        try:
            cfg = IpnoriaConfig.model_validate(config)
        except ValidationError as exc:
            err = exc.errors()[0]
            field_path = "/config/" + "/".join(str(p) for p in err["loc"])
            raise ApiError(
                422, "invalid_config", str(err["msg"]).removeprefix("Value error, "), field=field_path
            ) from None
        out: dict[str, Any] = {}
        if cfg.url is not None:
            out["url"] = cfg.url
        if cfg.ca_pem is not None:
            out["ca_imported"] = True
            out["_ca_pem"] = cfg.ca_pem  # pour register_endpoint seulement, jamais stocké dans la config
        return out

    def register_endpoint(self, conn: Conn, connector_id: Any, config: dict[str, Any]) -> None:
        from ..ids import uuid7

        url = config.get("url")
        if not url:
            return
        host, port = endpoint(str(url))
        ca_pem = config.get("_ca_pem")
        conn.execute(
            "INSERT INTO approved_endpoints (id, connector_id, scheme, host, port, ca_bundle_pem) "
            "VALUES (%s, %s, 'https', %s, %s, %s) ON CONFLICT (connector_id, scheme, host, port) "
            "DO UPDATE SET ca_bundle_pem = COALESCE(EXCLUDED.ca_bundle_pem, approved_endpoints.ca_bundle_pem)",
            (uuid7(), connector_id, host, port, str(ca_pem) if isinstance(ca_pem, str) else None),
        )


def test_connection(host: str, port: int, ca_pem: str | None, timeout: float = 5.0) -> dict[str, Any]:
    """Négociation TLS uniquement : le jeton n'est jamais lu par l'API ; le worker le met à l'épreuve."""
    result = vsphere.test_connection(host, port, ca_pem, timeout=timeout)
    if result["status"] == "ok":
        return {
            **result,
            "message": "TLS vérifié : chaîne, validité et nom d'hôte ; jeton et périmètre contrôlés par le worker",
        }
    return result


# ---------------------------------------------------------------------------------------------
# Demande d'enregistrement : validation pure
# ---------------------------------------------------------------------------------------------

_LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_TOKEN = re.compile(r"^ddi_[A-Za-z0-9_-]{20,80}$")
_ZONE = re.compile(r"^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


class InvalidRequest(ValueError):
    """Une demande qui ne respecte pas le contrat : elle n'est jamais envoyée."""

    def __init__(self, code: str, message: str, field_path: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.field = field_path


@dataclass(frozen=True, slots=True)
class Alias:
    name: str  # court (zone de l'hôte) ou nom complet pointé
    ttl: int | None = None


@dataclass(frozen=True, slots=True)
class RegistrationRequest:
    """Ce que Rackloom demande à Ipnoria. Tout vient d'une révision approuvée (inv. 3, 9)."""

    hostname: str
    zone: str
    ip: str
    aliases: tuple[Alias, ...] = ()
    ttl: int | None = None
    comment: str | None = None

    def validated(self) -> RegistrationRequest:
        """Normalise et valide ; lève `InvalidRequest`. Le résultat est celui qui part sur le réseau."""
        host = self.hostname.strip().lower()
        if not _LABEL.match(host):
            raise InvalidRequest("invalid_hostname", "nom d'hôte invalide (un seul libellé DNS)", "/hostname")
        zone = self.zone.strip().lower().rstrip(".")
        if len(zone) > 253 or not _ZONE.match(zone):
            raise InvalidRequest("invalid_zone", "nom de zone invalide", "/zone")
        try:
            ip = str(ipaddress.ip_address(self.ip.strip()))
        except ValueError:
            raise InvalidRequest("invalid_ip", "adresse IP invalide", "/ip") from None
        if len(self.aliases) > MAX_ALIASES:
            raise InvalidRequest("too_many_aliases", f"{MAX_ALIASES} alias au plus", "/aliases")
        seen: set[str] = set()
        aliases: list[Alias] = []
        for i, a in enumerate(self.aliases):
            name = a.name.strip().lower().rstrip(".")
            labels = name.split(".") if name else []
            if not labels or any(not _LABEL.match(label) for label in labels):
                raise InvalidRequest("invalid_alias", "nom d'alias invalide (pas de joker)", f"/aliases/{i}/name")
            if name in seen:
                raise InvalidRequest("alias_duplicate", "alias en double", f"/aliases/{i}/name")
            seen.add(name)
            if name == host:
                raise InvalidRequest(
                    "alias_is_host", "un alias ne peut pas porter le nom de l'hôte", f"/aliases/{i}/name"
                )
            _check_ttl(a.ttl, f"/aliases/{i}/ttl")
            aliases.append(Alias(name, a.ttl))
        _check_ttl(self.ttl, "/ttl")
        comment = self.comment.strip() if self.comment is not None else None
        if comment is not None and len(comment) > 200:
            raise InvalidRequest("invalid_comment", "commentaire de 200 caractères au plus", "/comment")
        return RegistrationRequest(host, zone, ip, tuple(aliases), self.ttl, comment or None)

    def body(self, *, confirm: bool) -> dict[str, Any]:
        """Corps JSON de l'API (champs du schéma d'Ipnoria, rien d'autre)."""
        req = self.validated()
        body: dict[str, Any] = {
            "hostname": req.hostname,
            "zone": req.zone,
            "ip": req.ip,
            "aliases": [{"name": a.name, **({"ttl": a.ttl} if a.ttl is not None else {})} for a in req.aliases],
            "confirm": confirm,
        }
        if req.ttl is not None:
            body["ttl"] = req.ttl
        if req.comment is not None:
            body["comment"] = req.comment
        return body


def _check_ttl(value: int | None, path: str) -> None:
    if value is not None and (isinstance(value, bool) or not 0 <= value <= 2_147_483_647):
        raise InvalidRequest("invalid_ttl", "TTL hors bornes", path)


def external_ref(change_id: str, hostname: str) -> str:
    """Référence d'idempotence : une par (changement, hôte), stable d'une relance à l'autre."""
    ref = f"rackloom.{change_id}.{hostname.strip().lower()}"
    if not _REF.match(ref):
        raise InvalidRequest("invalid_ref", "référence d'enregistrement invalide")
    return ref


# ---------------------------------------------------------------------------------------------
# Résultat d'un appel
# ---------------------------------------------------------------------------------------------

Status = Literal[
    "ok",  # lecture ou aperçu réussi (document dans `document`)
    "registered",  # confirmé (écrit, ou rejeu identique)
    "reserved",  # réservé seulement
    "released",  # réservation libérée (ou lue comme telle)
    "conflict",  # refus lié à l'existant (409) : rien n'a été écrit
    "rejected",  # demande refusée (400, 403, 404, 429, 503 réplique) : rien n'a été écrit
    "unauthorized",  # jeton refusé (401)
    "uncertain",  # on ne sait pas : relire la référence avant tout (inv. 18)
    "unreachable",  # jamais parti : réseau, DNS
    "tls_untrusted",  # certificat refusé : jamais parti
]
WRITTEN: frozenset[str] = frozenset({"registered", "reserved"})


@dataclass(frozen=True, slots=True)
class Outcome:
    status: Status
    code: str = ""
    http_status: int | None = None
    registration: dict[str, Any] | None = None
    document: dict[str, Any] | None = None
    problems: tuple[dict[str, Any], ...] = ()
    retry_after: int | None = None
    simulated: bool = False
    message: str = ""
    extra: Mapping[str, Any] = field(default_factory=dict)

    @property
    def dns_state(self) -> str | None:
        reg = self.registration or {}
        dns = reg.get("dns")
        return str(dns.get("state")) if isinstance(dns, dict) and dns.get("state") else None

    @property
    def wrote(self) -> bool:
        return self.status in WRITTEN

    @property
    def replayed(self) -> bool:
        return bool((self.registration or {}).get("replayed"))

    def as_event(self) -> dict[str, Any]:
        """Forme publiable (événements, audit) : aucun jeton, aucune URL, pas de corps brut."""
        reg = self.registration or {}
        host_raw = reg.get("host")
        host: dict[str, Any] = host_raw if isinstance(host_raw, dict) else {}
        return {
            "status": self.status,
            "code": self.code,
            "http_status": self.http_status,
            "simulated": self.simulated,
            "state": reg.get("state"),
            "fqdn": host.get("fqdn"),
            "ip": host.get("ip"),
            "dns_state": self.dns_state,
            "replayed": self.replayed,
            "problems": [{"code": p.get("code"), "field": p.get("field")} for p in self.problems][:20],
        }


def mismatch(request: RegistrationRequest, registration: Mapping[str, Any]) -> str | None:
    """La réponse décrit-elle bien ce qui a été demandé ? Sinon, ne jamais conclure à un succès (inv. 26)."""
    req = request.validated()
    host = registration.get("host")
    if not isinstance(host, dict):
        return "réponse sans description de l'hôte"
    if str(host.get("fqdn", "")).lower() != f"{req.hostname}.{req.zone}":
        return "nom d'hôte différent de la demande"
    if str(host.get("ip", "")) != req.ip:
        return "adresse différente de la demande"
    wanted = {a.name if "." in a.name else f"{a.name}.{req.zone}" for a in req.aliases}
    have = {str(a.get("fqdn", "")).lower() for a in registration.get("aliases", []) if isinstance(a, dict)}
    if not wanted <= have:
        return "alias manquants dans la réponse"
    return None


_STATE_STATUS: dict[str, Status] = {"confirmed": "registered", "reserved": "reserved", "released": "released"}


def _outcome_from_response(
    http_status: int, payload: Any, *, retry_after: str | None = None, document: bool = False
) -> Outcome:
    body: dict[str, Any] = payload if isinstance(payload, dict) else {}
    data_raw = body.get("data")
    data: dict[str, Any] = data_raw if isinstance(data_raw, dict) else {}
    code = str(data.get("code") or body.get("statusMessage") or "")
    problems = tuple(p for p in data.get("problems", []) if isinstance(p, dict))[:20]
    if http_status in (200, 201):
        if not isinstance(payload, dict):
            return Outcome("uncertain", "invalid_response", http_status, message="réponse Ipnoria illisible")
        if document:
            return Outcome("ok", "", http_status, document=payload)
        status = _STATE_STATUS.get(str(payload.get("state")))
        if status is None:
            return Outcome("uncertain", "invalid_response", http_status, message="état d'enregistrement inconnu")
        return Outcome(status, "", http_status, payload)
    if http_status == 401:
        return Outcome("unauthorized", code or "unauthorized", http_status, message=REASONS["unauthorized"])
    if http_status == 409:
        return Outcome("conflict", code or "conflict", http_status, problems=problems)
    if http_status == 429 or (http_status == 503 and code == "replica"):
        wait = int(retry_after) if retry_after and retry_after.isdigit() else None
        return Outcome("rejected", code or "rate_limited", http_status, retry_after=wait, problems=problems)
    if http_status in (400, 403, 404, 413):
        return Outcome("rejected", code or "rejected", http_status, problems=problems)
    # 5xx et tout le reste : l'écriture a peut-être eu lieu.
    return Outcome("uncertain", code or "server_error", http_status, message="résultat inconnu côté Ipnoria")


# ---------------------------------------------------------------------------------------------
# Client HTTPS
# ---------------------------------------------------------------------------------------------


def _ssl_context(ca_pem: str | None) -> ssl.SSLContext:
    ctx = ssl.create_default_context(cadata=ca_pem) if ca_pem else ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx


class _Raw:
    """Réponse brute d'un échange : état HTTP, JSON (ou None), Retry-After."""

    __slots__ = ("http_status", "payload", "retry_after")

    def __init__(self, http_status: int, payload: Any, retry_after: str | None) -> None:
        self.http_status = http_status
        self.payload = payload
        self.retry_after = retry_after


class _NotSent(Exception):
    """L'échange n'a pas commencé (connexion, TLS) : rien n'a pu être écrit."""

    def __init__(self, status: Status, code: str) -> None:
        super().__init__(code)
        self.status: Status = status
        self.code = code


class _MaybeSent(Exception):
    """La requête est peut-être partie : le résultat est inconnu."""


Transport = Callable[[str, str, bytes | None], _Raw]


class IpnoriaClient:
    """Client de l'API d'intégration. Un `Transport` injecté sert aux tests ; sinon HTTPS vérifié."""

    def __init__(
        self,
        *,
        base_url: str,
        token: str,
        ca_pem: str | None = None,
        timeout: float = 15.0,
        transport: Transport | None = None,
    ) -> None:
        cfg = IpnoriaConfig.model_validate({"url": base_url})
        if not _TOKEN.match(token):  # ni espace ni saut de ligne : aucun en-tête injecté
            raise InvalidRequest("invalid_token_format", "format de jeton Ipnoria invalide")
        self._base = cfg.url or ""
        self._token = token
        self._ca_pem = ca_pem
        self._timeout = timeout
        self._transport = transport or self._https

    def __repr__(self) -> str:  # le jeton ne s'affiche jamais, même dans un traceback
        return f"IpnoriaClient(base_url={self._base!r})"

    # -- transport réel ------------------------------------------------------------------
    def _https(self, method: str, path: str, body: bytes | None) -> _Raw:
        parts = urlsplit(self._base)
        host = parts.hostname or ""
        conn = http.client.HTTPSConnection(
            host, parts.port or 443, timeout=self._timeout, context=_ssl_context(self._ca_pem)
        )
        try:
            try:
                conn.connect()
            except ssl.SSLError:
                raise _NotSent("tls_untrusted", "tls_untrusted") from None
            except (OSError, TimeoutError):
                raise _NotSent("unreachable", "unreachable") from None
            headers = {
                "Authorization": f"Bearer {self._token}",
                "Accept": "application/json",
                "User-Agent": "rackloom-ipnoria/1.0",
            }
            if body is not None:
                headers["Content-Type"] = "application/json"
            try:
                conn.request(method, path, body=body, headers=headers)
                resp = conn.getresponse()
                raw = resp.read(MAX_BODY_BYTES + 1)
                retry_after = resp.getheader("Retry-After")
                status = resp.status
            except (OSError, TimeoutError, http.client.HTTPException) as exc:
                raise _MaybeSent from exc
            if len(raw) > MAX_BODY_BYTES:
                raise _MaybeSent
            try:
                payload = json.loads(raw.decode("utf-8")) if raw else None
            except (UnicodeDecodeError, json.JSONDecodeError):
                payload = None
            return _Raw(status, payload, retry_after)
        finally:
            conn.close()

    # -- appel générique -----------------------------------------------------------------
    def _call(
        self, method: str, path: str, body: dict[str, Any] | None = None, *, write: bool, document: bool = False
    ) -> Outcome:
        if not path.startswith(API_PREFIX + "/") or ".." in path or "//" in path[1:]:
            raise InvalidRequest("invalid_path", "chemin Ipnoria interdit")
        data = json.dumps(body, separators=(",", ":")).encode() if body is not None else None
        try:
            raw = self._transport(method, path, data)
        except _NotSent as exc:
            return Outcome(exc.status, exc.code, message=REASONS.get(exc.code, exc.code))
        except _MaybeSent:
            if write:
                return Outcome("uncertain", "no_response", message="aucune réponse exploitable après l'envoi")
            return Outcome("unreachable", "unreachable", message=REASONS["unreachable"])
        return _outcome_from_response(raw.http_status, raw.payload, retry_after=raw.retry_after, document=document)

    @staticmethod
    def _reg_path(ref: str, suffix: str = "") -> str:
        if not _REF.match(ref):
            raise InvalidRequest("invalid_ref", "référence d'enregistrement invalide")
        return f"{API_PREFIX}/registrations/{quote(ref, safe='')}{suffix}"

    # -- opérations ----------------------------------------------------------------------
    def capabilities(self) -> Outcome:
        """Lecture : sert de test de jeton et rend la portée (zones, réseaux, limites)."""
        return self._call("GET", f"{API_PREFIX}/capabilities", write=False, document=True)

    def preview(self, request: RegistrationRequest) -> Outcome:
        """Aperçu sans écriture : Ipnoria annonce ce qu'il créerait et tous les refus."""
        return self._call("POST", f"{API_PREFIX}/preview", request.body(confirm=False), write=False, document=True)

    def register(self, ref: str, request: RegistrationRequest, *, confirm: bool = True) -> Outcome:
        """Réserve (et confirme) : idempotent côté Ipnoria, mais une relance reste une action autorisée."""
        out = self._call("PUT", self._reg_path(ref), request.body(confirm=confirm), write=True)
        return self._checked(out, request)

    def confirm(self, ref: str) -> Outcome:
        return self._call("POST", self._reg_path(ref, "/confirm"), {}, write=True)

    def add_aliases(self, ref: str, aliases: tuple[Alias, ...]) -> Outcome:
        probe = RegistrationRequest("x", "x.test", "192.0.2.1", aliases).validated()
        body = {"aliases": [{"name": a.name, **({"ttl": a.ttl} if a.ttl is not None else {})} for a in probe.aliases]}
        return self._call("POST", self._reg_path(ref, "/aliases"), body, write=True)

    def get(self, ref: str) -> Outcome:
        """Relecture d'une référence : 404 = rien n'a été créé ; sert à réconcilier un résultat incertain."""
        return self._call("GET", self._reg_path(ref), write=False)

    def release(self, ref: str) -> Outcome:
        """Libère une réservation NON confirmée (Ipnoria refuse sinon, 409 `registration_confirmed`)."""
        return self._call("DELETE", self._reg_path(ref), write=True)

    @staticmethod
    def _checked(out: Outcome, request: RegistrationRequest) -> Outcome:
        """Une réponse « réussie » qui ne décrit pas la demande n'est pas un succès."""
        if out.status in WRITTEN and out.registration is not None:
            problem = mismatch(request, out.registration)
            if problem:
                return Outcome("uncertain", "response_mismatch", out.http_status, out.registration, message=problem)
        return out
