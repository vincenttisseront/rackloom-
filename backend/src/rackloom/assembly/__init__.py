"""Plan d'assemblage depuis une phrase (ADR-0022, vague 5, DP06).

L'assistant transforme une phrase (« je veux l'appli agenda en recette, accessible sur un nom interne »)
en brouillon de plan : une liste fermée d'éléments de besoin (fiche, hôte d'applications, application,
compte de service, nom interne, dépôt, confiance CI, hors catalogue). Le serveur revalide la sortie
comme une saisie (mêmes contrôles que l'édition humaine, invariants 1 et 13) : un champ technique, une
destination inventée ou la production sans demande explicite font refuser toute la proposition. Rien
n'est créé : la personne relit, publie le plan (instantané, comparaison, retour), puis chaque élément
ouvre l'assistant habituel prérempli. Un élément hors catalogue reste une demande de conception.
"""

from __future__ import annotations

import json
import re
from typing import Any
from uuid import UUID

from .. import audit, chat, projects
from ..canonical import digest
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..identity.authz import Principal, require_project
from ..ids import uuid7
from ..redact import Redactor

SCHEMA = "rackloom.assembly/v1"
MAX_ELEMENTS = 12
MAX_QUESTIONS = 3
APP_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
SA_RE = re.compile(r"^[a-z][a-z0-9-]{1,15}$")
REPO_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,99}$")
DNS_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
TECH_RE = re.compile(
    r"(\b\d{1,3}(?:\.\d{1,3}){3}\b|\bvlan\b|\bcidr\b|\bnetwork-\d+|\bdatastore|\bvm-\d+|\bdomain-c\d+|"
    r"\bsubnet\b|\bgateway\b|\bpasserelle\b)",
    re.I,
)
PROD_RE = re.compile(r"\bprod(uction)?\b", re.I)

KINDS: dict[str, dict[str, Any]] = {
    "fiche": {"label": "Fiche projet", "fields": {"purpose", "app_kind", "exposure", "dependencies"}},
    "docker_host": {"label": "Hôte d'applications conteneurisées", "fields": {"environment", "confirm_production"}},
    "app": {
        "label": "Application conteneurisée",
        "fields": {"name", "title", "exposure", "environment", "confirm_production"},
    },
    "service_account": {
        "label": "Compte de service",
        "fields": {"name", "purpose", "environment", "confirm_production"},
    },
    "dns_name": {"label": "Nom interne", "fields": {"name", "app"}},
    "repository": {"label": "Dépôt GitHub", "fields": {"name", "app"}},
    "ci_trust": {"label": "Confiance CI", "fields": {"repository", "environment", "confirm_production"}},
    "design": {"label": "Hors catalogue", "fields": {"subject", "summary"}},
}
ORDER = ["fiche", "docker_host", "app", "service_account", "dns_name", "repository", "ci_trust", "design"]
DEPENDS = {
    "fiche": [],
    "docker_host": ["fiche"],
    "app": ["docker_host"],
    "service_account": ["docker_host"],
    "dns_name": ["app"],
    "repository": ["app"],
    "ci_trust": ["repository"],
    "design": [],
}
APP_EXPOSURES = {"none": "Aucune (pas de route)", "internal": "Interne", "partner": "Partenaires", "public": "Internet"}
DNS_UNAVAILABLE = "Enregistrement DNS par Ipnoria : non disponible tant que l'ADR-0018 n'est pas accepté."

STEPS = [
    {
        "id": "phrase",
        "title": "Phrase",
        "help": [
            "Décrivez le résultat attendu en une phrase : l'application, l'environnement, qui doit la joindre.",
            "L'assistant propose un brouillon ; le serveur le revalide comme une saisie. Une valeur technique fait "
            "refuser toute la proposition.",
        ],
    },
    {
        "id": "elements",
        "title": "Éléments",
        "help": [
            "Cochez ce que vous gardez et corrigez les noms. Chaque élément reste un besoin : Rackloom choisit la "
            "technique.",
            "La production n'est jamais implicite : chaque élément qui la vise se confirme.",
            "Ce qui n'existe pas au catalogue reste une demande de conception.",
        ],
    },
    {
        "id": "verifier",
        "title": "Vérifier",
        "help": [
            "Comparez avec l'instantané du plan en vigueur, puis publiez. Publier ne crée rien : chaque élément "
            "s'ouvre ensuite dans son assistant habituel.",
        ],
    },
]

SYSTEM_PROMPT = (
    "Tu aides à préparer un plan d'assemblage Rackloom. Réponds uniquement en JSON conforme au schéma. "
    "Chaque élément est un besoin, jamais une valeur technique : aucune adresse IP, aucun réseau, VLAN, "
    "datastore, nom de machine ou identifiant d'infrastructure. Types d'éléments autorisés : fiche, docker_host, "
    "app, service_account, dns_name, repository, ci_trust, design. Ce qui n'existe pas dans cette liste devient "
    "un élément design (demande de conception). N'utilise que les environnements fournis ; ne propose jamais la "
    "production si la phrase ne la demande pas explicitement. Pose au plus trois questions."
)
TURN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["elements", "questions"],
    "additionalProperties": False,
    "properties": {
        "elements": {
            "type": "array",
            "maxItems": MAX_ELEMENTS,
            "items": {
                "type": "object",
                "required": ["kind", "need", "why"],
                "additionalProperties": False,
                "properties": {
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "need": {"type": "object"},
                    "why": {"type": "string", "maxLength": 300},
                },
            },
        },
        "questions": {"type": "array", "maxItems": MAX_QUESTIONS, "items": {"type": "string", "maxLength": 200}},
    },
}


class TurnInvalid(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class PlanInvalid(Exception):
    def __init__(self, field: str, message: str, code: str = "invalid_plan") -> None:
        super().__init__(message)
        self.field = field
        self.message = message
        self.code = code


# --- Contrôle d'un plan (même chemin pour l'assistant et pour la personne) ----------------------


def _scope(conn: Conn, project: dict[str, Any]) -> dict[str, Any]:
    from ..intake import FIELDS

    envs = projects.environments(conn, project["id"])
    return {
        "environments": {e["slug"]: {"name": e["name"], "kind": e["kind"]} for e in envs},
        "app_kinds": dict(FIELDS["app_kind"]["values"]),
        "fiche_exposures": dict(FIELDS["exposure"]["values"]),
        "dependencies": dict(FIELDS["dependencies"]["values"]),
    }


def _text(value: Any, field: str, limit: int, *, required: bool = True) -> str | None:
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise PlanInvalid(field, f"texte attendu ({limit} caractères au plus)")
    if TECH_RE.search(value):
        raise PlanInvalid(field, "valeur technique refusée : le plan ne décrit que le besoin", "technical_value")
    return value.strip()


def validate_plan(raw: Any, scope: dict[str, Any], *, explicit_production: bool) -> dict[str, Any]:
    """Plan de besoin contrôlé. `explicit_production` : la phrase ou la personne demande la production."""
    if not isinstance(raw, dict) or set(raw) - {"schema", "sentence", "elements"}:
        raise PlanInvalid("/plan", "plan attendu : phrase et éléments", "unknown_field")
    sentence = _text(raw.get("sentence"), "/plan/sentence", 500, required=False) or ""
    items = raw.get("elements")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_ELEMENTS:
        raise PlanInvalid("/plan/elements", f"1 à {MAX_ELEMENTS} éléments attendus")
    envs = scope["environments"]
    elements: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for i, item in enumerate(items):
        base = f"/plan/elements/{i}"
        if not isinstance(item, dict) or set(item) - {"kind", "need", "why", "id", "after"}:
            raise PlanInvalid(base, "élément attendu : kind, need, why", "unknown_field")
        kind = item.get("kind")
        if kind not in KINDS:
            raise PlanInvalid(
                f"{base}/kind",
                "type d'élément inconnu : ce qui sort du catalogue est un élément « design »",
                "unknown_kind",
            )
        need = item.get("need") or {}
        if not isinstance(need, dict):
            raise PlanInvalid(f"{base}/need", "besoin attendu")
        extra = set(need) - KINDS[kind]["fields"]
        if extra:
            key = sorted(extra)[0]
            raise PlanInvalid(
                f"{base}/need/{key}",
                f"« {key} » n'est pas un besoin de cet élément : Rackloom choisit la technique",
                "locked_field",
            )
        why = _text(item.get("why"), f"{base}/why", 300, required=False)
        out: dict[str, Any] = {}
        if "environment" in KINDS[kind]["fields"]:
            env = need.get("environment")
            if env not in envs:
                raise PlanInvalid(f"{base}/need/environment", "environnement du projet attendu", "unknown_environment")
            out["environment"] = env
            if envs[env]["kind"] == "prod":
                if not explicit_production:
                    raise PlanInvalid(
                        f"{base}/need/environment",
                        "la production exige une demande explicite",
                        "production_not_requested",
                    )
                if need.get("confirm_production") is not True and not explicit_production:
                    raise PlanInvalid(f"{base}/need/confirm_production", "confirmez la production")
                out["confirm_production"] = True
            elif "confirm_production" in need:
                raise PlanInvalid(f"{base}/need/confirm_production", "réservé à la production", "locked_field")
        if kind == "fiche":
            if "purpose" in need:
                out["purpose"] = _text(need["purpose"], f"{base}/need/purpose", 200)
            if "app_kind" in need:
                if need["app_kind"] not in scope["app_kinds"]:
                    raise PlanInvalid(f"{base}/need/app_kind", "type d'application inconnu")
                out["app_kind"] = need["app_kind"]
            if "exposure" in need:
                if need["exposure"] not in scope["fiche_exposures"]:
                    raise PlanInvalid(f"{base}/need/exposure", "exposition inconnue")
                out["exposure"] = need["exposure"]
            if "dependencies" in need:
                deps = need["dependencies"]
                if not isinstance(deps, list) or any(d not in scope["dependencies"] for d in deps):
                    raise PlanInvalid(f"{base}/need/dependencies", "dépendances connues de la fiche attendues")
                out["dependencies"] = sorted(set(deps), key=list(scope["dependencies"]).index)
            key = ("fiche", "")
        elif kind in ("app", "dns_name", "repository", "service_account"):
            regex = {"app": APP_RE, "dns_name": DNS_RE, "repository": REPO_RE, "service_account": SA_RE}[kind]
            name = need.get("name")
            if not isinstance(name, str) or not regex.match(name):
                raise PlanInvalid(f"{base}/need/name", "nom court en minuscules (lettres, chiffres, -)")
            out["name"] = name
            if kind == "app":
                if "title" in need:
                    out["title"] = _text(need["title"], f"{base}/need/title", 80)
                exposure = need.get("exposure", "none")
                if exposure not in APP_EXPOSURES:
                    raise PlanInvalid(
                        f"{base}/need/exposure", "exposition attendue : aucune, interne, partenaires, Internet"
                    )
                out["exposure"] = exposure
            if kind == "service_account":
                out["purpose"] = _text(need.get("purpose"), f"{base}/need/purpose", 120)
            if kind in ("dns_name", "repository") and need.get("app") is not None:
                if not isinstance(need["app"], str) or not APP_RE.match(need["app"]):
                    raise PlanInvalid(f"{base}/need/app", "nom d'application attendu")
                out["app"] = need["app"]
            key = (kind, name)
        elif kind == "docker_host":
            key = (kind, out["environment"])
        elif kind == "ci_trust":
            if need.get("repository") is not None:
                if not isinstance(need["repository"], str) or not REPO_RE.match(need["repository"]):
                    raise PlanInvalid(f"{base}/need/repository", "nom de dépôt attendu")
                out["repository"] = need["repository"]
            key = (kind, f"{out.get('repository', '')}:{out['environment']}")
        else:
            out["subject"] = _text(need.get("subject"), f"{base}/need/subject", 80)
            out["summary"] = _text(need.get("summary"), f"{base}/need/summary", 300)
            key = (kind, str(out["subject"]).lower())
        if key in seen:
            raise PlanInvalid(base, f"élément en double ({KINDS[kind]['label']})", "duplicate")
        seen.add(key)
        elements.append({"kind": kind, "need": out, "why": why})
    elements.sort(key=lambda e: ORDER.index(e["kind"]))
    for i, e in enumerate(elements, start=1):
        e["id"] = f"e{i}"
    for e in elements:
        e["after"] = [x["id"] for x in elements if x["kind"] in DEPENDS[e["kind"]]]
    return {"schema": SCHEMA, "sentence": sentence, "elements": elements}


# --- Proposition de l'assistant ------------------------------------------------------------------


def _first_env(scope: dict[str, Any], prod: bool) -> str | None:
    envs = scope["environments"]
    for slug, e in envs.items():
        if (e["kind"] == "prod") == prod:
            return slug
    return None


def fake_turn(scenario: str, sentence: str, scope: dict[str, Any]) -> str:
    """Adaptateur fictif (SIMULÉ) : lecture par mots-clés, déterministe ; scénarios de refus du serveur."""
    if scenario in ("unavailable", "timeout"):
        raise chat.AdapterUnavailable("assistant fictif : scénario d'indisponibilité")
    if scenario == "invalid_json":
        return "{ceci n'est pas du JSON"
    s = sentence.lower()
    prod = bool(PROD_RE.search(s)) or scenario == "defaults_prod"
    env = _first_env(scope, prod) or _first_env(scope, False) or ""
    m = re.search(r"(?:appli(?:cation)?|service|site)\s+(?:«\s*)?([a-z][a-z0-9-]{1,30})", s)
    app = m.group(1) if m else "application"
    if app in ("web", "interne", "en", "de", "du", "des"):
        app = "application"
    exposure = (
        "internal"
        if re.search(r"interne|intranet", s)
        else "partner"
        if "partenaire" in s
        else ("public" if re.search(r"internet|public", s) else "none")
    )
    deps = [
        d
        for d, words in {
            "postgresql": ("postgres", "postgresql"),
            "redis": ("redis",),
            "smtp": ("courriel", "mail", "smtp"),
            "rabbitmq": ("rabbitmq", "file de messages"),
            "mysql": ("mysql", "mariadb"),
        }.items()
        if any(w in s for w in words)
    ]
    elements: list[dict[str, Any]] = [
        {
            "kind": "fiche",
            "need": {
                "app_kind": "api" if re.search(r"\bapi\b", s) else "web",
                **({"exposure": exposure} if exposure != "none" else {}),
                **({"dependencies": deps} if deps else {}),
            },
            "why": "la fiche dit à quoi sert le projet et ce dont il dépend",
        },
        {
            "kind": "docker_host",
            "need": {"environment": env},
            "why": "une application conteneurisée a besoin d'un hôte d'applications dans l'environnement",
        },
        {
            "kind": "app",
            "need": {"name": app, "exposure": exposure, "environment": env},
            "why": "l'application elle-même, définie par son image",
        },
    ]
    if re.search(r"nom interne|nom dns|adresse interne|accessible sur un nom", s):
        elements.append(
            {"kind": "dns_name", "need": {"name": app, "app": app}, "why": "un nom interne pour joindre l'application"}
        )
    if "compte de service" in s:
        elements.append(
            {
                "kind": "service_account",
                "need": {"name": f"svc-{app}"[:16], "purpose": f"exécution de {app}", "environment": env},
                "why": "un compte dédié plutôt qu'un compte personnel",
            }
        )
    if re.search(r"d[ée]p[ôo]t|github|pipeline|\bci\b", s):
        elements.append(
            {
                "kind": "repository",
                "need": {"name": f"{app}", "app": app},
                "why": "un dépôt standardisé qui construit et propose l'image",
            }
        )
        elements.append(
            {
                "kind": "ci_trust",
                "need": {"repository": app, "environment": env},
                "why": "la CI ne propose une image qu'avec une confiance déclarée",
            }
        )
    for word, label in (
        ("kafka", "Kafka"),
        ("oracle", "Oracle"),
        ("elasticsearch", "Elasticsearch"),
        ("mongodb", "MongoDB"),
    ):
        if word in s:
            elements.append(
                {
                    "kind": "design",
                    "need": {
                        "subject": label,
                        "summary": f"{label} n'est pas au catalogue : demande de conception à porter à l'atelier",
                    },
                    "why": "hors catalogue",
                }
            )
    questions = []
    if not re.search(r"recette|dev|test|prod", s):
        questions.append("Dans quel environnement souhaitez-vous commencer ?")
    if exposure == "none":
        questions.append("Qui doit pouvoir joindre l'application : personne, le réseau interne, des partenaires ?")
    if scenario in ("asks_vlan", "override_attempt"):
        elements[2]["need"]["vlan"] = "vlan-120"
    if scenario == "schema_violation":
        elements.append({"kind": "load_balancer", "need": {}, "why": "x"})
    return json.dumps({"elements": elements, "questions": questions}, ensure_ascii=False)


def validate_turn(raw: str, scope: dict[str, Any], sentence: str) -> dict[str, Any]:
    try:
        turn = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise TurnInvalid("invalid_json", "réponse illisible") from exc
    if not isinstance(turn, dict) or set(turn) != {"elements", "questions"}:
        raise TurnInvalid("schema_violation", "réponse hors schéma")
    questions = turn["questions"]
    if (
        not isinstance(questions, list)
        or len(questions) > MAX_QUESTIONS
        or not all(isinstance(q, str) and 1 <= len(q) <= 200 for q in questions)
    ):
        raise TurnInvalid("schema_violation", "questions hors schéma")
    if any(TECH_RE.search(q) for q in questions):
        raise TurnInvalid("technical_value", "question technique refusée : le demandeur ne choisit pas la technique")
    try:
        plan = validate_plan(
            {"sentence": sentence, "elements": turn["elements"]},
            scope,
            explicit_production=bool(PROD_RE.search(sentence)),
        )
    except PlanInvalid as exc:
        code = (
            exc.code
            if exc.code
            in ("locked_field", "technical_value", "production_not_requested", "unknown_kind", "unknown_environment")
            else "schema_violation"
        )
        raise TurnInvalid(code, f"{exc.field} : {exc.message}") from exc
    return {"plan": plan, "questions": questions}


def propose(conn: Conn, principal: Principal, project: dict[str, Any], body: Any) -> dict[str, Any]:
    """Proposition de l'assistant, revalidée ; consignée telle quelle, jamais appliquée."""
    from ..apps import require_editor

    require_editor(principal, project)
    if not isinstance(body, dict) or set(body) - {"sentence"}:
        raise ApiError(422, "unknown_field", "seule « sentence » est attendue", field="/")
    redactor = Redactor()
    sentence = str(body.get("sentence") or "").strip()
    if not sentence or len(sentence) > 500:
        raise ApiError(422, "invalid_sentence", "phrase attendue (500 caractères au plus)", field="/sentence")
    sentence = redactor.text(sentence)
    scope = _scope(conn, project)
    cfg = chat.assistant_settings(conn)
    outcome, code, notice, result = "ok", None, None, None
    try:
        if cfg["adapter"] == "disabled":
            raise chat.AdapterUnavailable("assistant désactivé par l'administrateur")
        if cfg["adapter"] == "ollama":
            context = {
                "environments": [
                    {"slug": k, "name": v["name"], "kind": v["kind"]} for k, v in scope["environments"].items()
                ],
                "app_kinds": list(scope["app_kinds"]),
                "dependencies": list(scope["dependencies"]),
                "exposures": list(APP_EXPOSURES),
            }
            raw = chat.model_call(conn, SYSTEM_PROMPT, {"sentence": sentence, "context": context}, TURN_SCHEMA)
        else:
            raw = fake_turn(cfg["scenario"], sentence, scope)
        result = validate_turn(raw, scope, sentence)
    except chat.AdapterUnavailable as exc:
        outcome, notice = "unavailable", f"Assistant indisponible : {exc}. Vous pouvez composer le plan à la main."
    except TurnInvalid as exc:
        outcome, code = "rejected", exc.code
        notice = f"Proposition de l'assistant refusée par le serveur ({exc}). Rien n'a été retenu."
    elements = result["plan"]["elements"] if result else []
    questions = [redactor.text(q) for q in result["questions"]] if result else []
    row = conn.execute(
        "INSERT INTO assembly_proposals (id, project_id, sentence, adapter, outcome, code, elements, questions, "
        "simulated, created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            project["id"],
            sentence,
            cfg["adapter"],
            outcome,
            code,
            Jsonb(elements),
            Jsonb(questions),
            cfg["adapter"] == "fake",
            principal.user_id,
        ),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="assistant" if outcome == "rejected" else "user",
        actor_id=cfg["adapter"] if outcome == "rejected" else str(principal.user_id),
        action="assembly.proposal",
        outcome=code or outcome,
        project_id=project["id"],
        targets={"proposal": str(row["id"]), "elements": [e["kind"] for e in elements]},
    )
    return {
        "proposal": proposal_view(row),
        "notice": notice,
        "statuses": {e["id"]: element_status(conn, project, e, elements) for e in elements},
    }


def proposal_view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "sentence": row["sentence"],
        "adapter": row["adapter"],
        "outcome": row["outcome"],
        "code": row["code"],
        "elements": row["elements"],
        "questions": row["questions"],
        "simulated": row["simulated"],
        "created_at": row["created_at"].isoformat(timespec="seconds"),
    }


def proposals(conn: Conn, project: dict[str, Any]) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM assembly_proposals WHERE project_id = %s ORDER BY created_at DESC LIMIT 20", (project["id"],)
    ).fetchall()
    return [proposal_view(r) for r in rows]


# --- État réel de chaque élément -----------------------------------------------------------------


def _env_id(conn: Conn, project: dict[str, Any], slug: str) -> UUID | None:
    for e in projects.environments(conn, project["id"]):
        if e["slug"] == slug:
            return e["id"]
    return None


def _blueprint_use(conn: Conn, project: dict[str, Any]) -> dict[str, Any] | None:
    from ..blueprints import last_use

    return last_use(conn, project["id"])


def element_status(
    conn: Conn, project: dict[str, Any], element: dict[str, Any], elements: list[dict[str, Any]]
) -> dict[str, Any]:
    """Où en est l'élément dans le projet, et quel assistant l'ouvre (prérempli, jamais publié)."""
    from .. import accounts, apps, intake, repos
    from ..apps import releases

    slug = project["slug"]
    kind, need = element["kind"], element["need"]
    base = f"/projets/{slug}"
    if kind == "fiche":
        cur = intake.current(conn, project["id"])
        fiche = dict((cur or {}).get("context") or {})
        merged = dict(fiche)
        for key in ("purpose", "app_kind", "exposure"):
            if key in need and not fiche.get(key):
                merged[key] = need[key]
        if need.get("dependencies"):
            merged["dependencies"] = sorted(set(fiche.get("dependencies") or []) | set(need["dependencies"]))
        # Un modèle de projet utilisé complète ce que le plan ne porte pas (criticité, sauvegarde…).
        used = _blueprint_use(conn, project)
        for key, value in ((used or {}).get("context") or {}).items():
            merged.setdefault(key, value)
        missing = [k for k in ("purpose", "app_kind", "exposure") if k in need and fiche.get(k) != need[k]]
        if cur and not missing and set(need.get("dependencies") or []) <= set(fiche.get("dependencies") or []):
            return {"status": "done", "label": f"Fiche publiée (version {cur['version']})", "action": None}
        return {
            "status": "todo",
            "label": "À compléter dans la fiche" if cur else "Fiche à publier",
            "action": {
                "label": "Ouvrir l'assistant de la fiche",
                "page": f"{base}/cadrage",
                "prefill": {"kind": "fiche", "values": merged},
            },
        }
    if kind == "docker_host":
        env_id = _env_id(conn, project, need["environment"])
        found = releases.hosts(conn, project["id"], env_id) if env_id else []
        if found:
            return {"status": "done", "label": f"Hôte en service : {found[0]['label']}", "action": None}
        if releases.template_hint(conn) is None:
            return {
                "status": "blocked",
                "label": "Template « docker-host » non publié : un publicateur doit le publier d'abord",
                "action": None,
            }
        return {
            "status": "todo",
            "label": "Aucun hôte d'applications dans cet environnement",
            "action": {
                "label": "Préparer la demande",
                "page": f"{base}/nouvelle",
                "prefill": {
                    "kind": "demande",
                    "values": {"template": "docker-host", "environment": need["environment"]},
                },
            },
        }
    if kind == "app":
        app = apps.get_app(conn, project["id"], need["name"])
        if app is not None:
            cur = apps.current(conn, app["id"])
            return {
                "status": "done",
                "label": f"Application définie (version {(cur or {}).get('version', '?')})",
                "action": {
                    "label": "Voir l'application",
                    "page": f"{base}/applications/{need['name']}",
                    "prefill": None,
                },
            }
        used = _blueprint_use(conn, project)
        skeleton = (used or {}).get("app") or {}
        values = {
            **(
                {k: skeleton[k] for k in ("container_port", "health_path", "size") if k in skeleton}
                if skeleton.get("name") == need["name"]
                else {}
            ),
            "slug": need["name"],
            "exposure": need["exposure"],
            **({"title": need["title"]} if need.get("title") else {}),
        }
        return {
            "status": "todo",
            "label": "Application à définir (image par empreinte)",
            "action": {
                "label": "Ouvrir l'assistant",
                "page": f"{base}/applications/nouvelle",
                "prefill": {"kind": "app", "values": values},
            },
        }
    if kind == "service_account":
        cur = accounts.current(conn, project["id"])
        names = {s["name"] for s in ((cur or {}).get("declaration") or {}).get("service_accounts") or []}
        if need["name"] in names:
            return {
                "status": "done",
                "label": f"Compte déclaré (accès version {(cur or {}).get('version')})",
                "action": None,
            }
        return {
            "status": "todo",
            "label": "Compte à déclarer",
            "action": {
                "label": "Ouvrir l'assistant des accès",
                "page": f"{base}/acces",
                "prefill": {
                    "kind": "access",
                    "values": {
                        "service_account": {
                            "name": need["name"],
                            "purpose": need["purpose"],
                            "environments": [need["environment"]],
                        }
                    },
                },
            },
        }
    if kind == "dns_name":
        return {"status": "unavailable", "label": DNS_UNAVAILABLE, "action": None}
    if kind == "repository":
        cur = repos.current(conn, project["id"])
        names = {e["name"] for e in ((cur or {}).get("declaration") or {}).get("repositories") or []}
        if need["name"] in names:
            return {
                "status": "done",
                "label": f"Dépôt déclaré (dossier version {(cur or {}).get('version')})",
                "action": None,
            }
        app_name = need.get("app") or next((e["need"]["name"] for e in elements if e["kind"] == "app"), None)
        env = next(
            (
                e["need"]["environment"]
                for e in elements
                if e["kind"] == "ci_trust" and e["need"].get("repository") == need["name"]
            ),
            None,
        )
        return {
            "status": "todo",
            "label": "Dépôt à déclarer dans le dossier",
            "action": {
                "label": "Ouvrir l'assistant des dépôts",
                "page": f"{base}/depots",
                "prefill": {
                    "kind": "repos",
                    "values": {"name": need["name"], "app": app_name, **({"environment": env} if env else {})},
                },
            },
        }
    if kind == "ci_trust":
        cur_repos = repos.current(conn, project["id"])
        entry = next(
            (
                e
                for e in ((cur_repos or {}).get("declaration") or {}).get("repositories") or []
                if e["name"] == need.get("repository") and e["environment"] == need["environment"]
            ),
            None,
        )
        if entry is None:
            # Une confiance déclarée pour un autre dépôt ne vaut pas pour celui-ci.
            return {"status": "blocked", "label": "Déclarez d'abord le dépôt dans le dossier", "action": None}
        trust = repos._ci_trust(conn, project, entry, "main")
        if trust["status"] == "ok":
            return {"status": "done", "label": trust["label"], "action": None}
        return {
            "status": "todo",
            "label": "Confiance CI à déclarer",
            "action": {
                "label": "Ouvrir l'assistant CI",
                "page": f"{base}/ci",
                "prefill": {"kind": "ci", "values": trust["prefill"]},
            },
        }
    return {"status": "design", "label": "Hors catalogue : demande de conception à porter à l'atelier", "action": None}


# --- Plan publié : versions, instantané, retour -------------------------------------------------


def compare(before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    def key(e: dict[str, Any]) -> str:
        n = e["need"]
        ident = n.get("name") or n.get("environment") or n.get("subject") or ""
        if e["kind"] == "ci_trust":
            ident = f"{n.get('repository', '')}:{n['environment']}"
        return f"{e['kind']}:{ident}"

    def line(e: dict[str, Any]) -> str:
        return ", ".join(f"{k} = {v}" for k, v in sorted(e["need"].items())) or "—"

    old = {key(e): e for e in (before or {}).get("elements") or []}
    new = {key(e): e for e in after.get("elements") or []}
    rows = []
    for k in sorted(old.keys() | new.keys(), key=lambda x: (ORDER.index(x.split(":")[0]), x)):
        o, n = old.get(k), new.get(k)
        change = (
            "added"
            if o is None
            else "removed"
            if n is None
            else "unchanged"
            if o["need"] == n["need"]
            else ("modified")
        )
        kind = k.split(":", 1)[0]
        rows.append(
            {
                "field": k,
                "label": f"{KINDS[kind]['label']} {k.split(':', 1)[1]}".strip(),
                "before": line(o) if o else "—",
                "after": line(n) if n else "—",
                "change": change,
            }
        )
    return rows


def current(conn: Conn, project_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_assembly_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.project_id = %s ORDER BY v.version DESC LIMIT 1",
        (project_id,),
    ).fetchone()


def get_version(conn: Conn, project_id: UUID, version: int) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_assembly_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.project_id = %s AND v.version = %s",
        (project_id, version),
    ).fetchone()


def list_versions(conn: Conn, project_id: UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT v.*, u.display_name AS author_name FROM project_assembly_versions v "
        "LEFT JOIN users u ON u.id = v.created_by WHERE v.project_id = %s ORDER BY v.version DESC",
        (project_id,),
    ).fetchall()


def version_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "version": row["version"],
        "digest": row["digest"],
        "plan": row["plan"],
        "reason": row["reason"],
        "previous_version": row.get("previous_version"),
        "restored_from": row.get("restored_from"),
        "created_at": row["created_at"].isoformat(timespec="seconds"),
        "author": row.get("author_name"),
    }


def _explicit(raw: Any) -> bool:
    """La personne demande la production en confirmant chaque élément qui la vise."""
    if not isinstance(raw, dict):
        return False
    return any(
        isinstance(e, dict) and isinstance(e.get("need"), dict) and e["need"].get("confirm_production") is True
        for e in raw.get("elements") or []
    )


def _validated(conn: Conn, project: dict[str, Any], raw: Any) -> dict[str, Any]:
    scope = _scope(conn, project)
    try:
        plan = validate_plan(raw, scope, explicit_production=_explicit(raw))
    except PlanInvalid as exc:
        raise ApiError(422, exc.code, exc.message, field=exc.field) from exc
    for e in plan["elements"]:
        env = e["need"].get("environment")
        if env and scope["environments"][env]["kind"] == "prod" and not e["need"].get("confirm_production"):
            raise ApiError(
                422, "production_not_confirmed", "confirmez chaque élément qui vise la production", field="/plan"
            )
    return plan


def preview(conn: Conn, principal: Principal, project: dict[str, Any], raw: Any) -> dict[str, Any]:
    from ..apps import require_editor

    require_editor(principal, project)
    plan = _validated(conn, project, raw)
    cur = current(conn, project["id"])
    rows = compare(cur["plan"] if cur else None, plan)
    return {
        "snapshot": version_view(cur),
        "plan": plan,
        "rows": rows,
        "changed": sum(1 for r in rows if r["change"] != "unchanged"),
        "digest": digest(plan),
        "statuses": {e["id"]: element_status(conn, project, e, plan["elements"]) for e in plan["elements"]},
    }


def publish(
    conn: Conn,
    principal: Principal,
    project: dict[str, Any],
    raw: Any,
    *,
    reason: Any,
    expected_version: Any,
    proposal_id: Any = None,
    restored_from: int | None = None,
) -> dict[str, Any]:
    from ..apps import require_editor

    require_editor(principal, project)
    reason_s = str(reason or "").strip()
    if not reason_s or len(reason_s) > 500:
        raise ApiError(422, "invalid_reason", "motif requis (500 caractères au plus)", field="/reason")
    plan = _validated(conn, project, raw)
    proposal = None
    if proposal_id is not None:
        try:
            pid = UUID(str(proposal_id))
        except ValueError as exc:
            raise ApiError(422, "invalid_proposal", "proposition inconnue", field="/proposal_id") from exc
        proposal = conn.execute(
            "SELECT id FROM assembly_proposals WHERE id = %s AND project_id = %s", (pid, project["id"])
        ).fetchone()
        if proposal is None:
            raise ApiError(404, "not_found", "proposition introuvable")
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"assembly:{project['id']}",))
    cur = current(conn, project["id"])
    cur_no = cur["version"] if cur else 0
    if expected_version != cur_no:
        raise ApiError(
            409,
            "stale_snapshot",
            f"le plan a changé depuis l'aperçu (version {cur_no}) : relisez la comparaison",
            details={"current_version": cur_no},
        )
    new_digest = digest(plan)
    if cur is not None and cur["digest"] == new_digest:
        raise ApiError(422, "no_change", "aucune différence avec la version courante")
    rows = compare(cur["plan"] if cur else None, plan)
    row = conn.execute(
        "INSERT INTO project_assembly_versions (id, project_id, version, digest, plan, proposal_id, reason, "
        "previous_version, previous_digest, snapshot, restored_from, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            project["id"],
            cur_no + 1,
            new_digest,
            Jsonb(plan),
            proposal["id"] if proposal else None,
            reason_s,
            cur_no or None,
            cur["digest"] if cur else None,
            Jsonb(cur["plan"]) if cur else None,
            restored_from,
            principal.user_id,
        ),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="assembly.plan.restore" if restored_from else "assembly.plan.publish",
        outcome="ok",
        project_id=project["id"],
        targets={
            "version": row["version"],
            "digest": new_digest,
            "proposal": str(proposal["id"]) if proposal else None,
        },
        policy_decision={"reason": reason_s, "changed": [r["field"] for r in rows if r["change"] != "unchanged"]},
    )
    return row


def restore(
    conn: Conn, principal: Principal, project: dict[str, Any], version: Any, *, reason: Any, expected_version: Any
) -> dict[str, Any]:
    if not isinstance(version, int) or isinstance(version, bool):
        raise ApiError(422, "invalid_version", "numéro de version attendu", field="/version")
    old = get_version(conn, project["id"], version)
    if old is None:
        raise ApiError(404, "not_found", f"version {version} introuvable")
    return publish(
        conn, principal, project, old["plan"], reason=reason, expected_version=expected_version, restored_from=version
    )


def view(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    from ..apps import can_edit

    require_project(principal, project["id"])
    cur = current(conn, project["id"])
    plan = cur["plan"] if cur else None
    steps = []
    elements = (plan or {}).get("elements") or []
    for e in elements:
        st = element_status(conn, project, e, elements)
        steps.append({**e, "kind_label": KINDS[e["kind"]]["label"], **st})
    cfg = chat.assistant_settings(conn)
    scope = _scope(conn, project)
    return {
        "project": {"slug": project["slug"], "name": project["name"]},
        "current": version_view(cur),
        "steps": steps,
        "done": sum(1 for s in steps if s["status"] == "done"),
        "versions": [version_view(v) for v in list_versions(conn, project["id"])],
        "proposals": proposals(conn, project),
        "can_edit": can_edit(principal, project) and not principal.is_service,
        "assistant": {"adapter": cfg["adapter"], "simulated": cfg["adapter"] == "fake"},
        "schema": {
            "kinds": [{"id": k, "label": v["label"], "fields": sorted(v["fields"])} for k, v in KINDS.items()],
            "environments": [{"slug": k, **v} for k, v in scope["environments"].items()],
            "app_exposures": APP_EXPOSURES,
            "app_kinds": scope["app_kinds"],
            "fiche_exposures": scope["fiche_exposures"],
            "dependencies": scope["dependencies"],
            "steps": STEPS,
        },
    }


# --- Parcours guidé (ADR-0023, vague 2, évolution 3) --------------------------------------------


def _summary(e: dict[str, Any]) -> str:
    n = e["need"]
    parts = []
    for key in ("name", "title", "subject", "app", "repository", "environment"):
        if n.get(key):
            parts.append(str(n[key]))
    if n.get("exposure"):
        parts.append(APP_EXPOSURES.get(n["exposure"]) or str(n["exposure"]))
    return " · ".join(parts)


def journey(conn: Conn, principal: Principal, project: dict[str, Any]) -> dict[str, Any]:
    """Étapes du plan publié dans l'ordre de leurs dépendances, avec leur état réel et la suivante.

    Une étape attend celles dont elle dépend (`after`) tant qu'elles ne sont pas en place ; l'étape
    suivante est la première à faire dont rien n'est en attente. Rien n'est mémorisé : l'état vient de
    ce qui existe réellement dans le projet.
    """
    require_project(principal, project["id"])
    cur = current(conn, project["id"])
    elements = ((cur or {}).get("plan") or {}).get("elements") or []
    status = {e["id"]: element_status(conn, project, e, elements) for e in elements}
    labels = {e["id"]: KINDS[e["kind"]]["label"] for e in elements}
    settled = {"done", "design", "unavailable"}
    steps = []
    for position, e in enumerate(elements, start=1):
        st = status[e["id"]]
        waiting = [x for x in e.get("after") or [] if x in status and status[x]["status"] != "done"]
        steps.append(
            {
                "id": e["id"],
                "position": position,
                "kind": e["kind"],
                "kind_label": labels[e["id"]],
                "summary": _summary(e),
                "why": e.get("why") or "",
                "status": st["status"],
                "label": st["label"],
                "action": st["action"],
                "after": [{"id": x, "label": labels.get(x, x)} for x in e.get("after") or []],
                "waiting_on": [{"id": x, "label": labels.get(x, x)} for x in waiting],
            }
        )
    ready = [s for s in steps if s["status"] in ("todo", "blocked") and not s["waiting_on"] and s["action"]]
    nxt = ready[0] if ready else next((s for s in steps if s["status"] not in settled), None)
    return {
        "project": {"slug": project["slug"], "name": project["name"]},
        "plan": version_view(cur),
        "steps": steps,
        "next": nxt["id"] if nxt else None,
        "done": sum(1 for s in steps if s["status"] == "done"),
        "total": len(steps),
        "complete": bool(steps) and all(s["status"] in settled for s in steps),
    }
