"""Rotation guidée des secrets (ADR-0023, vague 6b, évolution 20).

Inventaire des secrets que Rackloom garde (références et âges, jamais une valeur), âge maximal avant
renouvellement, rappels, et un parcours guidé pour renouveler :

- un identifiant de connecteur (vCenter, annuaire LDAPS, canal de notification…) : nouvelle valeur scellée,
  contrôle propre au type, bascule, vérification, retour possible à l'ancienne valeur tant qu'elle n'est pas
  retirée, puis retrait qui l'efface (F43 complété) ;
- un secret d'application ou l'identifiant d'un compte de service : nouvelle version scellée ; chaque
  environnement en service garde sa valeur jusqu'à ce qu'une **demande ordinaire**, approuvée comme les
  autres, livre la nouvelle (invariants 3, 9, 16) ; l'ancienne valeur ne se retire que lorsqu'elle n'est
  plus en service ni attendue par une demande.

Rien ne bascule seul : la faucheuse ne fait que prévenir.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from .. import audit, clock, events, projects
from ..accounts import applies
from ..accounts import current as access_current
from ..apps import can_edit as app_can_edit
from ..apps import current as app_current
from ..apps import list_apps, releases, require_app, require_editor
from ..channels import parse_webhook, set_destination
from ..connectors import rotation as f43
from ..db import Conn
from ..errors import ApiError, forbidden, not_found
from ..identity import reauth
from ..identity.authz import Principal, require_project
from ..ids import uuid7
from ..notifications import notify_user
from ..secrets import versions

DEFAULT_MAX_AGE = 90
MAX_AGES = (30, 60, 90, 180, 365)
SOON_DAYS = 14

CONNECTOR_LABELS = {
    "vsphere": "vCenter",
    "directory": "Annuaire LDAPS",
    "rudder": "Rudder",
    "ipnoria": "Ipnoria",
    "idp": "Fournisseur d'identité",
    "channel_teams": "Microsoft Teams",
    "channel_slack": "Slack",
    "channel_email": "E-mail (SMTP)",
    "ssh_account": "Compte SSH de découverte",
}
SECRET_LABELS = {
    "password": "Mot de passe",
    "bind_password": "Mot de passe de liaison",
    "webhook_url": "Adresse du webhook",
    "token": "Jeton",
    "api_token": "Jeton d'API",
    "private_key": "Clé privée SSH",
}
VERIFY = {
    "directory": {"label": "Tester l'annuaire", "href": "/admin/source-utilisateurs"},
    "vsphere": {"label": "Tester vCenter", "href": "/admin/vcenter"},
    "rudder": {"label": "Tester le connecteur", "href": "/admin/connecteurs"},
    "ipnoria": {"label": "Tester le connecteur", "href": "/admin/connecteurs"},
    "ssh_account": {"label": "Tester la connexion", "href": "/admin/decouverte"},
}
OTHERS = [
    {"title": "Secret du client SSO", "href": "/admin/sso",
     "note": "Nouvelle valeur depuis l'écran SSO ; renouvellement guidé non disponible."},
    {"title": "Jeton du serveur Ollama", "href": "/admin/assistant",
     "note": "Nouvelle valeur depuis l'écran de l'assistant ; renouvellement guidé non disponible."},
    {"title": "Clés de l'appliance", "href": None,
     "note": "Renouvellement par la procédure de sauvegarde et de restauration hors ligne ; non disponible ici."},
]


def _bad(field: str, message: str, code: str = "invalid_value") -> ApiError:
    return ApiError(422, code, message, field=field)


def _only(body: Any, allowed: set[str]) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise _bad("/", "objet attendu")
    extra = sorted(set(body) - allowed)
    if extra:
        raise ApiError(422, "locked_field", f"champ non accepté : {extra[0]}", field=f"/{extra[0]}")
    return body


def _reason(raw: Any) -> str:
    text = str(raw or "").strip()
    if not text or len(text) > 500:
        raise _bad("/reason", "motif requis (500 caractères au plus)", "invalid_reason")
    return text


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None


# --- Âge maximal -----------------------------------------------------------------------------------------


def policy(conn: Conn, project_id: UUID | None) -> dict[str, Any]:
    """Âge maximal en vigueur : celui du projet, sinon celui de la plateforme, sinon 90 jours."""
    row = None
    if project_id is not None:
        row = conn.execute(
            "SELECT p.*, u.display_name AS by_name FROM secret_policies p LEFT JOIN users u ON u.id = p.created_by "
            "WHERE p.project_id = %s ORDER BY p.created_at DESC LIMIT 1",
            (project_id,),
        ).fetchone()
    inherited = row is None
    if row is None:
        row = conn.execute(
            "SELECT p.*, u.display_name AS by_name FROM secret_policies p LEFT JOIN users u ON u.id = p.created_by "
            "WHERE p.project_id IS NULL ORDER BY p.created_at DESC LIMIT 1"
        ).fetchone()
    return {
        "max_age_days": int(row["max_age_days"]) if row else DEFAULT_MAX_AGE,
        "default": row is None,
        "inherited": bool(project_id) and inherited,
        "by": row["by_name"] if row else None,
        "set_at": _iso(row["created_at"]) if row else None,
        "choices": list(MAX_AGES),
    }


def set_policy(conn: Conn, principal: Principal, project: dict[str, Any] | None, body: Any,
               request_id: str | None = None) -> dict[str, Any]:
    body = _only(body, {"max_age_days", "reason"})
    if project is None:
        if not principal.is_platform_admin:
            raise forbidden("administrateur de plateforme requis")
    else:
        require_project(principal, project["id"])
        if not principal.has_role("project_admin", project["id"]) and not principal.is_platform_admin:
            raise forbidden("administrateur du projet requis")
    days = body.get("max_age_days")
    if not isinstance(days, int) or isinstance(days, bool) or days not in MAX_AGES:
        raise _bad("/max_age_days", "âge maximal attendu : 30, 60, 90, 180 ou 365 jours")
    reason = _reason(body.get("reason"))
    pid = project["id"] if project else None
    conn.execute(
        "INSERT INTO secret_policies (id, project_id, max_age_days, reason, created_by) VALUES (%s, %s, %s, %s, %s)",
        (uuid7(), pid, days, reason, principal.user_id),
    )
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="secret.policy", outcome="ok",
                 project_id=pid, policy_decision={"max_age_days": days, "reason": reason}, request_id=request_id)
    return policy(conn, pid)


def state(sealed_at: datetime | None, max_age: int, now: datetime | None = None) -> dict[str, Any]:
    if sealed_at is None:
        return {"status": "missing", "label": "à saisir", "badge": "neutral", "age_days": None, "due_on": None}
    now = now or clock.now()
    due = sealed_at + timedelta(days=max_age)
    age = max(0, (now - sealed_at).days)
    left = (due - now).days
    if now >= due:
        status, label, badge = "overdue", "à renouveler", "bad"
    elif left <= SOON_DAYS:
        status, label, badge = "soon", f"à renouveler sous {max(left, 0)} j", "warn"
    else:
        status, label, badge = "ok", "à jour", "ok"
    return {"status": status, "label": label, "badge": badge, "age_days": age, "due_on": due.date().isoformat()}


def _summary(items: list[dict[str, Any]]) -> dict[str, int]:
    out = {"total": len(items), "ok": 0, "soon": 0, "overdue": 0, "missing": 0, "in_progress": 0}
    for i in items:
        out[i["state"]["status"]] += 1
        if i.get("rotation") or i.get("stale"):
            out["in_progress"] += 1
    return out


# --- Plateforme : identifiants de connecteurs -----------------------------------------------------------


def _require_platform_reader(principal: Principal) -> None:
    if not (principal.is_platform_admin or principal.is_global_auditor):
        raise forbidden("administrateur de plateforme ou auditeur global requis")


def _require_platform_admin(principal: Principal) -> None:
    if not principal.is_platform_admin:
        raise forbidden("administrateur de plateforme requis")


def _connector_rows(conn: Conn) -> list[dict[str, Any]]:
    return list(conn.execute(
        "SELECT c.id, c.slug, c.kind, c.mode, c.config, c.secret_refs, n.id AS channel_id, n.title AS channel_title "
        "FROM connectors c LEFT JOIN notification_channels n ON n.connector_id = c.id "
        "WHERE c.secret_refs <> '{}'::jsonb ORDER BY c.kind, c.slug"
    ).fetchall())


def _rotation_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    probe = row.get("test_result") or {}
    return {
        "id": str(row["id"]),
        "status": row["status"],
        "test": {k: probe.get(k) for k in ("status", "simulated", "message", "host") if probe.get(k) is not None},
        "created_at": _iso(row["created_at"]),
        "cutover_at": _iso(row.get("cutover_at")),
    }


def platform_items(conn: Conn, now: datetime | None = None) -> list[dict[str, Any]]:
    max_age = policy(conn, None)["max_age_days"]
    items = []
    for c in _connector_rows(conn):
        for name, ref in sorted((c["secret_refs"] or {}).items()):
            active = conn.execute(
                "SELECT * FROM connector_credential_rotations WHERE connector_id = %s AND secret_name = %s "
                "AND status IN ('proposed', 'validated', 'cutover') ORDER BY created_at DESC LIMIT 1",
                (c["id"], name),
            ).fetchone()
            last = conn.execute(
                "SELECT cutover_at FROM connector_credential_rotations WHERE connector_id = %s AND secret_name = %s "
                "AND status IN ('cutover', 'retired') ORDER BY cutover_at DESC NULLS LAST LIMIT 1",
                (c["id"], name),
            ).fetchone()
            kind = str(c["kind"])
            verify = ({"label": "Envoyer un essai", "channel_id": str(c["channel_id"])}
                      if c["channel_id"] else VERIFY.get(kind))
            items.append({
                "key": f"connector:{c['id']}:{name}",
                "connector_id": str(c["id"]),
                "secret_name": name,
                "domain": CONNECTOR_LABELS.get(kind, kind),
                "title": c["channel_title"] or (c["config"] or {}).get("account_name") or c["slug"],
                "secret_label": SECRET_LABELS.get(name, name),
                "simulated": c["mode"] == "simulated",
                "state": state(versions.sealed_at(conn, ref), max_age, now),
                "rotated_at": _iso(last["cutover_at"]) if last else None,
                "rotation": _rotation_view(dict(active) if active else None),
                "verify": verify,
            })
    return items


def platform(conn: Conn, principal: Principal) -> dict[str, Any]:
    _require_platform_reader(principal)
    items = platform_items(conn)
    return {"policy": policy(conn, None), "items": items, "summary": _summary(items), "others": OTHERS,
            "can_edit": principal.is_platform_admin}


def _probe(conn: Conn, connector: dict[str, Any], value: str) -> dict[str, Any] | None:
    """Contrôle avant bascule propre au type ; None : contrôle F43 par défaut."""
    kind = str(connector["kind"])
    simulated = connector["mode"] == "simulated"
    if kind in ("channel_teams", "channel_slack"):
        host, _port = parse_webhook(value)
        previous = (connector.get("config") or {}).get("host")
        return {"status": "deferred", "simulated": simulated, "host": host, "previous_host": previous,
                "message": "Adresse valide ; essai du canal après la bascule"}
    if kind == "channel_email":
        return {"status": "deferred", "simulated": simulated, "message": "Essai d'envoi après la bascule"}
    if kind == "directory":
        return {"status": "deferred", "simulated": simulated, "message": "Test de l'annuaire après la bascule"}
    return None


def propose(conn: Conn, principal: Principal, body: Any, request_id: str | None = None) -> dict[str, Any]:
    _require_platform_admin(principal)
    body = _only(body, {"connector_id", "secret_name", "value"})
    try:
        cid = UUID(str(body.get("connector_id")))
    except ValueError as exc:
        raise _bad("/connector_id", "connecteur attendu") from exc
    connector = conn.execute("SELECT * FROM connectors WHERE id = %s", (cid,)).fetchone()
    if connector is None:
        raise not_found("connecteur")
    value = body.get("value")
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise _bad("/value", "valeur attendue (4096 caractères au plus)", "invalid_secret")
    if connector["kind"] == "ssh_account":
        from ..discovery import accounts as ssh_accounts

        value, ssh_probe = ssh_accounts.rotation_probe(conn, dict(connector), str(body.get("secret_name") or ""),
                                                       value)
        return f43.propose(conn, principal, cid, secret_name=str(body.get("secret_name") or ""), value=value,
                           probe=ssh_probe, request_id=request_id)
    probe = _probe(conn, dict(connector), value)
    if probe is not None and str(connector["kind"]).startswith("channel_") and connector["kind"] != "channel_email":
        value = value.strip()
    return f43.propose(conn, principal, cid, secret_name=str(body.get("secret_name") or ""), value=value,
                       probe=probe, request_id=request_id)


def _rotation(conn: Conn, rotation_id: UUID) -> dict[str, Any]:
    row = conn.execute("SELECT r.*, c.kind, c.id AS cid FROM connector_credential_rotations r "
                       "JOIN connectors c ON c.id = r.connector_id WHERE r.id = %s", (rotation_id,)).fetchone()
    if row is None:
        raise not_found("rotation")
    return dict(row)


def cutover(conn: Conn, principal: Principal, rotation_id: UUID, request_id: str | None = None) -> dict[str, Any]:
    """Valide le contrôle puis bascule ; un canal webhook reçoit sa nouvelle destination approuvée."""
    _require_platform_admin(principal)
    row = _rotation(conn, rotation_id)
    if row["status"] == "proposed":
        f43.validate(conn, principal, rotation_id, request_id=request_id)
    out = f43.cutover(conn, principal, rotation_id, request_id=request_id)
    if row["kind"] == "ssh_account":
        from ..discovery import accounts as ssh_accounts

        ssh_accounts.apply_public_key(conn, row["cid"], row.get("test_result") or {}, revert=False)
    host = (row.get("test_result") or {}).get("host")
    if host and row["kind"] in ("channel_teams", "channel_slack"):
        set_destination(conn, row["cid"], str(host), 443)
    return out


def revert(conn: Conn, principal: Principal, rotation_id: UUID, request_id: str | None = None) -> dict[str, Any]:
    _require_platform_admin(principal)
    row = _rotation(conn, rotation_id)
    out = f43.revert(conn, principal, rotation_id, request_id=request_id)
    if row["kind"] == "ssh_account":
        from ..discovery import accounts as ssh_accounts

        ssh_accounts.apply_public_key(conn, row["cid"], row.get("test_result") or {}, revert=True)
    previous = (row.get("test_result") or {}).get("previous_host")
    if previous and row["kind"] in ("channel_teams", "channel_slack"):
        set_destination(conn, row["cid"], str(previous), 443)
    return out


def retire(conn: Conn, principal: Principal, rotation_id: UUID, request_id: str | None = None) -> dict[str, Any]:
    _require_platform_admin(principal)
    reauth.require_fresh(principal, action="retirer l'ancien identifiant d'un connecteur")
    return f43.retire(conn, principal, rotation_id, request_id=request_id)


# --- Projet : secrets d'applications et identifiants de comptes de service ---------------------------------


def _may_edit(principal: Principal, project: dict[str, Any]) -> bool:
    return app_can_edit(principal, project)


def _app_entries(conn: Conn, project: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    envs = projects.environments(conn, project["id"])
    for app in list_apps(conn, project["id"]):
        cur = app_current(conn, app["id"])
        definition = (cur or {}).get("definition") or {}
        for name in definition.get("secrets") or []:
            legacy = releases.secret_ref(project["slug"], app["slug"], name)
            places = []
            for env in envs:
                dep = releases.deployed(conn, app["id"], env["id"])
                pending = conn.execute(
                    "SELECT r.secret_versions, c.id AS change_id, c.seq FROM app_releases r "
                    "LEFT JOIN changes c ON c.id = r.change_id WHERE r.app_id = %s AND r.environment_id = %s "
                    "AND r.state IN ('planned', 'approved') ORDER BY r.created_at DESC LIMIT 1",
                    (app["id"], env["id"]),
                ).fetchone()
                if dep is None and pending is None:
                    continue
                places.append({
                    "key": env["slug"], "label": env["name"], "environment": env["slug"],
                    "in_service": ((dep["secret_versions"] or {}).get(name, versions.INITIAL)
                                   if dep is not None else None),
                    "pending": ((pending["secret_versions"] or {}).get(name) if pending else None),
                    "pending_change": ({"id": str(pending["change_id"]), "ref": f"CHG-{pending['seq']:04d}"}
                                       if pending and pending["change_id"] else None),
                })
            out.append({"kind": "app", "owner": app["slug"], "name": name, "legacy": legacy,
                        "title": definition.get("title") or app["slug"], "secret_label": name, "places": places})
    return out


def _account_entries(conn: Conn, project: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    cur = access_current(conn, project["id"])
    declaration = (cur or {}).get("declaration") or {}
    envs = projects.environments(conn, project["id"])
    for sa in declaration.get("service_accounts") or []:
        if not sa.get("credential"):
            continue
        legacy = applies.credential_ref(project["slug"], sa["name"])
        places = []
        for env in envs:
            for h in applies.hosts(conn, project["id"], env["id"]):
                running = applies.applied(conn, h["deployment_id"])
                pending = conn.execute(
                    "SELECT a.secret_versions, c.id AS change_id, c.seq FROM access_applies a "
                    "LEFT JOIN changes c ON c.id = a.change_id WHERE a.host_deployment_id = %s "
                    "AND a.state IN ('planned', 'approved') ORDER BY a.created_at DESC LIMIT 1",
                    (h["deployment_id"],),
                ).fetchone()
                if running is None and pending is None:
                    continue
                places.append({
                    "key": str(h["deployment_id"]), "label": f"{h['label']} ({env['name']})",
                    "environment": env["slug"], "host_deployment_id": str(h["deployment_id"]),
                    "in_service": ((running["secret_versions"] or {}).get(sa["name"], versions.INITIAL)
                                   if running is not None else None),
                    "pending": ((pending["secret_versions"] or {}).get(sa["name"]) if pending else None),
                    "pending_change": ({"id": str(pending["change_id"]), "ref": f"CHG-{pending['seq']:04d}"}
                                       if pending and pending["change_id"] else None),
                })
        out.append({"kind": "service_account", "owner": sa["name"], "name": applies.CREDENTIAL, "legacy": legacy,
                    "title": f"Compte de service {sa['name']}", "secret_label": "Identifiant", "places": places})
    return out


def _version_label(v: str | None, numbers: dict[str, int]) -> str | None:
    if v is None:
        return None
    if v == versions.INITIAL:
        return "valeur d'origine"
    return f"version {numbers[v]}" if v in numbers else "version retirée"


def _decorate(conn: Conn, project: dict[str, Any], entry: dict[str, Any], max_age: int,
              now: datetime | None = None) -> dict[str, Any]:
    kind, owner, name, legacy = entry["kind"], entry["owner"], entry["name"], entry["legacy"]
    cur = versions.current(conn, project["id"], kind, owner, name, legacy)
    hist = list(reversed(versions.history(conn, project["id"], kind, owner, name)))
    numbers = {str(h["id"]): i + 1 for i, h in enumerate(hist)}
    current_version = cur[1] if cur else None
    in_use = {p["in_service"] for p in entry["places"]} | {p["pending"] for p in entry["places"]}
    places = []
    for p in entry["places"]:
        if p["in_service"] == current_version and current_version is not None:
            st, badge = "à jour", "ok"
        elif p["pending"] == current_version and current_version is not None:
            st, badge = "livraison en attente d'approbation", "info"
        elif p["in_service"] is None:
            st, badge = "pas encore livré", "neutral"
        else:
            st, badge = "ancienne valeur en service", "warn"
        places.append({**{k: v for k, v in p.items() if k not in ("in_service", "pending")},
                       "in_service": _version_label(p["in_service"], numbers),
                       "status": st, "badge": badge, "up_to_date": p["in_service"] == current_version})
    old: list[dict[str, Any]] = []
    legacy_alive = versions.sealed_at(conn, legacy) is not None and not versions.retired(conn, legacy)
    if legacy_alive and current_version not in (None, versions.INITIAL):
        old.append({"version": versions.INITIAL, "label": "valeur d'origine", "created_at": None,
                    "retirable": versions.INITIAL not in in_use})
    for h in hist:
        vid = str(h["id"])
        if vid == current_version or h["retired_at"] is not None:
            continue
        old.append({"version": vid, "label": f"version {numbers[vid]}", "created_at": _iso(h["created_at"]),
                    "retirable": vid not in in_use})
    stale = [p for p in places if p["status"] == "ancienne valeur en service"]
    return {
        "key": f"{kind}:{owner}:{name}",
        "kind": kind,
        "owner": owner,
        "name": name,
        "title": entry["title"],
        "secret_label": entry["secret_label"],
        "state": state(versions.sealed_at(conn, cur[0]) if cur else None, max_age, now),
        "current": _version_label(current_version, numbers),
        "places": places,
        "stale": len(stale),
        "old_versions": old,
        "history": [{"label": f"version {numbers[str(h['id'])]}", "created_at": _iso(h["created_at"]),
                     "by": h["by_name"], "reason": h["reason"], "retired": h["retired_at"] is not None}
                    for h in reversed(hist)],
    }


def project_items(conn: Conn, project: dict[str, Any], now: datetime | None = None) -> list[dict[str, Any]]:
    max_age = policy(conn, project["id"])["max_age_days"]
    return [_decorate(conn, project, e, max_age, now)
            for e in _app_entries(conn, project) + _account_entries(conn, project)]


def project_view(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    require_project(principal, project["id"])
    items = project_items(conn, project)
    return {"project": {"slug": project["slug"], "name": project["name"]}, "policy": policy(conn, project["id"]),
            "items": items, "summary": _summary(items), "can_edit": _may_edit(principal, project),
            "can_set_policy": principal.has_role("project_admin", project["id"]) or principal.is_platform_admin}


def _entry(conn: Conn, project: dict[str, Any], kind: Any, owner: Any, name: Any) -> dict[str, Any]:
    if kind not in ("app", "service_account"):
        raise _bad("/kind", "type attendu : app ou service_account")
    pool = _app_entries(conn, project) if kind == "app" else _account_entries(conn, project)
    found = next((e for e in pool if e["owner"] == owner and e["name"] == name), None)
    if found is None:
        raise not_found("secret")
    return found


def rotate(conn: Conn, principal: Principal, project: dict[str, Any], body: Any,
           request_id: str | None = None) -> dict[str, Any]:
    """Scelle une nouvelle valeur ; ce qui est en service ne change pas."""
    require_editor(principal, project)
    reauth.require_fresh(principal, action="renouveler un secret de projet")
    body = _only(body, {"kind", "owner", "name", "value", "reason"})
    entry = _entry(conn, project, body.get("kind"), body.get("owner"), body.get("name"))
    value = body.get("value")
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise _bad("/value", "valeur attendue (4096 caractères au plus)", "invalid_secret")
    reason = _reason(body.get("reason"))
    if versions.current(conn, project["id"], entry["kind"], entry["owner"], entry["name"], entry["legacy"]) is None:
        raise ApiError(409, "secret_missing", "aucune valeur à renouveler : saisissez d'abord la valeur d'origine")
    row = versions.add(conn, project_id=project["id"], kind=entry["kind"], owner=entry["owner"], name=entry["name"],
                       legacy_ref=entry["legacy"], value=value, reason=reason, created_by=principal.user_id)
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="secret.rotate", outcome="ok",
                 project_id=project["id"], targets={"kind": entry["kind"], "owner": entry["owner"],
                                                    "secret": entry["name"], "version": str(row["id"])},
                 policy_decision={"reason": reason}, request_id=request_id)
    return _decorate(conn, project, _entry(conn, project, entry["kind"], entry["owner"], entry["name"]),
                     policy(conn, project["id"])["max_age_days"])


def roll_out(conn: Conn, principal: Principal, project: dict[str, Any], body: Any,
             request_id: str | None = None) -> dict[str, Any]:
    """Ouvre une demande ordinaire par environnement (ou machine) qui garde l'ancienne valeur.

    Chaque demande recalcule son rendu, fige la nouvelle version dans son empreinte et s'approuve comme les
    autres ; un environnement bloqué (production simulée, demande en cours…) est signalé, jamais contourné.
    """
    require_editor(principal, project)
    body = _only(body, {"kind", "owner", "name", "reason"})
    entry = _entry(conn, project, body.get("kind"), body.get("owner"), body.get("name"))
    reason = _reason(body.get("reason"))
    cur = versions.current(conn, project["id"], entry["kind"], entry["owner"], entry["name"], entry["legacy"])
    if cur is None:
        raise ApiError(409, "secret_missing", "aucune valeur scellée pour ce secret")
    opened, blocked, skipped = [], [], []
    for place in entry["places"]:
        if place["in_service"] is None or place["in_service"] == cur[1]:
            continue
        if place["pending"] is not None:
            skipped.append({"label": place["label"], "message": "une demande est déjà en attente ici",
                            "change": place["pending_change"]})
            continue
        try:
            with conn.transaction():
                if entry["kind"] == "app":
                    app = require_app(conn, project["id"], entry["owner"])
                    running = releases.deployed(conn, app["id"], next(
                        e["id"] for e in projects.environments(conn, project["id"]) if e["slug"] == place["key"]))
                    assert running is not None
                    req = {"environment": place["environment"], "version": running["app_version"],
                           "host_deployment_id": str(running["host_deployment_id"])}
                    pv = releases.preview(conn, principal, project, entry["owner"], req)
                    if pv["blocked"]:
                        first = pv["blocked"][0]
                        raise ApiError(422, first["code"], first["message"])
                    view = releases.create(conn, principal, project, entry["owner"],
                                           {**req, "reason": reason, "expected_digest": pv["digest"]},
                                           request_id=request_id)
                    change_id = view["change_id"]
                else:
                    req = {"environment": place["environment"], "host_deployment_id": place["host_deployment_id"]}
                    pv = applies.preview(conn, principal, project, req)
                    if pv["blocked"]:
                        first = pv["blocked"][0]
                        raise ApiError(422, first["code"], first["message"])
                    view = applies.create(conn, principal, project,
                                          {**req, "reason": reason, "expected_digest": pv["digest"]},
                                          request_id=request_id)
                    change_id = view["change_id"]
        except ApiError as exc:
            blocked.append({"label": place["label"], "code": exc.code, "message": exc.message})
            continue
        change = conn.execute("SELECT id, seq, title, state FROM changes WHERE id = %s",
                              (UUID(str(change_id)),)).fetchone()
        assert change is not None
        opened.append({"label": place["label"], "change": {"id": str(change["id"]),
                                                            "ref": f"CHG-{change['seq']:04d}",
                                                            "title": change["title"]}})
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="secret.roll_out", outcome="ok",
                 project_id=project["id"], targets={"kind": entry["kind"], "owner": entry["owner"],
                                                    "secret": entry["name"], "opened": len(opened),
                                                    "blocked": len(blocked)},
                 policy_decision={"reason": reason}, request_id=request_id)
    return {"opened": opened, "blocked": blocked, "skipped": skipped,
            "item": _decorate(conn, project, _entry(conn, project, entry["kind"], entry["owner"], entry["name"]),
                              policy(conn, project["id"])["max_age_days"])}


def retire_version(conn: Conn, principal: Principal, project: dict[str, Any], body: Any,
                   request_id: str | None = None) -> dict[str, Any]:
    """Efface une ancienne valeur qui n'est plus en service ni attendue par une demande."""
    require_editor(principal, project)
    reauth.require_fresh(principal, action="retirer une ancienne valeur de secret")
    body = _only(body, {"kind", "owner", "name", "version"})
    entry = _entry(conn, project, body.get("kind"), body.get("owner"), body.get("name"))
    item = _decorate(conn, project, entry, policy(conn, project["id"])["max_age_days"])
    version = str(body.get("version") or "")
    old = next((o for o in item["old_versions"] if o["version"] == version), None)
    if old is None:
        raise ApiError(409, "not_retirable", "seule une ancienne valeur encore conservée peut être retirée",
                       field="/version")
    if not old["retirable"]:
        raise ApiError(409, "in_use", "cette valeur est encore en service ou attendue par une demande : livrez "
                       "d'abord la nouvelle valeur partout", field="/version")
    ref = versions.ref_of(conn, entry["legacy"], version)
    assert ref is not None
    versions.erase(conn, ref, project_id=project["id"], by=principal.user_id)
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="secret.retire", outcome="ok",
                 project_id=project["id"], targets={"kind": entry["kind"], "owner": entry["owner"],
                                                    "secret": entry["name"], "version": version},
                 request_id=request_id)
    return _decorate(conn, project, entry, policy(conn, project["id"])["max_age_days"])


# --- Rappels (faucheuse du worker) -------------------------------------------------------------------------


def _platform_admins(conn: Conn) -> list[UUID]:
    rows = conn.execute(
        "SELECT DISTINCT b.user_id FROM role_bindings b JOIN users u ON u.id = b.user_id "
        "WHERE b.role = 'platform_admin' AND b.revoked_at IS NULL AND u.status = 'active'"
    ).fetchall()
    return [r["user_id"] for r in rows]


def _project_editors(conn: Conn, project: dict[str, Any]) -> list[UUID]:
    """Personnes qui peuvent renouveler (référent, administrateurs, opérateurs) ; jamais une identité de service."""
    rows = conn.execute(
        "SELECT DISTINCT u.id FROM users u LEFT JOIN role_bindings b ON b.user_id = u.id AND b.project_id = %s "
        "AND b.role IN ('project_admin', 'operator') AND b.revoked_at IS NULL "
        "WHERE u.status = 'active' AND u.kind = 'human' AND (b.id IS NOT NULL OR u.id = %s) ORDER BY u.id",
        (project["id"], project.get("referent_user_id")),
    ).fetchall()
    return [r["id"] for r in rows]


def sweep(conn: Conn, now: datetime | None = None) -> dict[str, int]:
    """Prévient (une fois par échéance) les personnes qui peuvent renouveler ; ne renouvelle rien."""
    now = now or clock.now()
    sent = 0
    due_platform = [i for i in platform_items(conn, now) if i["state"]["status"] in ("soon", "overdue")]
    admins = _platform_admins(conn) if due_platform else []
    for item in due_platform:
        label = f"{item['domain']} {item['title']} : {item['secret_label'].lower()}"
        for uid in admins:
            notify_user(conn, user_id=uid, kind="secret_rotation", title=f"Secret à renouveler : {label}"[:300],
                        body=f"Échéance le {item['state']['due_on']}. Rien n'est renouvelé sans vous.",
                        href="/admin/secrets", dedupe_key=f"secret.due:{item['key']}:{item['state']['due_on']}"[:200])
            sent += 1
    for project in conn.execute("SELECT * FROM projects ORDER BY slug").fetchall():
        due = [i for i in project_items(conn, dict(project), now) if i["state"]["status"] in ("soon", "overdue")]
        if not due:
            continue
        editors = _project_editors(conn, dict(project))
        for item in due:
            label = f"{item['title']} : {item['secret_label']}"
            key = f"secret.due:{project['id']}:{item['key']}:{item['state']['due_on']}"[:200]
            events.emit(conn, type="secret.rotation_due", source="system", project_id=project["id"],
                        data={"label": label[:120], "due_on": item["state"]["due_on"]}, dedupe_key=key)
            for uid in editors:
                notify_user(conn, user_id=uid, kind="secret_rotation", project_id=project["id"],
                            title=f"Secret à renouveler : {label}"[:300],
                            body=f"Échéance le {item['state']['due_on']}. Rien n'est renouvelé sans vous.",
                            href=f"/projets/{project['slug']}/secrets", dedupe_key=key)
                sent += 1
    return {"notified": sent}

