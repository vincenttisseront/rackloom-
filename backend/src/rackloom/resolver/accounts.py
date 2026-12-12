"""Rendu des comptes Linux d'un projet sur une machine (ADR-0022, DP11, DP12).

Fonction pure et déterministe. Elle reçoit la déclaration d'accès du projet (qui accède, à quel
niveau, quels comptes de service), les membres du projet tels que l'annuaire et Rackloom les
connaissent, la politique de l'environnement, la machine cible et le dernier rendu appliqué ; elle
choisit seule les identifiants, UID, groupes, règles sudo et principaux SSH, et indique la
provenance de chaque compte. Un compte qui n'a plus d'accès est verrouillé, jamais supprimé
(invariant 17). Aucune base, aucun secret : l'appelant indique seulement quels secrets existent.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from ..canonical import digest, sha256_hex

RENDER_SCHEMA = "rackloom.linux-access/v1"
LEVELS = ("read", "operate", "admin")
LEVEL_RANK = {"read": 1, "operate": 2, "admin": 3}
LEVEL_LABELS = {"read": "Lecture", "operate": "Exploitation", "admin": "Administration"}
LOGIN_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
RESERVED_LOGINS = frozenset(
    {"root", "admin", "administrator", "ubuntu", "daemon", "bin", "sys", "sync", "nobody", "sshd", "www-data", "syslog"}
)
RESERVED_PREFIXES = ("rackloom", "rl-", "svc-", "systemd-", "_")
HUMAN_UID_BASE, SERVICE_UID_BASE, UID_SPAN = 200000, 300000, 100000
PRINCIPALS_DIR = "/etc/ssh/rackloom_principals"
CREDENTIALS_DIR = "/etc/rackloom/credentials"

BLOCK_MESSAGES = {
    "host_missing": "Aucune machine du projet n'est choisie dans cet environnement.",
    "login_invalid": "Un identifiant Linux ne peut pas être déduit de ce compte.",
    "login_reserved": "L'identifiant déduit est réservé au système ou à Rackloom.",
    "login_collision": "Deux personnes obtiendraient le même identifiant Linux.",
    "uid_collision": "Deux comptes obtiendraient le même UID : renommez le compte de service.",
    "admin_not_allowed": "La politique de cet environnement n'autorise pas le niveau Administration.",
    "credential_missing": "Le secret attendu d'un compte de service n'est pas encore scellé.",
}

ORIGINS = {
    "ldap": "Annuaire (identifiant de l'annuaire)",
    "derived": "Rackloom (dérivé de l'e-mail, compte hors annuaire)",
    "service": "Déclaration du projet (compte de service)",
}


def _block(code: str, field: str | None = None, detail: str | None = None) -> dict[str, Any]:
    message = BLOCK_MESSAGES[code] + (f" ({detail})" if detail else "")
    return {"code": code, "message": message, "field": field}


def derive_login(member: dict[str, Any]) -> tuple[str, str]:
    """Identifiant Linux et origine : celui de l'annuaire s'il existe, sinon la partie locale de l'e-mail."""
    raw = member.get("directory_login")
    origin = "ldap"
    if not raw:
        raw = str(member["email"]).split("@", 1)[0]
        origin = "derived"
    login = re.sub(r"[^a-z0-9_-]", "-", str(raw).strip().lower())[:32]
    return login, origin


def _uid(base: int, key: str) -> int:
    return base + int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16) % UID_SPAN


def group_names(code: str) -> dict[str, str]:
    return {
        "read": f"rl-{code}-read",
        "operate": f"rl-{code}-operate",
        "admin": f"rl-{code}-admin",
        "service": f"rl-{code}-svc",
    }


def _file(path: str, content: str, mode: str) -> dict[str, Any]:
    return {"path": path, "content": content, "sha256": sha256_hex(content.encode("utf-8")), "mode": mode}


def _applies(item: dict[str, Any], env_slug: str, env_kind: str) -> bool:
    envs = item.get("environments") or []
    if envs:
        return env_slug in envs
    # Jamais la production par défaut (invariant 4) : sans liste, tous les environnements sauf la production.
    return env_kind != "prod"


def render(
    *,
    declaration: dict[str, Any],
    access_version: int,
    members: list[dict[str, Any]],
    project: dict[str, Any],
    environment: dict[str, Any],
    rules: dict[str, Any],
    host: dict[str, Any] | None,
    previous: dict[str, Any] | None,
    credentials_present: set[str],
    credential_versions: dict[str, str] | None = None,
) -> dict[str, Any]:
    code = project["code"]
    env_slug, env_kind = environment["slug"], environment["kind"]
    groups = group_names(code)
    access_rules = rules.get("linux_access") or {}
    blocked: list[dict[str, Any]] = []
    notices: list[str] = []
    if host is None:
        blocked.append(_block("host_missing", "/host_deployment_id"))

    by_email = {str(m["email"]).lower(): m for m in members}
    wanted: dict[str, dict[str, Any]] = {}
    for i, grant in enumerate(declaration.get("grants") or []):
        if not _applies(grant, env_slug, env_kind):
            continue
        subject = grant["subject"]
        if subject["kind"] == "user":
            member = by_email.get(subject["ref"].lower())
            targets = [member] if member else []
            via = "à titre individuel"
            if member is None:
                notices.append(f"{subject['ref']} n'est pas (ou plus) membre du projet : aucun compte pour lui.")
        else:
            targets = [m for m in members if subject["ref"] in (m.get("roles") or [])]
            via = f"rôle « {subject['ref']} » du projet"
        if grant["level"] == "admin" and not access_rules.get("admin_allowed"):
            blocked.append(_block("admin_not_allowed", f"/grants/{i}/level"))
        for m in targets:
            key = str(m["user_id"])
            entry = wanted.setdefault(key, {"member": m, "level": grant["level"], "via": []})
            if LEVEL_RANK[grant["level"]] > LEVEL_RANK[entry["level"]]:
                entry["level"] = grant["level"]
            entry["via"].append(f"{LEVEL_LABELS[grant['level']]} ({via})")

    accounts: list[dict[str, Any]] = []
    seen_logins: dict[str, str] = {}
    seen_uids: dict[int, str] = {}
    for key in sorted(wanted, key=lambda k: str(wanted[k]["member"]["email"])):
        entry = wanted[key]
        m = entry["member"]
        login, origin = derive_login(m)
        if not LOGIN_RE.match(login):
            blocked.append(_block("login_invalid", "/grants", str(m["email"])))
            continue
        if login in RESERVED_LOGINS or login.startswith(RESERVED_PREFIXES):
            blocked.append(_block("login_reserved", "/grants", login))
            continue
        if login in seen_logins:
            blocked.append(_block("login_collision", "/grants", f"{login} : {seen_logins[login]} et {m['email']}"))
            continue
        seen_logins[login] = str(m["email"])
        uid = _uid(HUMAN_UID_BASE, f"human:{key}")
        if uid in seen_uids:
            blocked.append(_block("uid_collision", "/grants", login))
            continue
        seen_uids[uid] = login
        level = entry["level"]
        accounts.append(
            {
                "login": login,
                "uid": uid,
                "kind": "human",
                "display": m.get("display_name") or m["email"],
                "email": str(m["email"]).lower(),
                "origin": origin,
                "origin_label": ORIGINS[origin],
                "level": level,
                "level_label": LEVEL_LABELS[level],
                "via": sorted(set(entry["via"])),
                "groups": [groups[level]],
                "sudo": "none" if level == "read" else level,
                "shell": "/bin/bash",
                "home": f"/home/{login}",
                "principals": [f"{login}@{code}-{env_slug}"],
                "credential": False,
                "locked": False,
            }
        )

    for i, sa in enumerate(declaration.get("service_accounts") or []):
        if not _applies(sa, env_slug, env_kind):
            continue
        login = f"svc-{code}-{sa['name']}"[:32]
        uid = _uid(SERVICE_UID_BASE, f"svc:{project['slug']}:{sa['name']}")
        if uid in seen_uids:
            blocked.append(_block("uid_collision", f"/service_accounts/{i}/name", login))
            continue
        seen_uids[uid] = login
        if sa.get("credential") and sa["name"] not in credentials_present:
            blocked.append(_block("credential_missing", f"/service_accounts/{i}/credential", sa["name"]))
        accounts.append(
            {
                "login": login,
                "uid": uid,
                "kind": "service",
                "display": sa["purpose"],
                "email": None,
                "origin": "service",
                "origin_label": ORIGINS["service"],
                "level": None,
                "level_label": "Compte de service",
                "via": ["déclaré dans l'accès du projet"],
                "groups": [groups["service"]],
                "sudo": "none",
                "shell": "/usr/sbin/nologin",
                "home": f"/srv/{code}/{sa['name']}" if sa.get("data_dir") else "/nonexistent",
                "principals": [],
                "credential": bool(sa.get("credential")),
                "locked": False,
            }
        )

    # Ce qui était appliqué et n'a plus d'accès : verrouillé, jamais supprimé.
    present = {a["login"] for a in accounts}
    for old in (previous or {}).get("accounts") or []:
        if old["login"] in present:
            continue
        accounts.append(
            {
                **old,
                "groups": [],
                "sudo": "none",
                "principals": [],
                "credential": False,
                "locked": True,
                "via": ["plus aucun accès : compte verrouillé, données conservées"],
            }
        )
    accounts.sort(key=lambda a: (a["locked"], a["kind"] != "human", a["login"]))

    services = sorted({s for s in ((host or {}).get("services") or []) if re.match(r"^[a-z0-9@._-]{1,64}$", s)})
    sudo_lines = ["# Généré par Rackloom : ne pas modifier à la main."]
    # Commandes exactes, sans joker ni pager (un pager lancé par sudo ouvrirait un shell root).
    operate_cmds = []
    for s in services:
        operate_cmds += [
            f"/usr/bin/systemctl --no-pager status {s}.service",
            f"/usr/bin/systemctl restart {s}.service",
            f"/usr/bin/journalctl --no-pager -n 200 -u {s}.service",
        ]
    if operate_cmds and any(a["sudo"] == "operate" and not a["locked"] for a in accounts):
        sudo_lines.append(f"%{groups['operate']} ALL=(root) NOPASSWD: " + ", ".join(operate_cmds))
    if any(a["sudo"] == "admin" and not a["locked"] for a in accounts):
        sudo_lines.append(f"%{groups['admin']} ALL=(ALL) NOPASSWD: ALL")
    files = [
        _file(f"/etc/sudoers.d/rackloom-{code}", "\n".join(sudo_lines) + "\n", "0440"),
        _file(
            f"/etc/ssh/sshd_config.d/60-rackloom-{code}.conf",
            "# Généré par Rackloom : ne pas modifier à la main.\n"
            f"Match Group rl-{code}-read,rl-{code}-operate,rl-{code}-admin\n"
            "    AuthorizedKeysFile none\n"
            "    PasswordAuthentication no\n"
            "    KbdInteractiveAuthentication no\n"
            f"    AuthorizedPrincipalsFile {PRINCIPALS_DIR}/%u\n",
            "0644",
        ),
    ]
    for a in accounts:
        if a["kind"] == "human":
            files.append(_file(f"{PRINCIPALS_DIR}/{a['login']}", "".join(p + "\n" for p in a["principals"]), "0644"))
    files.sort(key=lambda f: f["path"])

    rendered = {
        "schema": RENDER_SCHEMA,
        "project": project["slug"],
        "environment": env_slug,
        "access_version": access_version,
        "host": (
            {
                "deployment_id": str(host["deployment_id"]),
                "label": host.get("label"),
                "names": list(host.get("names") or []),
            }
            if host
            else None
        ),
        "groups": [{"name": groups[k], "gid": _uid(SERVICE_UID_BASE - UID_SPAN, f"group:{code}:{k}")} for k in groups],
        "accounts": accounts,
        "files": files,
        "authentication": "Certificats SSH courts signés par l'autorité de Rackloom (F15) ; aucun mot de passe.",
        "notices": notices,
    }
    # Identifiant renouvelé (ADR-0023, vague 6b) : la version emportée entre dans l'empreinte approuvée.
    renewed = {k: v for k, v in sorted((credential_versions or {}).items()) if v != "initial"}
    if renewed:
        rendered["credential_versions"] = renewed
    return {"blocked": blocked, "rendered": rendered, "digest": digest(rendered)}


def compare_accounts(before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    """Avant / après, compte par compte : ajouté, modifié, verrouillé, inchangé."""
    old = {a["login"]: a for a in ((before or {}).get("accounts") or [])}
    rows = []
    for a in after.get("accounts") or []:
        o = old.get(a["login"])
        if o is None:
            change = "added"
        elif a["locked"] and not o.get("locked"):
            change = "locked"
        elif not a["locked"] and o.get("locked"):
            change = "unlocked"
        elif (o.get("level"), o.get("groups"), o.get("principals"), o.get("sudo")) != (
            a.get("level"),
            a.get("groups"),
            a.get("principals"),
            a.get("sudo"),
        ):
            change = "modified"
        else:
            change = "unchanged"
        rows.append(
            {
                "login": a["login"],
                "display": a["display"],
                "kind": a["kind"],
                "origin_label": a["origin_label"],
                "uid": a["uid"],
                "before": (o.get("level_label") if o and not o.get("locked") else ("Verrouillé" if o else "—")),
                "after": "Verrouillé" if a["locked"] else a["level_label"],
                "groups": a["groups"],
                "sudo": a["sudo"],
                "principals": a["principals"],
                "via": a["via"],
                "credential": a["credential"],
                "change": change,
            }
        )
    return rows
