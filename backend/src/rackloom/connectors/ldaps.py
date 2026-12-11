"""Annuaire LDAPS en lecture seule (ADR-0017) : bind du compte de service et recherche paginée.

LDAPS uniquement (port 636 par défaut) : ni LDAP en clair, ni StartTLS. Le certificat est toujours
vérifié (chaîne, validité, nom d'hôte, TLS 1.2 minimum) avec la CA importée ou le magasin système, sauf
désactivation explicite par l'administrateur (exception de l'ADR-0014 étendue par l'ADR-0017).
La connexion passe par le relais de sortie de l'appliance (tunnel CONNECT, ADR-0013) quand il est
configuré : ldap3 ne sait pas emprunter un proxy, on lui fournit donc la socket TLS déjà ouverte.
Le mot de passe n'est ni journalisé ni renvoyé ; seul le worker l'a en clair, le temps du bind.
`verify_user` (ADR-0021) vérifie le mot de passe d'un utilisateur par un bind sur son DN, pour la connexion :
l'API ne manie alors que ce mot de passe saisi, jamais celui du compte de service.
"""

from __future__ import annotations

import socket
import ssl
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from ldap3 import BASE, NONE, SIMPLE, SUBTREE, Connection, Server
from ldap3.core.exceptions import LDAPException, LDAPInvalidFilterError
from ldap3.operation.search import parse_filter
from ldap3.strategy.sync import SyncStrategy
from ldap3.utils.conv import escape_filter_chars
from pydantic import BaseModel, ConfigDict, field_validator

from . import vsphere

DEFAULT_PORT = 636
PAGE_SIZE = 500
MAX_ENTRIES = 10000
# Utilisateurs ajoutés un par un (ADR-0020) : une recherche chacun, d'où la borne.
MAX_INDIVIDUALS = 200
TIMEOUT = 10.0
PAGED_OID = "1.2.840.113556.1.4.319"
# Active Directory : userAccountControl, bit ACCOUNTDISABLE.
AD_DISABLED = 0x2

REASONS = {
    **{
        k: v.replace("du vCenter", "de l'annuaire").replace("vCenter", "annuaire")
        for k, v in vsphere.REASONS.items()
        if k
        in {
            "unknown_ca",
            "hostname_mismatch",
            "certificate_expired",
            "certificate_invalid",
            "tls_error",
            "unreachable",
            "proxy_refused",
        }
    },
    "endpoint_not_approved": "endpoint non approuvé : enregistrez l'adresse de l'annuaire",
    "not_configured": "annuaire non configuré (adresse, compte de service et base de recherche)",
    "credentials_missing": "mot de passe du compte de service non défini",
    "bind_failed": "compte de service refusé par l'annuaire : vérifiez le DN et le mot de passe",
    "search_failed": "recherche refusée par l'annuaire : vérifiez la base, le filtre et les droits du compte",
    "invalid_filter": "filtre LDAP invalide",
    "base_not_found": "base de recherche introuvable dans l'annuaire : vérifiez le DN",
    "too_many_entries": f"plus de {MAX_ENTRIES} utilisateurs trouvés : resserrez la base ou le filtre",
    "protocol_error": "réponse inattendue de l'annuaire",
}

PRESETS: dict[str, dict[str, str]] = {
    "active_directory": {
        "user_filter": "(&(objectCategory=person)(objectClass=user)(mail=*))",
        "attr_id": "objectGUID",
        "attr_email": "mail",
        "attr_name": "displayName",
        "attr_groups": "memberOf",
        "attr_login": "sAMAccountName",
    },
    "openldap": {
        "user_filter": "(&(objectClass=inetOrgPerson)(mail=*))",
        "attr_id": "entryUUID",
        "attr_email": "mail",
        "attr_name": "cn",
        "attr_groups": "memberOf",
        "attr_login": "uid",
    },
}


class LdapsError(Exception):
    def __init__(self, code: str, detail: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.message = REASONS.get(code, code) + (f" ({detail})" if detail else "")


def _text(value: str | None, *, maximum: int, label: str, required: bool = True) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        if required:
            raise ValueError(f"{label} requis")
        return None
    if len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError(f"{label} invalide")
    return value


def check_filter(value: str) -> str:
    try:
        parse_filter(value, None, auto_escape=False, auto_encode=False, validator=None, check_names=False)
    except (LDAPInvalidFilterError, LDAPException, ValueError, IndexError) as exc:
        raise ValueError("filtre LDAP invalide, par exemple (&(objectClass=user)(mail=*))") from exc
    return value


class DirectoryConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    url: str | None = None
    bind_dn: str | None = None
    base_dn: str | None = None
    user_filter: str | None = None
    attr_id: str | None = None
    attr_email: str | None = None
    attr_name: str | None = None
    attr_groups: str | None = None
    attr_login: str | None = None
    ca_pem: str | None = None

    @field_validator("url")
    @classmethod
    def _url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parts = urlsplit(value.strip())
        if parts.scheme != "ldaps":
            raise ValueError("ldaps:// obligatoire (LDAP en clair et StartTLS refusés)")
        if not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError("adresse attendue sous la forme ldaps://hôte[:port]")
        if parts.path not in ("", "/"):
            raise ValueError("adresse attendue sous la forme ldaps://hôte[:port], sans base DN")
        try:
            port = parts.port or DEFAULT_PORT
        except ValueError:
            raise ValueError("port invalide") from None
        return f"ldaps://{parts.hostname.lower()}:{port}"

    @field_validator("bind_dn")
    @classmethod
    def _bind(cls, value: str | None) -> str | None:
        return _text(value, maximum=512, label="DN du compte de service")

    @field_validator("base_dn")
    @classmethod
    def _base(cls, value: str | None) -> str | None:
        return _text(value, maximum=512, label="base de recherche")

    @field_validator("user_filter")
    @classmethod
    def _filter(cls, value: str | None) -> str | None:
        text = _text(value, maximum=1024, label="filtre", required=False)
        return check_filter(text) if text else None

    @field_validator("attr_id", "attr_email", "attr_name", "attr_groups", "attr_login")
    @classmethod
    def _attr(cls, value: str | None) -> str | None:
        text = _text(value, maximum=64, label="attribut", required=False)
        if text and not (text[0].isalpha() and all(c.isalnum() or c == "-" for c in text)):
            raise ValueError("nom d'attribut LDAP attendu, par exemple mail")
        return text

    @field_validator("ca_pem")
    @classmethod
    def _ca(cls, value: str | None) -> str | None:
        return vsphere.check_ca_pem(value)


def endpoint(url: str) -> tuple[str, int]:
    parts = urlsplit(url)
    return parts.hostname or "", parts.port or DEFAULT_PORT


@dataclass
class Entry:
    dn: str
    external_id: str | None
    email: str | None
    display_name: str | None
    groups: list[str] = field(default_factory=list)
    disabled: bool = False
    login: str | None = None

    def keys(self) -> set[str]:
        """Ce par quoi un administrateur désigne ce compte (ADR-0020) : identifiant de connexion, e-mail, DN."""
        return {k.strip().lower() for k in (self.login, self.email, self.dn) if k and k.strip()}


@dataclass
class SearchResult:
    entries: list[Entry]
    missing: list[str] = field(default_factory=list)
    tls_version: str | None = None
    tls_verified: bool = True
    certificate_sha256: str | None = None


class _TunnelServer(Server):
    """Adresse non résolue localement : la résolution DNS se fait au bout du tunnel (relais)."""

    @property
    def address_info(self) -> list[list[Any]]:
        return [[socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (self.host, self.port), None, None]]


class _TunnelStrategy(SyncStrategy):
    """Ouvre la socket par `vsphere.open_tcp` (direct ou CONNECT) et la chiffre avec notre contexte TLS."""

    def __init__(self, connection: Connection, ctx: ssl.SSLContext, timeout: float) -> None:
        super().__init__(connection)
        self.ctx = ctx
        self.timeout = timeout
        self.open_error: BaseException | None = None
        self.peer: tuple[str | None, str | None] = (None, None)

    def _open_socket(self, address: Any, use_ssl: bool = False, unix_socket: bool = False) -> None:
        host, port = address[4]
        try:
            raw = vsphere.open_tcp(host, port, self.timeout)
            try:
                tls = self.ctx.wrap_socket(raw, server_hostname=host)
            except BaseException:
                raw.close()
                raise
        except BaseException as exc:
            self.open_error = exc  # ldap3 recrée l'exception et perd le code de vérification
            raise
        tls.settimeout(self.timeout)
        self.peer = (tls.version(), vsphere.fingerprint(tls.getpeercert(binary_form=True)))
        self.connection.socket = tls
        self.connection.closed = False


def _classify(exc: BaseException | None) -> str:
    if isinstance(exc, ssl.SSLCertVerificationError):
        return {**vsphere.VERIFY_CODES, 64: "hostname_mismatch"}.get(exc.verify_code, "certificate_invalid")
    if isinstance(exc, ssl.SSLError):
        return "tls_error"
    if isinstance(exc, vsphere.ProxyRefused):
        return "proxy_refused"
    return "unreachable"


def _connect(
    url: str, bind_dn: str, password: str, ca_pem: str | None, timeout: float, verify: bool = True
) -> Connection:
    host, port = endpoint(url)
    server = _TunnelServer(host, port=port, use_ssl=True, get_info=NONE, connect_timeout=timeout)
    conn = Connection(
        server,
        user=bind_dn,
        password=password,
        authentication=SIMPLE,
        auto_bind=False,
        read_only=True,
        raise_exceptions=False,
        receive_timeout=int(timeout),
        check_names=False,
    )
    strategy = _TunnelStrategy(conn, vsphere.ssl_context(ca_pem, verify=verify), timeout)
    conn.strategy = strategy
    conn.send = strategy.send
    conn.open = strategy.open
    conn.get_response = strategy.get_response
    conn.post_send_single_response = strategy.post_send_single_response
    conn.post_send_search = strategy.post_send_search
    try:
        conn.open()
    except (LDAPException, OSError):  # ldap3 relance une copie de l'exception d'ouverture
        raise LdapsError(_classify(strategy.open_error)) from None
    try:
        bound = conn.bind()
    except LDAPException:
        conn.unbind()
        raise LdapsError("protocol_error") from None
    if not bound:
        conn.unbind()
        raise LdapsError("bind_failed")
    return conn


def verify_user(
    url: str, dn: str, password: str, ca_pem: str | None, *, verify: bool = True, timeout: float = TIMEOUT
) -> bool:
    """Bind simple de l'utilisateur sur son DN. Faux si l'annuaire refuse ; `LdapsError` si l'annuaire est
    injoignable ou le certificat refusé. Un mot de passe vide est refusé avant tout appel : en LDAP, un bind
    simple sans mot de passe est une connexion anonyme qui « réussit » (RFC 4513, 5.1.2)."""
    if not password or not dn or "\x00" in password:
        return False
    try:
        conn = _connect(url, dn, password, ca_pem, timeout, verify)
    except LdapsError as exc:
        if exc.code == "bind_failed":
            return False
        raise
    conn.unbind()
    return True


def _first(values: Any) -> Any:
    if isinstance(values, list):
        return values[0] if values else None
    return values


def _ident(raw: Any) -> str | None:
    value = _first(raw)
    if value is None:
        return None
    if isinstance(value, bytes):
        try:
            text = value.decode("utf-8")
        except UnicodeDecodeError:
            return value.hex()
        # objectGUID : 16 octets binaires qui peuvent être de l'UTF-8 valide mais non imprimable.
        return text if text.isprintable() and len(value) != 16 else value.hex()
    return str(value)


def _texts(raw: Any) -> list[str]:
    out: list[str] = []
    for value in raw if isinstance(raw, list) else [raw]:
        if value is None:
            continue
        if isinstance(value, bytes):
            try:
                value = value.decode("utf-8")
            except UnicodeDecodeError:
                continue
        text = str(value).strip()
        if text:
            out.append(text)
    return out


def to_entry(dn: str, raw: dict[str, Any], cfg: dict[str, Any]) -> Entry:
    """Entrée LDAP (attributs bruts) → modèle Rackloom. Les noms d'attributs sont insensibles à la casse."""
    lowered = {k.lower(): v for k, v in raw.items()}

    def get(name: str) -> Any:
        return lowered.get(name.lower())

    emails = _texts(get(cfg["attr_email"]))
    names = _texts(get(cfg["attr_name"]))
    email = emails[0] if emails else None
    name = names[0] if names else None
    logins = _texts(get(cfg["attr_login"])) if cfg.get("attr_login") else []
    uac = _texts(get("userAccountControl"))
    disabled = bool(uac and uac[0].isdigit() and int(uac[0]) & AD_DISABLED)
    return Entry(
        dn=dn,
        external_id=_ident(get(cfg["attr_id"])),
        email=email.lower() if email else None,
        display_name=name,
        groups=_texts(get(cfg["attr_groups"])),
        disabled=disabled,
        login=logins[0] if logins else None,
    )


def looks_like_dn(value: str) -> bool:
    return "=" in value and "," in value


def _lookup(conn: Connection, cfg: dict[str, Any], attrs: list[str], who: str) -> list[Entry]:
    """Un utilisateur désigné nommément : par son DN (lecture de l'entrée), sinon par identifiant ou e-mail
    sous la base de recherche. Seules les personnes comptent ; plusieurs réponses = ambigu, rien n'est pris."""
    if looks_like_dn(who):
        ok = conn.search(who, "(objectClass=person)", search_scope=BASE, attributes=attrs)
    else:
        value = escape_filter_chars(who)
        clauses = f"({cfg['attr_email']}={value})"
        if cfg.get("attr_login"):
            clauses = f"(|({cfg['attr_login']}={value}){clauses})"
        ok = conn.search(
            cfg["base_dn"], f"(&(objectClass=person){clauses})", search_scope=SUBTREE, attributes=attrs, size_limit=2
        )
    code = conn.result.get("result")
    if not ok and code not in (0, 4, 32, None):  # 4 : plus de réponses que size_limit ; 32 : DN absent
        raise LdapsError("search_failed", str(conn.result.get("description") or "")[:80])
    found = [
        to_entry(str(item.get("dn") or ""), item.get("raw_attributes") or {}, cfg)
        for item in conn.response or []
        if item.get("type") == "searchResEntry"
    ]
    return found if len(found) == 1 and code != 4 else []


def search_users(
    cfg: dict[str, Any],
    password: str,
    ca_pem: str | None,
    *,
    verify: bool = True,
    timeout: float = TIMEOUT,
    individuals: list[str] | None = None,
) -> SearchResult:
    """Bind puis recherche paginée sous `base_dn`, plus les utilisateurs désignés nommément (`individuals`)
    que le filtre n'a pas ramenés. Lecture seule ; aucune écriture dans l'annuaire."""
    attrs = sorted(
        {cfg["attr_id"], cfg["attr_email"], cfg["attr_name"], cfg["attr_groups"], "userAccountControl"}
        | ({cfg["attr_login"]} if cfg.get("attr_login") else set())
    )
    conn = _connect(cfg["url"], cfg["bind_dn"], password, ca_pem, timeout, verify)
    entries: list[Entry] = []
    missing: list[str] = []
    try:
        cookie: bytes | None = None
        while True:
            ok = conn.search(
                cfg["base_dn"],
                cfg["user_filter"],
                search_scope=SUBTREE,
                attributes=attrs,
                paged_size=PAGE_SIZE,
                paged_cookie=cookie,
            )
            if not ok and conn.result.get("result") not in (0, None):
                if conn.result.get("result") == 32:
                    raise LdapsError("base_not_found")
                raise LdapsError("search_failed", str(conn.result.get("description") or "")[:80])
            for item in conn.response or []:
                if item.get("type") != "searchResEntry":
                    continue
                entries.append(to_entry(str(item.get("dn") or ""), item.get("raw_attributes") or {}, cfg))
                if len(entries) > MAX_ENTRIES:
                    raise LdapsError("too_many_entries")
            control = (conn.result.get("controls") or {}).get(PAGED_OID) or {}
            cookie = (control.get("value") or {}).get("cookie")
            if not cookie:
                break
        known: set[str] = set()
        for e in entries:
            known |= e.keys()
        seen_dns = {e.dn.lower() for e in entries}
        for who in (individuals or [])[:MAX_INDIVIDUALS]:
            if who.strip().lower() in known:
                continue
            found = _lookup(conn, cfg, attrs, who.strip())
            if not found:
                missing.append(who)
                continue
            if found[0].dn.lower() not in seen_dns:
                entries.append(found[0])
                seen_dns.add(found[0].dn.lower())
            known |= found[0].keys()
        peer = conn.strategy.peer
    except LDAPInvalidFilterError:
        raise LdapsError("invalid_filter") from None
    except LDAPException:
        raise LdapsError("protocol_error") from None
    finally:
        conn.unbind()
    return SearchResult(
        entries=entries, missing=missing, tls_version=peer[0], tls_verified=verify, certificate_sha256=peer[1]
    )
