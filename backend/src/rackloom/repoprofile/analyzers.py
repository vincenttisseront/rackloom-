"""Analyseurs déterministes des fichiers d'un dépôt (ADR-0022, DP03).

Ils lisent une liste fermée de fichiers (Dockerfile, Compose, `.env.example`, manifestes de
dépendances) et en tirent des *faits* : port d'écoute, chemin de santé, noms de variables et de
secrets, données conservées, dépendances, type d'application. Le contenu des fichiers est une donnée
non fiable (invariant 14) : il n'est jamais conservé, la valeur d'une variable n'est jamais lue, et
un réglage que Rackloom refuse (port publié, mode privilégié, socket du moteur) devient un fait
« ignoré » et ne sera jamais repris. Un fait n'est qu'une suggestion : l'humain le confirme.
"""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from typing import Any

import yaml

from ..apps import ENV_NAME_RE, HEALTH_RE, MOUNT_RE, RESERVED_MOUNTS, RESERVED_PREFIXES, SENSITIVE_RE

ALLOWED_FILES = (
    "Dockerfile",
    "Containerfile",
    "compose.yaml",
    "compose.yml",
    "docker-compose.yml",
    "docker-compose.yaml",
    ".env.example",
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "go.mod",
)
MAX_FILES = 10
MAX_BYTES = 64 * 1024
MAX_TOTAL = 256 * 1024

TARGETS = {"app": "Application", "fiche": "Fiche projet", "info": "Information"}
KIND_LABELS = {
    "container_port": "Port d'écoute de l'application",
    "health_path": "Chemin de santé",
    "env": "Variable de configuration",
    "secret": "Secret attendu",
    "volume": "Donnée conservée",
    "app_kind": "Type d'application",
    "dependency": "Dépendance",
    "runtime": "Environnement d'exécution",
    "root_user": "Utilisateur du conteneur",
    "ignored": "Réglage ignoré",
}
EXCLUSIVE = {"container_port", "health_path", "app_kind"}
APP_KIND_LABELS = {
    "web": "Application web",
    "api": "API",
    "worker": "Traitement en tâche de fond",
    "batch": "Traitement planifié",
    "static": "Site statique",
}
DEPENDENCY_LABELS = {
    "postgresql": "Base PostgreSQL",
    "mysql": "Base MySQL / MariaDB",
    "redis": "Cache Redis",
    "rabbitmq": "File de messages",
    "object_storage": "Stockage d'objets",
    "smtp": "Envoi de courriels",
    "directory": "Annuaire d'entreprise",
}

# Paquets et images connus : un nom de paquet ou d'image ne suffit pas à donner une adresse.
PACKAGE_DEPENDENCIES = {
    "postgresql": {
        "pg",
        "postgres",
        "psycopg",
        "psycopg2",
        "psycopg2-binary",
        "asyncpg",
        "github.com/lib/pq",
        "github.com/jackc/pgx/v5",
        "github.com/jackc/pgx/v4",
    },
    "mysql": {"mysql", "mysql2", "mysqlclient", "pymysql", "aiomysql", "mariadb", "github.com/go-sql-driver/mysql"},
    "redis": {"redis", "ioredis", "aioredis", "github.com/redis/go-redis/v9", "github.com/go-redis/redis/v8"},
    "rabbitmq": {"amqplib", "pika", "aio-pika", "github.com/rabbitmq/amqp091-go"},
    "object_storage": {"boto3", "minio", "@aws-sdk/client-s3", "aws-sdk", "github.com/minio/minio-go/v7"},
    "smtp": {"nodemailer", "aiosmtplib"},
    "directory": {"ldap3", "python-ldap", "ldapjs", "ldapts", "github.com/go-ldap/ldap/v3"},
}
IMAGE_DEPENDENCIES = {
    "postgres": "postgresql",
    "postgis/postgis": "postgresql",
    "mysql": "mysql",
    "mariadb": "mysql",
    "redis": "redis",
    "valkey/valkey": "redis",
    "rabbitmq": "rabbitmq",
    "minio/minio": "object_storage",
    "axllent/mailpit": "smtp",
    "mailhog/mailhog": "smtp",
    "osixia/openldap": "directory",
}
KIND_HINTS = {
    "api": {
        "fastapi",
        "express",
        "@nestjs/core",
        "koa",
        "fastify",
        "github.com/gin-gonic/gin",
        "github.com/labstack/echo/v4",
        "djangorestframework",
    },
    "web": {"next", "nuxt", "react-scripts", "vite", "@angular/core", "django", "flask", "@sveltejs/kit"},
    "worker": {"celery", "rq", "bullmq", "dramatiq", "arq"},
}
STATIC_BASES = ("nginx", "httpd", "caddy", "nginxinc/nginx-unprivileged")
_URL_PATH = re.compile(r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?::\d{1,5})?(/[^\s\"'|;&)]*)?")
_IMAGE_TEXT = re.compile(r"^[A-Za-z0-9._:/@${}-]{1,160}$")


class FilesInvalid(ValueError):
    def __init__(self, field: str, message: str, code: str = "invalid_value") -> None:
        super().__init__(message)
        self.field = field
        self.code = code


def check_files(raw: Any) -> list[dict[str, str]]:
    """Liste fermée de fichiers, bornés en nombre et en taille ; un fichier de secrets est refusé."""
    if not isinstance(raw, list) or not raw:
        raise FilesInvalid("/files", "au moins un fichier attendu", "missing_field")
    if len(raw) > MAX_FILES:
        raise FilesInvalid("/files", f"{MAX_FILES} fichiers au plus")
    out: list[dict[str, str]] = []
    total = 0
    for i, item in enumerate(raw):
        if not isinstance(item, dict) or set(item) != {"path", "content"}:
            raise FilesInvalid(f"/files/{i}", "fichier attendu : {path, content}")
        path, content = item["path"], item["content"]
        if path in (".env", ".env.local", ".env.production") or (isinstance(path, str) and path.endswith(".pem")):
            raise FilesInvalid(
                f"/files/{i}/path",
                "fichier de secrets refusé : collez .env.example (noms seulement), jamais un fichier de valeurs",
                "secret_file_refused",
            )
        if path not in ALLOWED_FILES:
            raise FilesInvalid(
                f"/files/{i}/path", f"fichier non lu par Rackloom (attendus : {', '.join(ALLOWED_FILES)})"
            )
        if any(f["path"] == path for f in out):
            raise FilesInvalid(f"/files/{i}/path", f"{path} fourni deux fois")
        if not isinstance(content, str) or "\x00" in content:
            raise FilesInvalid(f"/files/{i}/content", "texte attendu")
        size = len(content.encode("utf-8"))
        if size > MAX_BYTES:
            raise FilesInvalid(f"/files/{i}/content", f"{path} : {MAX_BYTES // 1024} Kio au plus")
        total += size
        if total > MAX_TOTAL:
            raise FilesInvalid("/files", f"{MAX_TOTAL // 1024} Kio au plus au total")
        out.append({"path": path, "content": content})
    return out


def file_rows(files: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Ce qui est conservé d'un fichier lu : son nom, sa taille et son empreinte, jamais son contenu."""
    return [
        {
            "path": f["path"],
            "bytes": len(f["content"].encode("utf-8")),
            "lines": f["content"].count("\n") + (0 if f["content"].endswith("\n") or not f["content"] else 1),
            "sha256": hashlib.sha256(f["content"].encode("utf-8")).hexdigest(),
        }
        for f in files
    ]


class _Facts:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self._seen: set[str] = set()

    def add(self, kind: str, value: Any, display: str, path: str, line: int | None, reason: str = "") -> None:
        key = f"{kind}:{json.dumps(value, sort_keys=True, ensure_ascii=False)}"
        if key in self._seen:
            for item in self.items:
                if item["key"] == key:
                    item["sources"].append({"path": path, "line": line})
            return
        self._seen.add(key)
        target = (
            "app"
            if kind in ("container_port", "health_path", "env", "secret", "volume")
            else "fiche"
            if kind in ("app_kind", "dependency")
            else "info"
        )
        self.items.append(
            {
                "key": key,
                "kind": kind,
                "kind_label": KIND_LABELS[kind],
                "target": target,
                "target_label": TARGETS[target],
                "value": value,
                "display": display[:160],
                "reason": reason[:200],
                "sources": [{"path": path, "line": line}],
                "selectable": target != "info",
            }
        )


def _line_of(content: str, needle: str) -> int | None:
    for n, line in enumerate(content.splitlines(), 1):
        if needle in line:
            return n
    return None


def _env_name(facts: _Facts, name: str, path: str, line: int | None) -> None:
    if not ENV_NAME_RE.match(name) or name.startswith(RESERVED_PREFIXES):
        facts.add(
            "ignored", f"variable:{name}"[:80], f"{name[:60]} : nom non repris (préfixe réservé ou format)", path, line
        )
        return
    if SENSITIVE_RE.search(name):
        facts.add("secret", name, name, path, line, "le nom ressemble à un secret : valeur scellée, jamais en clair")
    else:
        facts.add("env", name, name, path, line, "valeur à saisir dans Rackloom ; celle du fichier n'est pas lue")


def _volume(facts: _Facts, mount: str, name_hint: str | None, path: str, line: int | None) -> None:
    mount = mount.rstrip("/") or "/"
    if not MOUNT_RE.match(mount) or ".." in mount or mount in RESERVED_MOUNTS:
        facts.add(
            "ignored", f"volume:{mount}"[:80], f"{mount[:80]} : chemin réservé ou invalide, non repris", path, line
        )
        return
    base = (name_hint or mount.rsplit("/", 1)[-1]).lower()
    name = re.sub(r"[^a-z0-9-]+", "-", base).strip("-")[:31]
    if not name or not name[0].isalpha():
        name = "data"
    facts.add("volume", {"name": name, "mount_path": mount}, f"{name} → {mount}", path, line)


def _health(facts: _Facts, text: str, path: str, line: int | None) -> None:
    m = _URL_PATH.search(text)
    if m is None:
        return
    health = m.group(1) or "/"
    if HEALTH_RE.match(health) and ".." not in health:
        facts.add("health_path", health, health, path, line, "sonde de santé du fichier")


def _port(facts: _Facts, raw: Any, path: str, line: int | None) -> None:
    text = str(raw).strip()
    m = re.fullmatch(r"(\d{1,5})(?:/(?:tcp|udp))?", text)
    if m and 1 <= int(m.group(1)) <= 65535:
        port = int(m.group(1))
        facts.add("container_port", port, str(port), path, line)


def _dockerfile(facts: _Facts, path: str, content: str, state: dict[str, Any]) -> None:
    logical: list[tuple[int, str]] = []
    buf, start = "", 0
    for n, raw in enumerate(content.splitlines(), 1):
        stripped = raw.strip()
        if not buf and (not stripped or stripped.startswith("#")):
            continue
        if not buf:
            start = n
        if stripped.endswith("\\"):
            buf += stripped[:-1] + " "
            continue
        logical.append((start, buf + stripped))
        buf = ""
    if buf:
        logical.append((start, buf))
    user: tuple[int, str] | None = None
    base: tuple[int, str] | None = None
    for n, line in logical:
        parts = line.split(None, 1)
        op = parts[0].upper()
        arg = parts[1] if len(parts) > 1 else ""
        if op == "FROM":
            image = arg.split()[0] if arg.split() else ""
            if image and not image.startswith("--"):
                base = (n, image)
                user = None
        elif op == "EXPOSE":
            for token in arg.split():
                _port(facts, token, path, n)
        elif op == "HEALTHCHECK":
            _health(facts, arg, path, n)
        elif op == "USER":
            user = (n, arg.strip().split(":")[0])
        elif op == "VOLUME":
            arg = arg.strip()
            mounts: list[str] = []
            if arg.startswith("["):
                try:
                    parsed = json.loads(arg)
                    mounts = [str(m) for m in parsed if isinstance(m, str)]
                except ValueError:
                    mounts = []
            else:
                mounts = arg.split()
            for mount in mounts:
                _volume(facts, mount, None, path, n)
    if base is not None:
        image = base[1] if _IMAGE_TEXT.match(base[1]) else "(nom d'image illisible)"
        state["base_image"] = image
        facts.add("runtime", f"image:{image}", f"Image de base : {image}", path, base[0])
    if user is None or user[1] in ("root", "0", ""):
        facts.add(
            "root_user",
            "root",
            "Le conteneur tourne en root",
            path,
            user[0] if user else None,
            "Rackloom retire toutes les capacités ; un utilisateur non privilégié dans l'image reste préférable",
        )


def _compose(facts: _Facts, path: str, content: str, state: dict[str, Any]) -> None:
    try:
        doc = yaml.safe_load(content)
    except yaml.YAMLError:
        facts.add("ignored", f"compose:{path}", f"{path} : YAML illisible, non analysé", path, None)
        return
    services = (doc or {}).get("services") if isinstance(doc, dict) else None
    if not isinstance(services, dict) or not services:
        return
    main_name = next((n for n, s in services.items() if isinstance(s, dict) and s.get("build")), None)
    for name, svc in services.items():
        if not isinstance(svc, dict):
            continue
        image = str(svc.get("image") or "")
        repo = image.split("@")[0].rsplit(":", 1)[0] if ":" in image.split("/")[-1] else image.split("@")[0]
        repo = repo.removeprefix("docker.io/").removeprefix("library/")
        dep = IMAGE_DEPENDENCIES.get(repo)
        if dep and name != main_name:
            facts.add(
                "dependency",
                dep,
                DEPENDENCY_LABELS[dep],
                path,
                _line_of(content, f"{name}:"),
                f"service « {str(name)[:40]} » du fichier Compose",
            )
        elif main_name is None:
            main_name = str(name)
    svc = services.get(main_name) if main_name is not None else None
    if not isinstance(svc, dict):
        return
    for raw in svc.get("ports") or []:
        line = _line_of(content, str(raw)) if not isinstance(raw, dict) else _line_of(content, "ports:")
        if isinstance(raw, dict):
            if raw.get("target") is not None:
                _port(facts, raw["target"], path, line)
            published = raw.get("published") is not None
        else:
            text = str(raw).split("/")[0]
            _port(facts, text.rsplit(":", 1)[-1], path, line)
            published = ":" in text
        if published:
            facts.add(
                "ignored",
                f"published:{raw}"[:80],
                "Port publié sur l'hôte : ignoré (Rackloom n'en publie aucun)",
                path,
                line,
            )
    for raw in svc.get("expose") or []:
        _port(facts, raw, path, _line_of(content, str(raw)))
    env = svc.get("environment")
    names: list[str] = []
    if isinstance(env, dict):
        names = [str(k) for k in env]
    elif isinstance(env, list):
        names = [str(e).split("=", 1)[0] for e in env]
    for name in names:
        _env_name(facts, name.strip(), path, _line_of(content, name))
    check = svc.get("healthcheck")
    if isinstance(check, dict) and check.get("test") is not None:
        test = check["test"]
        _health(
            facts,
            " ".join(map(str, test)) if isinstance(test, list) else str(test),
            path,
            _line_of(content, "healthcheck"),
        )
    for raw in svc.get("volumes") or []:
        line = _line_of(content, str(raw)) if isinstance(raw, str) else _line_of(content, "volumes:")
        if isinstance(raw, dict):
            source, target = str(raw.get("source") or ""), str(raw.get("target") or "")
        else:
            bits = str(raw).split(":")
            source, target = (bits[0], bits[1]) if len(bits) >= 2 else ("", bits[0])
        if "docker.sock" in source or "docker.sock" in target:
            facts.add("ignored", "docker.sock", "Socket du moteur de conteneurs : refusé, jamais monté", path, line)
            continue
        named = source if source and not source.startswith((".", "/", "~", "$")) else None
        if target:
            _volume(facts, target, named, path, line)
    if svc.get("privileged"):
        facts.add(
            "ignored", "privileged", "Mode privilégié : refusé par Rackloom", path, _line_of(content, "privileged")
        )
    if svc.get("network_mode") == "host":
        facts.add(
            "ignored", "network_mode", "Réseau de l'hôte : refusé par Rackloom", path, _line_of(content, "network_mode")
        )
    if svc.get("cap_add"):
        facts.add(
            "ignored",
            "cap_add",
            "Capacités ajoutées : refusées (Rackloom les retire toutes)",
            path,
            _line_of(content, "cap_add"),
        )


def _env_example(facts: _Facts, path: str, content: str) -> None:
    for n, raw in enumerate(content.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name = line.split("=", 1)[0].removeprefix("export ").strip()
        _env_name(facts, name, path, n)


def _norm(name: str) -> str:
    return re.split(r"[\s<>=~!\[;@]", name.strip(), maxsplit=1)[0].lower()


def _packages(path: str, content: str) -> list[tuple[str, int | None]]:
    names: list[str] = []
    if path == "package.json":
        try:
            doc = json.loads(content)
        except ValueError:
            return []
        for key in ("dependencies", "devDependencies"):
            section = doc.get(key) if isinstance(doc, dict) else None
            if isinstance(section, dict):
                names += [str(k).lower() for k in section]
    elif path == "pyproject.toml":
        try:
            doc = tomllib.loads(content)
        except tomllib.TOMLDecodeError:
            return []
        names += [_norm(str(d)) for d in (doc.get("project") or {}).get("dependencies") or []]
        poetry = ((doc.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}
        names += [str(k).lower() for k in poetry if str(k).lower() != "python"]
    elif path == "requirements.txt":
        names += [
            _norm(line) for line in content.splitlines() if line.strip() and not line.strip().startswith(("#", "-"))
        ]
    elif path == "go.mod":
        for line in content.splitlines():
            bits = line.strip().removeprefix("require").strip().split()
            if bits and "/" in bits[0] and not bits[0].startswith(("module", "//")):
                names.append(bits[0].lower())
    return [(n, _line_of(content, n) if path != "go.mod" else _line_of(content, n)) for n in names if n]


RUNTIMES = {"package.json": "Node.js", "pyproject.toml": "Python", "requirements.txt": "Python", "go.mod": "Go"}


def analyze(files: list[dict[str, str]]) -> dict[str, Any]:
    """Faits tirés des fichiers, dans un ordre stable. Aucune entrée réseau, aucune exécution."""
    facts = _Facts()
    state: dict[str, Any] = {}
    packages: list[tuple[str, str, int | None]] = []
    order = {p: i for i, p in enumerate(ALLOWED_FILES)}
    for f in sorted(files, key=lambda f: order[f["path"]]):
        path, content = f["path"], f["content"]
        if path in ("Dockerfile", "Containerfile"):
            _dockerfile(facts, path, content, state)
        elif path in ("compose.yaml", "compose.yml", "docker-compose.yml", "docker-compose.yaml"):
            _compose(facts, path, content, state)
        elif path == ".env.example":
            _env_example(facts, path, content)
        else:
            found = _packages(path, content)
            if found or content.strip():
                facts.add("runtime", f"runtime:{RUNTIMES[path]}", RUNTIMES[path], path, None)
            packages += [(name, path, line) for name, line in found]
    names = {name for name, _p, _l in packages}
    for dep, known in PACKAGE_DEPENDENCIES.items():
        for name, path, line in packages:
            if name in known:
                facts.add("dependency", dep, DEPENDENCY_LABELS[dep], path, line, f"paquet « {name} »")
                break
    has_port = any(i["kind"] == "container_port" for i in facts.items)
    hint = None
    for kind in ("worker", "api", "web"):
        hit = sorted(names & KIND_HINTS[kind])
        if hit and (kind != "worker" or not has_port):
            hint = (kind, f"paquet « {hit[0]} »")
            break
    if hint is None:
        base = str(state.get("base_image") or "").split("@")[0].rsplit(":", 1)[0]
        if base in STATIC_BASES and not packages:
            hint = ("static", f"image de base {base} sans code applicatif")
        elif has_port:
            hint = ("web", "un port d'écoute est déclaré (déduction faible)")
    if hint is not None:
        source = next((p for n, p, _l in packages if hint[1].endswith(f"« {n} »")), "Dockerfile")
        facts.add("app_kind", hint[0], APP_KIND_LABELS[hint[0]], source, None, hint[1])
    items = facts.items
    rank = list(KIND_LABELS)
    items.sort(key=lambda i: (list(TARGETS).index(i["target"]), rank.index(i["kind"])))
    for n, item in enumerate(items, 1):
        item["id"] = f"f{n}"
        item.pop("key")
    # Premier fait d'un groupe exclusif : proposé coché, les autres décochés.
    seen: set[str] = set()
    for item in items:
        item["exclusive"] = item["kind"] in EXCLUSIVE
        item["preselected"] = item["selectable"] and not (item["exclusive"] and item["kind"] in seen)
        if item["exclusive"]:
            seen.add(item["kind"])
    return {"facts": items}


def suggest(facts: list[dict[str, Any]], selected: Any) -> dict[str, Any]:
    """Partie de définition d'application et de fiche tirée des faits confirmés par l'humain."""
    if not isinstance(selected, list) or not all(isinstance(s, str) for s in selected):
        raise FilesInvalid("/facts", "liste d'identifiants de faits attendue")
    by_id = {f["id"]: f for f in facts}
    unknown = [s for s in selected if s not in by_id]
    if unknown:
        raise FilesInvalid("/facts", f"fait inconnu : {unknown[0]}", "unknown_fact")
    chosen = [by_id[s] for s in dict.fromkeys(selected)]
    if any(not f["selectable"] for f in chosen):
        raise FilesInvalid("/facts", "un fait d'information ne se reprend pas", "not_selectable")
    for kind in EXCLUSIVE:
        if sum(1 for f in chosen if f["kind"] == kind) > 1:
            raise FilesInvalid("/facts", f"{KIND_LABELS[kind]} : une seule valeur", "conflicting_facts")
    app: dict[str, Any] = {}
    fiche: dict[str, Any] = {}
    for f in chosen:
        if f["kind"] in ("container_port", "health_path"):
            app[f["kind"]] = f["value"]
        elif f["kind"] == "env":
            app.setdefault("env", []).append({"name": f["value"], "value": ""})
        elif f["kind"] == "secret":
            app.setdefault("secrets", []).append(f["value"])
        elif f["kind"] == "volume":
            if all(v["name"] != f["value"]["name"] for v in app.get("volumes", [])):
                app.setdefault("volumes", []).append(dict(f["value"]))
        elif f["kind"] == "app_kind":
            fiche["app_kind"] = f["value"]
        elif f["kind"] == "dependency":
            fiche.setdefault("dependencies", []).append(f["value"])
    for key in ("env", "secrets", "volumes"):
        if key in app:
            app[key] = app[key][: {"env": 30, "secrets": 10, "volumes": 5}[key]]
    return {"app": app, "fiche": fiche}
