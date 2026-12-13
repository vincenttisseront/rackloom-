"""Lecture stricte de la sortie du script de découverte (ADR-0024).

La sortie vient d'une machine : c'est une donnée non fiable (invariant 14). Seuls les champs attendus sont
gardés, bornés en longueur ; une ligne mal formée est ignorée et comptée, jamais interprétée.
"""

from __future__ import annotations

import json
import re
from typing import Any

MAX_BYTES = 4 * 1024 * 1024
MAX_CONTAINERS = 2000
MAX_PODS = 5000
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,252}$")
_IMAGE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@+-]{0,499}$")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_VERSION = re.compile(r"^v?[0-9][0-9A-Za-z.+-]{0,40}$")
STATES = {"running", "exited", "restarting", "paused", "created", "dead", "removing"}
PHASES = {
    "Pending": "pending",
    "Running": "running",
    "Succeeded": "succeeded",
    "Failed": "failed",
    "Unknown": "unknown",
}


class ParseError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _text(value: Any, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = "".join(ch for ch in value if ch.isprintable())[:limit].strip()
    return cleaned or None


def _image(value: Any) -> str | None:
    text = _text(value, 500)
    return text if text and _IMAGE.match(text) else None


def _name(value: Any) -> str | None:
    text = _text(value, 253)
    if text and "," in text:
        text = text.split(",", 1)[0]
    return text if text and _NAME.match(text) else None


def _digest_of(image: str | None, digests: list[str]) -> str | None:
    """Empreinte de l'image : celle écrite dans le nom, sinon la première empreinte du registre."""
    if image and "@sha256:" in image:
        return image
    repo = (image or "").split("@", 1)[0].rsplit(":", 1)[0] if image else ""
    for d in digests:
        if repo and d.split("@", 1)[0] == repo:
            return d
    return digests[0] if digests else None


def parse(raw: bytes) -> dict[str, Any]:
    """Renvoie {hostname, docker, kubernetes, workloads, ignored} ; ParseError si ce n'est pas le script attendu."""
    if len(raw) > MAX_BYTES:
        raise ParseError("output_too_large", "sortie du script trop volumineuse")
    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    host: dict[str, Any] = {}
    ended = False
    docker: dict[str, Any] = {"present": False}
    k8s: dict[str, Any] = {"present": False}
    containers: dict[str, dict[str, Any]] = {}
    inspects: dict[str, dict[str, Any]] = {}
    images: dict[str, list[str]] = {}
    pods: list[dict[str, Any]] = []
    ignored = 0
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith("pod\t"):
            if len(pods) >= MAX_PODS:
                ignored += 1
                continue
            pod = _pod(line)
            if pod is None:
                ignored += 1
            else:
                pods.append(pod)
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            ignored += 1
            continue
        if not isinstance(obj, dict):
            ignored += 1
            continue
        t = obj.get("t")
        if t == "host":
            if obj.get("v") != 1:
                raise ParseError("script_version", "version du script inattendue : relancez l'installation")
            host = {"hostname": _text(obj.get("hostname"), 120)}
        elif t == "docker":
            if obj.get("absent"):
                docker = {"present": False}
            elif obj.get("error"):
                docker = {"present": True, "error": "le démon Docker ne répond pas"}
            else:
                version = _text(obj.get("version"), 40)
                docker = {"present": True, "version": version if version and _VERSION.match(version) else None}
        elif t == "c":
            cid = _text(obj.get("id"), 80)
            name = _name(obj.get("name"))
            state = _text(obj.get("state"), 20)
            if not cid or not name or len(containers) >= MAX_CONTAINERS:
                ignored += 1
                continue
            containers[cid] = {
                "name": name,
                "image": _image(obj.get("image")),
                "state": state if state in STATES else "unknown",
                "status_text": _text(obj.get("status"), 200),
                "ports": _text(obj.get("ports"), 500),
                "compose_project": _text(obj.get("project"), 200),
                "compose_service": _text(obj.get("service"), 200),
            }
        elif t == "ci":
            cid = _text(obj.get("id"), 80)
            if not cid:
                ignored += 1
                continue
            restarts = obj.get("restarts")
            inspects[cid] = {
                "restarts": restarts if isinstance(restarts, int) and 0 <= restarts < 10**7 else None,
                "health": _text(obj.get("health"), 40),
                "image_id": _text(obj.get("image_id"), 100),
            }
        elif t == "img":
            iid = _text(obj.get("id"), 100)
            dig = obj.get("digests")
            raw_digests: list[Any] = dig if isinstance(dig, list) else []
            digests = [d for d in (_image(x) for x in raw_digests[:20]) if d and _DIGEST.search(d)]
            if iid:
                images[iid] = digests
        elif t == "k8s":
            if obj.get("absent"):
                k8s = {"present": False}
            elif obj.get("error"):
                k8s = {
                    "present": True,
                    "error": {
                        "api": "l'API Kubernetes ne répond pas au compte de lecture",
                        "kubectl": "kubectl introuvable",
                    }.get(str(obj.get("error")), "erreur Kubernetes"),
                }
            else:
                raw_ver = obj.get("version")
                ver: dict[str, Any] = raw_ver if isinstance(raw_ver, dict) else {}
                gv = _text(ver.get("gitVersion"), 40)
                k8s = {"present": True, "version": gv if gv and _VERSION.match(gv) else None}
        elif t == "end":
            ended = True
        else:
            ignored += 1
    if not host:
        raise ParseError("script_missing", "le script de découverte n'a pas répondu (installation à faire)")
    if not ended:
        raise ParseError("output_truncated", "sortie du script incomplète")
    workloads: list[dict[str, Any]] = []
    for cid, c in containers.items():
        ins = next((v for k, v in inspects.items() if k.startswith(cid) or cid.startswith(k)), {})
        digests = images.get(ins.get("image_id") or "", [])
        workloads.append(
            {
                "runtime": "docker",
                "namespace": c["compose_project"],
                "name": c["name"],
                "image": c["image"],
                "image_digest": _digest_of(c["image"], digests),
                "state": c["state"],
                "status_text": c["status_text"],
                "restarts": ins.get("restarts"),
                "health": ins.get("health"),
                "ports": c["ports"],
                "owner": None,
                "node": None,
                "compose_project": c["compose_project"],
                "compose_service": c["compose_service"],
            }
        )
    workloads.extend(pods)
    if docker.get("present") and not docker.get("error"):
        docker["containers"] = sum(1 for w in workloads if w["runtime"] == "docker")
        docker["running"] = sum(1 for w in workloads if w["runtime"] == "docker" and w["state"] == "running")
    if k8s.get("present") and not k8s.get("error"):
        k8s["pods"] = len(pods)
        k8s["running"] = sum(1 for p in pods if p["state"] == "running")
        k8s["namespaces"] = len({p["namespace"] for p in pods})
    return {
        "hostname": host["hostname"],
        "docker": docker,
        "kubernetes": k8s,
        "workloads": workloads,
        "ignored": ignored,
    }


def _pod(line: str) -> dict[str, Any] | None:
    parts = line.split("\t")
    if len(parts) != 10:
        return None
    _, ns, name, phase, node, imgs, restarts, ready, image_ids, owner = parts
    ns_v, name_v = _name(ns), _name(name)
    if not ns_v or not name_v:
        return None
    images = [i for i in (_image(x) for x in imgs.split()[:20]) if i]
    counts = [int(x) for x in restarts.split() if x.isdigit()]
    readies = ready.split()
    digests = [m.group(0) for m in (_DIGEST.search(x) for x in image_ids.split()[:20]) if m]
    owner_v = _text(owner, 300)
    state = PHASES.get(phase.strip(), "unknown")
    return {
        "runtime": "kubernetes",
        "namespace": ns_v,
        "name": name_v,
        "image": ", ".join(images)[:500] or None,
        "image_digest": (", ".join(digests)[:500] or None),
        "state": state,
        "status_text": (f"{sum(1 for r in readies if r == 'true')}/{len(readies)} prêts" if readies else None),
        "restarts": sum(counts) if counts else None,
        "health": None,
        "ports": None,
        "owner": owner_v if owner_v and owner_v != "/" else None,
        "node": _name(node),
        "compose_project": None,
        "compose_service": None,
    }
