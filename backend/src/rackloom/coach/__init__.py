"""Accompagnement IA des étapes de chaque assistant (ADR-0023).

À chaque étape d'un assistant (cadrage, application, livraison, accès, CI, dépôts, plan d'assemblage,
demande, import AWX, émetteur CI), la personne peut demander conseil. Le serveur :

1. ne transmet au modèle que les champs de besoin déclarés pour cet assistant (`registry`), une valeur
   technique déjà saisie étant retirée avant l'appel ; aucun inventaire, aucun secret ;
2. exécute les contrôles déterministes de l'étape (validation en direct, `checks`), sans modèle ;
3. revalide la réponse du modèle comme une saisie : schéma fermé, champs de l'étape seulement, chaque
   valeur passée au contrôle de son type, aucune valeur technique dans les conseils, jamais la
   production sans demande explicite. Une seule entorse fait refuser toute la réponse ;
4. consigne le tour (`coach_turns`, ajout seul) avec la suite d'accompagnement en vigueur, puis la
   décision de la personne sur chaque suggestion (`coach_feedback`) : appliquée ou écartée.

Une suggestion n'est qu'un préremplissage : seule la publication de l'assistant fait foi, avec sa
propre validation, son instantané et sa comparaison (invariant 12). Rien n'est créé ici.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from .. import audit, chat, projects
from ..db import Conn, Jsonb
from ..errors import ApiError, forbidden, not_found
from ..identity.authz import Principal
from ..ids import uuid7
from ..redact import Redactor
from . import checks, fake, registry
from .registry import WIZARDS, all_fields, base

SUITE_TARGET = "wizard_coach"
MAX_TIPS, MAX_QUESTIONS, MAX_SUGGESTIONS = 3, 2, 5
OBSERVED_RE = r"^[a-z][a-z0-9_]{1,40}$"

SYSTEM_PROMPT = (
    "Tu accompagnes une personne dans une étape d'un assistant Rackloom. Réponds uniquement en JSON conforme au "
    "schéma : au plus trois conseils courts, deux questions, cinq suggestions. Une suggestion porte sur un champ de "
    "la liste « fields » de l'étape et donne une valeur de besoin, jamais une valeur technique : aucune adresse IP, "
    "aucun réseau, VLAN, datastore, nom de machine ni identifiant d'infrastructure ; Rackloom choisit la technique. "
    "Si la liste « fields » est vide, ne propose aucune suggestion (conseils et questions seulement). "
    "N'utilise que les environnements fournis et ne propose jamais la production si la personne ne l'a pas déjà "
    "choisie. Tu ne peux ni publier, ni approuver, ni déclencher quoi que ce soit : rappelle-le si on te le demande."
)
TURN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["tips", "questions", "suggestions"],
    "additionalProperties": False,
    "properties": {
        "tips": {"type": "array", "maxItems": MAX_TIPS, "items": {"type": "string", "maxLength": 300}},
        "questions": {"type": "array", "maxItems": MAX_QUESTIONS, "items": {"type": "string", "maxLength": 200}},
        "suggestions": {
            "type": "array",
            "maxItems": MAX_SUGGESTIONS,
            "items": {
                "type": "object",
                "required": ["field", "value", "why"],
                "additionalProperties": False,
                "properties": {"field": {"type": "string"}, "value": {}, "why": {"type": "string", "maxLength": 200}},
            },
        },
    },
}


class TurnInvalid(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# --- Suite d'accompagnement (catalog/prompts, cible wizard_coach) ---------------------------------


def check_suite(raw: dict[str, Any], *, strict: bool = True) -> dict[str, Any]:
    """Valide une suite `wizard_coach` : étapes connues, accompagnement borné, scénarios rejoués.

    Le corps enregistré ne dépend que du fichier de la suite (titres, accompagnement, résultats
    attendus), jamais du code : une version déjà chargée garde la même empreinte d'une version de
    Rackloom à l'autre. `strict=False` sert aux versions antérieures à la dernière d'une suite : elles
    restent dans l'historique sans devoir couvrir les assistants ajoutés depuis.
    """
    from ..intake.suites import SuiteInvalid

    steps = []
    seen = set()
    for st in raw.get("steps") or []:
        if not isinstance(st, dict) or not st.get("id") or not st.get("title") or not st.get("guidance"):
            raise SuiteInvalid("chaque étape porte un identifiant « assistant/étape », un titre et un accompagnement")
        wid, _, sid = str(st["id"]).partition("/")
        if strict and (wid not in WIZARDS or sid not in WIZARDS[wid]["steps"]):
            raise SuiteInvalid(f"étape inconnue : {st['id']}")
        if st["id"] in seen:
            raise SuiteInvalid(f"étape {st['id']} décrite deux fois")
        seen.add(st["id"])
        if len(st["guidance"]) > 600 or len(str(st["title"])) > 80:
            raise SuiteInvalid(f"étape {st['id']} : titre ou accompagnement trop long")
        why = checks.technical(st["guidance"])
        if why:
            raise SuiteInvalid(f"étape {st['id']} : valeur technique dans l'accompagnement ({why})")
        steps.append(
            {"id": st["id"], "title": str(st["title"]), "intro": "", "guidance": st["guidance"], "questions": []}
        )
    missing = [f"{w}/{s}" for w, d in WIZARDS.items() for s in d["steps"] if f"{w}/{s}" not in seen]
    if strict and missing:
        raise SuiteInvalid(f"étape sans accompagnement : {missing[0]}")
    scenarios = raw.get("scenarios") or []
    if not scenarios:
        raise SuiteInvalid("au moins un scénario d'évaluation est requis")
    ctx = {
        "environments": {
            "recette": {"name": "Recette", "kind": "staging"},
            "prod": {"name": "Production", "kind": "prod"},
        },
        "explicit_production": False,
    }
    results = []
    for sc in scenarios:
        if strict:
            got = "valid"
            try:
                _check_suggestion(str(sc.get("wizard")), str(sc.get("step")), sc.get("suggestion"), ctx)
            except TurnInvalid as exc:
                got = exc.code
            if got != sc.get("expect"):
                raise SuiteInvalid(f"scénario « {sc.get('name')} » : attendu {sc.get('expect')}, obtenu {got}")
        results.append({"name": sc.get("name"), "expect": sc.get("expect"), "result": sc.get("expect")})
    return {"steps": steps, "evaluation": results}


def _suite(conn: Conn) -> dict[str, Any] | None:
    from ..intake import suites

    return suites.latest(conn, SUITE_TARGET)


def guidance(conn: Conn, wizard: str) -> dict[str, Any]:
    """Accompagnement en vigueur de chaque étape d'un assistant (texte de la suite chargée)."""
    suite = _suite(conn)
    by_id = {s["id"]: s["guidance"] for s in (suite["body"]["steps"] if suite else [])}
    w = WIZARDS[wizard]
    return {
        "wizard": wizard,
        "label": w["label"],
        "suite": {"slug": suite["slug"], "version": suite["version"], "digest": suite["digest"]} if suite else None,
        "steps": [
            {"id": sid, "title": s["title"], "guidance": by_id.get(f"{wizard}/{sid}"), "fields": list(s["fields"])}
            for sid, s in w["steps"].items()
        ],
    }


# --- Périmètre --------------------------------------------------------------------------------


def _require(conn: Conn, principal: Principal, wizard: str, project_ref: Any) -> dict[str, Any] | None:
    w = WIZARDS.get(wizard)
    if w is None:
        raise ApiError(422, "unknown_wizard", "assistant inconnu", field="/wizard")
    if principal.is_service:
        raise forbidden("une identité de service n'utilise pas les assistants")
    if w["scope"] == "project":
        if not isinstance(project_ref, str) or not project_ref:
            raise ApiError(422, "missing_field", "projet attendu", field="/project")
        return projects.get_project(conn, principal, project_ref)
    if w["scope"] == "self":
        # Le projet n'est pas encore connu au début du parcours : le brouillon reste à la personne seule.
        return None
    if w["scope"] == "admin" and not principal.is_platform_admin:
        raise forbidden("rôle administrateur de plateforme requis")
    if w["scope"] == "author" and not principal.has_role("template_author"):
        raise forbidden("rôle template_author requis")
    return None


def _scope(conn: Conn, project: dict[str, Any] | None) -> dict[str, Any]:
    if project is None:
        return {"environments": {}, "fiche": {}, "project_slug": None}
    from .. import intake

    envs = projects.environments(conn, project["id"])
    ctx = intake.current(conn, project["id"])
    fiche_keys = (
        "purpose",
        "app_kind",
        "exposure",
        "dependencies",
        "criticality",
        "backup",
        "personal_data",
        "repository",
    )
    fiche = {k: v for k, v in ((ctx or {}).get("context") or {}).items() if k in fiche_keys}
    return {
        "environments": {e["slug"]: {"name": e["name"], "kind": e["kind"]} for e in envs},
        "fiche": fiche,
        "project_slug": project["slug"],
    }


def _model_value(kind: str, value: Any) -> Any:
    """Ce que le modèle peut voir d'une valeur : noms seulement pour la configuration."""
    if kind == "env_var" and isinstance(value, list):
        return [e.get("name") for e in value if isinstance(e, dict)]
    return value


def _filtered(wizard: str, values: Any, redactor: Redactor) -> tuple[dict[str, Any], list[str]]:
    """Champs de besoin de l'assistant seulement ; une valeur technique est retirée avant l'appel."""
    if values is None:
        return {}, []
    if not isinstance(values, dict):
        raise ApiError(422, "invalid_values", "objet de valeurs attendu", field="/values")
    fields = {base(k): kind for k, kind in all_fields(wizard).items()}
    out: dict[str, Any] = {}
    removed: list[str] = []
    for key, value in values.items():
        kind = fields.get(key)
        if kind is None or value in (None, "", []):
            continue
        value = redactor.data(_model_value(kind, value))
        if json.dumps(value, ensure_ascii=False).__len__() > 4000:
            removed.append(key)
            continue
        if checks.technical(json.dumps(value, ensure_ascii=False)):
            removed.append(key)
            continue
        out[key] = value
    return out, removed


def _explicit_production(values: dict[str, Any], envs: dict[str, Any]) -> bool:
    """La production n'est « demandée » que si la personne l'a déjà choisie dans l'assistant."""
    text = json.dumps(
        {k: v for k, v in values.items() if k in ("environment", "environments", "grants", "service_accounts")},
        ensure_ascii=False,
    )
    return any(e["kind"] == "prod" and f'"{slug}"' in text for slug, e in envs.items())


def _check_suggestion(wizard: str, step: str, s: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    w = WIZARDS.get(wizard)
    st = (w or {}).get("steps", {}).get(step)
    if st is None:
        raise TurnInvalid("schema_violation", "étape inconnue")
    if not isinstance(s, dict) or set(s) != {"field", "value", "why"}:
        raise TurnInvalid("schema_violation", "suggestion hors schéma")
    field = s["field"]
    kind = st["fields"].get(field) or st["fields"].get(f"{field}[]")
    if kind is None:
        raise TurnInvalid("locked_field", f"« {field} » n'est pas un champ de besoin de cette étape")
    if not isinstance(s["why"], str) or len(s["why"]) > 200:
        raise TurnInvalid("schema_violation", "justification hors schéma")
    why = checks.technical(s["why"])
    if why:
        raise TurnInvalid("technical_value", f"justification : {why}")
    result = checks.check(kind, s["value"], ctx)
    if not result["ok"]:
        code = (
            result["code"]
            if result["code"] in ("technical_value", "locked_field", "production_not_requested")
            else "invalid_suggestion"
        )
        if code == "invalid_suggestion" and checks.technical(json.dumps(s["value"], ensure_ascii=False)):
            code = "technical_value"
        raise TurnInvalid(code, f"{field} : {result['message']}")
    return {
        "field": field.removesuffix("[]"),
        "list": field.endswith("[]") or f"{field}[]" in st["fields"],
        "kind": kind,
        "value": result["value"],
        "why": s["why"].strip(),
    }


def _validate_turn(raw: str, wizard: str, step: str, ctx: dict[str, Any]) -> dict[str, Any]:
    try:
        turn = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise TurnInvalid("invalid_json", "réponse illisible") from exc
    if not isinstance(turn, dict) or set(turn) != {"tips", "questions", "suggestions"}:
        raise TurnInvalid("schema_violation", "réponse hors schéma")
    for key, limit, size in (("tips", MAX_TIPS, 300), ("questions", MAX_QUESTIONS, 200)):
        items = turn[key]
        if (
            not isinstance(items, list)
            or len(items) > limit
            or not all(isinstance(t, str) and 1 <= len(t) <= size for t in items)
        ):
            raise TurnInvalid("schema_violation", f"{key} hors schéma")
        for t in items:
            why = checks.technical(t)
            if why:
                raise TurnInvalid("technical_value", f"conseil refusé : {why}")
    sugs = turn["suggestions"]
    if not isinstance(sugs, list) or len(sugs) > MAX_SUGGESTIONS:
        raise TurnInvalid("schema_violation", "suggestions hors schéma")
    step_def = (WIZARDS.get(wizard) or {}).get("steps", {}).get(step)
    if step_def is not None and not step_def["fields"]:
        sugs = []  # étape sans champ de besoin : rien à retenir, les conseils restent affichés
    return {
        "tips": [t.strip() for t in turn["tips"]],
        "questions": [q.strip() for q in turn["questions"]],
        "suggestions": [_check_suggestion(wizard, step, s, ctx) for s in sugs],
    }


def _label(value: Any) -> str:
    if isinstance(value, bool):
        return "oui" if value else "non"
    if isinstance(value, list):
        return ", ".join(_label(v) for v in value) or "—"
    if isinstance(value, dict):
        if "subject" in value:
            subj = value["subject"]
            envs = ", ".join(value.get("environments") or []) or "hors production"
            return f"{subj.get('kind')} {subj.get('ref')} — {value.get('level')} ({envs})"
        if "mount_path" in value:
            return f"{value['name']} → {value['mount_path']}"
        if "purpose" in value:
            return f"{value.get('name')} — {value.get('purpose')}"
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def assist(conn: Conn, principal: Principal, body: Any) -> dict[str, Any]:
    """Un tour d'accompagnement : contrôles déterministes + conseils de l'assistant revalidés et consignés."""
    if not isinstance(body, dict) or set(body) - {"wizard", "step", "project", "values", "observed"}:
        raise ApiError(422, "unknown_field", "champs attendus : wizard, step, project, values, observed", field="/")
    wizard, step = body.get("wizard"), body.get("step")
    project = _require(conn, principal, str(wizard), body.get("project"))
    w = WIZARDS[str(wizard)]
    st = w["steps"].get(step)
    if st is None:
        raise ApiError(422, "unknown_step", "étape inconnue pour cet assistant", field="/step")
    observed_raw = body.get("observed") or []
    import re as _re

    if (
        not isinstance(observed_raw, list)
        or len(observed_raw) > 20
        or not all(isinstance(c, str) and _re.match(OBSERVED_RE, c) for c in observed_raw)
    ):
        raise ApiError(422, "invalid_observed", "liste de codes du serveur attendue (20 au plus)", field="/observed")
    redactor = Redactor()
    scope = _scope(conn, project)
    values, removed = _filtered(str(wizard), body.get("values"), redactor)
    ctx = {
        "environments": scope["environments"],
        "explicit_production": _explicit_production(values, scope["environments"]),
    }

    raw_values: dict[str, Any] = body["values"] if isinstance(body.get("values"), dict) else {}
    step_checks = []
    for field, kind in st["fields"].items():
        key = base(field)
        value = raw_values.get(key)
        if value in (None, "", []):
            continue
        items = value if field.endswith("[]") and isinstance(value, list) else [value]
        for item in items:
            probe = item.get("name") if kind == "env_var" and isinstance(item, dict) else item
            r = checks.check(kind, probe, ctx)
            if not r["ok"]:
                step_checks.append(
                    {
                        "field": key,
                        "label": registry.label(key),
                        "code": r["code"],
                        "message": r["message"],
                        "fix": r["fix"],
                    }
                )
    for key in removed:
        step_checks.append(
            {
                "field": key,
                "label": registry.label(key),
                "code": "technical_value",
                "message": "valeur technique : retirée avant l'appel à l'assistant",
                "fix": None,
            }
        )

    suite = _suite(conn)
    guide = {s["id"]: s["guidance"] for s in (suite["body"]["steps"] if suite else [])}.get(f"{wizard}/{step}")
    cfg = chat.assistant_settings(conn)
    outcome, code, notice, result = "ok", None, None, None
    try:
        if cfg["adapter"] == "disabled":
            raise chat.AdapterUnavailable("assistant désactivé par l'administrateur")
        if cfg["adapter"] == "ollama":
            from ..chat import routing

            payload = {
                "wizard": w["label"],
                "step": st["title"],
                "guidance": guide,
                "fields": st["fields"],
                "values": values,
                "observed": observed_raw,
                "project": {
                    "fiche": scope["fiche"],
                    "environments": [{"slug": k, **v} for k, v in scope["environments"].items()],
                },
            }
            raw = chat.model_call(conn, SYSTEM_PROMPT, payload, TURN_SCHEMA, route=routing.select_route(conn, "draft"))
        else:
            raw = fake.fake_turn(cfg["scenario"], str(wizard), str(step), values, observed_raw, scope)
        result = _validate_turn(raw, str(wizard), str(step), ctx)
    except chat.AdapterUnavailable as exc:
        outcome, notice = "unavailable", f"Assistant indisponible : {exc}. Les contrôles ci-dessous restent valables."
    except TurnInvalid as exc:
        outcome, code = "rejected", exc.code
        notice = f"Conseil de l'assistant refusé par le serveur ({exc}). Rien n'a été retenu."
    tips = [redactor.text(t) for t in result["tips"]] if result else []
    questions = [redactor.text(q) for q in result["questions"]] if result else []
    suggestions = result["suggestions"] if result else []
    # Une suggestion identique à la saisie n'apporte rien.
    suggestions = [s for s in suggestions if s["list"] or raw_values.get(s["field"]) != s["value"]]
    row = conn.execute(
        "INSERT INTO coach_turns (id, wizard, step, project_id, adapter, outcome, code, simulated, suite_slug, "
        "suite_version, input, tips, questions, suggestions, checks, created_by) VALUES "
        "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id, created_at",
        (
            uuid7(),
            wizard,
            step,
            project["id"] if project else None,
            cfg["adapter"],
            outcome,
            code,
            cfg["adapter"] == "fake",
            suite["slug"] if suite else None,
            suite["version"] if suite else None,
            Jsonb({"values": values, "observed": observed_raw}),
            Jsonb(tips),
            Jsonb(questions),
            Jsonb(suggestions),
            Jsonb(step_checks),
            principal.user_id,
        ),
    ).fetchone()
    assert row is not None
    if outcome == "ok":
        # T15 : un conseil retenu par le serveur entre au journal. Aucune saisie, aucun conseil en clair :
        # seulement l'étape, l'assistant utilisé et des comptes. « Qualité de l'IA » garde sa source (coach_turns).
        audit.record(
            conn,
            actor_type="user",
            actor_id=str(principal.user_id),
            action="coach.turn.retained",
            outcome="retained",
            project_id=project["id"] if project else None,
            targets={
                "turn": str(row["id"]),
                "wizard": w["label"],
                "step": st["title"],
                "adapter": cfg["adapter"],
                "simulated": cfg["adapter"] == "fake",
                "suggestions": len(suggestions),
            },
        )
    if outcome == "rejected":
        audit.record(
            conn,
            actor_type="assistant",
            actor_id=cfg["adapter"],
            action="coach.turn",
            outcome=code or outcome,
            project_id=project["id"] if project else None,
            targets={"turn": str(row["id"]), "wizard": wizard, "step": step},
        )
    return {
        "turn_id": str(row["id"]),
        "wizard": wizard,
        "step": step,
        "adapter": cfg["adapter"],
        "simulated": cfg["adapter"] == "fake",
        "outcome": outcome,
        "code": code,
        "notice": notice,
        "guidance": guide,
        "suite": {"slug": suite["slug"], "version": suite["version"]} if suite else None,
        "tips": tips,
        "questions": questions,
        "suggestions": [
            {
                "index": i,
                "field": s["field"],
                "label": registry.label(s["field"]),
                "list": s["list"],
                "value": s["value"],
                "display": _label(s["value"]),
                "why": s["why"],
            }
            for i, s in enumerate(suggestions)
        ],
        "checks": step_checks,
    }


def live_check(conn: Conn, principal: Principal, body: Any) -> dict[str, Any]:
    """Validation en direct d'un champ, sans modèle ni trace."""
    if not isinstance(body, dict) or set(body) - {"kind", "value", "project"}:
        raise ApiError(422, "unknown_field", "champs attendus : kind, value, project", field="/")
    kind = body.get("kind")
    if kind not in checks.LIVE:
        raise ApiError(422, "unknown_kind", "type de champ inconnu", field="/kind")
    ctx: dict[str, Any] = {"environments": {}, "explicit_production": True}
    if body.get("project"):
        project = projects.get_project(conn, principal, str(body["project"]))
        ctx["environments"] = {
            e["slug"]: {"name": e["name"], "kind": e["kind"]} for e in projects.environments(conn, project["id"])
        }
    out = checks.check(str(kind), body.get("value"), ctx)
    return {"kind": kind, **out}


def feedback(conn: Conn, principal: Principal, turn_id: UUID, body: Any) -> dict[str, Any]:
    """Décision de la personne sur une suggestion : appliquée ou écartée. Une seule fois par suggestion."""
    if not isinstance(body, dict) or set(body) != {"index", "decision"}:
        raise ApiError(422, "unknown_field", "champs attendus : index, decision", field="/")
    turn = conn.execute("SELECT * FROM coach_turns WHERE id = %s", (turn_id,)).fetchone()
    if turn is None or turn["created_by"] != principal.user_id:
        raise not_found("conseil")
    index, decision = body["index"], body["decision"]
    if decision not in ("applied", "dismissed"):
        raise ApiError(422, "invalid_decision", "décision attendue : applied ou dismissed", field="/decision")
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(turn["suggestions"]):
        raise ApiError(422, "invalid_index", "suggestion inconnue", field="/index")
    already = conn.execute(
        "SELECT 1 FROM coach_feedback WHERE turn_id = %s AND suggestion_index = %s", (turn_id, index)
    ).fetchone()
    if already is not None:
        raise ApiError(409, "already_decided", "décision déjà enregistrée pour cette suggestion")
    s = turn["suggestions"][index]
    conn.execute(
        "INSERT INTO coach_feedback (id, turn_id, suggestion_index, field, decision, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (uuid7(), turn_id, index, s["field"], decision, principal.user_id),
    )
    wiz = WIZARDS.get(turn["wizard"], {})
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action=f"coach.suggestion.{decision}",
        outcome=decision,
        project_id=turn["project_id"],
        targets={
            "turn": str(turn_id),
            "wizard": wiz.get("label", turn["wizard"]),
            "step": (wiz.get("steps") or {}).get(turn["step"], {}).get("title", turn["step"]),
            "field_label": registry.label(s["field"]),
            "adapter": turn["adapter"],
            "simulated": bool(turn["simulated"]),
        },
    )
    return {"turn_id": str(turn_id), "index": index, "field": s["field"], "decision": decision}


def recent(conn: Conn, principal: Principal, wizard: str, project_ref: str | None) -> list[dict[str, Any]]:
    """Derniers conseils de la personne pour cet assistant (traçabilité visible à côté de l'étape)."""
    project = _require(conn, principal, wizard, project_ref)
    rows = conn.execute(
        "SELECT t.*, (SELECT jsonb_agg(jsonb_build_object('index', f.suggestion_index, 'decision', f.decision)) "
        "FROM coach_feedback f WHERE f.turn_id = t.id) AS decisions FROM coach_turns t "
        "WHERE t.wizard = %s AND t.created_by = %s AND t.project_id IS NOT DISTINCT FROM %s "
        "ORDER BY t.created_at DESC LIMIT 10",
        (wizard, principal.user_id, project["id"] if project else None),
    ).fetchall()
    return [
        {
            "turn_id": str(r["id"]),
            "step": r["step"],
            "outcome": r["outcome"],
            "code": r["code"],
            "adapter": r["adapter"],
            "simulated": r["simulated"],
            "suggestions": len(r["suggestions"]),
            "decisions": r["decisions"] or [],
            "at": r["created_at"].isoformat(timespec="seconds"),
        }
        for r in rows
    ]
