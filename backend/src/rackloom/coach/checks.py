"""Validation en direct des champs d'assistant (évolution n° 5), sans modèle.

Chaque type de champ a un contrôle déterministe qui renvoie un verdict lisible et, quand c'est sûr,
une correction proposée (« Mon Appli » → « mon-appli »). Les mêmes contrôles revalident les
suggestions de l'assistant (invariant 13). Ils ne remplacent pas la validation de publication de
chaque domaine, qui reste la seule à faire foi : ils évitent seulement d'attendre la dernière étape
pour découvrir une faute de frappe ou une valeur technique.

Une adresse IP, un VLAN ou un CIDR n'est jamais une saisie valable : Rackloom choisit la technique.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from datetime import date
from typing import Any

import yaml

from ..accounts import LEVELS, ROLES, SA_NAME_RE
from ..apps import (
    APP_SLUG_RE,
    ENV_NAME_RE,
    EXPOSURES,
    HEALTH_RE,
    IMAGE_RE,
    MOUNT_RE,
    RESERVED_MOUNTS,
    RESERVED_PREFIXES,
    SENSITIVE_RE,
    SIZES,
    VOLUME_RE,
)
from ..ci import REF_RE
from ..ci import REPO_RE as CI_REPO_RE
from ..intake import FIELDS as CONTEXT_FIELDS
from ..repos import NAME_RE as REPO_NAME_RE

Check = Callable[[Any, dict[str, Any]], dict[str, Any]]

IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b")
IPV6 = re.compile(r"\b(?:[0-9a-f]{1,4}:){3,7}[0-9a-f]{1,4}\b", re.IGNORECASE)
TECH_WORDS = re.compile(
    r"\b(vlan|cidr|subnet|sous-r[ée]seau|gateway|passerelle|datastore|portgroup|vcpu|domain-c\d+|vm-\d+|network-\d+)\b",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$")
REPOSITORY_URL_RE = re.compile(r"^https://[A-Za-z0-9.-]+/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?$")
DNS_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
DIGEST_RE = re.compile(r"@sha256:[0-9a-f]{64}$")


def technical(text: str) -> str | None:
    """Motif lisible si le texte contient une valeur technique, sinon None."""
    if IPV4.search(text) or IPV6.search(text):
        return "adresse IP : Rackloom choisit les adresses, décrivez plutôt qui doit joindre le service"
    m = TECH_WORDS.search(text)
    if m:
        return f"« {m.group(0)} » est un choix technique : Rackloom le déduit du besoin"
    return None


def slugify(value: str, limit: int = 31) -> str:
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    if text and not text[0].isalpha():
        text = f"a-{text}"
    return text[:limit].rstrip("-")


def _ok(value: Any, message: str = "valeur acceptée") -> dict[str, Any]:
    return {"ok": True, "code": None, "message": message, "value": value, "fix": None}


def _bad(code: str, message: str, fix: Any = None) -> dict[str, Any]:
    return {"ok": False, "code": code, "message": message, "value": None, "fix": fix}


def _text(limit: int) -> Check:
    def check(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(value, str) or not value.strip():
            return _bad("missing_field", "texte attendu")
        if len(value) > limit:
            return _bad("too_long", f"{limit} caractères au plus ({len(value)} saisis)", value[:limit])
        why = technical(value)
        if why:
            return _bad("technical_value", why)
        return _ok(value.strip())

    return check


def _enum(values: dict[str, str]) -> Check:
    def check(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
        if value in values:
            return _ok(value, values[value])
        if isinstance(value, str):
            low = value.strip().lower()
            for k, label in values.items():
                if low in (k, label.lower()):
                    return _bad("invalid_value", f"valeur attendue : {k}", k)
        return _bad("invalid_value", "valeur attendue : " + ", ".join(values))

    return check


def _multi(values: dict[str, str]) -> Check:
    one = _enum(values)

    def check(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
        items = value if isinstance(value, list) else [value]
        for item in items:
            r = one(item, ctx)
            if not r["ok"]:
                return r
        return _ok(items)

    return check


def _email(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, str) or not value.strip():
        return _bad("missing_field", "adresse e-mail attendue")
    v = value.strip()
    if EMAIL_RE.match(v):
        return _ok(v.lower()) if v != v.lower() else _ok(v)
    if " " in v and EMAIL_RE.match(v.replace(" ", "")):
        return _bad("invalid_value", "espaces dans l'adresse", v.replace(" ", "").lower())
    return _bad("invalid_value", "adresse e-mail attendue (nom@domaine.tld)")


def _date(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, str):
        return _bad("invalid_value", "date AAAA-MM-JJ attendue")
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", value.strip())
    if m:
        return _bad(
            "invalid_value", "format AAAA-MM-JJ attendu", f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
        )
    try:
        d = date.fromisoformat(value.strip())
    except ValueError:
        return _bad("invalid_value", "date AAAA-MM-JJ attendue")
    if d < date.today():
        return _bad("date_in_past", "date passée : une date de fin doit être à venir")
    return _ok(d.isoformat())


def _bool(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if isinstance(value, bool):
        return _ok(value, "oui" if value else "non")
    return _bad("invalid_value", "oui ou non attendu")


def _repository(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, str) or not value.strip():
        return _bad("missing_field", "adresse du dépôt attendue")
    v = value.strip()
    if v.startswith("git@"):
        host, _, path = v[4:].partition(":")
        return _bad("invalid_value", "adresse https attendue", f"https://{host}/{path.removesuffix('.git')}")
    if v.endswith(".git"):
        return _bad("invalid_value", "sans le suffixe .git", v.removesuffix(".git"))
    if IPV4.search(v):
        return _bad("technical_value", "dépôt désigné par son nom d'hôte, jamais par une adresse IP")
    if not REPOSITORY_URL_RE.match(v):
        return _bad("invalid_value", "adresse attendue : https://forge/propriétaire/dépôt")
    return _ok(v)


def _image(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, str) or not value.strip():
        return _bad("missing_field", "référence d'image attendue")
    v = value.strip()
    if "://" in v:
        return _bad("locked_field", "sans schéma : registre/chemin[:étiquette]@sha256:…", v.split("://", 1)[1])
    registry = v.split("/", 1)[0]
    if IPV4.search(registry) or registry.split(":")[0] == "localhost":
        return _bad("locked_field", "registre désigné par son nom, jamais par une adresse")
    if "@" not in v:
        return _bad(
            "image_not_pinned", "image non épinglée : ajoutez son empreinte @sha256:… (une étiquette peut changer)"
        )
    if not DIGEST_RE.search(v):
        return _bad("invalid_value", "empreinte attendue : @sha256: suivi de 64 caractères hexadécimaux")
    if not IMAGE_RE.match(v):
        return _bad("invalid_value", "référence attendue : registre/chemin[:étiquette]@sha256:<64 hex>")
    return _ok(v)


def _port(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if isinstance(value, str) and value.strip().isdigit():
        return _bad("invalid_value", "nombre attendu", int(value.strip()))
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 65535:
        return _bad("invalid_value", "port entre 1 et 65535 : celui où l'application écoute dans son conteneur")
    if value < 1024:
        return _ok(value, "port privilégié : l'image doit pouvoir écouter dessus sans être root")
    return _ok(value)


def _health(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, str) or not value:
        return _bad("missing_field", "chemin attendu, par exemple /health")
    v = value.strip()
    if v.startswith("http"):
        path = "/" + v.split("://", 1)[-1].split("/", 1)[-1] if "/" in v.split("://", 1)[-1] else "/"
        return _bad("invalid_value", "chemin seul, sans nom d'hôte", path)
    if not v.startswith("/"):
        return _bad("invalid_value", "le chemin commence par /", f"/{v}")
    if not HEALTH_RE.match(v) or ".." in v:
        return _bad("invalid_value", "lettres, chiffres, . _ ~ / - seulement")
    return _ok(v)


def _slug(regex: re.Pattern[str], limit: int, label: str) -> Check:
    def check(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(value, str) or not value:
            return _bad("missing_field", f"{label} attendu")
        if regex.match(value):
            return _ok(value)
        fix = slugify(value, limit)
        return _bad(
            "invalid_value", f"{label} en minuscules (lettres, chiffres, -), {limit} caractères au plus", fix or None
        )

    return check


def _env(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    envs = ctx.get("environments") or {}
    if value not in envs:
        return _bad("unknown_environment", "environnement du projet attendu : " + ", ".join(envs))
    if envs[value]["kind"] == "prod" and not ctx.get("explicit_production"):
        return _bad("production_not_requested", "la production se demande explicitement, jamais par défaut")
    return _ok(value, envs[value]["name"])


def _env_list(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, list):
        return _bad("invalid_value", "liste d'environnements attendue")
    for v in value:
        r = _env(v, ctx)
        if not r["ok"]:
            return r
    return _ok(value)


def _env_var(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, str) or not value:
        return _bad("missing_field", "nom de variable attendu")
    if SENSITIVE_RE.search(value):
        return _bad("secret_in_env", f"{value} ressemble à un secret : déclarez-le dans Secrets")
    if value.startswith(RESERVED_PREFIXES):
        return _bad("locked_field", f"préfixe réservé ({value.split('_')[0]}_)")
    if not ENV_NAME_RE.match(value):
        fix = re.sub(r"[^A-Z0-9_]", "_", value.upper())
        return _bad(
            "invalid_value", "nom en MAJUSCULES (lettres, chiffres, _)", fix if ENV_NAME_RE.match(fix) else None
        )
    return _ok(value)


def _env_value(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, str) or len(value) > 500 or "\n" in value:
        return _bad("invalid_value", "valeur sur une ligne, 500 caractères au plus")
    if IPV4.search(value):
        return _bad("locked_field", "adresse IP : déclarez la dépendance dans la fiche, Rackloom fournit les adresses")
    return _ok(value)


def _secret_name(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, str) or not value:
        return _bad("missing_field", "nom de secret attendu")
    if not ENV_NAME_RE.match(value) or value.startswith(RESERVED_PREFIXES):
        fix = re.sub(r"[^A-Z0-9_]", "_", value.upper())
        return _bad(
            "invalid_value", "nom en MAJUSCULES (lettres, chiffres, _)", fix if ENV_NAME_RE.match(fix) else None
        )
    return _ok(value, "nom seulement : la valeur se scelle à part et n'est jamais réaffichée")


def _volume(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if isinstance(value, dict):
        if set(value) != {"name", "mount_path"}:
            return _bad("locked_field", "donnée attendue : nom et répertoire seulement")
        name = value.get("name")
        if not isinstance(name, str) or not VOLUME_RE.match(name):
            return _bad("invalid_value", "nom court en minuscules (lettres, chiffres, -)")
        r = _volume(value.get("mount_path"), ctx)
        return _ok({"name": name, "mount_path": r["value"]}) if r["ok"] else r
    if not isinstance(value, str) or not value:
        return _bad("missing_field", "répertoire attendu, par exemple /data")
    v = value.strip().rstrip("/") or "/"
    if v in RESERVED_MOUNTS or ".." in v:
        return _bad("locked_field", f"{v} est un répertoire système, refusé")
    if not MOUNT_RE.match(v):
        return _bad("invalid_value", "chemin absolu dans le conteneur, par exemple /data")
    return _ok(v)


def _ci_repo(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, str) or not value:
        return _bad("missing_field", "dépôt attendu : propriétaire/nom")
    v = value.strip()
    if v.startswith("https://"):
        path = v.split("://", 1)[1].split("/", 1)[-1].removesuffix(".git").strip("/")
        return _bad("invalid_value", "le dépôt tel que la CI le nomme, sans l'adresse", path)
    if not CI_REPO_RE.match(v) or ".." in v:
        return _bad("invalid_value", "dépôt attendu : propriétaire/nom")
    return _ok(v)


def _ci_ref(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, str) or not value:
        return _bad("missing_field", "référence attendue")
    v = value.strip()
    if v in ("*", "refs/heads/*", "refs/tags/*", "refs/*"):
        return _bad("invalid_value", "jamais toutes les branches : une branche précise ou une famille d'étiquettes")
    if not v.startswith("refs/"):
        fix = f"refs/tags/{v}" if v.startswith("v") else f"refs/heads/{v}"
        return _bad("invalid_value", "référence complète attendue", fix)
    if not REF_RE.match(v) or "*" in v[:-1] or ".." in v:
        return _bad("invalid_value", "refs/heads/<branche> ou refs/tags/<préfixe>*")
    return _ok(v)


def _grant(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) - {"subject", "level", "environments"}:
        return _bad("locked_field", "accès attendu : qui, niveau et environnements seulement")
    subject = value.get("subject") or {}
    if not isinstance(subject, dict) or subject.get("kind") != "role" or subject.get("ref") not in ROLES:
        return _bad(
            "invalid_value", "l'assistant ne propose qu'un rôle du projet (opérateurs, approbateurs, auditeurs)"
        )
    if value.get("level") not in LEVELS:
        return _bad("invalid_value", "niveau attendu : lecture, exploitation ou administration")
    envs = value.get("environments") or []
    r = _env_list(envs, ctx)
    if not r["ok"]:
        return r
    return _ok(value)


def _service_account(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) - {"name", "purpose", "data_dir", "credential", "environments"}:
        return _bad("locked_field", "compte attendu : nom, usage, données, secret, environnements")
    name = value.get("name")
    if not isinstance(name, str) or not SA_NAME_RE.match(name):
        return _bad("invalid_value", "nom court en minuscules (lettres, chiffres, -), 2 à 16 caractères")
    r = _text(120)(value.get("purpose"), ctx)
    if not r["ok"]:
        return r
    r = _env_list(value.get("environments") or [], ctx)
    if not r["ok"]:
        return r
    for flag in ("data_dir", "credential"):
        if not isinstance(value.get(flag, False), bool):
            return _bad("invalid_value", "oui ou non attendu")
    return _ok(value)


def _yaml(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, str):
        return _bad("invalid_value", "texte YAML attendu")
    if "$ANSIBLE_VAULT" in value:
        return _bad("secret_file_refused", "chiffré Ansible Vault : les secrets ne vivent pas dans un rôle")
    if re.search(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", value):
        return _bad("secret_file_refused", "clé privée refusée")
    if "\t" in value.split("#", 1)[0]:
        line = next(i for i, ln in enumerate(value.splitlines(), 1) if "\t" in ln)
        return _bad(
            "invalid_yaml", f"ligne {line} : tabulation, le YAML n'accepte que des espaces", value.replace("\t", "  ")
        )
    try:
        list(yaml.safe_load_all(value))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"ligne {mark.line + 1}, colonne {mark.column + 1} : " if mark is not None else ""
        problem = getattr(exc, "problem", None) or "syntaxe invalide"
        return _bad("invalid_yaml", f"{where}{problem}")
    return _ok(value, "YAML lisible")


def _ip_refused(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    """Champ libre où quelqu'un pourrait coller une adresse : on refuse toujours, avec l'explication."""
    if isinstance(value, str) and (IPV4.search(value) or IPV6.search(value)):
        return _bad(
            "technical_value", "adresse IP : Rackloom choisit l'adresse (réservée dans l'IPAM), pas le demandeur"
        )
    return _text(200)(value, ctx)


def _deploy_sentence(value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    """Phrase du parcours « Déployer une application » : du besoin seulement, jamais de valeur technique."""
    from ..express.reading import scan

    if isinstance(value, str):
        found = scan(value)
        if found["secret"]:
            return _bad("technical_value", "un secret ne s’écrit jamais dans une demande")
        if found["technical"]:
            return _bad("technical_value", "valeur technique : Rackloom retrouve la cible et la version lui-même")
    return _text(500)(value, ctx)


_CTX = CONTEXT_FIELDS
KINDS: dict[str, Any] = {
    "deploy_sentence": _deploy_sentence,
    "text80": _text(80),
    "text120": _text(120),
    "text500": _text(500),
    "email": _email,
    "date": _date,
    "bool": _bool,
    "repository": _repository,
    "app_kind": _enum(_CTX["app_kind"]["values"]),
    "dependencies": _multi(_CTX["dependencies"]["values"]),
    "context_exposure": _enum(_CTX["exposure"]["values"]),
    "criticality": _enum(_CTX["criticality"]["values"]),
    "backup": _enum(_CTX["backup"]["values"]),
    "maintenance_window": _enum(_CTX["maintenance_window"]["values"]),
    "image": _image,
    "port": _port,
    "health_path": _health,
    "size": _enum(SIZES),
    "app_exposure": _enum(EXPOSURES),
    "app_name": _slug(APP_SLUG_RE, 31, "nom"),
    "dns_label": _slug(DNS_LABEL_RE, 63, "nom"),
    "sa_name": _slug(SA_NAME_RE, 16, "nom de compte"),
    "repo_name": _slug(REPO_NAME_RE, 100, "nom de dépôt"),
    "env_var": _env_var,
    "env_value": _env_value,
    "secret_name": _secret_name,
    "volume": _volume,
    "environment": _env,
    "environments": _env_list,
    "ci_repo": _ci_repo,
    "ci_ref": _ci_ref,
    "grant": _grant,
    "service_account": _service_account,
    "size_tier": _enum({"small": "Petite", "medium": "Moyenne", "large": "Grande"}),
    "quantity": lambda v, c: (
        _ok(v)
        if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 20
        else _bad("invalid_value", "nombre entre 1 et 20")
    ),
    "yaml": _yaml,
    "free_text": _ip_refused,
}

# Types que la WebUI peut demander à la volée (validation en direct). Les autres ne servent qu'à
# revalider les suggestions de l'assistant.
LIVE = tuple(k for k in KINDS if k not in ("grant", "service_account"))


def check(kind: str, value: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    fn = KINDS.get(kind)
    if fn is None:
        return _bad("unknown_kind", f"type de champ inconnu : {kind}")
    result: dict[str, Any] = fn(value, ctx)
    return result
