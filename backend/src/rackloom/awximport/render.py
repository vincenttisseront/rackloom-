"""Rendu du dossier d'import d'un rôle AWX (fonction pure) : composant, contrat de rôle, rôle enveloppé.

Le rôle d'origine n'est pas réécrit : ses tâches deviennent `tasks/awx-main.yml`, appelé après un contrôle
des paramètres reçus. Ses variables par défaut deviennent les paramètres choisis du composant (transmis
par `rackloom_params`) ou des valeurs fixes du rôle ; aucune variable n'est laissée à un inventaire.
Le dossier entre au catalogue par le dépôt, après revue ; publier reste un acte distinct.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

import yaml

from ..registry import CatalogError, check_parameter, validate_component

SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,40}$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
PARAM_TYPES = ("boolean", "integer", "string", "enum")
CHOICE_KEYS = {"slug", "version", "title", "parameters"}
PARAM_CHOICE_KEYS = {"expose", "type", "min", "max", "values", "label", "default"}


class ChoicesInvalid(Exception):
    def __init__(self, field: str, message: str, code: str = "invalid_choices") -> None:
        super().__init__(message)
        self.field = field
        self.message = message
        self.code = code


def default_choices(analysis: dict[str, Any], label: str) -> dict[str, Any]:
    base = re.sub(r"[^a-z0-9-]+", "-", label.lower()).strip("-")[:30] or "role-importe"
    slug = base if SLUG_RE.match(base) else f"r-{base}"[:40]
    params: dict[str, Any] = {}
    for v in analysis["variables"]:
        if not v["exposable"]:
            continue
        spec: dict[str, Any] = {
            "expose": v["origin"] == "awx" or v["type"] in ("boolean", "integer"),
            "type": v["type"] if v["type"] in PARAM_TYPES else "string",
            "label": v["name"].replace("_", " ").capitalize(),
        }
        if v["default"] is not None:
            spec["default"] = v["default"]
        if spec["type"] == "integer" and isinstance(v["default"], int):
            spec["min"], spec["max"] = 0, max(65535, v["default"])
        params[v["name"]] = spec
    return {"slug": slug, "version": "1.0.0", "title": label[:120], "parameters": params}


def validate_choices(raw: Any, analysis: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ChoicesInvalid("/choices", "choix du composant attendus")
    extra = set(raw) - CHOICE_KEYS
    if extra:
        raise ChoicesInvalid(f"/choices/{sorted(extra)[0]}", f"champ « {sorted(extra)[0]} » refusé", "unknown_field")
    slug, version, title = raw.get("slug"), raw.get("version"), raw.get("title")
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        raise ChoicesInvalid("/choices/slug", "nom de composant attendu (minuscules, chiffres, tirets)")
    if not isinstance(version, str) or not VERSION_RE.match(version):
        raise ChoicesInvalid("/choices/version", "version attendue au format 1.0.0")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
        raise ChoicesInvalid("/choices/title", "titre attendu (120 caractères au plus)")
    known = {v["name"]: v for v in analysis["variables"]}
    params = raw.get("parameters") or {}
    if not isinstance(params, dict):
        raise ChoicesInvalid("/choices/parameters", "dictionnaire de paramètres attendu")
    out: dict[str, Any] = {}
    for name, spec in params.items():
        base = f"/choices/parameters/{name}"
        var = known.get(name)
        if var is None:
            raise ChoicesInvalid(base, f"« {name} » n'est pas une variable du rôle", "unknown_variable")
        if not isinstance(spec, dict) or set(spec) - PARAM_CHOICE_KEYS:
            raise ChoicesInvalid(base, "réglage de paramètre invalide", "unknown_field")
        if not spec.get("expose"):
            continue
        if not var["exposable"]:
            raise ChoicesInvalid(
                base, f"« {name} » ne peut pas devenir un paramètre ({var['type_label']})", "not_exposable"
            )
        t = spec.get("type")
        if t not in PARAM_TYPES:
            raise ChoicesInvalid(f"{base}/type", "type attendu : booléen, entier, texte ou liste de valeurs")
        p: dict[str, Any] = {"type": t}
        label = spec.get("label")
        if label is not None:
            if not isinstance(label, str) or len(label) > 80:
                raise ChoicesInvalid(f"{base}/label", "libellé de 80 caractères au plus")
            p["label"] = label
        if t == "integer":
            for bound in ("min", "max"):
                if bound in spec:
                    if not isinstance(spec[bound], int) or isinstance(spec[bound], bool):
                        raise ChoicesInvalid(f"{base}/{bound}", "borne entière attendue")
                    p[bound] = spec[bound]
            if "min" in p and "max" in p and p["min"] > p["max"]:
                raise ChoicesInvalid(f"{base}/min", "borne basse supérieure à la borne haute")
        if t == "enum":
            values = spec.get("values")
            if (
                not isinstance(values, list)
                or not 1 <= len(values) <= 20
                or not all(isinstance(v, str) and 1 <= len(v) <= 60 for v in values)
            ):
                raise ChoicesInvalid(f"{base}/values", "liste de 1 à 20 valeurs attendue")
            p["values"] = values
        if "default" in spec:
            p["default"] = spec["default"]
            problem = check_parameter(p, spec["default"])
            if problem:
                raise ChoicesInvalid(f"{base}/default", f"valeur par défaut : {problem}")
        out[name] = p
    return {"slug": slug, "version": version, "title": title.strip(), "parameters": out}


def _dump(data: Any) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, default_flow_style=False, width=120)


def render(
    files: list[dict[str, str]],
    analysis: dict[str, Any],
    choices: dict[str, Any],
    *,
    source_label: str,
) -> dict[str, Any]:
    """Dossier d'import : fichiers à ajouter au catalogue, constats de rendu et empreinte."""
    slug, version = choices["slug"], choices["version"]
    role = f"rackloom.{slug}"
    params = choices["parameters"]
    variables = {v["name"]: v for v in analysis["variables"]}
    blocked = [f for f in analysis["findings"] if f["severity"] == "blocking"]
    render_findings: list[dict[str, Any]] = []
    for v in analysis["variables"]:
        if v["origin"] == "awx" and v["name"] not in params:
            render_findings.append(
                {
                    "severity": "blocking",
                    "severity_label": "Bloquant",
                    "code": "awx_variable_unmapped",
                    "message": f"« {v['name']} » venait d'AWX : déclarez-la comme paramètre, sinon le rôle échouerait",
                    "sources": [{"path": "tasks/main.yml", "line": None}],
                }
            )
    effects = analysis["effects"]
    component: dict[str, Any] = {
        "schema": "rackloom.component/v1",
        "slug": slug,
        "version": version,
        "title": choices["title"],
        "supports": {"os": ["ubuntu-24.04"], "prerequisites": ["apt_signed_repository"]},
        "parameters": params,
        "secret_refs": {},
        "depends_on": [],
        "incompatible_with": [],
        "effects": {
            "packages": effects["packages"],
            "services": [
                {"unit": s["unit"], "enabled": s["enabled"], "state": s["state"]} for s in effects["services"]
            ],
            "ports": effects["ports"],
            "files": effects["files"],
            "reboot": "never" if effects["reboot"] == "never" else "may",
        },
        "checks": [{"type": "package_installed", "package": p} for p in effects["packages"]]
        + [{"type": "service_active", "unit": s["unit"]} for s in effects["services"]],
        "implementation": {"ansible_role": role, "version": version},
    }
    try:
        validate_component(component)
    except CatalogError as exc:
        render_findings.append(
            {
                "severity": "blocking",
                "severity_label": "Bloquant",
                "code": "component_invalid",
                "message": f"composant refusé par le chargeur du catalogue : {exc}",
                "sources": [{"path": "component.yaml", "line": None}],
            }
        )
    if effects["reboot"] != "never":
        render_findings.append(
            {
                "severity": "blocking",
                "severity_label": "Bloquant",
                "code": "reboot_unsupported",
                "message": "un composant du catalogue ne redémarre pas la machine : retirez le redémarrage du rôle",
                "sources": [{"path": "tasks/main.yml", "line": None}],
            }
        )
    contract = {
        "schema": "rackloom.role-contract/v1",
        "name": role,
        "version": version,
        "parameters": sorted(params),
        "packages": effects["packages"],
        "services": [{"name": s["unit"], "state": "started", "enabled": s["enabled"]} for s in effects["services"]],
        "privilege_escalation": "required"
        if effects["become"] or effects["packages"] or effects["services"]
        else "none",
        "identity": "rackloom-config",
        "origin": {"source": "awx", "label": source_label},
        "check_mode": {
            "covered": [],
            "not_covered": ["rôle importé d'AWX : couverture du mode vérification non évaluée"],
        },
    }
    vars_main: dict[str, Any] = {}
    for name, v in variables.items():
        if name in params:
            vars_main[name] = "{{ rackloom_params." + name + " }}"
        elif v["origin"] == "defaults" and not v["secret"] and not name.startswith("ansible_"):
            vars_main[name] = v["default"]
    asserts = []
    for name, p in sorted(params.items()):
        ref = f"rackloom_params.{name}"
        if p["type"] == "boolean":
            asserts.append(f"{ref} in [true, false]")
        elif p["type"] == "integer":
            asserts.append(f"{ref} | int == {ref}")
            if "min" in p:
                asserts.append(f"{ref} | int >= {p['min']}")
            if "max" in p:
                asserts.append(f"{ref} | int <= {p['max']}")
        elif p["type"] == "enum":
            asserts.append(f"{ref} in {json.dumps(p['values'], ensure_ascii=False)}")
        else:
            asserts.append(f"{ref} is string")
    entry: list[dict[str, Any]] = []
    if asserts:
        entry.append(
            {"name": "Contrôler les paramètres reçus", "ansible.builtin.assert": {"that": asserts, "quiet": True}}
        )
    entry.append({"name": "Tâches du rôle importé d'AWX", "ansible.builtin.import_tasks": "awx-main.yml"})

    role_dir = f"catalog/ansible/roles/{role}/{version}"
    out: dict[str, str] = {
        f"catalog/components/{slug}/{version}/component.yaml": _dump(component),
        f"{role_dir}/meta/rackloom.yml": _dump(contract),
        f"{role_dir}/tasks/main.yml": "---\n" + _dump(entry),
    }
    if vars_main:
        out[f"{role_dir}/vars/main.yml"] = "---\n" + _dump(vars_main)
    for f in files:
        top = f["path"].split("/", 1)[0]
        if top in ("defaults", "meta"):
            continue
        if f["path"] == "vars/main.yml":
            continue
        target = "tasks/awx-main.yml" if f["path"] == "tasks/main.yml" else f["path"]
        out[f"{role_dir}/{target}"] = f["content"]
    findings = list(analysis["findings"]) + render_findings
    all_blocking = blocked + render_findings
    report = [
        f"# Import AWX : {choices['title']}",
        "",
        f"- Source : {source_label}",
        f"- Composant : `{slug}` {version}, rôle `{role}` {version}",
        f"- Paramètres : {', '.join(sorted(params)) or 'aucun'}",
        f"- Constats : {sum(1 for f in findings if f['severity'] == 'blocking')} bloquant(s), "
        f"{sum(1 for f in findings if f['severity'] == 'warning')} à revoir",
        "",
        "Entrée au catalogue par le dépôt, après revue. Publier reste un acte distinct (invariant 6).",
        "",
        "| Gravité | Constat | Source |",
        "|---|---|---|",
    ]
    for f in findings:
        src = f["sources"][0]
        where = f"{src['path']}:{src['line']}" if src.get("line") else src["path"]
        report.append(f"| {f['severity_label']} | {f['message']} | {where} |")
    out[f"{role_dir}/IMPORT.md"] = "\n".join(report) + "\n"
    rows = [
        {
            "path": path,
            "bytes": len(content.encode("utf-8")),
            "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "generated": not any(
                path == f"{role_dir}/{('tasks/awx-main.yml' if f['path'] == 'tasks/main.yml' else f['path'])}"
                for f in files
            ),
            "content": content,
        }
        for path, content in sorted(out.items())
    ]
    dossier_digest = hashlib.sha256(
        json.dumps([[r["path"], r["sha256"]] for r in rows], ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return {
        "component": {"slug": slug, "version": version, "title": choices["title"], "role": role},
        "parameters": [{"name": n, **p, "origin": variables[n]["origin"]} for n, p in sorted(params.items())],
        "fixed": sorted(k for k in vars_main if k not in params),
        "files": rows,
        "findings": findings,
        "blocked": [{"code": f["code"], "message": f["message"]} for f in all_blocking],
        "digest": dossier_digest,
    }
