"""Annuaire OpenLDAP jetable en LDAPS pour les tests (ADR-0017).

Démarré seulement si `slapd` et `ldapadd` sont installés (paquets slapd et ldap-utils) ; sinon les tests qui
l'utilisent sont ignorés. Autorité et certificat générés à la volée, identités en `.invalid`.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

SLAPD = shutil.which("slapd") or ("/usr/sbin/slapd" if Path("/usr/sbin/slapd").exists() else None)
LDAPADD = shutil.which("ldapadd")
AVAILABLE = bool(SLAPD and LDAPADD and Path("/etc/ldap/schema/inetorgperson.schema").exists())

SUFFIX = "dc=demo,dc=invalid"
BIND_DN = f"cn=svc,ou=services,{SUFFIX}"
BIND_PASSWORD = "svc-ldap-fixture-77"  # noqa: S105 — annuaire jetable
ROOT_PASSWORD = "root-ldap-fixture-77"  # noqa: S105


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _pem(cert: x509.Certificate) -> bytes:
    return cert.public_bytes(serialization.Encoding.PEM)


def _certs(directory: Path, hostname: str) -> str:
    now = datetime.now(UTC)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Rackloom LDAP test CA")])
    ca = (
        x509.CertificateBuilder()
        .subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    key = ec.generate_private_key(ec.SECP256R1())
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)]))
        .issuer_name(ca_name).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(hostname)]), critical=False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    (directory / "ca.pem").write_bytes(_pem(ca))
    (directory / "srv.pem").write_bytes(_pem(cert))
    (directory / "srv.key").write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                          serialization.NoEncryption())
    )
    os.chmod(directory / "srv.key", 0o600)
    return _pem(ca).decode()


def person(uid: str, name: str, mail: str | None, password: str | None = None) -> str:
    lines = [f"dn: uid={uid},ou=people,{SUFFIX}", "objectClass: inetOrgPerson", f"uid: {uid}", f"cn: {name}",
             f"sn: {name.split()[-1]}"]
    if mail:
        lines.append(f"mail: {mail}")
    if password:
        lines.append(f"userPassword: {password}")
    return "\n".join(lines) + "\n"


def group(cn: str, members: list[str]) -> str:
    lines = [f"dn: cn={cn},ou=groups,{SUFFIX}", "objectClass: groupOfNames", f"cn: {cn}"]
    lines += [f"member: uid={m},ou=people,{SUFFIX}" for m in members]
    return "\n".join(lines) + "\n"


BASE_LDIF = f"""dn: {SUFFIX}
objectClass: dcObject
objectClass: organization
o: demo
dc: demo

dn: ou=people,{SUFFIX}
objectClass: organizationalUnit
ou: people

dn: ou=groups,{SUFFIX}
objectClass: organizationalUnit
ou: groups

dn: ou=services,{SUFFIX}
objectClass: organizationalUnit
ou: services

dn: {BIND_DN}
objectClass: inetOrgPerson
cn: svc
sn: svc
userPassword: {BIND_PASSWORD}
"""


@contextmanager
def ldaps_server(tmp: Path, ldif: str, *, hostname: str = "localhost"):
    """Yield {url, ca_pem, bind_dn, bind_password, base_dn, add(ldif)} ; arrête slapd à la sortie."""
    work = tmp / "slapd"
    (work / "db").mkdir(parents=True)
    ca_pem = _certs(work, hostname)
    port, admin_port = _free_port(), _free_port()
    (work / "slapd.conf").write_text(
        f"""include /etc/ldap/schema/core.schema
include /etc/ldap/schema/cosine.schema
include /etc/ldap/schema/inetorgperson.schema
modulepath /usr/lib/ldap
moduleload back_mdb
moduleload memberof
pidfile {work}/slapd.pid
TLSCACertificateFile {work}/ca.pem
TLSCertificateFile {work}/srv.pem
TLSCertificateKeyFile {work}/srv.key
database mdb
suffix "{SUFFIX}"
rootdn "cn=admin,{SUFFIX}"
rootpw {ROOT_PASSWORD}
directory {work}/db
overlay memberof
access to * by dn.exact="{BIND_DN}" read by anonymous auth by * none
""",
        encoding="utf-8",
    )
    assert SLAPD is not None
    proc = subprocess.Popen(  # noqa: S603
        [SLAPD, "-d", "0", "-f", str(work / "slapd.conf"),
         "-h", f"ldaps://127.0.0.1:{port}/ ldap://127.0.0.1:{admin_port}/"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    def add(text: str) -> None:
        assert LDAPADD is not None
        subprocess.run(  # noqa: S603
            [LDAPADD, "-x", "-H", f"ldap://127.0.0.1:{admin_port}", "-D", f"cn=admin,{SUFFIX}",
             "-w", ROOT_PASSWORD],
            input=text, text=True, check=True, capture_output=True, timeout=20,
        )

    def modify(text: str) -> None:
        assert LDAPADD is not None
        subprocess.run(  # noqa: S603
            [LDAPADD.replace("ldapadd", "ldapmodify"), "-x", "-H", f"ldap://127.0.0.1:{admin_port}",
             "-D", f"cn=admin,{SUFFIX}", "-w", ROOT_PASSWORD],
            input=text, text=True, check=True, capture_output=True, timeout=20,
        )

    try:
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", admin_port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)
        add(BASE_LDIF + "\n" + ldif)
        info: dict[str, Any] = {
            "url": f"ldaps://{hostname}:{port}",
            "port": port,
            "ca_pem": ca_pem,
            "bind_dn": BIND_DN,
            "bind_password": BIND_PASSWORD,
            "base_dn": f"ou=people,{SUFFIX}",
            "add": add,
            "modify": modify,
        }
        yield info
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
