"""Connecteur vSphere : configuration stricte et test de connexion TLS (T19).

La CA du vCenter s'importe et le nom d'hôte est vérifié. Seule exception (ADR-0014) : l'écran
Administration › vCenter peut désactiver la vérification du certificat de ce connecteur
(`verify=False`), par un administrateur réauthentifié, tracé dans l'audit et signalé en permanence.
La sortie réseau n'a lieu que vers un endpoint approuvé (`approved_endpoints`).

La collecte d'inventaire réelle (`collect_inventory`) est en lecture seule : session REST
`/api/session` (vCenter 7.0 U2 ou plus récent), puis listes datacenter, cluster, hôte, datastore,
réseau, dossier de VM et VM. Elle s'exécute dans le worker, seul à pouvoir révéler le mot de passe,
sans transaction ouverte (invariant 15). Niveau de preuve : testé localement contre un faux vCenter
HTTPS ; non vérifié contre un vCenter réel. Le suivi réel reste hors périmètre.
"""

from __future__ import annotations

import base64
import hashlib
import json
import socket
import ssl
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, getproxies, proxy_bypass, urlopen

from cryptography import x509
from pydantic import BaseModel, ConfigDict, field_validator

MAX_CA_PEM = 64 * 1024

REASONS = {
    "unknown_ca": "certificat émis par une autorité inconnue : importez la CA du vCenter",
    "hostname_mismatch": "le certificat ne correspond pas au nom d'hôte configuré",
    "certificate_expired": "certificat expiré ou pas encore valide",
    "certificate_invalid": "certificat refusé",
    "tls_error": "négociation TLS en échec",
    "unreachable": "hôte injoignable",
    "endpoint_not_approved": "endpoint non approuvé : enregistrez l'URL du connecteur",
    "not_configured": "URL du vCenter non configurée",
    "credentials_missing": "identifiants du vCenter non définis (compte et mot de passe)",
    "unauthorized": "identifiants refusés par le vCenter : vérifiez le compte et le mot de passe",
    "forbidden": "compte vCenter sans droit de lecture sur l'inventaire",
    "api_unavailable": "API REST /api introuvable : vCenter 7.0 U2 ou plus récent requis",
    "invalid_response": "réponse inattendue du vCenter",
    "too_many_items": "inventaire trop volumineux pour une collecte (limite atteinte)",
    "proxy_refused": "sortie réseau refusée par le relais de l'appliance (endpoint non approuvé)",
}
MAX_ITEMS = 20000
# Codes de vérification OpenSSL (X509_V_ERR_*).
VERIFY_CODES = {9: "certificate_expired", 10: "certificate_expired", 18: "unknown_ca", 19: "unknown_ca",
                20: "unknown_ca", 21: "unknown_ca", 62: "hostname_mismatch"}


class VsphereConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    url: str | None = None
    username: str | None = None
    ca_pem: str | None = None

    @field_validator("username")
    @classmethod
    def _username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value or len(value) > 256 or any(ord(c) < 32 for c in value):
            raise ValueError("compte attendu, par exemple lecteur@vsphere.local")
        return value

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
        return check_ca_pem(value)


def check_ca_pem(value: str | None) -> str | None:
    """CA importée : PEM lisible, certificats d'autorité seulement (vCenter, annuaire LDAPS)."""
    if value is None:
        return None
    if len(value) > MAX_CA_PEM:
        raise ValueError("CA trop volumineuse")
    try:
        certs = x509.load_pem_x509_certificates(value.encode())
    except ValueError as exc:
        raise ValueError("CA illisible : certificat PEM attendu") from exc
    for cert in certs:
        try:
            is_ca = cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
        except x509.ExtensionNotFound:
            is_ca = False
        if not is_ca:
            raise ValueError("le PEM importé doit contenir des certificats d'autorité")
    return value


def endpoint(url: str) -> tuple[str, int]:
    parts = urlsplit(url)
    return parts.hostname or "", parts.port or 443


def failure(code: str) -> dict[str, Any]:
    return {"status": "failed", "simulated": False, "code": code, "message": REASONS[code]}


def fingerprint(der: bytes | None) -> str | None:
    if not der:
        return None
    digest = hashlib.sha256(der).hexdigest().upper()
    return ":".join(digest[i : i + 2] for i in range(0, len(digest), 2))


def test_connection(host: str, port: int, ca_pem: str | None, timeout: float = 5.0, *,
                    verify: bool = True) -> dict[str, Any]:
    """Négociation TLS avec vérification complète (chaîne, validité, nom d'hôte), sauf `verify=False`."""
    ctx = ssl_context(ca_pem, verify=verify)
    try:
        with open_tcp(host, port, timeout) as sock, ctx.wrap_socket(sock, server_hostname=host) as tls:
            version = tls.version()
            presented = fingerprint(tls.getpeercert(binary_form=True))
    except ssl.SSLCertVerificationError as exc:
        return failure(VERIFY_CODES.get(exc.verify_code, "certificate_invalid"))
    except ssl.SSLError:
        return failure("tls_error")
    except ProxyRefused:
        return failure("proxy_refused")
    except OSError:
        return failure("unreachable")
    if not verify:
        return {
            "status": "ok",
            "simulated": False,
            "tls_verified": False,
            "certificate_sha256": presented,
            "message": (
                f"Connexion TLS établie ({version}) SANS vérification du certificat : l'identité du vCenter "
                "n'est pas garantie. Comparez l'empreinte SHA-256 avec celle affichée par le vCenter."
            ),
        }
    return {
        "status": "ok",
        "simulated": False,
        "tls_verified": True,
        "certificate_sha256": presented,
        "message": (
            f"TLS vérifié ({version}) : chaîne, validité et nom d'hôte. "
            "Le compte et le mot de passe sont vérifiés à la collecte de l'inventaire."
        ),
    }


def ssl_context(ca_pem: str | None, *, verify: bool = True) -> ssl.SSLContext:
    if not verify:
        # ADR-0014 : désactivation explicite par l'administrateur. Le chiffrement reste exigé.
        unverified = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        unverified.minimum_version = ssl.TLSVersion.TLSv1_2
        unverified.check_hostname = False
        unverified.verify_mode = ssl.CERT_NONE
        return unverified
    ctx = ssl.create_default_context(cadata=ca_pem) if ca_pem else ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx


class ProxyRefused(OSError):
    pass


def _proxy(host: str) -> tuple[str, int] | None:
    """Relais de sortie de l'appliance (ADR-0013), lu dans l'environnement comme le fait urllib."""
    raw = getproxies().get("https")
    if not raw or proxy_bypass(host):
        return None
    parts = urlsplit(raw if "://" in raw else f"http://{raw}")
    if not parts.hostname:
        return None
    return parts.hostname, parts.port or 3128


def open_tcp(host: str, port: int, timeout: float) -> socket.socket:
    """Connexion TCP directe, ou tunnel CONNECT par le relais de sortie s'il est configuré."""
    proxy = _proxy(host)
    if proxy is None:
        return socket.create_connection((host, port), timeout=timeout)
    sock = socket.create_connection(proxy, timeout=timeout)
    try:
        sock.sendall(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode())
        head = b""
        while b"\r\n\r\n" not in head and len(head) < 8192:
            chunk = sock.recv(1024)
            if not chunk:
                break
            head += chunk
        status = head.split(b"\r\n", 1)[0].split(b" ")
        code = int(status[1]) if len(status) > 1 and status[1].isdigit() else 0
        if code == 403:
            raise ProxyRefused("endpoint non approuvé")
        if code != 200:
            raise OSError(f"relais : HTTP {code}")
    except BaseException:
        sock.close()
        raise
    return sock


class VsphereError(Exception):
    def __init__(self, code: str, detail: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.message = REASONS.get(code, code) + (f" ({detail})" if detail else "")


class _Session:
    """Client REST minimal : chemins fixés par Rackloom, jamais fournis par un utilisateur."""

    def __init__(self, base_url: str, ca_pem: str | None, timeout: float, verify: bool = True) -> None:
        parts = urlsplit(base_url)
        if parts.scheme != "https" or not parts.hostname:
            raise VsphereError("not_configured")
        self.base = f"https://{parts.netloc}"
        self.ctx = ssl_context(ca_pem, verify=verify)
        self.timeout = timeout
        self.token: str | None = None

    def call(self, method: str, path: str, *, query: dict[str, str] | None = None,
             headers: dict[str, str] | None = None) -> Any:
        url = self.base + path + (f"?{urlencode(query)}" if query else "")
        hdrs = {"Accept": "application/json", "User-Agent": "rackloom-vsphere/1.0", **(headers or {})}
        if self.token:
            hdrs["vmware-api-session-id"] = self.token
        req = Request(url, headers=hdrs, method=method)  # noqa: S310 — https uniquement, chemin fixé
        try:
            with urlopen(req, context=self.ctx, timeout=self.timeout) as resp:  # noqa: S310 — https + CA, chemin fixé
                raw = resp.read(32 * 1024 * 1024)
        except HTTPError as exc:
            if exc.code == 401:
                raise VsphereError("unauthorized") from None
            if exc.code == 403:
                raise VsphereError("forbidden") from None
            if exc.code == 404:
                raise VsphereError("api_unavailable") from None
            raise VsphereError("invalid_response", f"HTTP {exc.code}") from None
        except ssl.SSLCertVerificationError as exc:
            raise VsphereError(VERIFY_CODES.get(exc.verify_code, "certificate_invalid")) from None
        except ssl.SSLError:
            raise VsphereError("tls_error") from None
        except URLError as exc:
            reason = exc.reason
            if isinstance(reason, ssl.SSLCertVerificationError):
                raise VsphereError(VERIFY_CODES.get(reason.verify_code, "certificate_invalid")) from None
            if isinstance(reason, ssl.SSLError):
                raise VsphereError("tls_error") from None
            if "403" in str(reason):
                raise VsphereError("proxy_refused") from None
            raise VsphereError("unreachable") from None
        except (TimeoutError, OSError):
            raise VsphereError("unreachable") from None
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise VsphereError("invalid_response", "JSON attendu") from None

    def login(self, username: str, password: str) -> None:
        basic = base64.b64encode(f"{username}:{password}".encode()).decode()
        token = self.call("POST", "/api/session", headers={"Authorization": f"Basic {basic}"})
        if not isinstance(token, str) or not token:
            raise VsphereError("invalid_response", "jeton de session absent")
        self.token = token

    def logout(self) -> None:
        if self.token:
            try:
                self.call("DELETE", "/api/session")
            except VsphereError:
                pass
            self.token = None

    def list(self, path: str, query: dict[str, str] | None = None) -> list[dict[str, Any]]:
        data = self.call("GET", path, query=query)
        if not isinstance(data, list) or not all(isinstance(x, dict) for x in data):
            raise VsphereError("invalid_response", f"liste attendue pour {path}")
        return data


def _text(value: Any, limit: int = 255) -> str:
    return str(value if value is not None else "")[:limit]


def _gb(value: Any) -> int | None:
    return int(value) // (1024**3) if isinstance(value, int) else None


def _guest_identity(session: _Session, vm_id: str) -> dict[str, Any]:
    """ADR-0024 : famille, système, nom et IPv4 de l'invité lus par les VMware Tools ; vide si indisponible."""
    if not vm_id or "/" in vm_id or "?" in vm_id:
        return {}
    try:
        data = session.call("GET", f"/api/vcenter/vm/{vm_id}/guest/identity")
    except VsphereError as exc:
        if exc.code == "unauthorized":
            raise
        return {}  # VMware Tools absents ou droit manquant : la VM reste sans adresse lue
    if not isinstance(data, dict):
        return {}
    out: dict[str, Any] = {}
    family = _text(data.get("family"), 32)
    if family:
        out["guest_family"] = family
    name = data.get("full_name")
    full = name.get("default_message") if isinstance(name, dict) else None
    if isinstance(full, str) and full:
        out["guest_os"] = _text(full, 200)
    host = _text(data.get("host_name"), 120)
    if host:
        out["guest_hostname"] = host
    ip = _text(data.get("ip_address"), 45)
    if ip and ip.count(".") == 3 and all(p.isdigit() and int(p) < 256 for p in ip.split(".")):
        out["guest_ip"] = ip
    return out


def collect_inventory(base_url: str, username: str, password: str, ca_pem: str | None,
                      timeout: float = 30.0, *, verify: bool = True) -> list[dict[str, Any]]:
    """Lecture seule. Renvoie des éléments au format des instantanés (`inventory.record_snapshot`)."""
    session = _Session(base_url, ca_pem, timeout, verify)
    session.login(username, password)
    items: list[dict[str, Any]] = []
    try:
        for dc in session.list("/api/vcenter/datacenter"):
            dc_id = _text(dc.get("datacenter"))
            items.append({"kind": "datacenter", "stable_id": dc_id, "name": _text(dc.get("name"))})
            scope = {"datacenters": dc_id}
            for c in session.list("/api/vcenter/cluster", scope):
                items.append({"kind": "cluster", "stable_id": _text(c.get("cluster")), "name": _text(c.get("name")),
                              "parent": dc_id, "attributes": {"ha_enabled": bool(c.get("ha_enabled")),
                                                              "drs_enabled": bool(c.get("drs_enabled"))}})
            for h in session.list("/api/vcenter/host", scope):
                items.append({"kind": "host", "stable_id": _text(h.get("host")), "name": _text(h.get("name")),
                              "parent": dc_id, "attributes": {"connection_state": _text(h.get("connection_state"), 32),
                                                              "power_state": _text(h.get("power_state"), 32)}})
            for d in session.list("/api/vcenter/datastore", scope):
                items.append({"kind": "datastore", "stable_id": _text(d.get("datastore")), "name": _text(d.get("name")),
                              "parent": dc_id, "attributes": {"type": _text(d.get("type"), 32),
                                                              "capacity_gb": _gb(d.get("capacity")),
                                                              "free_gb": _gb(d.get("free_space"))}})
            for n in session.list("/api/vcenter/network", scope):
                items.append({"kind": "network", "stable_id": _text(n.get("network")), "name": _text(n.get("name")),
                              "parent": dc_id, "attributes": {"type": _text(n.get("type"), 32)}})
            for f in session.list("/api/vcenter/folder", {**scope, "type": "VIRTUAL_MACHINE"}):
                items.append({"kind": "folder", "stable_id": _text(f.get("folder")), "name": _text(f.get("name")),
                              "parent": dc_id})
            for v in session.list("/api/vcenter/vm", scope):
                power = {"POWERED_ON": "poweredOn", "POWERED_OFF": "poweredOff", "SUSPENDED": "suspended"}
                attrs = {
                    "power": power.get(str(v.get("power_state")), _text(v.get("power_state"), 32)),
                    "vcpu": v.get("cpu_count") if isinstance(v.get("cpu_count"), int) else None,
                    "memory_mb": v.get("memory_size_MiB") if isinstance(v.get("memory_size_MiB"), int) else None,
                    "observation": "vcenter",
                }
                if attrs["power"] == "poweredOn":
                    attrs.update(_guest_identity(session, _text(v.get("vm"))))
                items.append({"kind": "vm", "stable_id": _text(v.get("vm")), "name": _text(v.get("name")),
                              "parent": dc_id, "attributes": attrs})
            if len(items) > MAX_ITEMS:
                raise VsphereError("too_many_items")
    finally:
        session.logout()
    # Un même identifiant ne figure qu'une fois par type (contrainte d'unicité de l'instantané).
    unique: dict[tuple[str, str], dict[str, Any]] = {}
    for item in items:
        if item["stable_id"]:
            unique.setdefault((item["kind"], item["stable_id"]), item)
    return list(unique.values())
