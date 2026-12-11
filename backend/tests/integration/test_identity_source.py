"""ADR-0017 : source des comptes, SSO OIDC ou annuaire LDAPS.

Niveau de preuve : testé localement. Les tests du parcours complet remplacent la lecture de l'annuaire par
des entrées fixes ; `test_annuaire_ldaps_reel_*` parle à un vrai OpenLDAP en LDAPS (ignoré sans slapd).
Aucun Active Directory réel.
"""

from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from rackloom import secrets
from rackloom.api.app import create_app
from rackloom.connectors import ldaps
from rackloom.identity import directory, oidc
from support import ldap_server

API = "/api/v1"
SECRET = "svc-annuaire-secret-91"  # noqa: S105 — valeur de test
ADMINS = "CN=Rackloom Admins,OU=Groups,DC=demo,DC=invalid"
AUDITORS = "CN=rackloom-auditeurs,OU=Groups,DC=demo,DC=invalid"


def _entry(uid: str, email: str | None, groups: list[str] | None = None, *, disabled: bool = False) -> ldaps.Entry:
    return ldaps.Entry(
        dn=f"uid={uid},ou=people,dc=demo,dc=invalid",
        external_id=f"guid-{uid}",
        email=email,
        display_name=uid.capitalize(),
        groups=groups or [],
        disabled=disabled,
        login=uid,
    )


class FakeDirectory:
    """`entries` : ce que ramène le filtre ; `others` : présents dans l'annuaire, hors filtre (ADR-0020)."""

    def __init__(self) -> None:
        self.entries: list[ldaps.Entry] = []
        self.others: list[ldaps.Entry] = []
        self.calls: list[dict] = []
        self.error: str | None = None

    def __call__(self, cfg, password, ca_pem, *, verify=True, timeout=10.0, individuals=None):
        self.calls.append({"cfg": cfg, "password": password, "verify": verify, "ca": bool(ca_pem),
                           "individuals": list(individuals or [])})
        if self.error:
            raise ldaps.LdapsError(self.error)
        entries, missing = list(self.entries), []
        for who in individuals or []:
            key = who.strip().lower()
            if any(key in e.keys() for e in entries):
                continue
            match = [e for e in self.others if key in e.keys()]
            if match:
                entries.append(match[0])
            else:
                missing.append(who)
        return ldaps.SearchResult(entries=entries, missing=missing, tls_version="TLSv1.3", tls_verified=verify,
                                  certificate_sha256="AA:BB")


@pytest.fixture
def fake_dir(monkeypatch) -> FakeDirectory:
    fake = FakeDirectory()
    monkeypatch.setattr(ldaps, "search_users", fake)
    return fake


def _configure(admin, **extra):
    body = {
        "url": "ldaps://annuaire.demo.invalid",
        "bind_dn": "CN=svc-rackloom,OU=Services,DC=demo,DC=invalid",
        "base_dn": "OU=People,DC=demo,DC=invalid",
        "password": SECRET,
        **extra,
    }
    r = admin.put(f"{API}/admin/directory", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _secret_absent(conn) -> None:
    for table, column in (("jobs", "result"), ("events", "data"), ("audit_log", "targets"), ("connectors", "config"),
                          ("connectors", "last_test_result")):
        dump = json.dumps([r[column] for r in conn.execute(f"SELECT {column} FROM {table}").fetchall()],  # noqa: S608
                          default=str)
        assert SECRET not in dump, table


def test_source_par_defaut_sso_et_annuaire_requis(api, conn, demo, worker_env):
    admin = api("admin")
    view = admin.get(f"{API}/admin/identity-source").json()
    assert view["source"] == "sso" and view["ldaps"]["configured"] is False
    status = admin.get(f"{API}/platform/status").json()
    assert status["identity"]["source"] == "sso" and status["identity"]["sso_enabled"] is False
    r = admin.put(f"{API}/admin/identity-source", json={"source": "ldaps"})
    assert r.status_code == 409 and r.json()["code"] == "directory_not_configured"
    assert admin.put(f"{API}/admin/identity-source", json={"source": "ldap"}).status_code == 422
    assert api("alice").get(f"{API}/admin/identity-source").status_code == 403
    assert admin.post(f"{API}/admin/directory/preview").status_code == 409


def test_configuration_validation_et_secret_scelle(api, conn, demo, worker_env):
    admin = api("admin")
    for body, field in (
        ({"url": "ldap://annuaire.demo.invalid", "bind_dn": "x", "base_dn": "y"}, "/url"),
        ({"url": "ldaps://annuaire.demo.invalid/dc=x", "bind_dn": "x", "base_dn": "y"}, "/url"),
        ({"url": "ldaps://a.demo.invalid", "bind_dn": "x", "base_dn": "y", "user_filter": "(objectClass=user"},
         "/user_filter"),
        ({"url": "ldaps://a.demo.invalid", "bind_dn": "x", "base_dn": "y", "attr_email": "mail;x"}, "/attr_email"),
        ({"url": "ldaps://a.demo.invalid", "bind_dn": "x"}, "/base_dn"),
        ({"url": "ldaps://a.demo.invalid", "bind_dn": "x", "base_dn": "y", "sync_interval_minutes": 5},
         "/sync_interval_minutes"),
    ):
        r = admin.put(f"{API}/admin/directory", json=body)
        assert r.status_code == 422 and r.json()["field"] == field, (body, r.text)
    r = admin.put(f"{API}/admin/directory", json={"url": "ldaps://a.demo.invalid", "bind_dn": "x", "base_dn": "y",
                                                  "insecure": True})
    assert r.status_code == 422 and r.json()["code"] == "unknown_field"

    view = _configure(admin, preset="openldap")
    ld = view["ldaps"]
    assert ld["url"] == "ldaps://annuaire.demo.invalid:636"
    assert ld["password"] == "défini" and ld["ready"] is True and ld["verify_certificate"] is True
    assert ld["attr_id"] == "entryUUID" and ld["user_filter"].startswith("(&(objectClass=inetOrgPerson)")
    assert SECRET not in json.dumps(view)
    row = conn.execute("SELECT * FROM connectors WHERE slug = 'annuaire'").fetchone()
    assert row["kind"] == "directory" and row["mode"] == "real"
    assert secrets.exists(conn, row["secret_refs"]["password"])
    ep = conn.execute("SELECT * FROM approved_endpoints WHERE connector_id = %s", (row["id"],)).fetchone()
    assert (ep["scheme"], ep["host"], ep["port"]) == ("ldaps", "annuaire.demo.invalid", 636)
    # Réenregistrer sans mot de passe le conserve.
    again = _configure(admin, password=None)
    assert again["ldaps"]["password"] == "défini"
    _secret_absent(conn)


def test_apercu_sans_ecriture_puis_bascule_et_synchronisation(api, conn, demo, worker_env, worker, fake_dir):
    admin = api("admin")
    _configure(admin)
    me = demo.principal("admin", step_up=True)
    oidc.add_group_mapping(conn, me, idp_group="Rackloom Admins", role="platform_admin")
    oidc.add_group_mapping(conn, me, idp_group=AUDITORS, role="auditor")
    conn.commit()
    fake_dir.entries = [
        _entry("zoe", "Zoe@Corp.demo.invalid", [ADMINS]),
        _entry("yann", "yann@corp.demo.invalid", [AUDITORS.lower(), "CN=Autre,DC=x"]),
        _entry("sansmail", None),
        _entry("parti", "parti@corp.demo.invalid", disabled=True),
        _entry("alice", "alice@demo.invalid", [AUDITORS]),  # compte local existant
    ]
    users_before = conn.execute("SELECT count(*) AS n FROM users").fetchone()["n"]

    job = admin.post(f"{API}/admin/directory/preview").json()["job"]
    assert job["dry_run"] is True
    assert worker.drain(kinds=["directory_sync"]) == ["directory_sync"]
    done = conn.execute("SELECT * FROM jobs WHERE id = %s", (UUID(job["id"]),)).fetchone()
    assert done["state"] == "succeeded", done["result"]
    assert done["class"] == "read"
    res = done["result"]
    assert res["counts"]["create"] == 2 and res["counts"]["update"] == 1  # alice : compte local repris
    assert res["counts"]["takeover"] == 1 and res["samples"]["takeover"] == ["alice@demo.invalid"]
    assert res["skipped"] == {"no_email": 1, "disabled_in_directory": 1}
    assert {"name": "rackloom admins", "members": 1, "mapped": True} in res["groups"]
    assert conn.execute("SELECT count(*) AS n FROM users").fetchone()["n"] == users_before
    assert fake_dir.calls[0]["password"] == SECRET and fake_dir.calls[0]["verify"] is True

    # Sync manuelle refusée tant que le SSO est la source.
    assert admin.post(f"{API}/admin/directory/sync").json()["code"] == "not_source"

    switched = admin.put(f"{API}/admin/identity-source", json={"source": "ldaps"})
    assert switched.status_code == 200, switched.text
    assert switched.json()["source"] == "ldaps" and switched.json()["running"]["dry_run"] is False
    assert worker.drain(kinds=["directory_sync"]) == ["directory_sync"]

    zoe = conn.execute("SELECT * FROM users WHERE email = 'zoe@corp.demo.invalid'").fetchone()
    assert zoe["provisioned_by"] == "ldap" and zoe["external_id"] == "ldap:guid-zoe" and zoe["status"] == "active"
    roles = {(r["role"], r["binding_source"]) for r in conn.execute(
        "SELECT role, binding_source FROM role_bindings WHERE user_id = %s AND revoked_at IS NULL", (zoe["id"],))}
    assert roles == {("platform_admin", "ldap")}
    # ADR-0021 : le compte local de même e-mail est repris par l'annuaire.
    alice = demo.user("alice")
    assert alice["provisioned_by"] == "ldap" and alice["external_id"] == "ldap:guid-alice"
    assert alice["directory_dn"] == "uid=alice,ou=people,dc=demo,dc=invalid" and alice["directory_login"] == "alice"
    assert conn.execute(
        "SELECT 1 FROM role_bindings WHERE user_id = %s AND role = 'auditor' AND binding_source = 'ldap' "
        "AND revoked_at IS NULL", (alice["id"],)).fetchone()
    actions = {r["action"] for r in conn.execute("SELECT action FROM audit_log").fetchall()}
    assert {"identity_source.change", "directory.configure", "directory.sync_queued", "directory.sync",
            "directory.user.create", "directory.user.takeover"} <= actions
    view = admin.get(f"{API}/admin/identity-source").json()
    assert view["last_sync"]["counts"]["create"] == 2
    assert view["users_by_source"]["ldap"] == 3
    users = {u["email"]: u for u in admin.get(f"{API}/users").json()}
    assert users["zoe@corp.demo.invalid"]["provisioned_by"] == "ldap"

    # Départ de Yann, Zoe quitte les admins, Alice désactivée dans l'annuaire (compte repris : l'annuaire prévaut).
    fake_dir.entries = [_entry("zoe", "zoe@corp.demo.invalid", []),
                        _entry("alice", "alice@demo.invalid", [], disabled=True)]
    assert admin.post(f"{API}/admin/directory/sync").status_code == 200
    worker.drain(kinds=["directory_sync"])
    yann = conn.execute("SELECT * FROM users WHERE email = 'yann@corp.demo.invalid'").fetchone()
    assert yann["status"] == "disabled" and yann["privilege_epoch"] == 1
    assert not conn.execute("SELECT 1 FROM role_bindings WHERE user_id = %s AND revoked_at IS NULL",
                            (zoe["id"],)).fetchone()
    assert demo.user("alice")["status"] == "disabled"
    assert "directory.user.deactivate" in {r["action"] for r in conn.execute("SELECT action FROM audit_log")}

    # Retour de Yann : réactivé.
    fake_dir.entries.append(_entry("yann", "yann@corp.demo.invalid"))
    admin.post(f"{API}/admin/directory/sync")
    worker.drain(kinds=["directory_sync"])
    assert conn.execute("SELECT status FROM users WHERE id = %s", (yann["id"],)).fetchone()["status"] == "active"
    _secret_absent(conn)


def test_garde_fou_resultat_vide_et_erreurs_lisibles(api, conn, demo, worker_env, worker, fake_dir):
    admin = api("admin")
    _configure(admin)
    fake_dir.entries = [_entry(u, f"{u}@corp.demo.invalid") for u in ("a", "b", "c", "d", "e", "f", "g")]
    admin.put(f"{API}/admin/identity-source", json={"source": "ldaps"})
    worker.drain(kinds=["directory_sync"])
    assert conn.execute("SELECT count(*) AS n FROM users WHERE provisioned_by = 'ldap'").fetchone()["n"] == 7

    fake_dir.entries = []
    job_id = admin.post(f"{API}/admin/directory/sync").json()["job"]["id"]
    worker.drain(kinds=["directory_sync"])
    job = conn.execute("SELECT * FROM jobs WHERE id = %s", (UUID(job_id),)).fetchone()
    assert job["state"] == "failed" and job["result"]["error"] == "empty_result"
    assert conn.execute("SELECT count(*) AS n FROM users WHERE provisioned_by = 'ldap' AND status = 'active'"
                        ).fetchone()["n"] == 7

    fake_dir.entries = [_entry("a", "a@corp.demo.invalid")]
    job_id = admin.post(f"{API}/admin/directory/sync").json()["job"]["id"]
    worker.drain(kinds=["directory_sync"])
    job = conn.execute("SELECT * FROM jobs WHERE id = %s", (UUID(job_id),)).fetchone()
    assert job["result"]["error"] == "too_many_deactivations"

    fake_dir.error = "bind_failed"
    job_id = admin.post(f"{API}/admin/directory/preview").json()["job"]["id"]
    worker.drain(kinds=["directory_sync"])
    view = admin.get(f"{API}/admin/identity-source").json()
    assert view["last_preview"]["code"] == "bind_failed"
    assert "compte de service refusé" in view["ldaps"]["last_test_result"]["message"]


def test_verification_certificat_desactivable_et_auditee(api, conn, demo, worker_env, worker, fake_dir):
    admin = api("admin")
    _configure(admin)
    off = _configure(admin, verify_certificate=False, password=None)
    assert off["ldaps"]["verify_certificate"] is False
    status = admin.get(f"{API}/platform/status").json()
    assert status["identity"]["ldaps"]["verify_certificate"] is False
    fake_dir.entries = [_entry("a", "a@corp.demo.invalid")]
    admin.post(f"{API}/admin/directory/preview")
    worker.drain(kinds=["directory_sync"])
    assert fake_dir.calls[-1]["verify"] is False
    assert "NON vérifié" in admin.get(f"{API}/admin/identity-source").json()["last_preview"]["message"]
    on = _configure(admin, verify_certificate=True, password=None)
    assert on["ldaps"]["verify_certificate"] is True
    actions = [r["action"] for r in conn.execute("SELECT action FROM audit_log ORDER BY id").fetchall()]
    assert actions.count("connector.tls_verification_disabled") == 1
    assert actions.count("connector.tls_verification_enabled") == 1
    bad = admin.put(f"{API}/admin/directory", json={"url": "ldaps://a.demo.invalid", "bind_dn": "x",
                                                    "base_dn": "y", "verify_certificate": "non"})
    assert bad.status_code == 422


def test_synchronisation_periodique_planifiee_et_annulee(api, conn, demo, worker_env, worker, fake_dir):
    admin = api("admin")
    _configure(admin, sync_interval_minutes=60)
    assert admin.get(f"{API}/admin/identity-source").json()["next_sync_at"] is None  # SSO source : rien de prévu
    fake_dir.entries = [_entry("a", "a@corp.demo.invalid")]
    admin.put(f"{API}/admin/identity-source", json={"source": "ldaps"})
    view = admin.get(f"{API}/admin/identity-source").json()
    assert view["next_sync_at"] is not None
    worker.drain(kinds=["directory_sync"])  # la synchro immédiate ; la planifiée attend son heure
    planned = conn.execute("SELECT * FROM jobs WHERE kind = 'directory_sync' AND state = 'queued'").fetchall()
    assert len(planned) == 1 and planned[0]["payload"]["scheduled"] is True
    admin.put(f"{API}/admin/identity-source", json={"source": "sso"})
    assert not conn.execute("SELECT 1 FROM jobs WHERE kind = 'directory_sync' AND state = 'queued'").fetchone()
    assert admin.get(f"{API}/admin/identity-source").json()["next_sync_at"] is None


def test_utilisateurs_ajoutes_individuellement(api, conn, demo, worker_env, worker, fake_dir):
    """ADR-0020 : un utilisateur de l'annuaire reçoit un rôle sans passer par un groupe, même hors du filtre."""
    admin = api("admin")
    _configure(admin)
    vitrine = str(demo.project("vitrine")["id"])
    for body in (
        {"subject_type": "user", "idp_group": "dave", "role": "operator", "project_id": vitrine},
        {"subject_type": "user", "idp_group": "Zoe@Corp.demo.invalid", "role": "auditor"},
        {"subject_type": "user", "idp_group": "uid=eve,ou=people,dc=demo,dc=invalid", "role": "auditor"},
        {"subject_type": "user", "idp_group": "fantome", "role": "auditor"},
        {"idp_group": "Rackloom Admins", "role": "platform_admin"},
    ):
        r = admin.post(f"{API}/admin/oidc/mappings", json=body)
        assert r.status_code == 200, r.text
    mappings = admin.get(f"{API}/admin/identity-source").json()["mappings"]
    assert {(m["subject_type"], m["idp_group"]) for m in mappings} >= {("user", "dave"), ("group", "Rackloom Admins")}
    # Même libellé pour un groupe et un utilisateur : deux correspondances distinctes ; doublon exact refusé.
    assert admin.post(f"{API}/admin/oidc/mappings", json={"idp_group": "dave", "role": "auditor"}).status_code == 200
    dup = admin.post(f"{API}/admin/oidc/mappings", json={"subject_type": "user", "idp_group": "dave",
                                                          "role": "operator", "project_id": vitrine})
    assert dup.status_code == 409
    bad = admin.post(f"{API}/admin/oidc/mappings", json={"subject_type": "compte", "idp_group": "x",
                                                          "role": "auditor"})
    assert bad.status_code == 422 and bad.json()["field"] == "/subject_type"

    fake_dir.entries = [_entry("zoe", "zoe@corp.demo.invalid"), _entry("yann", "yann@corp.demo.invalid", [ADMINS])]
    fake_dir.others = [_entry("dave", "dave@corp.demo.invalid"), _entry("eve", "eve@corp.demo.invalid")]
    admin.put(f"{API}/admin/identity-source", json={"source": "ldaps"})
    assert worker.drain(kinds=["directory_sync"]) == ["directory_sync"]
    assert sorted(fake_dir.calls[-1]["individuals"]) == sorted(
        ["dave", "Zoe@Corp.demo.invalid", "uid=eve,ou=people,dc=demo,dc=invalid", "fantome"])

    def roles(email):
        return {(r["role"], r["binding_source"]) for r in conn.execute(
            "SELECT b.role, b.binding_source FROM role_bindings b JOIN users u ON u.id = b.user_id "
            "WHERE u.email = %s AND b.revoked_at IS NULL", (email,))}

    assert roles("dave@corp.demo.invalid") == {("operator", "ldap")}  # hors filtre, importé par son identifiant
    assert roles("eve@corp.demo.invalid") == {("auditor", "ldap")}  # par son DN
    assert roles("zoe@corp.demo.invalid") == {("auditor", "ldap")}  # par son e-mail, sans tenir compte de la casse
    assert roles("yann@corp.demo.invalid") == {("platform_admin", "ldap")}  # le groupe marche toujours
    view = admin.get(f"{API}/admin/identity-source").json()
    found = {i["name"]: i for i in view["last_sync"]["individuals"]}
    assert found["fantome"] == {"name": "fantome", "found": False, "account": None}
    assert found["dave"]["found"] is True and found["dave"]["account"] == "dave@corp.demo.invalid"
    assert "1 utilisateur(s) ajouté(s) individuellement introuvable(s)" in view["last_sync"]["message"]

    # Retirer la correspondance de Dave : il n'est plus cherché, donc absent de l'annuaire vu par Rackloom.
    dave_map = next(m for m in view["mappings"] if m["idp_group"] == "dave" and m["subject_type"] == "user")
    assert admin.delete(f"{API}/admin/oidc/mappings/{dave_map['id']}").status_code == 200
    admin.post(f"{API}/admin/directory/sync")
    worker.drain(kinds=["directory_sync"])
    dave = conn.execute("SELECT * FROM users WHERE email = 'dave@corp.demo.invalid'").fetchone()
    assert dave["status"] == "disabled" and roles("dave@corp.demo.invalid") == set()
    actions = [r["targets"] for r in conn.execute(
        "SELECT targets FROM audit_log WHERE action = 'oidc.mapping.create' ORDER BY id")]
    assert actions[0]["subject_type"] == "user"


def test_correspondance_utilisateur_au_sso(conn, demo):
    """Source SSO : une correspondance d'utilisateur s'applique par e-mail ou identifiant du jeton."""
    me = demo.principal("admin", step_up=True)
    vitrine = demo.project("vitrine")["id"]
    oidc.add_group_mapping(conn, me, idp_group="Bruno@demo.invalid", role="approver", project_id=vitrine,
                           subject_type="user")
    oidc.add_group_mapping(conn, me, idp_group="bruno@demo.invalid", role="auditor")  # un groupe homonyme
    bruno = demo.user("bruno")["id"]
    applied = oidc.sync_group_bindings(conn, bruno, [], {"bruno@demo.invalid", "bruno"})
    assert [(a["role"], a["idp_group"]) for a in applied] == [("approver", "Bruno@demo.invalid")]
    assert oidc.sync_group_bindings(conn, bruno, [], {"autre@demo.invalid"}) == []
    with pytest.raises(Exception) as bad:
        oidc.add_group_mapping(conn, me, idp_group="x\nlogin", role="auditor", subject_type="user")
    assert getattr(bad.value, "code", None) == "invalid_user"


@pytest.fixture
def oidc_keys(tmp_path, monkeypatch):
    from rackloom import security
    from rackloom.config import get_settings

    keys_dir = tmp_path / "oidc-keys"
    security.generate_keys(keys_dir)
    monkeypatch.setenv("RACKLOOM_KEYS_DIR", str(keys_dir))
    get_settings.cache_clear()
    return keys_dir


def _oidc_login(email: str):
    from urllib.parse import urlparse

    import httpx

    c = TestClient(create_app(), base_url="https://testserver", raise_server_exceptions=False)
    begin = c.get(f"{API}/auth/oidc/login", follow_redirects=False)
    assert begin.status_code == 302, begin.text
    with httpx.Client(follow_redirects=False) as http:
        r = http.get(begin.headers["location"] + f"&login_hint={email}")
    loc = urlparse(r.headers["location"])
    return c, c.get(loc.path + "?" + loc.query, follow_redirects=False)


def test_sso_en_mode_annuaire_ne_cree_pas_de_compte(api, conn, demo, oidc_keys):
    from fake_oidc import FakeOidcIdP

    idp = FakeOidcIdP()
    idp.start()
    try:
        admin_p = demo.principal("admin", step_up=True)
        oidc.configure(conn, admin_p, enabled=True, issuer_url=idp.base_url, client_id=idp.client_id,
                       scopes=["openid", "email", "groups"])
        oidc.add_group_mapping(conn, admin_p, idp_group="rackloom-approvers", role="approver",
                               project_id=demo.project("vitrine")["id"])
        idp.users["nouveau@demo.invalid"] = {"sub": "n-sub", "email": "nouveau@demo.invalid", "name": "Nouveau",
                                             "groups": ["rackloom-admins"], "acr": "pwd"}
        conn.execute("UPDATE identity_source_settings SET source = 'ldaps'")
        conn.commit()

        _, refused = _oidc_login("nouveau@demo.invalid")
        assert refused.status_code in (302, 403)
        assert not conn.execute("SELECT 1 FROM users WHERE email = 'nouveau@demo.invalid'").fetchone()

        before = conn.execute("SELECT count(*) AS n FROM role_bindings WHERE revoked_at IS NULL").fetchone()["n"]
        client, ok = _oidc_login("bruno@demo.invalid")
        assert ok.status_code == 302, ok.text
        assert client.get(f"{API}/session").json()["user"]["email"] == "bruno@demo.invalid"
        after = conn.execute("SELECT count(*) AS n FROM role_bindings WHERE revoked_at IS NULL").fetchone()["n"]
        assert after == before  # les rôles viennent de l'annuaire, pas du jeton

        conn.execute("UPDATE identity_source_settings SET source = 'sso'")
        conn.commit()
        _, created = _oidc_login("nouveau@demo.invalid")
        assert created.status_code == 302
        row = conn.execute("SELECT provisioned_by FROM users WHERE email = 'nouveau@demo.invalid'").fetchone()
        assert row["provisioned_by"] == "sso"
    finally:
        idp.stop()


def test_issuer_approuve_et_proxy_de_sortie(conn, demo, monkeypatch):
    admin_p = demo.principal("admin", step_up=True)
    oidc.configure(conn, admin_p, issuer_url="https://login.corp.demo.invalid/realms/x", client_id="rackloom")
    ep = conn.execute(
        "SELECT e.* FROM approved_endpoints e JOIN connectors c ON c.id = e.connector_id WHERE c.slug = 'sso-oidc'"
    ).fetchone()
    assert (ep["scheme"], ep["host"], ep["port"]) == ("https", "login.corp.demo.invalid", 443)
    monkeypatch.setenv("HTTPS_PROXY", "http://egress:3128")
    monkeypatch.setenv("NO_PROXY", "localhost,127.0.0.1,dex")
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.delenv("https_proxy", raising=False)
    assert oidc.idp_proxy("https://login.corp.demo.invalid/realms/x") == "http://egress:3128"
    assert oidc.idp_proxy("http://dex:5556/dex") is None
    assert oidc.idp_proxy("http://127.0.0.1:5556/dex") is None


@pytest.mark.skipif(not ldap_server.AVAILABLE, reason="slapd et ldap-utils absents")
def test_annuaire_ldaps_reel_openldap(tmp_path: Path):
    ldif = "\n".join([
        ldap_server.person("alice", "Alice Martin", "Alice@demo.invalid"),
        ldap_server.person("bob", "Bob Durand", "bob@demo.invalid"),
        ldap_server.person("carol", "Carol Sansmail", None),
        ldap_server.group("rackloom-admins", ["alice"]),
    ])
    with ldap_server.ldaps_server(tmp_path, ldif) as srv:
        cfg = {"url": srv["url"], "bind_dn": srv["bind_dn"], "base_dn": srv["base_dn"],
               **ldaps.PRESETS["openldap"], "user_filter": "(objectClass=inetOrgPerson)"}
        old = ldaps.PAGE_SIZE
        ldaps.PAGE_SIZE = 1  # force la pagination
        try:
            found = ldaps.search_users(cfg, srv["bind_password"], srv["ca_pem"])
        finally:
            ldaps.PAGE_SIZE = old
        by_mail = {e.email: e for e in found.entries}
        assert set(by_mail) == {"alice@demo.invalid", "bob@demo.invalid", None}
        assert by_mail["alice@demo.invalid"].groups == ["cn=rackloom-admins,ou=groups,dc=demo,dc=invalid"]
        assert by_mail["alice@demo.invalid"].external_id and found.tls_verified is True
        assert found.certificate_sha256 and found.tls_version in ("TLSv1.2", "TLSv1.3")

        with pytest.raises(ldaps.LdapsError) as bad:
            ldaps.search_users(cfg, "mauvais", srv["ca_pem"])
        assert bad.value.code == "bind_failed"
        with pytest.raises(ldaps.LdapsError) as unknown:
            ldaps.search_users(cfg, srv["bind_password"], None)
        assert unknown.value.code == "unknown_ca"
        # ADR-0014 étendu : sans vérification, la liaison chiffrée aboutit et le dit.
        insecure = ldaps.search_users(cfg, srv["bind_password"], None, verify=False)
        assert insecure.tls_verified is False and len(insecure.entries) == 3
        with pytest.raises(ldaps.LdapsError) as mismatch:
            ldaps.search_users({**cfg, "url": f"ldaps://127.0.0.1:{srv['port']}"}, srv["bind_password"],
                               srv["ca_pem"])
        assert mismatch.value.code == "hostname_mismatch"
        with pytest.raises(ldaps.LdapsError) as bad_filter:
            ldaps.search_users({**cfg, "base_dn": "ou=absent,dc=demo,dc=invalid"}, srv["bind_password"],
                               srv["ca_pem"])
        assert bad_filter.value.code == "base_not_found"

        # ADR-0020 : utilisateurs désignés nommément, cherchés même hors du filtre.
        narrow = {**cfg, "user_filter": "(uid=alice)"}
        named = ldaps.search_users(
            narrow, srv["bind_password"], srv["ca_pem"],
            individuals=["alice", "BOB", "uid=carol,ou=people,dc=demo,dc=invalid", "rackloom-admins", "absent",
                         "uid=absent,ou=people,dc=demo,dc=invalid"],
        )
        assert sorted(e.login for e in named.entries) == ["alice", "bob", "carol"]
        assert named.missing == ["rackloom-admins", "absent", "uid=absent,ou=people,dc=demo,dc=invalid"]
        by_mail = ldaps.search_users(narrow, srv["bind_password"], srv["ca_pem"], individuals=["bob@demo.invalid"])
        assert [e.email for e in by_mail.entries] == ["alice@demo.invalid", "bob@demo.invalid"]
        injected = ldaps.search_users(narrow, srv["bind_password"], srv["ca_pem"], individuals=["*"])
        assert injected.missing == ["*"] and len(injected.entries) == 1


@pytest.mark.skipif(not ldap_server.AVAILABLE, reason="slapd et ldap-utils absents")
def test_annuaire_ldaps_reel_via_relais_de_sortie(tmp_path: Path, monkeypatch):
    """Le tunnel CONNECT du relais de l'appliance (ADR-0013) transporte la session LDAPS."""
    import asyncio
    import threading

    from rackloom import egress

    with ldap_server.ldaps_server(tmp_path, ldap_server.person("alice", "Alice", "alice@demo.invalid")) as srv:
        allow = tmp_path / "allow.json"
        allow.write_text(json.dumps({"endpoints": [{"scheme": "ldaps", "host": "localhost", "port": srv["port"]}]}))
        loop = asyncio.new_event_loop()
        allowlist = egress.Allowlist(allow)

        async def serve():
            return await asyncio.start_server(lambda r, w: egress.handle(allowlist, r, w), "127.0.0.1", 0)

        server = loop.run_until_complete(serve())
        port = server.sockets[0].getsockname()[1]
        thread = threading.Thread(target=loop.run_forever, daemon=True)
        thread.start()
        try:
            for name in ("https_proxy", "no_proxy", "HTTPS_PROXY", "NO_PROXY"):
                monkeypatch.delenv(name, raising=False)
            monkeypatch.setenv("HTTPS_PROXY", f"http://127.0.0.1:{port}")
            cfg = {"url": srv["url"], "bind_dn": srv["bind_dn"], "base_dn": srv["base_dn"],
                   **ldaps.PRESETS["openldap"]}
            found = ldaps.search_users(cfg, srv["bind_password"], srv["ca_pem"])
            assert [e.email for e in found.entries] == ["alice@demo.invalid"]
            allow.write_text(json.dumps({"endpoints": []}))
            import os
            import time

            os.utime(allow, (time.time() + 5, time.time() + 5))
            with pytest.raises(ldaps.LdapsError) as refused:
                ldaps.search_users(cfg, srv["bind_password"], srv["ca_pem"])
            assert refused.value.code == "proxy_refused"
        finally:
            loop.call_soon_threadsafe(loop.stop)
            thread.join(timeout=5)


def test_correspondance_des_groupes():
    assert directory.group_keys("CN=Rackloom Admins,OU=G,DC=x") == {"cn=rackloom admins,ou=g,dc=x", "rackloom admins"}
    assert directory.group_keys(r"cn=a\,b,ou=g") == {r"cn=a\,b,ou=g", "a,b"}
    assert directory.group_keys("rackloom") == {"rackloom"}


# --- ADR-0021 : reprise des comptes locaux et connexion par le mot de passe de l'annuaire -------------------


LDAP_PASSWORD = "mdp-annuaire-alice-42"  # noqa: S105 — annuaire jetable


def _login(client: TestClient, ident: str, password: str):
    return client.post(f"{API}/auth/login", json={"email": ident, "password": password})


def test_compte_local_repris_par_l_annuaire(api, conn, demo, worker_env, worker, fake_dir):
    """Même e-mail (casse comprise) : l'annuaire prévaut, sans doublon ni échec ; rôles manuels conservés ;
    l'ancien mot de passe Rackloom ne sert plus qu'en accès d'urgence (F14)."""
    from conftest import DEMO_PASSWORD
    from rackloom.identity import emergency

    admin = api("admin")
    _configure(admin)
    alice = demo.user("alice")
    manual = conn.execute(
        "SELECT count(*) AS n FROM role_bindings WHERE user_id = %s AND revoked_at IS NULL "
        "AND binding_source = 'manual'",
        (alice["id"],),
    ).fetchone()["n"]
    fake_dir.entries = [_entry("adupont", "ALICE@demo.invalid"), _entry("zoe", "zoe@corp.demo.invalid")]
    users_before = conn.execute("SELECT count(*) AS n FROM users").fetchone()["n"]
    assert admin.put(f"{API}/admin/identity-source", json={"source": "ldaps"}).status_code == 200
    assert worker.drain(kinds=["directory_sync"]) == ["directory_sync"]
    job = conn.execute("SELECT * FROM jobs WHERE kind = 'directory_sync' ORDER BY created_at DESC LIMIT 1").fetchone()
    assert job["state"] == "succeeded", job["result"]
    assert job["result"]["counts"]["takeover"] == 1 and job["result"]["counts"]["create"] == 1
    assert conn.execute("SELECT count(*) AS n FROM users").fetchone()["n"] == users_before + 1  # zoe seulement
    after = demo.user("alice")
    assert after["id"] == alice["id"] and after["provisioned_by"] == "ldap"
    assert after["directory_login"] == "adupont" and after["display_name"] == "Adupont"
    assert conn.execute(
        "SELECT count(*) AS n FROM role_bindings WHERE user_id = %s AND revoked_at IS NULL "
        "AND binding_source = 'manual'",
        (alice["id"],),
    ).fetchone()["n"] == manual

    # Ancien mot de passe local : refusé en temps normal (l'annuaire est injoignable ici : pas de bind réel).
    anon = api()
    r = _login(anon, "alice@demo.invalid", DEMO_PASSWORD)
    assert r.status_code == 503 and r.json()["code"] == "directory_unavailable"
    conn.execute("UPDATE identity_source_settings SET source = 'sso'")
    conn.commit()
    assert _login(api(), "alice@demo.invalid", DEMO_PASSWORD).status_code == 401
    # Accès d'urgence : l'ancien mot de passe Rackloom reste la porte de secours.
    emergency.activate(conn, reason="annuaire en panne (test ADR-0021)", minutes=30, user_ids=[alice["id"]],
                       actor="console", simulate_idp_down=True)
    conn.commit()
    r = _login(api(), "alice@demo.invalid", DEMO_PASSWORD)
    assert r.status_code == 200, r.text
    assert r.json()["auth_method"] == "emergency"


@pytest.mark.skipif(not ldap_server.AVAILABLE, reason="slapd et ldap-utils absents")
def test_connexion_par_mot_de_passe_de_l_annuaire(api, conn, demo, worker_env, worker, fake_dir, tmp_path: Path):
    """Bind LDAPS réel (OpenLDAP) sur le DN recopié par la synchronisation : identifiant ou e-mail, mauvais mot
    de passe, mot de passe vide (bind anonyme), compte désactivé, réauthentification (F12)."""
    from conftest import DEMO_PASSWORD

    ldif = ldap_server.person("adupont", "Alice Dupont", "alice@demo.invalid", LDAP_PASSWORD)
    with ldap_server.ldaps_server(tmp_path, ldif) as srv:
        admin = api("admin")
        _configure(admin, url=srv["url"], ca_pem=srv["ca_pem"], preset="openldap")
        anon = api()
        assert anon.get(f"{API}/auth/setup").json()["directory_login"] is False
        fake_dir.entries = [_entry("adupont", "alice@demo.invalid"), _entry("zoe", "zoe@corp.demo.invalid")]
        assert admin.put(f"{API}/admin/identity-source", json={"source": "ldaps"}).status_code == 200
        worker.drain(kinds=["directory_sync"])
        assert demo.user("alice")["directory_dn"] == "uid=adupont,ou=people,dc=demo,dc=invalid"
        assert anon.get(f"{API}/auth/setup").json()["directory_login"] is True

        # Identifiant de l'annuaire, casse indifférente.
        alice = api()
        r = _login(alice, "ADupont", LDAP_PASSWORD)
        assert r.status_code == 200, r.text
        assert r.json()["auth_method"] == "ldap" and r.json()["user"]["email"] == "alice@demo.invalid"
        alice.headers["X-CSRF-Token"] = r.json()["csrf_token"]
        # F12 : la réauthentification passe aussi par l'annuaire ; l'ancien mot de passe Rackloom ne vaut rien.
        assert alice.post(f"{API}/auth/reauth", json={"password": DEMO_PASSWORD}).status_code == 401
        up = alice.post(f"{API}/auth/reauth", json={"password": LDAP_PASSWORD})
        assert up.status_code == 200, up.text
        assert up.json()["acr"] == "urn:rackloom:step-up"

        # Adresse e-mail.
        assert _login(api(), "alice@demo.invalid", LDAP_PASSWORD).status_code == 200
        # Mauvais mot de passe, mot de passe vide (bind anonyme), ancien mot de passe local.
        for password in ("faux", "", DEMO_PASSWORD):
            r = _login(api(), "adupont", password)
            assert r.status_code == 401 and r.json()["code"] == "invalid_credentials", password
        # Zoe n'a pas de DN réel dans l'annuaire : refusée, sans erreur.
        assert _login(api(), "zoe", LDAP_PASSWORD).status_code == 401
        # Inconnu : chemin local habituel.
        assert _login(api(), "personne", LDAP_PASSWORD).status_code == 401

        # Compte désactivé dans Rackloom : refusé même si l'annuaire accepte.
        conn.execute("UPDATE users SET status = 'disabled' WHERE email = 'alice@demo.invalid'")
        conn.commit()
        assert _login(api(), "adupont", LDAP_PASSWORD).status_code == 401
        conn.execute("UPDATE users SET status = 'active' WHERE email = 'alice@demo.invalid'")
        conn.commit()

        # Limitation de débit : comptée sur le compte, quel que soit l'identifiant saisi.
        from rackloom.config import get_settings

        for _ in range(get_settings().login_max_failures):
            _login(api(), "alice@demo.invalid", "faux")
        assert _login(api(), "adupont", LDAP_PASSWORD).status_code == 429

        dump = json.dumps([r["targets"] for r in conn.execute("SELECT targets FROM audit_log").fetchall()],
                          default=str)
        assert LDAP_PASSWORD not in dump


def _denials(conn) -> list[dict]:
    return [r["targets"] for r in conn.execute(
        "SELECT targets FROM audit_log WHERE action = 'auth.login' AND outcome = 'denied' ORDER BY id"
    ).fetchall()]


def test_comptes_sans_dn_resynchronises_et_motifs_d_audit(api, conn, demo, worker_env, worker, fake_dir):
    """Comptes importés avant la 0.7.0 (sans DN) : la tentative de connexion demande une synchronisation, et
    l'audit dit pourquoi la connexion est refusée, sans rien dire au client."""
    from conftest import DEMO_PASSWORD
    from rackloom.identity import directory_login

    admin = api("admin")
    _configure(admin)
    fake_dir.entries = [_entry("vtest", "vincent@corp.demo.invalid")]
    assert admin.put(f"{API}/admin/identity-source", json={"source": "ldaps"}).status_code == 200
    worker.drain(kinds=["directory_sync"])
    conn.execute("UPDATE users SET directory_dn = NULL, directory_login = NULL "
                 "WHERE email = 'vincent@corp.demo.invalid'")
    conn.commit()
    conn.execute("UPDATE jobs SET created_at = created_at - interval '1 hour' WHERE kind = 'directory_sync'")
    conn.commit()
    before = conn.execute("SELECT count(*) AS n FROM jobs WHERE kind = 'directory_sync'").fetchone()["n"]

    r = _login(api(), "vincent@corp.demo.invalid", "mdp-annuaire")
    assert r.status_code == 401 and r.json()["code"] == "invalid_credentials"
    denied = _denials(conn)[-1]
    assert denied["reason"] == "directory_account_local_password"
    assert denied["directory"] == "directory_dn_missing"
    assert conn.execute("SELECT count(*) AS n FROM jobs WHERE kind = 'directory_sync'").fetchone()["n"] == before + 1
    # Au plus une demande toutes les 10 minutes.
    _login(api(), "vincent@corp.demo.invalid", "mdp-annuaire")
    assert directory_login.sync_for_missing_dn(conn) is None
    assert conn.execute("SELECT count(*) AS n FROM jobs WHERE kind = 'directory_sync'").fetchone()["n"] == before + 1
    worker.drain(kinds=["directory_sync"])
    row = conn.execute("SELECT * FROM users WHERE email = 'vincent@corp.demo.invalid'").fetchone()
    assert row["directory_dn"] == "uid=vtest,ou=people,dc=demo,dc=invalid" and row["directory_login"] == "vtest"

    # Habitudes Windows : DOMAINE\identifiant et identifiant@domaine désignent le même compte.
    assert directory_login.candidates("CORP\\VTest") == ("corp\\vtest", ["corp\\vtest", "vtest"])
    assert directory_login.candidates("vtest@corp.demo.invalid")[1] == ["vtest@corp.demo.invalid", "vtest"]
    for ident in ("CORP\\vtest", "vtest@corp.local"):
        target = directory_login.prepare(conn, ident)
        assert isinstance(target, directory_login.Target), (ident, target)
        assert target.dn == "uid=vtest,ou=people,dc=demo,dc=invalid"
    # Annuaire injoignable ici : le bind n'est pas tenté en silence, l'erreur est lisible.
    r = _login(api(), "CORP\\vtest", "mdp-annuaire")
    assert r.status_code == 503 and r.json()["code"] == "directory_unavailable"

    # Motifs des refus locaux.
    _login(api(), "personne@demo.invalid", "x")
    assert _denials(conn)[-1]["reason"] == "unknown_account"
    _login(api(), "alice@demo.invalid", "faux")
    assert _denials(conn)[-1]["reason"] == "wrong_password"
    assert _login(api(), "alice@demo.invalid", DEMO_PASSWORD).status_code == 200
    assert all("mdp-annuaire" not in json.dumps(d) for d in _denials(conn))
