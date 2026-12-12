"""Rendu technique d'une application conteneurisée (ADR-0022, DP09, DP17, DP18).

Fonction pure et déterministe : mêmes entrées, mêmes fichiers, même empreinte. Elle reçoit le
besoin (définition d'application), le profil d'exposition publié, la politique de l'environnement
et l'hôte cible ; elle choisit seule les valeurs techniques (réseaux, volumes, limites, nom d'hôte,
routes Traefik) et indique la provenance de chacune. Aucun accès base, connecteur ni secret :
l'appelant fournit la liste des secrets présents, jamais leurs valeurs.
"""

from __future__ import annotations

import ipaddress
from typing import Any

import yaml

from ..canonical import digest, sha256_hex

RENDER_SCHEMA = "rackloom.app-render/v1"
EXPOSURE_ORDER = {"none": 0, "internal": 1, "partner": 2, "public": 3}
EDGE_NETWORK = "rl-edge"
SECRETS_ROOT = "/run/rackloom/apps"

SIZES: dict[str, dict[str, str | int]] = {
    "small": {"memory": "256m", "cpus": "0.5", "pids": 128},
    "medium": {"memory": "512m", "cpus": "1.0", "pids": 256},
    "large": {"memory": "1024m", "cpus": "2.0", "pids": 512},
}

BLOCK_MESSAGES = {
    "host_missing": "Aucun hôte d'applications conteneurisées n'est choisi dans cet environnement.",
    "host_not_container_capable": "Le service choisi n'est pas un hôte d'applications conteneurisées.",
    "host_not_ready": "L'hôte d'applications n'est pas prêt (contrôles de santé non réussis).",
    "registry_not_approved": "Le registre de l'image n'est pas approuvé par la politique de cet environnement.",
    "exposure_profile_missing": "Aucun profil d'exposition publié pour ce niveau d'exposition.",
    "exposure_not_declared": "L'exposition demandée dépasse celle déclarée dans la fiche du projet.",
    "public_exposure_not_allowed": "La politique de cet environnement n'autorise pas l'exposition Internet.",
    "partner_ranges_missing": "La politique de cet environnement ne déclare aucun réseau partenaire.",
    "exposure_domain_missing": "Aucun domaine d'applications n'est défini pour ce type d'environnement.",
    "hostname_too_long": "Le nom d'hôte calculé dépasse les limites DNS : raccourcissez le nom de l'application.",
    "secret_missing": "Un secret déclaré n'a pas encore de valeur scellée.",
}


def _block(code: str, field: str | None = None, detail: str | None = None) -> dict[str, Any]:
    message = BLOCK_MESSAGES[code]
    if detail:
        message = f"{message} ({detail})"
    return {"code": code, "message": message, "field": field}


def registry_of(image: str) -> str:
    return image.split("/", 1)[0]


def _value(key: str, label: str, value: Any, source: str) -> dict[str, Any]:
    return {"key": key, "label": label, "value": value, "source": source}


def _dump(doc: dict[str, Any]) -> str:
    return "# Généré par Rackloom : ne pas modifier à la main.\n" + yaml.safe_dump(
        doc, sort_keys=False, allow_unicode=True, default_flow_style=False, width=120
    )


def _hostname(profile: dict[str, Any], rules: dict[str, Any], env_kind: str, app: str, project: str) -> str | None:
    domain = (rules.get("exposure") or {}).get("domain") or (profile.get("domains") or {}).get(env_kind)
    if not domain:
        return None
    pattern = str(profile.get("hostname") or "{app}.{project}.{domain}")
    return pattern.format(app=app, project=project, domain=domain)


def _hostname_ok(name: str) -> bool:
    return len(name) <= 253 and all(1 <= len(label) <= 63 for label in name.split("."))


def render(
    *,
    app_slug: str,
    app_version: int,
    definition: dict[str, Any],
    project_slug: str,
    environment: dict[str, Any],
    rules: dict[str, Any],
    profile: dict[str, Any] | None,
    host: dict[str, Any] | None,
    declared_exposure: str | None,
    secrets_present: set[str],
    secret_versions: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Valeurs techniques, fichiers et motifs de blocage d'une livraison d'application.

    `secret_versions` : version de chaque secret emportée par la livraison (référence, jamais la valeur) ;
    une valeur renouvelée change l'empreinte, donc ce que l'approbation couvre (ADR-0023, vague 6b).
    """
    blocked: list[dict[str, Any]] = []
    values: list[dict[str, Any]] = []
    env_kind = str(environment["kind"])
    exposure = str(definition.get("exposure") or "none")
    name = f"rl-{project_slug}-{app_slug}"

    # Hôte cible.
    if host is None:
        blocked.append(_block("host_missing", "/host"))
    elif not host.get("container_capable"):
        blocked.append(_block("host_not_container_capable", "/host", host.get("label")))
    elif host.get("service_status") != "ready":
        blocked.append(_block("host_not_ready", "/host", host.get("label")))

    # Origine de l'image : registre approuvé par la politique de l'environnement.
    registry = registry_of(str(definition["image"]))
    allowed = [str(r) for r in (rules.get("containers") or {}).get("allowed_registries") or []]
    if registry not in allowed:
        blocked.append(_block("registry_not_approved", "/image", registry))

    # Exposition : jamais plus large que la fiche du projet, jamais sans profil publié.
    hostname: str | None = None
    source_ranges: list[str] = []
    if exposure != "none":
        if declared_exposure is None or EXPOSURE_ORDER[exposure] > EXPOSURE_ORDER.get(declared_exposure, 0):
            blocked.append(_block("exposure_not_declared", "/exposure", declared_exposure or "fiche non publiée"))
        if profile is None:
            blocked.append(_block("exposure_profile_missing", "/exposure", exposure))
        else:
            if profile.get("requires_policy") == "public_exposure" and not (rules.get("exposure") or {}).get(
                "public_allowed"
            ):
                blocked.append(_block("public_exposure_not_allowed", "/exposure"))
            if profile.get("source_ranges_from_policy"):
                key = str(profile["source_ranges_from_policy"])
                source_ranges = [str(r) for r in (rules.get("exposure") or {}).get(key) or []]
                if not source_ranges:
                    blocked.append(_block("partner_ranges_missing", "/exposure"))
            else:
                source_ranges = [str(r) for r in profile.get("source_ranges") or []]
            hostname = _hostname(profile, rules, env_kind, app_slug, project_slug)
            if hostname is None:
                blocked.append(_block("exposure_domain_missing", "/exposure", env_kind))
            elif not _hostname_ok(hostname):
                blocked.append(_block("hostname_too_long", "/slug", hostname))

    # Secrets : références dérivées, jamais de valeur.
    secret_names = [str(s) for s in definition.get("secrets") or []]
    for index, secret in enumerate(secret_names):
        if secret not in secrets_present:
            blocked.append(_block("secret_missing", f"/secrets/{index}", secret))

    size = SIZES[str(definition.get("size") or "small")]
    networks = [f"rl-{project_slug}"] + ([EDGE_NETWORK] if exposure != "none" else [])
    values.extend(
        [
            _value("compose_project", "Projet Compose", name, "Rackloom (convention de nommage)"),
            _value("container_name", "Nom du conteneur", name, "Rackloom (convention de nommage)"),
            _value("networks", "Réseaux", ", ".join(networks), "Rackloom (réseau du projet, point d'entrée)"),
            _value("memory", "Mémoire maximale", size["memory"], "Rackloom (taille choisie)"),
            _value("cpus", "Processeurs maximum", size["cpus"], "Rackloom (taille choisie)"),
            _value("pids", "Processus maximum", size["pids"], "Rackloom (taille choisie)"),
            _value(
                "security",
                "Durcissement",
                "capacités retirées, no-new-privileges, aucun port publié sur l'hôte",
                "Rackloom (socle de sécurité)",
            ),
        ]
    )
    volumes = [{"name": f"{name}-{v['name']}", "mount_path": v["mount_path"]} for v in definition.get("volumes") or []]
    for v in volumes:
        values.append(_value(f"volume:{v['name']}", f"Volume {v['mount_path']}", v["name"], "Rackloom (nommage)"))

    service: dict[str, Any] = {
        "image": definition["image"],
        "container_name": name,
        "restart": "unless-stopped",
        "read_only": False,
        "cap_drop": ["ALL"],
        "security_opt": ["no-new-privileges:true"],
        "mem_limit": size["memory"],
        "cpus": size["cpus"],
        "pids_limit": size["pids"],
        "networks": list(networks),
        "labels": {
            "rackloom.project": project_slug,
            "rackloom.app": app_slug,
            "rackloom.app-version": str(app_version),
            "traefik.enable": "false",
        },
    }
    env: dict[str, str] = {str(e["name"]): str(e["value"]) for e in definition.get("env") or []}
    for secret in secret_names:
        env[f"{secret}_FILE"] = f"/run/secrets/{secret.lower()}"
    if env:
        service["environment"] = env
    if secret_names:
        service["secrets"] = [s.lower() for s in secret_names]
    if volumes:
        service["volumes"] = [f"{v['name']}:{v['mount_path']}" for v in volumes]

    compose: dict[str, Any] = {"name": name, "services": {"app": service}}
    compose["networks"] = {
        f"rl-{project_slug}": {"name": f"rl-{project_slug}"},
        **({EDGE_NETWORK: {"external": True}} if exposure != "none" else {}),
    }
    if volumes:
        compose["volumes"] = {v["name"]: {"name": v["name"]} for v in volumes}
    if secret_names:
        compose["secrets"] = {s.lower(): {"file": f"{SECRETS_ROOT}/{name}/secrets/{s.lower()}"} for s in secret_names}
    files = [{"path": f"apps/{name}/compose.yaml", "content": _dump(compose)}]

    if exposure != "none" and profile is not None and hostname is not None:
        middlewares: dict[str, Any] = {}
        chain: list[str] = []
        if source_ranges:
            middlewares[f"{name}-sources"] = {"ipAllowList": {"sourceRange": sorted(source_ranges)}}
            chain.append(f"{name}-sources")
        headers = profile.get("headers") or {}
        header_cfg: dict[str, Any] = {
            "frameDeny": bool(headers.get("frame_deny", True)),
            "contentTypeNosniff": bool(headers.get("content_type_nosniff", True)),
            "referrerPolicy": str(headers.get("referrer_policy") or "same-origin"),
        }
        if int(headers.get("sts_seconds") or 0) > 0:
            header_cfg["stsSeconds"] = int(headers["sts_seconds"])
            header_cfg["stsIncludeSubdomains"] = False
        middlewares[f"{name}-headers"] = {"headers": header_cfg}
        chain.append(f"{name}-headers")
        rate = profile.get("rate_limit")
        if rate:
            middlewares[f"{name}-rate"] = {"rateLimit": {"average": int(rate["average"]), "burst": int(rate["burst"])}}
            chain.append(f"{name}-rate")
        health_path = str(definition.get("health_path") or "/")
        route = {
            "http": {
                "routers": {
                    name: {
                        "rule": f"Host(`{hostname}`)",
                        "entryPoints": [str(profile.get("entrypoint") or "websecure")],
                        "service": name,
                        "middlewares": chain,
                        "tls": {},
                    }
                },
                "services": {
                    name: {
                        "loadBalancer": {
                            "servers": [{"url": f"http://{name}:{int(definition['container_port'])}"}],
                            "healthCheck": {"path": health_path, "interval": "10s", "timeout": "3s"},
                        }
                    }
                },
                "middlewares": middlewares,
            }
        }
        files.append({"path": f"traefik/dynamic/{name}.yml", "content": _dump(route)})
        values.extend(
            [
                _value(
                    "hostname", "Nom d'hôte", hostname, f"Profil d'exposition {profile['slug']}@{profile['version']}"
                ),
                _value(
                    "sources",
                    "Sources autorisées",
                    ", ".join(sorted(source_ranges)) if source_ranges else "toutes (Internet)",
                    "Politique de l'environnement"
                    if profile.get("source_ranges_from_policy")
                    else f"Profil d'exposition {profile['slug']}",
                ),
                _value("tls", "Certificat", "AC interne de l'appliance", f"Profil d'exposition {profile['slug']}"),
                _value(
                    "middlewares",
                    "Protections Traefik",
                    ", ".join(m.removeprefix(f"{name}-") for m in chain),
                    f"Profil d'exposition {profile['slug']}",
                ),
            ]
        )

    for f in files:
        f["sha256"] = sha256_hex(str(f["content"]).encode("utf-8"))
    rendered = {
        "schema": RENDER_SCHEMA,
        "app": app_slug,
        "app_version": app_version,
        "definition_digest": digest(definition),
        "project": project_slug,
        "environment": {"slug": environment["slug"], "kind": env_kind},
        "host": (
            {"deployment_id": str(host["deployment_id"]), "label": host.get("label"), "names": host.get("names") or []}
            if host
            else None
        ),
        "exposure": (
            {"level": exposure, "profile": f"{profile['slug']}@{profile['version']}", "digest": digest(profile)}
            if profile is not None and exposure != "none"
            else {"level": exposure, "profile": None, "digest": None}
        ),
        "hostname": hostname,
        "values": values,
        "files": files,
    }
    renewed = {k: v for k, v in sorted((secret_versions or {}).items()) if v != "initial"}
    if renewed:
        rendered["secret_versions"] = renewed
    return {"blocked": blocked, "rendered": rendered, "digest": digest(rendered)}


def check_ranges(ranges: list[Any]) -> list[str]:
    """Plages CIDR normalisées (politique d'environnement) ; ValueError si l'une est invalide."""
    return sorted({str(ipaddress.ip_network(str(r), strict=False)) for r in ranges})


def compare_values(before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    """Avant / après des valeurs techniques choisies par Rackloom."""
    old = {v["key"]: v for v in ((before or {}).get("values") or [])}
    new = {v["key"]: v for v in after.get("values") or []}
    rows = []
    for key in list(new) + [k for k in old if k not in new]:
        o, n = old.get(key), new.get(key)
        label = (n or o or {}).get("label", key)
        ov = "—" if o is None else str(o["value"])
        nv = "—" if n is None else str(n["value"])
        if o is None:
            change = "added"
        elif n is None:
            change = "removed"
        else:
            change = "unchanged" if ov == nv else "modified"
        rows.append({"field": key, "label": label, "before": ov, "after": nv, "change": change})
    return rows


def compare_files(before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    """Fichiers rendus : ajoutés, retirés, modifiés (par empreinte)."""
    old = {f["path"]: f for f in ((before or {}).get("files") or [])}
    new = {f["path"]: f for f in after.get("files") or []}
    rows = []
    for path in sorted(set(old) | set(new)):
        o, n = old.get(path), new.get(path)
        if o is None:
            change = "added"
        elif n is None:
            change = "removed"
        else:
            change = "unchanged" if o["sha256"] == n["sha256"] else "modified"
        rows.append(
            {
                "path": path,
                "before_sha256": o["sha256"] if o else None,
                "after_sha256": n["sha256"] if n else None,
                "change": change,
            }
        )
    return rows
