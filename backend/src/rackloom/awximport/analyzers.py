"""Analyse d'un rôle AWX à importer au catalogue (ADR-0022, vague 5, DP15 voie A).

Fonctions pures et déterministes : aucun modèle, aucun réseau, aucune base. Le contenu des fichiers n'est
jamais conservé ; un constat cite un fichier et une ligne. Un constat bloquant empêche le rendu du dossier :
le rôle doit être corrigé dans sa source, puis relu.
"""

from __future__ import annotations

import hashlib
import re
import shlex
from typing import Any

import yaml

MAX_FILES = 40
MAX_BYTES = 64 * 1024
MAX_TOTAL = 512 * 1024
PATH_RE = re.compile(r"^(tasks|handlers|defaults|vars|meta|templates|files)/[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+){0,2}$")
YAML_DIRS = ("tasks", "handlers", "defaults", "vars", "meta")
SECRET_RE = re.compile(r"(pass(word|wd)?|secret|token|private_key|api_key|credential)", re.I)
IPV4_RE = re.compile(r"(?<![\d.])((?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3})(?![\d.])")
NEUTRAL_ADDRESSES = {"0.0.0.0", "127.0.0.1", "255.255.255.255"}  # noqa: S104 — adresses neutres, pas une écoute
JINJA_VAR_RE = re.compile(r"(?:\{\{-?|\{%-?\s*(?:if|elif|for\s+\w+\s+in))\s*([A-Za-z_][A-Za-z0-9_]*)")
WHEN_VAR_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\b")

TASK_KEYWORDS = {
    "name",
    "when",
    "loop",
    "loop_control",
    "register",
    "notify",
    "become",
    "become_user",
    "become_method",
    "become_flags",
    "tags",
    "vars",
    "changed_when",
    "failed_when",
    "no_log",
    "ignore_errors",
    "args",
    "environment",
    "until",
    "retries",
    "delay",
    "listen",
    "check_mode",
    "diff",
    "block",
    "rescue",
    "always",
    "delegate_to",
    "delegate_facts",
    "run_once",
    "local_action",
    "timeout",
    "throttle",
    "any_errors_fatal",
    "module_defaults",
    "collections",
    "debugger",
    "connection",
    "remote_user",
    "port",
    "poll",
    "async",
    "ignore_unreachable",
    "with_items",
    "with_dict",
    "with_fileglob",
    "with_together",
    "with_nested",
    "with_sequence",
    "with_first_found",
    "with_list",
    "with_subelements",
    "hosts",
}
REFUSED_MODULES = {"raw", "script", "expect", "telnet"}
SHELL_MODULES = {"shell", "command"}
FETCH_MODULES = {"get_url", "uri", "unarchive", "git", "subversion"}
REPO_MODULES = {"apt_key", "apt_repository", "deb822_repository", "yum_repository", "rpm_key"}
ACCOUNT_MODULES = {"user", "group", "authorized_key"}
PACKAGE_MODULES = {"apt", "package", "dnf", "yum"}
SERVICE_MODULES = {"service", "systemd", "systemd_service"}
FILE_MODULES = {"template", "copy"}
INCLUDE_TASKS = {"include_tasks", "import_tasks", "include"}
INCLUDE_ROLES = {"include_role", "import_role"}
MAGIC_VARS = {
    "item",
    "inventory_hostname",
    "inventory_hostname_short",
    "hostvars",
    "groups",
    "group_names",
    "play_hosts",
    "role_path",
    "playbook_dir",
    "omit",
    "lookup",
    "query",
    "q",
    "range",
    "true",
    "false",
    "none",
    "True",
    "False",
    "None",
    "not",
    "and",
    "or",
    "is",
    "in",
    "defined",
    "undefined",
    "loop",
    "ansible_loop",
    "rackloom_params",
    "now",
    "environment",
    "role_name",
    "ansible_facts",
    "vars",
}
SEVERITY_LABELS = {"blocking": "Bloquant", "warning": "À revoir", "info": "Information"}

DEMO_PREFIX = "Export AWX de démonstration"


class FilesInvalid(Exception):
    def __init__(self, field: str, message: str, code: str = "invalid_files") -> None:
        super().__init__(message)
        self.field = field
        self.message = message
        self.code = code


class _LineLoader(yaml.SafeLoader):
    """Chargeur sûr qui note la ligne de chaque tâche ; les étiquettes Ansible restent du texte."""


def _mapping(loader: _LineLoader, node: yaml.MappingNode) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    out: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=True)
        out[key if isinstance(key, (str, int, float, bool)) or key is None else str(key)] = loader.construct_object(
            value_node, deep=True
        )
    out["__line__"] = node.start_mark.line + 1
    return out


def _unsafe(loader: _LineLoader, node: yaml.Node) -> Any:
    return loader.construct_scalar(node) if isinstance(node, yaml.ScalarNode) else None


_LineLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)
_LineLoader.add_constructor("!unsafe", _unsafe)


def _strip(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if k != "__line__"}
    if isinstance(value, list):
        return [_strip(v) for v in value]
    return value


def check_files(files: Any) -> list[dict[str, str]]:
    """Fichiers d'un rôle, contrôlés avant toute lecture. Rien n'est conservé hormis nom, taille et empreinte."""
    if not isinstance(files, list) or not files:
        raise FilesInvalid("/files", "au moins un fichier du rôle est attendu")
    if len(files) > MAX_FILES:
        raise FilesInvalid("/files", f"{MAX_FILES} fichiers au plus")
    seen: set[str] = set()
    total = 0
    out = []
    for i, f in enumerate(files):
        if not isinstance(f, dict) or set(f) - {"path", "content"}:
            raise FilesInvalid(f"/files/{i}", "chaque fichier a un chemin et un contenu, rien d'autre")
        path, content = f.get("path"), f.get("content")
        if not isinstance(path, str) or not PATH_RE.match(path) or ".." in path:
            raise FilesInvalid(
                f"/files/{i}/path", "chemin attendu sous tasks/, handlers/, defaults/, vars/, meta/, templates/, files/"
            )
        if path.endswith((".pem", ".key", ".p12", ".pfx")) or re.search(r"(^|/)id_(rsa|ed25519|ecdsa)", path):
            raise FilesInvalid(f"/files/{i}/path", "clé ou certificat privé refusé dans un rôle", "secret_file_refused")
        if path in seen:
            raise FilesInvalid(f"/files/{i}/path", f"{path} figure deux fois")
        seen.add(path)
        if not isinstance(content, str) or not content.strip():
            raise FilesInvalid(f"/files/{i}/content", f"{path} est vide")
        size = len(content.encode("utf-8"))
        if size > MAX_BYTES:
            raise FilesInvalid(f"/files/{i}/content", f"{path} dépasse {MAX_BYTES // 1024} Kio")
        total += size
        if "$ANSIBLE_VAULT" in content or re.search(r"!vault\b", content):
            raise FilesInvalid(
                f"/files/{i}/content",
                f"{path} contient un chiffré Ansible Vault : les secrets ne vivent pas dans un rôle du catalogue",
                "vault_refused",
            )
        if "\x00" in content:
            raise FilesInvalid(f"/files/{i}/content", f"{path} n'est pas un fichier texte", "binary_refused")
        out.append({"path": path, "content": content})
    if total > MAX_TOTAL:
        raise FilesInvalid("/files", f"{MAX_TOTAL // 1024} Kio au plus en tout")
    if not any(f["path"] == "tasks/main.yml" for f in out):
        raise FilesInvalid("/files", "tasks/main.yml est attendu : c'est le point d'entrée du rôle", "entry_missing")
    return sorted(out, key=lambda f: f["path"])


def file_rows(files: list[dict[str, str]]) -> list[dict[str, Any]]:
    return [
        {
            "path": f["path"],
            "bytes": len(f["content"].encode("utf-8")),
            "lines": f["content"].count("\n") + (0 if f["content"].endswith("\n") else 1),
            "sha256": hashlib.sha256(f["content"].encode("utf-8")).hexdigest(),
        }
        for f in files
    ]


def _load(path: str, content: str) -> Any:
    try:
        return yaml.load(content, Loader=_LineLoader)  # noqa: S506 — chargeur dérivé de SafeLoader
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" (ligne {mark.line + 1})" if mark is not None else ""
        raise FilesInvalid("/files", f"{path} : YAML illisible{where}", "yaml_invalid") from exc


def _module(task: dict[str, Any]) -> str | None:
    for key in task:
        if key != "__line__" and key not in TASK_KEYWORDS:
            return str(key)
    return None


def _short(module: str) -> str:
    for prefix in ("ansible.builtin.", "ansible.legacy."):
        if module.startswith(prefix):
            return module[len(prefix) :]
    return module


def _args(task: dict[str, Any], module: str) -> dict[str, Any]:
    raw = task.get(module)
    args: dict[str, Any] = {}
    if isinstance(raw, dict):
        args.update(_strip(raw))
    elif isinstance(raw, str):
        try:
            parts = shlex.split(raw)
        except ValueError:
            parts = raw.split()
        free = []
        for part in parts:
            if "=" in part and re.match(r"^[a-z_]+=", part):
                k, v = part.split("=", 1)
                args[k] = v
            else:
                free.append(part)
        if free:
            args["_raw"] = " ".join(free)
    if isinstance(task.get("args"), dict):
        args.update(_strip(task["args"]))
    return args


def _walk(items: Any, path: str, out: list[dict[str, Any]]) -> None:
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        for block in ("block", "rescue", "always"):
            if block in item:
                _walk(item[block], path, out)
        out.append({"path": path, "line": item.get("__line__"), "task": item, "module": _module(item)})


def _texts(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for k, v in value.items() if k != "__line__" for t in _texts(v)]
    if isinstance(value, list):
        return [t for v in value for t in _texts(v)]
    return []


def _jinja_names(text: str) -> set[str]:
    return set(JINJA_VAR_RE.findall(text))


def _type_of(value: Any) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "dict"
    if isinstance(value, float):
        return "float"
    return "none"


TYPE_LABELS = {
    "boolean": "Booléen",
    "integer": "Entier",
    "string": "Texte",
    "list": "Liste",
    "dict": "Dictionnaire",
    "float": "Décimal",
    "none": "Vide",
}


def analyze(files: list[dict[str, str]]) -> dict[str, Any]:
    """Constats, modules, variables et effets proposés d'un rôle. Aucune valeur secrète n'est renvoyée."""
    findings: list[dict[str, Any]] = []

    def add(severity: str, code: str, message: str, path: str, line: int | None = None) -> None:
        findings.append(
            {"severity": severity, "code": code, "message": message, "sources": [{"path": path, "line": line}]}
        )

    by_path = {f["path"]: f["content"] for f in files}
    tasks: list[dict[str, Any]] = []
    defaults: dict[str, Any] = {}
    fixed_vars: dict[str, Any] = {}
    var_lines: dict[str, tuple[str, int | None]] = {}
    for path, content in by_path.items():
        top = path.split("/", 1)[0]
        if top not in YAML_DIRS or not path.endswith((".yml", ".yaml")):
            continue
        data = _load(path, content)
        if top in ("tasks", "handlers"):
            if data is not None and not isinstance(data, list):
                raise FilesInvalid("/files", f"{path} : une liste de tâches est attendue", "yaml_invalid")
            for item in data or []:
                if isinstance(item, dict) and ("hosts" in item or "roles" in item):
                    add(
                        "blocking",
                        "playbook_not_role",
                        "un playbook (hosts:) n'est pas un rôle : n'importez que ses tâches",
                        path,
                        item.get("__line__"),
                    )
            _walk([i for i in data or [] if not (isinstance(i, dict) and ("hosts" in i or "roles" in i))], path, tasks)
        elif top in ("defaults", "vars"):
            if data is not None and not isinstance(data, dict):
                raise FilesInvalid("/files", f"{path} : un dictionnaire de variables est attendu", "yaml_invalid")
            target = defaults if top == "defaults" else fixed_vars
            root = yaml.compose(content, Loader=yaml.SafeLoader) if data else None
            for node in root.value if root is not None else []:
                var_lines[str(node[0].value)] = (path, node[0].start_mark.line + 1)
            for key, value in _strip(data or {}).items():
                target[str(key)] = value
        elif path == "meta/main.yml" and isinstance(data, dict):
            deps = _strip(data.get("dependencies") or [])
            if deps:
                add(
                    "blocking",
                    "role_dependency",
                    "le rôle dépend d'autres rôles : importez-les d'abord comme "
                    "composants, puis déclarez la dépendance entre composants",
                    path,
                    data.get("__line__"),
                )

    for name, value in {**defaults, **fixed_vars}.items():
        path, line = var_lines.get(name, ("defaults/main.yml", None))
        if name.startswith("ansible_"):
            add(
                "blocking",
                "ansible_var_refused",
                f"« {name} » : une variable ansible_* ne se fixe pas dans un rôle du catalogue (invariant 21)",
                path,
                line,
            )
        elif SECRET_RE.search(name):
            if isinstance(value, str) and value.strip():
                add(
                    "blocking",
                    "secret_literal",
                    f"« {name} » porte une valeur de secret en clair : retirez-la de la "
                    "source (la valeur n'est ni lue ni conservée ici)",
                    path,
                    line,
                )
            else:
                add(
                    "blocking",
                    "secret_variable",
                    f"« {name} » attend un secret : la transmission d'un secret à un "
                    "rôle importé est non disponible ; retirez la variable ou passez par un composant existant",
                    path,
                    line,
                )

    modules: dict[str, dict[str, Any]] = {}
    packages: list[str] = []
    services: list[dict[str, Any]] = []
    dests: list[str] = []
    ports: list[dict[str, Any]] = []
    registered: set[str] = set()
    set_facts: set[str] = set()
    used: set[str] = set()
    loop_vars: set[str] = set()
    reboot = False
    become = False
    for t in tasks:
        task, path, line, raw_module = t["task"], t["path"], t["line"], t["module"]
        if task.get("register"):
            registered.add(str(task["register"]))
        lc = task.get("loop_control")
        if isinstance(lc, dict) and lc.get("loop_var"):
            loop_vars.add(str(lc["loop_var"]))
        if task.get("become") in (True, "yes", "true"):
            become = True
        texts = _texts(task)
        for text in texts:
            used |= _jinja_names(text)
            if "StrictHostKeyChecking=no" in text or "UserKnownHostsFile=/dev/null" in text:
                add(
                    "blocking",
                    "ssh_host_key_check_disabled",
                    "vérification de la clé d'hôte SSH désactivée (invariant 25)",
                    path,
                    line,
                )
        for clause in ("when", "changed_when", "failed_when", "until"):
            for text in _texts(task.get(clause)):
                used |= set(WHEN_VAR_RE.findall(re.sub(r"(['\"]).*?\1", "", text)))
        if any(k in task for k in ("delegate_to", "local_action", "connection")):
            add(
                "blocking",
                "delegation_refused",
                "délégation ou connexion locale : un rôle du catalogue ne s'exécute que sur la machine visée",
                path,
                line,
            )
        if task.get("ignore_errors") in (True, "yes", "true"):
            add("warning", "ignore_errors", "erreurs ignorées : un échec passerait pour un succès", path, line)
        if raw_module is None:
            continue
        module = _short(raw_module)
        entry = modules.setdefault(module, {"module": module, "fqcn": raw_module, "count": 0, "sources": []})
        entry["count"] += 1
        entry["sources"].append({"path": path, "line": line})
        if not task.get("name") and "block" not in task:
            add("info", "unnamed_task", f"tâche {module} sans nom : le journal sera moins lisible", path, line)
        args = _args(task, raw_module)
        if "." in module:
            collection = ".".join(module.split(".")[:2])
            add(
                "warning",
                "collection_dependency",
                f"module {module} : la collection {collection} doit figurer "
                "dans les dépendances verrouillées du runner Ansible",
                path,
                line,
            )
        if module in REFUSED_MODULES:
            add(
                "blocking",
                "module_refused",
                f"module {module} refusé : il contourne Ansible et rend l'effet invérifiable",
                path,
                line,
            )
        elif module in SHELL_MODULES:
            text = " ".join(_texts(task.get(raw_module)))
            if re.search(r"(curl|wget)[^|;]*\|\s*(ba|z)?sh", text):
                add("blocking", "pipe_to_shell", "téléchargement exécuté directement (… | sh) refusé", path, line)
            if not ({"creates", "removes"} & set(args) or "changed_when" in task):
                add(
                    "warning",
                    "shell_not_idempotent",
                    f"{module} sans creates, removes ni changed_when : la tâche change à chaque passage",
                    path,
                    line,
                )
            else:
                add("info", "shell_command", f"{module} : préférer un module dédié si possible", path, line)
        elif module in FETCH_MODULES:
            url = str(args.get("url") or args.get("repo") or args.get("src") or "")
            if url.startswith("http://") or url.startswith("git://"):
                add("blocking", "insecure_fetch", f"{module} en clair ({url.split(':')[0]}) refusé", path, line)
            elif url.startswith(("https://", "git@", "ssh://")) or (module == "uri"):
                add(
                    "warning",
                    "network_fetch",
                    f"{module} : téléchargement à l'exécution, à remplacer par le dépôt de "
                    "paquets approuvé ou une source épinglée par empreinte",
                    path,
                    line,
                )
            if str(args.get("validate_certs", "")).lower() in ("false", "no", "0"):
                add("blocking", "tls_check_disabled", "vérification TLS désactivée (invariant 25)", path, line)
        elif module in REPO_MODULES:
            add(
                "warning",
                "external_repository",
                f"{module} : Rackloom installe depuis son dépôt approuvé et signé ; un dépôt tiers exige une revue",
                path,
                line,
            )
        elif module in ACCOUNT_MODULES:
            add(
                "warning",
                "account_elsewhere",
                f"{module} : les comptes Linux sont posés par les accès du projet (un seul chemin d'écriture)",
                path,
                line,
            )
        elif module in INCLUDE_ROLES:
            role = args.get("name") or args.get("_raw") or "?"
            add(
                "blocking", "role_dependency", f"{module} {role} : importez d'abord ce rôle comme composant", path, line
            )
        elif module in INCLUDE_TASKS:
            included = str(args.get("file") or args.get("_raw") or (task.get(raw_module) or ""))
            if "{{" not in included and f"tasks/{included}" not in by_path:
                add("blocking", "missing_file", f"{module} {included} : fichier absent de l'import", path, line)
        elif module == "include_vars":
            included = str(args.get("file") or args.get("_raw") or "")
            if "{{" not in included and f"vars/{included}" not in by_path:
                add("blocking", "missing_file", f"include_vars {included} : fichier absent de l'import", path, line)
        elif module == "set_fact":
            for key in args:
                set_facts.add(str(key))
                if str(key).startswith("ansible_"):
                    add(
                        "blocking",
                        "ansible_var_refused",
                        f"set_fact {key} : une variable ansible_* ne se fixe pas (invariant 21)",
                        path,
                        line,
                    )
        elif module == "pause" and ("prompt" in args or "_raw" in args):
            add(
                "blocking",
                "interactive_refused",
                "pause interactive refusée : un job ne pose pas de question",
                path,
                line,
            )
        elif module == "reboot":
            reboot = True
            add(
                "warning",
                "reboot",
                "redémarrage de la machine : l'effet doit être déclaré et la fenêtre d'intervention respectée",
                path,
                line,
            )
        if isinstance(task.get("vars"), dict):
            for key in task["vars"]:
                if str(key).startswith("ansible_"):
                    add(
                        "blocking",
                        "ansible_var_refused",
                        f"vars {key} : une variable ansible_* ne se fixe pas (invariant 21)",
                        path,
                        line,
                    )
        if module in PACKAGE_MODULES and str(args.get("state", "present")) != "absent":
            names = args.get("name") or args.get("pkg") or []
            for n in names if isinstance(names, list) else str(names).split(","):
                n = str(n).strip()
                if n and "{{" not in n and n not in packages:
                    packages.append(n)
        if (
            module in SERVICE_MODULES
            and path.startswith("tasks/")
            and args.get("name")
            and "{{" not in str(args["name"])
        ):
            enabled = args.get("enabled") in (True, "yes", "true")
            if str(args.get("state", "")) in ("started", "restarted", "reloaded") or enabled:
                unit = str(args["name"])
                current = next((s for s in services if s["unit"] == unit), None)
                if current is None:
                    services.append({"unit": unit, "enabled": enabled, "state": "started"})
                else:
                    current["enabled"] = current["enabled"] or enabled
        if module in FILE_MODULES and args.get("dest") and "{{" not in str(args["dest"]):
            if str(args["dest"]) not in dests:
                dests.append(str(args["dest"]))
        if module in ("ufw", "community.general.ufw") and str(args.get("rule", "")) == "allow" and args.get("port"):
            ports.append({"port": str(args["port"]), "proto": str(args.get("proto", "tcp"))})
        if not task.get("no_log") and any(SECRET_RE.search(n) for n in _jinja_names(" ".join(texts))):
            add(
                "warning",
                "no_log_missing",
                "variable de type secret sans no_log : elle apparaîtrait dans le journal",
                path,
                line,
            )

    for path, content in by_path.items():
        if path.startswith("templates/"):
            used |= _jinja_names(content)
        for lineno, text in enumerate(content.splitlines(), start=1):
            for ip in IPV4_RE.findall(text):
                if ip not in NEUTRAL_ADDRESSES and not ip.startswith("127."):
                    add(
                        "warning",
                        "hardcoded_address",
                        f"adresse {ip} écrite en dur : elle doit venir d'un paramètre",
                        path,
                        lineno,
                    )

    known = set(defaults) | set(fixed_vars) | registered | set_facts | loop_vars | MAGIC_VARS
    awx_vars = sorted(
        n for n in used if n not in known and not n.startswith("ansible_") and not n.startswith("_") and not n.isupper()
    )
    for name in awx_vars:
        add(
            "warning",
            "awx_variable",
            f"« {name} » n'est pas définie dans le rôle : AWX la fournissait (inventaire "
            "ou variables du job). Déclarez-la comme paramètre du composant.",
            *_first_use(by_path, name),
        )

    variables = []
    for name, value in defaults.items():
        vtype = _type_of(value)
        secret = bool(SECRET_RE.search(name))
        variables.append(
            {
                "name": name,
                "origin": "defaults",
                "type": vtype,
                "type_label": TYPE_LABELS[vtype],
                "default": None if secret else value,
                "secret": secret,
                "exposable": vtype in ("boolean", "integer", "string")
                and not secret
                and not name.startswith("ansible_"),
                "used": name in used,
            }
        )
    for name in awx_vars:
        variables.append(
            {
                "name": name,
                "origin": "awx",
                "type": "string",
                "type_label": TYPE_LABELS["string"],
                "default": None,
                "secret": bool(SECRET_RE.search(name)),
                "exposable": not SECRET_RE.search(name),
                "used": True,
            }
        )
    for f in findings:
        f["severity_label"] = SEVERITY_LABELS[f["severity"]]
    order = {"blocking": 0, "warning": 1, "info": 2}
    findings.sort(key=lambda f: (order[f["severity"]], f["sources"][0]["path"], f["sources"][0]["line"] or 0))
    for i, f in enumerate(findings, start=1):
        f["id"] = f"c{i}"
    return {
        "findings": findings,
        "counts": {s: sum(1 for f in findings if f["severity"] == s) for s in order},
        "modules": sorted(modules.values(), key=lambda m: m["module"]),
        "variables": variables,
        "fixed_vars": sorted(fixed_vars),
        "effects": {
            "packages": packages,
            "services": services,
            "files": dests,
            "ports": ports,
            "reboot": "may" if reboot else "never",
            "become": become,
        },
    }


def _first_use(by_path: dict[str, str], name: str) -> tuple[str, int | None]:
    for path, content in sorted(by_path.items()):
        for lineno, text in enumerate(content.splitlines(), start=1):
            if re.search(rf"\b{re.escape(name)}\b", text):
                return path, lineno
    return "tasks/main.yml", None
