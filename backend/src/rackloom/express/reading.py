"""Étape 1 du parcours express : comprendre la phrase sans rien inventer.

Lecture déterministe, sans modèle : la phrase est rapprochée des seuls objets que Rackloom connaît et que la
personne peut voir (projets, environnements, applications et leurs versions publiées, VM d'applications
existantes, dépôts déclarés). Chaque information est rangée sous son origine réelle :

- « Fourni dans votre demande » : la phrase nomme un objet que Rackloom retrouve, et un seul ;
- « Connu par Rackloom » : un fait enregistré (la VM où l'application est en service, le demandeur…) ;
- « Proposé, à confirmer » : une déduction (la dernière version publiée pour « la nouvelle version »…),
  jamais appliquée tant que la personne ne l'a pas confirmée ;
- « Choisi par vous » : la réponse de la personne à une question de l'étape 3 ;
- « Manquant » : rien de vérifiable ; une question est posée.

Une adresse, un chemin, une URL, un identifiant ou un secret écrits dans la phrase ne sont jamais repris ;
la lecture le signale. Fonction pure : elle ne lit ni n'écrit la base.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

EXPLICIT = "explicit"
KNOWN = "known"
PROPOSED = "proposed"
CHOSEN = "chosen"
MISSING = "missing"
ORIGIN_LABELS = {
    EXPLICIT: "Fourni dans votre demande",
    KNOWN: "Connu par Rackloom",
    PROPOSED: "Proposé, à confirmer",
    CHOSEN: "Choisi par vous",
    MISSING: "Manquant",
}
FIELD_LABELS = {
    "project": "Projet",
    "application": "Application",
    "source": "Dépôt ou source",
    "version": "Version souhaitée",
    "environment": "Environnement",
    "host": "VM cible",
    "moment": "Moment souhaité",
    "requester": "Demandeur",
}
MOMENT_LABELS = {
    "asap": "Dès l'approbation, dans la fenêtre de changement de l'environnement",
    "not_before": "Pas avant l'heure choisie",
}
MAX_TEXT = 500

STOPWORDS = {
    "les",
    "des",
    "une",
    "sur",
    "pour",
    "par",
    "dans",
    "avec",
    "son",
    "ses",
    "mon",
    "mes",
    "ton",
    "notre",
    "nos",
    "votre",
    "vos",
    "leur",
    "aux",
    "qui",
    "que",
    "est",
    "deja",
    "the",
    "and",
    "app",
    "application",
    "applications",
    "projet",
    "service",
    "equipe",
    "version",
    "nouvelle",
    "derniere",
    "vm",
    "machine",
    "serveur",
    "hote",
    "environnement",
    "env",
    "deploie",
    "deployer",
    "deploiement",
    "livrer",
    "livraison",
    "utilisee",
    "utilise",
}
ENV_SYNONYMS = {
    "dev": {"dev", "developpement", "development", "devel"},
    "test": {"test", "tests", "recette", "qualif", "qualification", "integration"},
    "staging": {"staging", "preprod", "preproduction", "pre", "prepro"},
    "prod": {"prod", "production"},
}
ASAP_RE = re.compile(r"\b(maintenant|des que possible|au plus vite|tout de suite|immediatement|asap|aujourd hui)\b")
LATER_RE = re.compile(
    r"\b(demain|ce soir|cette nuit|cet apres midi|ce matin|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|"
    r"semaine prochaine|\d{1,2} ?h(?: ?\d{2})?|\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?)\b"
)
VERSION_NUM_RE = re.compile(r"\b(?:version|v)\s*(\d{1,4})\b(?![.,]\d)")
SEMVER_RE = re.compile(r"\b(?:version\s*|v)?(\d+\.\d+(?:\.\d+)?)\b")
LATEST_RE = re.compile(
    r"\b(?:nouvelle|derniere|plus recente) version\b|\blatest\b|\bversion (?:la plus recente|a jour)\b"
)
ALREADY_RE = re.compile(r"\b(deja|existante?|actuelle?|habituelle?|meme|en place|en service|utilisee?)\b")
CREATE_RE = re.compile(
    r"\b(cree|creer|creation|provisionne\w*|installe\w*|monte\w*)\b.{0,30}\b(vm|machine|serveur|hote)s?\b"
    r"|\bnouvel(?:le)? (vm|machine|serveur|hote)\b"
)
PROD_RE = re.compile(r"\b(prod|production)\b")

# Ce qui ressemble à une valeur technique ou à un secret : jamais repris, toujours signalé.
SECRET_RES = [
    re.compile(r"(mot de passe|password|passwd|mdp|token|jeton|secret|api[ _-]?key|cle privee)\s*[:=]\s*\S+", re.I),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\$ANSIBLE_VAULT"),
    re.compile(r"\b[A-Za-z0-9+/_-]{40,}={0,2}"),
]
TECHNICAL_RES = {
    "address": re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?:/\d{1,2})?\b|\b[0-9a-f]{0,4}(?::[0-9a-f]{0,4}){2,7}\b", re.I),
    "url": re.compile(r"\b[a-z][a-z0-9+.-]*://\S+", re.I),
    "path": re.compile(r"(?:^|\s)(?:~|\.{0,2})/[\w.-]+(?:/[\w.-]*)*"),
    "hostname": re.compile(r"\b[a-z0-9-]+\.[a-z0-9-]+\.[a-z]{2,}\b", re.I),
    "port": re.compile(r"(?:\bport\s*\d{2,5}\b|:\d{2,5}\b)", re.I),
}
TECHNICAL_LABELS = {
    "address": "une adresse",
    "url": "une URL",
    "path": "un chemin",
    "hostname": "un nom d'hôte",
    "port": "un port",
}


def normalize(text: str) -> str:
    """Minuscules, sans accents ni ponctuation : la forme sur laquelle la lecture rapproche les mots."""
    flat = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()
    return " ".join(re.findall(r"[a-z0-9]+", flat))


def _words(label: str | None) -> set[str]:
    out = set()
    for w in normalize(label or "").split():
        if len(w) >= 3 and w not in STOPWORDS and not w.isdigit():
            out.add(w)
    return out


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 4 and word.endswith("s") else word


def _score(text_words: set[str], *labels: str | None) -> int:
    stems = {_stem(w) for w in text_words}
    found = set()
    for label in labels:
        for w in _words(label):
            if w in text_words or _stem(w) in stems:
                found.add(w)
    return len(found)


def _best(text_words: set[str], items: list[dict[str, Any]], labels: Any) -> list[dict[str, Any]]:
    """Objets les plus cités par la phrase (vide si aucun n'est cité)."""
    scored = [(_score(text_words, *labels(i)), i) for i in items]
    top = max((s for s, _ in scored), default=0)
    return [i for s, i in scored if s and s == top]


def scan(text: str) -> dict[str, Any]:
    """Secrets et valeurs techniques présents dans la phrase. Les valeurs elles-mêmes ne sont jamais rendues."""
    secret = any(r.search(text) for r in SECRET_RES)
    technical = [k for k, r in TECHNICAL_RES.items() if r.search(text)]
    warnings = []
    if secret:
        warnings.append(
            {
                "code": "secret_in_text",
                "message": (
                    "Votre demande semble contenir un secret. Il n'est ni conservé, ni transmis, ni affiché ; "
                    "retirez-le de la phrase. Un secret se déclare et se scelle sur la page de l'application, "
                    "jamais dans une demande."
                ),
            }
        )
    if technical:
        kinds = ", ".join(TECHNICAL_LABELS[k] for k in technical)
        warnings.append(
            {
                "code": "technical_value_ignored",
                "message": (
                    f"Votre demande contient {kinds}. Rackloom ne reprend aucune valeur technique écrite dans "
                    "une demande : il retrouve la cible et la version dans ses sources vérifiées."
                ),
            }
        )
    return {"secret": secret, "technical": technical, "warnings": warnings}


def _field(fid: str, value: Any, display: str | None, origin: str, note: str | None = None) -> dict[str, Any]:
    return {
        "id": fid,
        "label": FIELD_LABELS[fid],
        "value": value,
        "display": display,
        "origin": origin,
        "origin_label": ORIGIN_LABELS[origin],
        "note": note,
    }


def _question(
    fid: str,
    text: str,
    choices: list[dict[str, Any]],
    proposed: Any = None,
    note: str | None = None,
    kind: str = "choice",
) -> dict[str, Any]:
    return {
        "field": fid,
        "label": FIELD_LABELS[fid],
        "text": text,
        "kind": kind,
        "choices": choices,
        "proposed": proposed,
        "note": note,
    }


def read(text: str, catalog: dict[str, Any], selection: dict[str, Any] | None = None) -> dict[str, Any]:
    """Reformulation de la phrase et sélection effective.

    `catalog` : ce que la personne peut voir (voir `checks.catalog`). `selection` : les choix de la personne
    (étape 3) ; un choix l'emporte toujours sur la lecture. Une proposition n'entre dans la sélection
    effective qu'une fois choisie."""
    sel = dict(selection or {})
    norm = normalize(text[:MAX_TEXT])
    tw = set(norm.split())
    fields: dict[str, dict[str, Any]] = {}
    questions: list[dict[str, Any]] = []
    incoherences: list[dict[str, Any]] = []
    effective: dict[str, Any] = {}
    found = scan(text)

    if CREATE_RE.search(norm):
        incoherences.append(
            {
                "code": "machine_creation",
                "message": (
                    "Votre demande parle de créer une machine. Ce parcours déploie une application sur une VM "
                    "qui existe déjà et ne crée aucune VM : pour une nouvelle machine, préparez une demande de "
                    "création depuis le projet."
                ),
            }
        )

    # Projet.
    projects = [p for p in catalog["projects"] if not p.get("closed")]
    by_slug = {p["slug"]: p for p in catalog["projects"]}
    project = None
    if sel.get("project"):
        project = by_slug.get(str(sel["project"]))
        if project is not None:
            fields["project"] = _field("project", project["slug"], project["name"], CHOSEN)
    if project is None:
        named = _best(tw, projects, lambda p: (p["name"], p["slug"], p.get("code")))
        via_app = [p for p in projects if any(_score(tw, a["slug"], a.get("title")) for a in p["apps"])]
        closed = [p for p in catalog["projects"] if p.get("closed") and _score(tw, p["name"], p["slug"])]
        if closed and not named:
            incoherences.append(
                {
                    "code": "project_closed",
                    "message": f"Le projet « {closed[0]['name']} » est clos : aucune demande ne peut y être ouverte.",
                }
            )
        if len(named) == 1:
            project = named[0]
            fields["project"] = _field("project", project["slug"], project["name"], EXPLICIT)
        elif not named and len(via_app) == 1:
            project = via_app[0]
            fields["project"] = _field(
                "project", project["slug"], project["name"], KNOWN, "Seul projet où l'application citée est définie."
            )
        elif not named and not via_app and len(projects) == 1:
            project = projects[0]
            fields["project"] = _field(
                "project", project["slug"], project["name"], KNOWN, "Seul projet ouvert auquel vous avez accès."
            )
        else:
            pool = named or via_app or projects
            fields["project"] = _field(
                "project",
                None,
                None,
                MISSING,
                "Plusieurs projets correspondent : choisissez." if len(pool) > 1 else None,
            )
            questions.append(
                _question("project", "Dans quel projet ?", [{"value": p["slug"], "label": p["name"]} for p in pool])
            )
    if project is not None:
        effective["project"] = project["slug"]

    apps: list[dict[str, Any]] = project["apps"] if project else []
    envs: list[dict[str, Any]] = project["environments"] if project else []

    # Application.
    app = None
    if sel.get("application"):
        app = next((a for a in apps if a["slug"] == sel["application"]), None)
        if app is not None:
            fields["application"] = _field("application", app["slug"], app.get("title") or app["slug"], CHOSEN)
    if app is None and project is not None:
        named = _best(tw, apps, lambda a: (a["slug"], a.get("title")))
        if len(named) == 1:
            app = named[0]
            fields["application"] = _field("application", app["slug"], app.get("title") or app["slug"], EXPLICIT)
        else:
            proposed = apps[0]["slug"] if not named and len(apps) == 1 else None
            pool = named or apps
            note = (
                "Aucune application n'est définie dans ce projet."
                if not apps
                else "Seule application définie dans le projet : confirmez-la."
                if proposed
                else "Plusieurs applications correspondent : choisissez."
                if len(pool) > 1
                else None
            )
            fields["application"] = _field(
                "application",
                proposed,
                apps[0].get("title") if proposed else None,
                PROPOSED if proposed else MISSING,
                note,
            )
            if apps:
                questions.append(
                    _question(
                        "application",
                        "Quelle application ?",
                        [{"value": a["slug"], "label": a.get("title") or a["slug"]} for a in pool],
                        proposed=proposed,
                    )
                )
    elif project is None:
        fields["application"] = _field("application", None, None, MISSING, "Choisissez d'abord le projet.")
    if app is not None:
        effective["application"] = app["slug"]

    # Environnement.
    env = None
    if sel.get("environment"):
        env = next((e for e in envs if e["slug"] == sel["environment"]), None)
        if env is not None:
            fields["environment"] = _field("environment", env["slug"], env["name"], CHOSEN)
    if env is None and project is not None:
        named = [
            e
            for e in envs
            if _score(tw, e["name"], e["slug"])
            or (ENV_SYNONYMS.get(e["kind"], set()) & tw)
            or (normalize(e["slug"]) in tw)
        ]
        if len(named) == 1:
            env = named[0]
            fields["environment"] = _field("environment", env["slug"], env["name"], EXPLICIT)
        else:
            running = [e for e in envs if app and app["deployed"].get(e["slug"])]
            proposed = (
                running[0]["slug"] if not named and len(running) == 1 and not running[0]["is_production"] else None
            )
            pool = named or envs
            note = (
                "Plusieurs environnements correspondent : choisissez."
                if len(named) > 1
                else "Seul environnement où l'application est en service : confirmez-le."
                if proposed
                else None
            )
            fields["environment"] = _field(
                "environment",
                proposed,
                next((e["name"] for e in envs if e["slug"] == proposed), None),
                PROPOSED if proposed else MISSING,
                note,
            )
            questions.append(
                _question(
                    "environment",
                    "Dans quel environnement ?",
                    [
                        {"value": e["slug"], "label": e["name"] + (" (production)" if e["is_production"] else "")}
                        for e in pool
                    ],
                    proposed=proposed,
                    note="La production n'est jamais choisie par défaut.",
                )
            )
    elif project is None:
        fields["environment"] = _field("environment", None, None, MISSING, "Choisissez d'abord le projet.")
    if env is not None:
        effective["environment"] = env["slug"]
        if PROD_RE.search(norm) and not env["is_production"]:
            incoherences.append(
                {
                    "code": "production_mentioned",
                    "message": f"Votre demande cite la production, mais l'environnement retenu est "
                    f"« {env['name']} ». Vérifiez l'environnement.",
                }
            )

    # VM cible : une VM d'applications existante du projet dans cet environnement, jamais une autre.
    hosts: list[dict[str, Any]] = (project["hosts"].get(env["slug"]) or []) if project and env else []
    host = None
    if sel.get("host"):
        host = next((h for h in hosts if h["id"] == str(sel["host"])), None)
        if host is not None:
            fields["host"] = _field("host", host["id"], host["label"], CHOSEN)
    if host is None and env is not None:
        named = [h for h in hosts if any(normalize(n) and normalize(n) in norm for n in h["names"])]
        current = app["hosting"].get(env["slug"]) if app else None
        current_host = next((h for h in hosts if h["id"] == current), None)
        if len(named) == 1:
            host = named[0]
            fields["host"] = _field("host", host["id"], host["label"], EXPLICIT)
        elif not named and current_host is not None:
            host = current_host
            fields["host"] = _field(
                "host",
                host["id"],
                host["label"],
                KNOWN,
                "VM où cette application est en service dans cet environnement.",
            )
        else:
            pool = named or hosts
            proposed = hosts[0]["id"] if not named and len(hosts) == 1 else None
            note = (
                "Aucune VM d'applications n'existe dans cet environnement. Ce parcours ne crée pas de VM."
                if not hosts
                else "Seule VM d'applications de cet environnement : confirmez-la."
                if proposed
                else "Plusieurs VM correspondent : choisissez la cible."
            )
            fields["host"] = _field(
                "host", proposed, hosts[0]["label"] if proposed else None, PROPOSED if proposed else MISSING, note
            )
            if hosts:
                questions.append(
                    _question(
                        "host",
                        "Sur quelle VM ?",
                        [{"value": h["id"], "label": h["label"]} for h in pool],
                        proposed=proposed,
                        note="Seules les VM existantes du projet dans cet environnement sont proposées.",
                    )
                )
        if ALREADY_RE.search(norm) and current_host is None and hosts and app is not None:
            incoherences.append(
                {
                    "code": "not_running_here",
                    "message": "Votre demande parle d'une VM déjà utilisée, mais Rackloom n'a aucune "
                    "livraison de cette application en service dans cet environnement. "
                    "Choisissez la VM.",
                }
            )
    elif env is None:
        fields["host"] = _field("host", None, None, MISSING, "Choisissez d'abord l'environnement.")
    if host is not None:
        effective["host"] = host["id"]

    # Version : un numéro de version publiée de l'application, jamais une valeur inventée.
    versions: list[int] = app["versions"] if app else []
    in_service = app["deployed"].get(env["slug"]) if app and env else None
    version = None
    if sel.get("version") not in (None, ""):
        try:
            wanted = int(sel["version"])
        except (TypeError, ValueError):
            wanted = None
        if wanted in versions:
            version = wanted
            fields["version"] = _field("version", version, f"version {version}", CHOSEN)
    if version is None and app is not None:
        num = VERSION_NUM_RE.search(text.lower())
        semver = SEMVER_RE.search(text.lower())
        latest = versions[0] if versions else None
        proposed = None
        note = None
        if num and int(num.group(1)) in versions:
            version = int(num.group(1))
            fields["version"] = _field("version", version, f"version {version}", EXPLICIT)
        else:
            if num:
                incoherences.append(
                    {"code": "version_unknown", "message": f"L'application n'a pas de version {num.group(1)} publiée."}
                )
            elif semver:
                incoherences.append(
                    {
                        "code": "version_unknown",
                        "message": f"Rackloom ne connaît pas la version « {semver.group(1)} » : les "
                        "versions de l'application sont celles publiées dans Rackloom. "
                        "Choisissez-en une.",
                    }
                )
            elif LATEST_RE.search(norm) and latest is not None:
                proposed = latest
                note = "Dernière version publiée de l'application : confirmez-la."
                if in_service == latest:
                    incoherences.append(
                        {
                            "code": "already_running",
                            "message": f"La dernière version publiée ({latest}) est déjà en service "
                            "dans cet environnement : la livrer ne changerait rien.",
                        }
                    )
            fields["version"] = _field(
                "version",
                proposed,
                f"version {proposed}" if proposed else None,
                PROPOSED if proposed else MISSING,
                note,
            )
            questions.append(
                _question(
                    "version",
                    "Quelle version mettre en service ?",
                    [
                        {
                            "value": v,
                            "label": f"Version {v}"
                            + (" (en service)" if v == in_service else "")
                            + (" (dernière publiée)" if v == latest else ""),
                        }
                        for v in versions
                    ],
                    proposed=proposed,
                )
            )
    elif app is None:
        fields["version"] = _field("version", None, None, MISSING, "Choisissez d'abord l'application.")
    if version is not None:
        effective["version"] = version

    # Source : le dépôt déclaré dans le dossier de dépôts du projet pour cette application.
    repos = [r for r in (project["repos"] if project else []) if app and r["app"] == app["slug"]]
    if repos:
        cited = [
            r
            for r in repos
            if normalize(r["full_name"]) in norm
            or (app is not None and r["name"] != app["slug"] and normalize(r["name"]) in norm)
        ]
        repo = cited[0] if len(cited) == 1 else repos[0]
        fields["source"] = _field(
            "source",
            repo["full_name"],
            repo["full_name"],
            EXPLICIT if len(cited) == 1 else KNOWN,
            "Dépôt déclaré dans le dossier de dépôts du projet. Ce qui est déployé est la "
            "version publiée de l'application (image épinglée par empreinte).",
        )
    else:
        fields["source"] = _field(
            "source",
            None,
            None,
            MISSING,
            "Aucun dépôt déclaré pour cette application. Ce qui est déployé reste la version "
            "publiée de l'application (image épinglée par empreinte)."
            if app
            else None,
        )

    # Moment souhaité.
    if sel.get("moment") in MOMENT_LABELS:
        nb = sel.get("not_before") if sel["moment"] == "not_before" else None
        if sel["moment"] == "not_before" and not nb:
            fields["moment"] = _field("moment", None, None, MISSING, "Indiquez l'heure.")
        else:
            fields["moment"] = _field("moment", sel["moment"], MOMENT_LABELS[sel["moment"]], CHOSEN)
            effective["moment"] = sel["moment"]
            if nb:
                effective["not_before"] = nb
    else:
        asap = ASAP_RE.search(norm)
        later = LATER_RE.search(norm)
        if asap and not later:
            fields["moment"] = _field("moment", "asap", MOMENT_LABELS["asap"], EXPLICIT)
            effective["moment"] = "asap"
        else:
            proposed = None if later else "asap"
            note = (
                f"Vous avez écrit « {later.group(1)} » : choisissez l'heure exacte."
                if later
                else "Aucun moment indiqué : confirmez ou choisissez une heure."
            )
            fields["moment"] = _field(
                "moment", proposed, MOMENT_LABELS["asap"] if proposed else None, PROPOSED if proposed else MISSING, note
            )
            questions.append(
                _question(
                    "moment",
                    "Quand ?",
                    [{"value": k, "label": v} for k, v in MOMENT_LABELS.items()],
                    proposed=proposed,
                    kind="moment",
                    note="Le démarrage attend toujours l'approbation, la fenêtre de changement et la levée d'un gel.",
                )
            )

    fields["requester"] = _field(
        "requester", catalog["requester"], catalog["requester"], KNOWN, "La personne connectée."
    )
    order = ["application", "source", "version", "environment", "host", "moment", "requester", "project"]
    return {
        "fields": [fields[k] for k in order if k in fields],
        "questions": questions,
        "incoherences": incoherences,
        "warnings": found["warnings"],
        "has_secret": found["secret"],
        "machine_creation": any(i["code"] == "machine_creation" for i in incoherences),
        "effective": effective,
        "summary": _sentence(fields),
    }


def _sentence(fields: dict[str, dict[str, Any]]) -> str:
    """Reformulation en une phrase, avec seulement ce qui est établi (fourni, connu ou choisi)."""

    def val(k: str) -> str | None:
        f = fields.get(k)
        return f["display"] if f and f["origin"] in (EXPLICIT, KNOWN, CHOSEN) and f["display"] else None

    app, version, env, host = val("application"), val("version"), val("environment"), val("host")
    parts = [f"Déployer {app or 'une application à préciser'}"]
    parts.append(f"en {version}" if version else "dans une version à préciser")
    parts.append(f"sur la VM existante {host}" if host else "sur une VM existante à préciser")
    parts.append(f"de l'environnement {env}" if env else "dans un environnement à préciser")
    moment = fields.get("moment")
    if moment and moment["origin"] in (EXPLICIT, CHOSEN) and moment["value"] == "asap":
        parts.append("dès l'approbation")
    return " ".join(parts) + "."
