"""T11 : déclaration d'un projet et de ses environnements, créée et modifiée depuis l'application.

La déclaration ne contient que du besoin : un nom, un code court, un référent et des environnements
(nom, nature, production ou non). Rackloom en déduit les identifiants et la politique initiale de
chaque environnement. Chaque publication est une version immuable : motif obligatoire, instantané de
l'état précédent, comparaison montrée avant d'enregistrer, audit. Un brouillon n'est jamais une
version : abandonner l'assistant ne crée rien.

Règles :
- l'administrateur de plateforme seul crée ou modifie la déclaration, avec une preuve d'identité
  récente (vérifiée par la route) ; il ne lit ensuite le contenu du projet qu'avec un rôle dessus ;
- le référent est un compte actif ; il reçoit le rôle « Administrateur de projet » sur le projet,
  ce qui le rend visible pour lui ; un changement de référent ne retire aucun rôle ;
- la production n'est jamais créée par défaut : elle se déclare explicitement, environnement par
  environnement, et exige toujours un approbateur distinct du demandeur ;
- aucune suppression : un environnement déclaré ne se retire pas ; son code, sa nature et son
  statut de production ne changent plus ; le code court du projet non plus.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any
from uuid import UUID

from .. import audit
from ..canonical import digest
from ..db import Conn, Jsonb
from ..errors import ApiError, not_found
from ..identity.authz import Principal, require_admin
from ..ids import uuid7
from . import add_policy_version, environments

KINDS = {"dev": "Développement", "test": "Test", "preprod": "Préproduction", "prod": "Production"}
MAX_ENVIRONMENTS = 8
CODE_RE = re.compile(r"^[a-z]{2,6}$")
SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,40}$")

# Politique initiale d'un environnement : du besoin seulement (aucune valeur d'infrastructure).
# Elle se modifie ensuite par une nouvelle version de politique, comme pour tout environnement.
POLICY_STANDARD = {
    "explicit_request": False,
    "lifetime": {"required": True, "max_days": 30},
    "approval": {"required": True, "distinct_approver": False},
}
POLICY_PRODUCTION = {
    "explicit_request": True,
    "lifetime": {"required": False},
    "approval": {"required": True, "distinct_approver": True},
}
PLAN_TTL = {False: 14400, True: 3600}


def _bad(field: str, message: str, code: str = "invalid_value", status: int = 422) -> ApiError:
    return ApiError(status, code, message, field=field)


def slugify(text: str) -> str:
    """Identifiant déduit d'un nom : minuscules sans accent, tirets, commence par une lettre."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    plain = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")
    plain = re.sub(r"^[^a-z]+", "", plain)[:41].strip("-")
    return plain


def _text(value: Any, field: str, label: str, max_len: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _bad(field, f"{label} requis", "missing_field")
    text = " ".join(value.split())
    if len(text) > max_len:
        raise _bad(field, f"{label} : {max_len} caractères au plus")
    return text


def _referent(conn: Conn, value: Any) -> dict[str, Any]:
    try:
        user_id = UUID(str(value))
    except ValueError as exc:
        raise _bad("/declaration/referent", "choisissez le référent parmi les comptes", "missing_field") from exc
    row = conn.execute("SELECT id, display_name, email, status FROM users WHERE id = %s", (user_id,)).fetchone()
    if row is None:
        raise _bad("/declaration/referent", "compte inconnu", "referent_unknown")
    if row["status"] != "active":
        raise _bad("/declaration/referent", "le référent doit avoir un compte actif", "referent_inactive")
    return row


def validate(conn: Conn, raw: Any, current: dict[str, Any] | None = None) -> dict[str, Any]:
    """Revalide la déclaration reçue et la complète des identifiants déduits.

    `current` est la déclaration en vigueur d'un projet existant : ses environnements restent tous,
    avec leur code, leur nature et leur statut de production.
    """
    if not isinstance(raw, dict):
        raise _bad("/declaration", "objet attendu", "unknown_field")
    extra = set(raw) - {"name", "code", "referent", "environments"}
    if extra:
        key = sorted(extra)[0]
        raise _bad(f"/declaration/{key}", f"champ « {key} » refusé : Rackloom en décide", "locked_field")
    name = _text(raw.get("name"), "/declaration/name", "nom du projet", 80)
    if not slugify(name) or len(slugify(name)) < 2:
        raise _bad("/declaration/name", "le nom doit contenir au moins deux lettres")
    code = str(raw.get("code") or "").strip().lower()
    if current is not None and code != current["code"]:
        raise _bad("/declaration/code", "le code court d'un projet ne change plus après sa création", "code_locked")
    if not CODE_RE.match(code):
        raise _bad("/declaration/code", "code court : 2 à 6 lettres minuscules, sans chiffre ni accent")
    referent = _referent(conn, raw.get("referent"))
    items = raw.get("environments")
    if not isinstance(items, list) or not items:
        raise _bad("/declaration/environments", "déclarez au moins un environnement", "missing_field")
    if len(items) > MAX_ENVIRONMENTS:
        raise _bad("/declaration/environments", f"{MAX_ENVIRONMENTS} environnements au plus")
    before = {e["slug"]: e for e in (current or {}).get("environments", [])}
    envs: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, item in enumerate(items):
        base = f"/declaration/environments/{i}"
        if not isinstance(item, dict):
            raise _bad(base, "objet attendu")
        extra = set(item) - {"slug", "name", "kind", "production"}
        if extra:
            key = sorted(extra)[0]
            raise _bad(f"{base}/{key}", f"champ « {key} » refusé : Rackloom en décide", "locked_field")
        env_name = _text(item.get("name"), f"{base}/name", "nom de l'environnement", 60)
        slug = item.get("slug")
        if slug is not None and slug not in before:
            raise _bad(f"{base}/slug", "l'identifiant d'un nouvel environnement est déduit de son nom", "locked_field")
        slug = slug or slugify(env_name)
        if not SLUG_RE.match(slug):
            raise _bad(f"{base}/name", "le nom doit commencer par une lettre et en contenir au moins deux")
        if slug in seen:
            raise _bad(f"{base}/name", "deux environnements portent le même nom", "duplicate_environment")
        seen.add(slug)
        kind = item.get("kind")
        if kind not in KINDS:
            raise _bad(f"{base}/kind", "nature attendue : développement, test, préproduction ou production")
        production = item.get("production")
        if not isinstance(production, bool):
            raise _bad(f"{base}/production", "indiquez explicitement s'il s'agit de la production", "missing_field")
        if kind == "prod" and not production:
            raise _bad(f"{base}/production", "un environnement de nature production est un environnement de production")
        old = before.get(slug)
        if old is not None and (old["kind"] != kind or old["production"] != production):
            raise _bad(f"{base}/kind", "la nature et le statut de production d'un environnement ne changent plus",
                       "environment_locked")
        envs.append({"slug": slug, "name": env_name, "kind": kind, "production": production})
    missing = sorted(set(before) - seen)
    if missing:
        raise _bad("/declaration/environments", f"un environnement ne se retire pas ({before[missing[0]]['name']})",
                   "environment_removed")
    return {"name": name, "code": code, "referent": str(referent["id"]), "environments": envs,
            "closed": bool((current or {}).get("closed"))}


# --- Lecture ---------------------------------------------------------------------------------------


def _project(conn: Conn, slug: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM projects WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        raise not_found("projet")
    return row


def current_version(conn: Conn, project_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_versions v LEFT JOIN users u ON u.id = v.created_by "
        "WHERE v.project_id = %s ORDER BY v.version DESC LIMIT 1",
        (project_id,),
    ).fetchone()


def state_of(conn: Conn, project: dict[str, Any]) -> dict[str, Any]:
    """Déclaration en vigueur lue sur les tables du projet (aussi pour un projet sans version)."""
    envs = environments(conn, project["id"])
    return {
        "name": project["name"],
        "code": project["code"],
        "referent": str(project["referent_user_id"]) if project["referent_user_id"] else None,
        "environments": [
            {"slug": e["slug"], "name": e["name"], "kind": e["kind"], "production": e["is_production"]} for e in envs
        ],
        "closed": project.get("closed_at") is not None,
    }


def _user_names(conn: Conn, ids: set[str]) -> dict[str, str]:
    valid = [UUID(i) for i in ids if i]
    rows = conn.execute("SELECT id, display_name FROM users WHERE id = ANY(%s)", (valid,)).fetchall()
    return {str(r["id"]): r["display_name"] for r in rows}


def _env_text(e: dict[str, Any] | None) -> str:
    if e is None:
        return "—"
    prod = "environnement de production" if e["production"] else "hors production"
    return f"{e['name']} · nature {KINDS[e['kind']].lower()} · {prod}"


def compare(conn: Conn, before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    names = _user_names(conn, {(before or {}).get("referent") or "", after["referent"]})

    def row(field: str, label: str, old: str, new: str) -> dict[str, Any]:
        change = "added" if before is None else "unchanged" if old == new else "modified"
        return {"field": field, "label": label, "before": old if before else "—", "after": new, "change": change}

    rows = [
        row("name", "Nom", (before or {}).get("name", ""), after["name"]),
        row("code", "Code court", (before or {}).get("code", ""), after["code"]),
        row("referent", "Référent", names.get((before or {}).get("referent") or "", "—"),
            names.get(after["referent"], "—")),
    ]
    old_envs = {e["slug"]: e for e in (before or {}).get("environments", [])}
    for e in after["environments"]:
        old = old_envs.get(e["slug"])
        change = "added" if old is None else "unchanged" if old == e else "modified"
        rows.append({"field": f"environment:{e['slug']}", "label": f"Environnement {e['name']}",
                     "before": _env_text(old), "after": _env_text(e), "change": change})
    return rows


def version_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "version": row["version"],
        "digest": row["digest"],
        "declaration": row["declaration"],
        "reason": row["reason"],
        "previous_version": row["previous_version"],
        "created_at": row["created_at"].isoformat(timespec="seconds"),
        "author": row.get("author_name"),
    }


def registry_view(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    """Ce que l'administrateur voit d'un projet : sa déclaration, jamais son contenu (demandes, services…)."""
    decl = state_of(conn, project)
    names = _user_names(conn, {decl["referent"] or ""})
    cur = current_version(conn, project["id"])
    return {
        "id": str(project["id"]),
        "slug": project["slug"],
        "name": project["name"],
        "code": project["code"],
        "referent": {"id": decl["referent"], "name": names.get(decl["referent"] or "")},
        "environments": [{**e, "kind_label": KINDS[e["kind"]]} for e in decl["environments"]],
        "version": cur["version"] if cur else 0,
        "declared_by": "application" if cur else "profil de démonstration ou ligne de commande",
        "created_at": project["created_at"].isoformat(timespec="seconds"),
        "can_open": principal.can_see_project(project["id"]),
        "state": state(conn, project),
    }


def list_registry(conn: Conn, principal: Principal) -> list[dict[str, Any]]:
    require_admin(principal)
    rows = conn.execute("SELECT * FROM projects ORDER BY name, slug").fetchall()
    return [registry_view(conn, principal, p) for p in rows]


def history(conn: Conn, principal: Principal, slug: str) -> dict[str, Any]:
    require_admin(principal)
    project = _project(conn, slug)
    rows = conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_versions v LEFT JOIN users u ON u.id = v.created_by "
        "WHERE v.project_id = %s ORDER BY v.version DESC",
        (project["id"],),
    ).fetchall()
    return {"project": registry_view(conn, principal, project), "versions": [version_view(r) for r in rows]}


# --- Aperçu et publication -------------------------------------------------------------------------


def preview(conn: Conn, principal: Principal, raw: Any, slug: str | None = None) -> dict[str, Any]:
    require_admin(principal)
    project = _project(conn, slug) if slug else None
    before = state_of(conn, project) if project else None
    if before is not None and before["closed"]:
        raise ApiError(409, "project_closed", "projet clos : sa déclaration ne se modifie plus")
    decl = validate(conn, raw, before)
    if project is None:
        _check_unique(conn, decl)
    cur = current_version(conn, project["id"]) if project else None
    rows = compare(conn, before, decl)
    return {
        "snapshot": {"version": cur["version"] if cur else 0, "declaration": before,
                     "created_at": cur["created_at"].isoformat(timespec="seconds") if cur else None,
                     "digest": digest(before)} if project else None,
        "rows": rows,
        "changed": sum(1 for r in rows if r["change"] != "unchanged"),
        "slug": project["slug"] if project else slugify(decl["name"]),
        "declaration": decl,
        "referent_role": _referent_role_note(conn, project, decl),
        "production": [e["name"] for e in decl["environments"] if e["production"]],
    }


def _referent_role_note(conn: Conn, project: dict[str, Any] | None, decl: dict[str, Any]) -> str | None:
    if project is not None and _has_project_admin(conn, project["id"], UUID(decl["referent"])):
        return None
    return "Le référent reçoit le rôle « Administrateur de projet » sur ce projet."


def _has_project_admin(conn: Conn, project_id: UUID, user_id: UUID) -> bool:
    return conn.execute(
        "SELECT 1 FROM role_bindings WHERE user_id = %s AND project_id = %s AND role = 'project_admin' "
        "AND environment_id IS NULL AND revoked_at IS NULL",
        (user_id, project_id),
    ).fetchone() is not None


def _check_unique(conn: Conn, decl: dict[str, Any], exclude: UUID | None = None) -> None:
    slug = slugify(decl["name"])
    if conn.execute("SELECT 1 FROM projects WHERE code = %s AND id IS DISTINCT FROM %s", (decl["code"], exclude)
                    ).fetchone():
        raise _bad("/declaration/code", "ce code court est déjà pris par un autre projet", "code_taken", 409)
    if exclude is None and conn.execute("SELECT 1 FROM projects WHERE slug = %s", (slug,)).fetchone():
        raise _bad("/declaration/name", "un projet porte déjà ce nom", "name_taken", 409)


def _reason(reason: Any) -> str:
    text = str(reason or "").strip()
    if not text or len(text) > 500:
        raise _bad("/reason", "motif requis (500 caractères au plus)", "invalid_reason")
    return text


def _grant_referent(
    conn: Conn, principal: Principal, project_id: UUID, referent: UUID, request_id: str | None
) -> bool:
    if _has_project_admin(conn, project_id, referent):
        return False
    conn.execute(
        "INSERT INTO role_bindings (id, user_id, role, project_id, granted_by) "
        "VALUES (%s, %s, 'project_admin', %s, %s)",
        (uuid7(), referent, project_id, principal.user_id),
    )
    audit.record(conn, actor_type="user", actor_id=str(principal.user_id), action="role.grant", outcome="ok",
                 project_id=project_id, targets={"user": str(referent), "role": "project_admin", "environment": ""},
                 policy_decision={"reason": "référent du projet"}, request_id=request_id)
    return True


def _add_environment(conn: Conn, principal: Principal, project_id: UUID, e: dict[str, Any]) -> None:
    env = conn.execute(
        "INSERT INTO environments (id, project_id, slug, name, kind, is_production, requires_distinct_approver, "
        "plan_ttl_seconds) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (uuid7(), project_id, e["slug"], e["name"], e["kind"], e["production"], e["production"],
         PLAN_TTL[e["production"]]),
    ).fetchone()
    assert env is not None
    policy = POLICY_PRODUCTION if e["production"] else POLICY_STANDARD
    add_policy_version(conn, env["id"], policy, principal.user_id, "politique initiale de l'environnement")


def _insert_version(conn: Conn, principal: Principal, project_id: UUID, decl: dict[str, Any], reason: str,
                    before: dict[str, Any] | None, cur_no: int) -> dict[str, Any]:
    row = conn.execute(
        "INSERT INTO project_versions (id, project_id, version, digest, declaration, reason, previous_version, "
        "previous_digest, snapshot, created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (uuid7(), project_id, cur_no + 1, digest(decl), Jsonb(decl), reason, cur_no or None,
         digest(before) if before is not None else None, Jsonb(before) if before is not None else None,
         principal.user_id),
    ).fetchone()
    assert row is not None
    return row


def create(conn: Conn, principal: Principal, raw: Any, *, reason: Any, expected_version: Any,
           request_id: str | None = None) -> dict[str, Any]:
    require_admin(principal)
    reason_s = _reason(reason)
    if expected_version not in (0, None):
        raise ApiError(409, "stale_snapshot", "un nouveau projet n'a pas de version antérieure",
                       details={"current_version": 0})
    decl = validate(conn, raw)
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('projects'))")
    _check_unique(conn, decl)
    project = conn.execute(
        "INSERT INTO projects (id, slug, code, name, referent_user_id, created_by) VALUES (%s, %s, %s, %s, %s, %s) "
        "RETURNING *",
        (uuid7(), slugify(decl["name"]), decl["code"], decl["name"], UUID(decl["referent"]), principal.user_id),
    ).fetchone()
    assert project is not None
    for e in decl["environments"]:
        _add_environment(conn, principal, project["id"], e)
    row = _insert_version(conn, principal, project["id"], decl, reason_s, None, 0)
    granted = _grant_referent(conn, principal, project["id"], UUID(decl["referent"]), request_id)
    audit.record(
        conn, actor_type="user", actor_id=str(principal.user_id), action="project.create", outcome="ok",
        project_id=project["id"],
        targets={"project": project["slug"], "code": decl["code"], "referent": decl["referent"],
                 "environments": [e["slug"] for e in decl["environments"]],
                 "production": [e["slug"] for e in decl["environments"] if e["production"]]},
        versions={"project": 1, "digest": row["digest"]},
        policy_decision={"reason": reason_s, "referent_role_granted": granted},
        request_id=request_id,
    )
    return registry_view(conn, principal, project)


def update(conn: Conn, principal: Principal, slug: str, raw: Any, *, reason: Any, expected_version: Any,
           request_id: str | None = None) -> dict[str, Any]:
    require_admin(principal)
    reason_s = _reason(reason)
    project = _project(conn, slug)
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('project:' || %s))", (str(project["id"]),))
    cur = current_version(conn, project["id"])
    cur_no = cur["version"] if cur else 0
    if expected_version != cur_no:
        raise ApiError(409, "stale_snapshot",
                       f"la déclaration du projet a changé depuis l'aperçu (version {cur_no}) : relisez la comparaison",
                       details={"current_version": cur_no})
    before = state_of(conn, project)
    if before["closed"]:
        raise ApiError(409, "project_closed", "projet clos : sa déclaration ne se modifie plus")
    decl = validate(conn, raw, before)
    if digest(decl) == digest(before):
        raise ApiError(422, "no_change", "aucune différence avec la déclaration en vigueur")
    _check_unique(conn, decl, exclude=project["id"])
    conn.execute("UPDATE projects SET name = %s, referent_user_id = %s WHERE id = %s",
                 (decl["name"], UUID(decl["referent"]), project["id"]))
    old_envs = {e["slug"]: e for e in before["environments"]}
    for e in decl["environments"]:
        old = old_envs.get(e["slug"])
        if old is None:
            _add_environment(conn, principal, project["id"], e)
        elif old["name"] != e["name"]:
            conn.execute("UPDATE environments SET name = %s WHERE project_id = %s AND slug = %s",
                         (e["name"], project["id"], e["slug"]))
    row = _insert_version(conn, principal, project["id"], decl, reason_s, before, cur_no)
    granted = _grant_referent(conn, principal, project["id"], UUID(decl["referent"]), request_id)
    rows = compare(conn, before, decl)
    audit.record(
        conn, actor_type="user", actor_id=str(principal.user_id), action="project.update", outcome="ok",
        project_id=project["id"],
        targets={"project": project["slug"], "version": row["version"], "previous_digest": row["previous_digest"]},
        versions={"project": row["version"], "digest": row["digest"]},
        policy_decision={"reason": reason_s, "changed": [r["label"] for r in rows if r["change"] != "unchanged"],
                         "referent_role_granted": granted},
        request_id=request_id,
    )
    project = _project(conn, slug)
    return registry_view(conn, principal, project)


# --- T12 : états du projet -------------------------------------------------------------------------

STATES = {"preparation": "En préparation", "active": "Actif", "closed": "Clos"}
# Une demande dans l'un de ces états est terminée ; toute autre est « en cours » et empêche la clôture.
FINISHED = ("succeeded", "partially_succeeded", "failed", "cancelled")


def state(conn: Conn, project: dict[str, Any]) -> dict[str, Any]:
    """État fonctionnel : Clos s'il a été clos ; Actif si sa fiche de cadrage est publiée ; sinon En préparation."""
    if project.get("closed_at") is not None:
        return {
            "code": "closed",
            "label": STATES["closed"],
            "detail": "consultable ; n'accepte plus de nouvelle demande",
            "closed_at": project["closed_at"].isoformat(timespec="seconds"),
            "reason": project.get("close_reason"),
        }
    published = conn.execute(
        "SELECT 1 FROM project_context_versions WHERE project_id = %s LIMIT 1", (project["id"],)
    ).fetchone()
    if published is None:
        return {"code": "preparation", "label": STATES["preparation"],
                "detail": "fiche de cadrage pas encore publiée ; les demandes restent possibles"}
    return {"code": "active", "label": STATES["active"], "detail": "fiche de cadrage publiée"}


def open_changes(conn: Conn, project_id: UUID) -> int:
    row = conn.execute(
        "SELECT count(*) AS n FROM changes WHERE project_id = %s AND NOT (state = ANY(%s))",
        (project_id, list(FINISHED)),
    ).fetchone()
    return int(row["n"]) if row else 0


def new_request(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    """Action « Nouvelle demande » calculée par le serveur (revérifiée à la création)."""
    if project.get("closed_at") is not None:
        return {"available": False, "reason": "projet clos : il n'accepte plus de nouvelle demande"}
    if not principal.has_role("operator", project["id"]):
        return {"available": False, "reason": "rôle opérateur requis"}
    return {"available": True, "reason": None}


def preview_close(conn: Conn, principal: Principal, slug: str) -> dict[str, Any]:
    require_admin(principal)
    project = _project(conn, slug)
    before = state_of(conn, project)
    cur = current_version(conn, project["id"])
    pending = open_changes(conn, project["id"])
    blocker = None
    if before["closed"]:
        blocker = "projet déjà clos"
    elif pending:
        blocker = f"{pending} demande(s) en cours : elles doivent être terminées ou annulées avant la clôture"
    return {
        "snapshot": {"version": cur["version"] if cur else 0, "digest": digest(before),
                     "created_at": cur["created_at"].isoformat(timespec="seconds") if cur else None},
        "state": state(conn, project),
        "rows": [{"field": "state", "label": "État", "before": state(conn, project)["label"],
                  "after": STATES["closed"], "change": "unchanged" if before["closed"] else "modified"}],
        "open_changes": pending,
        "blocker": blocker,
        "effects": [
            "Le projet, ses demandes, services et versions restent consultables par les personnes qui ont un rôle.",
            "Aucune nouvelle demande n'est acceptée, quel qu'en soit le chemin (écran, API, intégration continue).",
            "Sa déclaration ne se modifie plus. Rien n'est supprimé.",
        ],
    }


def close(conn: Conn, principal: Principal, slug: str, *, reason: Any, expected_version: Any,
          request_id: str | None = None) -> dict[str, Any]:
    require_admin(principal)
    reason_s = _reason(reason)
    project = _project(conn, slug)
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('project:' || %s))", (str(project["id"]),))
    project = _project(conn, slug)
    cur = current_version(conn, project["id"])
    cur_no = cur["version"] if cur else 0
    if expected_version != cur_no:
        raise ApiError(409, "stale_snapshot",
                       f"la déclaration du projet a changé depuis l'aperçu (version {cur_no}) : relisez-la",
                       details={"current_version": cur_no})
    before = state_of(conn, project)
    if before["closed"]:
        raise ApiError(409, "project_closed", "projet déjà clos")
    pending = open_changes(conn, project["id"])
    if pending:
        raise ApiError(409, "changes_in_progress",
                       f"{pending} demande(s) en cours : terminez-les ou annulez-les avant de clore le projet",
                       details={"open_changes": pending})
    conn.execute("UPDATE projects SET closed_at = now(), closed_by = %s, close_reason = %s WHERE id = %s",
                 (principal.user_id, reason_s, project["id"]))
    decl = {**before, "closed": True}
    row = _insert_version(conn, principal, project["id"], decl, reason_s, before, cur_no)
    audit.record(
        conn, actor_type="user", actor_id=str(principal.user_id), action="project.close", outcome="ok",
        project_id=project["id"],
        targets={"project": project["slug"], "version": row["version"], "previous_digest": row["previous_digest"]},
        versions={"project": row["version"], "digest": row["digest"]},
        policy_decision={"reason": reason_s},
        request_id=request_id,
    )
    return registry_view(conn, principal, _project(conn, slug))
