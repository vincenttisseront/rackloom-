"""Mise à jour de l'appliance Rackloom, côté hôte (ADR-0012).

Programme root, hors conteneur, au même niveau que rackloom.service et
rackloom-firstboot. Il ne fait confiance ni à l'API, ni au réseau, ni à un
fichier déposé : chaque étape revérifie la signature Ed25519 de l'éditeur
(clés publiques dans /usr/share/rackloom/release-keys) et le SHA-256 de chaque
fichier contre le manifeste signé.

L'API ne fait que déposer une demande JSON à schéma fermé dans requests/ ;
l'état est publié dans status/state.json, lu par l'API en lecture seule.

Bibliothèque standard seulement (python3 d'Ubuntu Server) ; la signature est
vérifiée par OpenSSL (Ed25519, -rawin).
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

FORMAT = "rackloom.appliance_release.v1"
VERSION_RE = re.compile(r"^(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,5})$")
FILE_NAME_RE = re.compile(r"^rackloom-\d+\.\d+\.\d+(-images-[a-z0-9-]+\.tar\.gz|-payload\.tar\.gz)$")
REQUEST_ID_RE = re.compile(r"^[0-9a-f-]{36}$")
ACTIONS = ("check", "download", "apply", "rollback", "import")
REQUEST_MAX_BYTES = 4096
MANIFEST_MAX_BYTES = 256 * 1024
FILE_MAX_BYTES = 4 * 1024**3
UPLOAD_NAME = "upload.tar"
API_UID = 10001
KEEP_VERSIONS = 2
LOG_LINES = 200
HISTORY = 20
DEFAULT_RELEASES_URL = "https://api.github.com/repos/vincenttisseront/rackloom-/releases"


class UpdateError(Exception):
    """Refus ou échec lisible par l'administrateur (aucun secret, aucun contenu non fiable)."""


class FetchError(UpdateError):
    """Échec réseau d'un téléchargement : code HTTP (0 sans réponse) et limite de l'API GitHub."""

    def __init__(self, message: str, *, status: int = 0, rate_limited: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.rate_limited = rate_limited


def display_url(url: str) -> str:
    """URL sans la requête (les liens signés des fichiers de release sont longs et changent à chaque fois)."""
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))[:300]


def http_failure(url: str, exc: urllib.error.HTTPError) -> FetchError:
    """Message lisible : URL, code HTTP et, si GitHub limite l'adresse publique, l'heure de reprise."""
    headers = exc.headers
    remaining = headers.get("X-RateLimit-Remaining") if headers is not None else None
    reset = headers.get("X-RateLimit-Reset") if headers is not None else None
    retry_after = headers.get("Retry-After") if headers is not None else None
    rate_limited = exc.code in (403, 429) and (remaining == "0" or retry_after is not None)
    msg = f"téléchargement impossible : HTTP {exc.code} sur {display_url(url)}"
    if rate_limited:
        msg += " (limite de requêtes de l'API GitHub atteinte pour l'adresse publique de l'appliance"
        if reset and reset.isdigit():
            msg += ", reprise à " + datetime.fromtimestamp(int(reset), UTC).strftime("%H:%M UTC")
        msg += ")"
    return FetchError(msg, status=exc.code, rate_limited=rate_limited)


def github_web_base(releases_url: str) -> str | None:
    """https://api.github.com/repos/O/R/releases -> https://github.com/O/R ; None pour un autre serveur."""
    m = re.fullmatch(r"https://api\.github\.com/repos/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/releases/?", releases_url)
    return f"https://github.com/{m.group(1)}/{m.group(2)}" if m else None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def semver(value: str) -> tuple[int, int, int]:
    m = VERSION_RE.match(value)
    if not m:
        raise UpdateError(f"version invalide : {value[:40]!r}")
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


# --------------------------------------------------------------------- chemins


@dataclass
class Paths:
    root: Path = Path("/")

    def p(self, rel: str) -> Path:
        return self.root / rel.lstrip("/")

    @property
    def conf(self) -> Path:
        return self.p("/etc/rackloom/update.conf")

    @property
    def version_file(self) -> Path:
        return self.p("/etc/rackloom/VERSION")

    @property
    def env_file(self) -> Path:
        return self.p("/etc/rackloom/appliance.env")

    @property
    def keys(self) -> Path:
        return self.p("/usr/share/rackloom/release-keys")

    @property
    def base(self) -> Path:
        return self.p("/var/lib/rackloom/update")

    @property
    def requests(self) -> Path:
        return self.base / "requests"

    @property
    def incoming(self) -> Path:
        return self.base / "incoming"

    @property
    def status_dir(self) -> Path:
        return self.base / "status"

    @property
    def status(self) -> Path:
        return self.status_dir / "state.json"

    @property
    def snapshots(self) -> Path:
        return self.base / "snapshots"

    @property
    def lock(self) -> Path:
        return self.base / ".lock"

    @property
    def releases(self) -> Path:
        return self.p("/opt/rackloom/releases")

    @property
    def compose_dir(self) -> Path:
        return self.p("/opt/rackloom/compose")

    def release(self, version: str) -> Path:
        semver(version)
        return self.releases / version


# ------------------------------------------------------------- manifeste signé


def load_public_keys(directory: Path) -> dict[str, Path]:
    keys: dict[str, Path] = {}
    if directory.is_dir():
        for pem in sorted(directory.glob("*.pem")):
            keys[pem.stem] = pem
    return keys


def verify_signature(manifest: bytes, signature: bytes, keys_dir: Path) -> str:
    """Retourne l'identifiant de la clé qui a signé ; lève UpdateError sinon."""
    keys = load_public_keys(keys_dir)
    if not keys:
        raise UpdateError("aucune clé publique de release installée")
    if len(signature) != 64:
        raise UpdateError("signature de release invalide")
    with tempfile.TemporaryDirectory() as tmp:
        m, s = Path(tmp, "m"), Path(tmp, "s")
        m.write_bytes(manifest)
        s.write_bytes(signature)
        for key_id, pem in keys.items():
            res = subprocess.run(
                ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(pem), "-rawin",
                 "-in", str(m), "-sigfile", str(s)],
                capture_output=True, check=False,
            )
            if res.returncode == 0:
                return key_id
    raise UpdateError("signature de release refusée : aucune clé de confiance ne la vérifie")


def parse_manifest(raw: bytes) -> dict[str, Any]:
    if len(raw) > MANIFEST_MAX_BYTES:
        raise UpdateError("manifeste trop volumineux")
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise UpdateError("manifeste illisible") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise UpdateError("format de manifeste inconnu")
    version = str(data.get("version", ""))
    semver(version)
    semver(str(data.get("min_from_version", "")))
    files = data.get("files")
    if not isinstance(files, list) or not files:
        raise UpdateError("manifeste sans fichiers")
    names = set()
    for f in files:
        if not isinstance(f, dict) or set(f) != {"name", "size", "sha256"}:
            raise UpdateError("entrée de fichier invalide dans le manifeste")
        name = f["name"]
        if not isinstance(name, str) or not FILE_NAME_RE.match(name) or not name.startswith(f"rackloom-{version}-"):
            raise UpdateError("nom de fichier refusé dans le manifeste")
        if not isinstance(f["size"], int) or not 0 < f["size"] <= FILE_MAX_BYTES:
            raise UpdateError(f"taille refusée pour {name}")
        if not isinstance(f["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", f["sha256"]):
            raise UpdateError(f"empreinte refusée pour {name}")
        names.add(name)
    if f"rackloom-{version}-payload.tar.gz" not in names:
        raise UpdateError("manifeste sans payload hôte")
    if not any("-images-" in n for n in names):
        raise UpdateError("manifeste sans images")
    if len(names) != len(files):
        raise UpdateError("fichier en double dans le manifeste")
    return data


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verified_release(paths: Paths, version: str, *, require_files: bool) -> dict[str, Any]:
    """Relit et revérifie une release posée dans /opt/rackloom/releases/<version>."""
    return verify_dir(paths.release(version), version, paths.keys, require_files=require_files)


def verify_dir(rel: Path, version: str, keys: Path, *, require_files: bool) -> dict[str, Any]:
    mpath, spath = rel / f"rackloom-{version}.manifest.json", rel / f"rackloom-{version}.manifest.sig"
    if not mpath.is_file() or not spath.is_file():
        raise UpdateError(f"release {version} absente de l'appliance")
    raw = mpath.read_bytes()
    key_id = verify_signature(raw, spath.read_bytes(), keys)
    manifest = parse_manifest(raw)
    if manifest["version"] != version:
        raise UpdateError("le manifeste ne correspond pas à la version demandée")
    if require_files:
        for f in manifest["files"]:
            fp = rel / f["name"]
            if not fp.is_file() or fp.stat().st_size != f["size"] or sha256_file(fp) != f["sha256"]:
                raise UpdateError(f"fichier absent ou altéré : {f['name']}")
    manifest["_key_id"] = key_id
    return manifest


def files_present(paths: Paths, version: str) -> bool:
    """Contrôle rapide (tailles) pour l'affichage ; apply et download revérifient les empreintes."""
    rel = paths.release(version)
    try:
        manifest = parse_manifest((rel / f"rackloom-{version}.manifest.json").read_bytes())
    except (OSError, UpdateError):
        return False
    for f in manifest["files"]:
        fp = rel / f["name"]
        if not fp.is_file() or fp.stat().st_size != f["size"]:
            return False
    return True


# ------------------------------------------------------------------ hôte réel


class Host:
    """Actions privilégiées. Remplacée par un double dans les tests."""

    def __init__(self, paths: Paths) -> None:
        self.paths = paths

    def _compose(self) -> list[str]:
        return ["docker", "compose", "--env-file", str(self.paths.env_file),
                "-f", str(self.paths.compose_dir / "compose.yaml")]

    def run(self, cmd: list[str], timeout: int = 1800) -> str:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        if res.returncode != 0:
            tail = (res.stderr or res.stdout).strip().splitlines()[-5:]
            raise UpdateError(f"« {' '.join(cmd[:4])} … » en échec : " + " | ".join(tail))
        return res.stdout

    def docker_load(self, archive: Path) -> None:
        self.run(["docker", "load", "--quiet", "-i", str(archive)])

    def active_jobs(self) -> int:
        # « jobs list » sans option : compris aussi par les versions sans --active (0.3.0).
        out = self.run([*self._compose(), "run", "--rm", "-T", "cli", "jobs", "list"], timeout=600)
        return count_active(out)

    def stop_stack(self) -> None:
        self.run(["systemctl", "stop", "rackloom.service"], timeout=600)
        # rackloom.service peut être inactif (pile lancée par firstboot) : arrêt explicite.
        self.run([*self._compose(), "down"], timeout=600)

    def start_postgres(self) -> None:
        self.run([*self._compose(), "up", "-d", "--wait", "postgres"], timeout=900)

    def migrate(self) -> None:
        # Comme au premier démarrage : crée les clés qu'une nouvelle version ajoute (ADR-0015 : model-token)
        # et les recopie vers l'API. `keys init` ne remplace jamais une clé existante.
        self.run([*self._compose(), "run", "--rm", "--no-deps", "init"], timeout=600)
        self.run([*self._compose(), "run", "--rm", "cli", "migrate"], timeout=1800)
        self.run([*self._compose(), "run", "--rm", "cli", "catalog", "load"], timeout=900)

    def start_stack(self) -> None:
        self.run(["systemctl", "daemon-reload"])
        self.run(["systemctl", "restart", "rackloom.service"], timeout=1800)

    def pgdata_dir(self) -> Path:
        out = self.run(["docker", "volume", "inspect", "-f", "{{.Mountpoint}}", "rackloom_pgdata"]).strip()
        return Path(out)

    def snapshot_pgdata(self, dest: Path) -> None:
        src = self.pgdata_dir()
        dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = dest.with_suffix(".part")
        self.run(["tar", "--numeric-owner", "--xattrs", "-C", str(src), "-cf", str(tmp), "."])
        tmp.rename(dest)

    def restore_pgdata(self, snapshot: Path) -> None:
        dst = self.pgdata_dir()
        for child in dst.iterdir():
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
        self.run(["tar", "--numeric-owner", "--xattrs", "-C", str(dst), "-xf", str(snapshot)])

    def free_bytes(self, path: Path) -> int:
        return shutil.disk_usage(path).free

    def prune_images(self, keep: set[str]) -> None:
        out = self.run(["docker", "image", "ls", "--format", "{{.Repository}}:{{.Tag}}", "rackloom/*"])
        for ref in out.split():
            tag = ref.rsplit(":", 1)[-1]
            if VERSION_RE.match(tag) and tag not in keep:
                subprocess.run(["docker", "image", "rm", ref], capture_output=True, check=False)

    def fetch(self, url: str, dest: Path | None, max_bytes: int) -> bytes:
        """GET HTTPS borné. Écrit dans dest (flux) ou retourne le contenu."""
        if not url.startswith("https://"):
            raise UpdateError("seules les URL HTTPS sont acceptées")
        req = urllib.request.Request(url, headers={"Accept": "application/octet-stream, application/json",
                                                   "User-Agent": "rackloom-appliance-update"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 (https vérifié)
                if dest is None:
                    data = resp.read(max_bytes + 1)
                    if len(data) > max_bytes:
                        raise UpdateError("réponse trop volumineuse")
                    return bytes(data)
                total = 0
                with dest.open("wb") as fh:
                    for chunk in iter(lambda: resp.read(1024 * 1024), b""):
                        total += len(chunk)
                        if total > max_bytes:
                            raise UpdateError("téléchargement plus gros qu'annoncé")
                        fh.write(chunk)
                return b""
        except urllib.error.HTTPError as exc:
            raise http_failure(url, exc) from exc
        except urllib.error.URLError as exc:
            reason = exc.reason if isinstance(exc.reason, str) else type(exc.reason).__name__
            raise FetchError(f"téléchargement impossible : {reason[:120]} sur {display_url(url)}") from exc
        except OSError as exc:
            raise FetchError(f"téléchargement impossible ({type(exc).__name__}) sur {display_url(url)}") from exc

    def redirect_target(self, url: str) -> str:
        """Location d'une redirection HTTPS, sans la suivre (page web « dernière release » de GitHub)."""
        if not url.startswith("https://"):
            raise UpdateError("seules les URL HTTPS sont acceptées")
        req = urllib.request.Request(url, method="HEAD",  # noqa: S310 (https vérifié)
                                     headers={"User-Agent": "rackloom-appliance-update"})
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(req, timeout=60) as resp:
                status, location = resp.status, resp.headers.get("Location")
        except urllib.error.HTTPError as exc:
            if exc.code not in (301, 302, 303, 307, 308):
                raise http_failure(url, exc) from exc
            status, location = exc.code, exc.headers.get("Location")
        except OSError as exc:
            raise FetchError(f"téléchargement impossible ({type(exc).__name__}) sur {display_url(url)}") from exc
        if not location:
            raise FetchError(f"aucune redirection (HTTP {status}) sur {display_url(url)}", status=status)
        return urllib.parse.urljoin(url, location)


# ------------------------------------------------------------------- l'outil


@dataclass
class Updater:
    paths: Paths
    host: Host
    log_lines: list[str] = field(default_factory=list)

    # --- état publié ---------------------------------------------------------

    def read_state(self) -> dict[str, Any]:
        try:
            data = json.loads(self.paths.status.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def write_state(self, **changes: Any) -> dict[str, Any]:
        state = self.read_state()
        state.update(changes)
        state["schema"] = 1
        state["current_version"] = self.current_version()
        state["downloaded"] = [v for v in self.local_versions() if files_present(self.paths, v)]
        state["rollback_version"] = self.rollback_target()
        state["updated_at"] = now()
        self.paths.status_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.paths.status_dir, 0o755)
        tmp = self.paths.status.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1))
        os.chmod(tmp, 0o644)
        tmp.replace(self.paths.status)
        return state

    def log(self, message: str) -> None:
        line = f"{now()} {message}"
        print(f"rackloom-update: {message}", flush=True)
        self.log_lines.append(line)
        state = self.read_state()
        op = state.get("operation") or {}
        op["log"] = (op.get("log") or [])[-LOG_LINES:] + [line]
        op["step"] = message
        self.write_state(operation=op)

    def begin(self, request_id: str | None, action: str, version: str | None) -> None:
        self.write_state(operation={"request_id": request_id, "action": action, "version": version,
                                    "state": "running", "step": "démarrage", "started_at": now(),
                                    "finished_at": None, "log": []})

    def finish(self, outcome: str, message: str) -> None:
        state = self.read_state()
        op = state.get("operation") or {}
        op.update({"state": outcome, "message": message, "finished_at": now()})
        history = (state.get("history") or [])[-(HISTORY - 1):]
        history.append({k: op.get(k) for k in ("request_id", "action", "version", "state", "message",
                                                 "started_at", "finished_at")})
        self.write_state(operation=op, history=history)

    # --- versions ------------------------------------------------------------

    def current_version(self) -> str | None:
        try:
            v = self.paths.version_file.read_text().strip()
            semver(v)
            return v
        except (OSError, UpdateError):
            return None

    def local_versions(self) -> list[str]:
        if not self.paths.releases.is_dir():
            return []
        out = [d.name for d in self.paths.releases.iterdir() if d.is_dir() and VERSION_RE.match(d.name)]
        return sorted(out, key=semver)

    def rollback_target(self) -> str | None:
        """Version précédente dont on possède le payload, les images et l'instantané de base."""
        cur = self.current_version()
        if cur is None:
            return None
        candidates = [v for v in self.local_versions() if semver(v) < semver(cur)
                      and (self.paths.snapshots / v / "pgdata.tar").is_file()
                      and (self.paths.release(v) / f"rackloom-{v}-payload.tar.gz").is_file()]
        return candidates[-1] if candidates else None

    # --- configuration ------------------------------------------------------

    def config(self) -> dict[str, str]:
        conf = {"RELEASES_URL": DEFAULT_RELEASES_URL, "CHECK": "1"}
        with contextlib.suppress(OSError):
            for line in self.paths.conf.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    if k.strip() in conf:
                        conf[k.strip()] = v.strip().strip('"')
        return conf

    # --- vérification de disponibilité -------------------------------------

    def check(self) -> str:
        conf = self.config()
        if conf["CHECK"] != "1":
            raise UpdateError("vérification en ligne désactivée (/etc/rackloom/update.conf)")
        url = conf["RELEASES_URL"]
        try:
            return self._check(url)
        except UpdateError as exc:
            self.write_state(last_check={"at": now(), "result": str(exc)[:500]})
            raise

    def _check(self, url: str) -> str:
        try:
            listing = json.loads(self.host.fetch(f"{url}?per_page=20", None, 2 * 1024 * 1024))
        except FetchError as exc:
            web = github_web_base(url)
            if not exc.rate_limited or web is None:
                raise
            # API limitée à 60 requêtes par heure et par adresse publique, souvent partagée par tout un site :
            # la page web « dernière release » et les liens de téléchargement ne sont pas comptés.
            # Rien ne change côté confiance : le manifeste reste vérifié par sa signature.
            self.log(f"{exc} ; repli sur {web}/releases/latest")
            return self._check_web(web)
        best: tuple[tuple[int, int, int], dict[str, Any]] | None = None
        for rel in listing if isinstance(listing, list) else []:
            tag = str(rel.get("tag_name", ""))
            if rel.get("draft") or rel.get("prerelease") or not tag.startswith("v") or not VERSION_RE.match(tag[1:]):
                continue
            if best is None or semver(tag[1:]) > best[0]:
                best = (semver(tag[1:]), rel)
        if best is None:
            self.write_state(last_check={"at": now(), "result": "aucune release publiée"}, available=None)
            return "aucune release publiée"
        rel = best[1]
        version = str(rel["tag_name"])[1:]
        assets = {a["name"]: a["browser_download_url"] for a in rel.get("assets", [])
                  if isinstance(a, dict) and isinstance(a.get("name"), str)}
        return self._record_release(version, assets, notes=str(rel.get("body") or "")[:20000],
                                    published_at=rel.get("published_at"), url=rel.get("html_url"))

    def _check_web(self, web: str) -> str:
        target = self.host.redirect_target(f"{web}/releases/latest")
        m = re.fullmatch(re.escape(web) + r"/releases/tag/v([0-9.]+)", target)
        if not m or not VERSION_RE.match(m.group(1)):
            raise UpdateError(f"dernière release introuvable sur {web}/releases/latest")
        version = m.group(1)
        download = f"{web}/releases/download/v{version}"
        names = [f"rackloom-{version}.manifest.json", f"rackloom-{version}.manifest.sig"]
        assets = {n: f"{download}/{n}" for n in names}
        # Les autres fichiers sont nommés par le manifeste signé ; leurs liens suivent le même schéma.
        notes = ("Notes de version non chargées : l'API GitHub limite l'adresse publique de l'appliance. "
                 "Voir la release.")
        return self._record_release(version, assets, notes=notes, published_at=None,
                                    url=f"{web}/releases/tag/v{version}", download_base=download)

    def _record_release(self, version: str, assets: dict[str, str], *, notes: str, published_at: Any,
                        url: Any, download_base: str | None = None) -> str:
        mname, sname = f"rackloom-{version}.manifest.json", f"rackloom-{version}.manifest.sig"
        if mname not in assets or sname not in assets:
            raise UpdateError(f"release {version} sans manifeste signé")
        raw = self.host.fetch(assets[mname], None, MANIFEST_MAX_BYTES)
        sig = self.host.fetch(assets[sname], None, 1024)
        verify_signature(raw, sig, self.paths.keys)
        manifest = parse_manifest(raw)
        if manifest["version"] != version:
            raise UpdateError("le manifeste ne correspond pas au tag de la release")
        rel_dir = self.paths.release(version)
        rel_dir.mkdir(parents=True, exist_ok=True)
        (rel_dir / mname).write_bytes(raw)
        (rel_dir / sname).write_bytes(sig)
        wanted = {f["name"] for f in manifest["files"]}
        if download_base is not None:
            assets = {**{n: f"{download_base}/{n}" for n in wanted}, **assets}
        urls = {n: assets[n] for n in wanted if n in assets}
        (rel_dir / "assets.json").write_text(json.dumps(urls))
        available = self._available_view(manifest, notes=notes, published_at=published_at, url=url)
        self.write_state(last_check={"at": now(), "result": "ok"}, available=available)
        return version

    def _available_view(self, manifest: dict[str, Any], *, notes: str, published_at: Any, url: Any) -> dict[str, Any]:
        cur = self.current_version()
        version = manifest["version"]
        newer = cur is None or semver(version) > semver(cur)
        compatible = cur is not None and semver(manifest["min_from_version"]) <= semver(cur)
        return {
            "version": version,
            "min_from_version": manifest["min_from_version"],
            "newer": newer,
            "compatible": compatible,
            "size_bytes": sum(f["size"] for f in manifest["files"]),
            "notes": notes,
            "published_at": published_at if isinstance(published_at, str) else None,
            "url": url if isinstance(url, str) and url.startswith("https://github.com/") else None,
            "commit": str(manifest.get("commit", ""))[:40],
        }

    # --- téléchargement / import -------------------------------------------

    def download(self, version: str) -> None:
        manifest = verified_release(self.paths, version, require_files=False)
        rel_dir = self.paths.release(version)
        try:
            urls = json.loads((rel_dir / "assets.json").read_text())
        except (OSError, ValueError) as exc:
            raise UpdateError("vérifier la disponibilité avant de télécharger") from exc
        need = sum(f["size"] for f in manifest["files"])
        if self.host.free_bytes(rel_dir) < need + 2 * 1024**3:
            raise UpdateError("place disque insuffisante pour télécharger la release")
        for f in manifest["files"]:
            dest = rel_dir / f["name"]
            if dest.is_file() and dest.stat().st_size == f["size"] and sha256_file(dest) == f["sha256"]:
                continue
            url = urls.get(f["name"])
            if not isinstance(url, str):
                raise UpdateError(f"fichier absent de la release : {f['name']}")
            self.log(f"téléchargement de {f['name']} ({f['size'] // (1024 * 1024)} Mio)")
            part = dest.with_name(dest.name + ".part")
            self.host.fetch(url, part, f["size"])
            if part.stat().st_size != f["size"] or sha256_file(part) != f["sha256"]:
                part.unlink(missing_ok=True)
                raise UpdateError(f"empreinte incorrecte : {f['name']}")
            part.replace(dest)
        verified_release(self.paths, version, require_files=True)

    def import_upload(self) -> str:
        """Importe incoming/upload.tar déposé par l'API (ou à la main). Copie d'abord, vérifie ensuite."""
        src = self.paths.incoming / UPLOAD_NAME
        staging = Path(tempfile.mkdtemp(prefix=".import-", dir=self.paths.releases))
        try:
            local = staging / "upload.tar"
            copy_untrusted(src, local)
            with tarfile.open(local, "r:") as tar:
                members = tar.getmembers()
                manifests = [m for m in members if re.fullmatch(r"rackloom-\d+\.\d+\.\d+\.manifest\.json", m.name)]
                if len(manifests) != 1:
                    raise UpdateError("archive sans manifeste unique")
                version = manifests[0].name[len("rackloom-"):-len(".manifest.json")]
                semver(version)
                allowed = {f"rackloom-{version}.manifest.json", f"rackloom-{version}.manifest.sig"}
                for m in members:
                    if not m.isfile() or "/" in m.name or m.name.startswith("."):
                        raise UpdateError("archive refusée : entrée non autorisée")
                    if m.name not in allowed and not FILE_NAME_RE.match(m.name):
                        raise UpdateError("archive refusée : fichier inattendu")
                    if m.size > FILE_MAX_BYTES:
                        raise UpdateError("archive refusée : fichier trop gros")
                out = staging / "release"
                out.mkdir()
                for m in members:
                    fh = tar.extractfile(m)
                    if fh is None:
                        raise UpdateError("archive illisible")
                    with fh, (out / m.name).open("wb") as dst:
                        shutil.copyfileobj(fh, dst)
            local.unlink()
            verify_dir(out, version, self.paths.keys, require_files=True)
            if version == self.current_version():
                raise UpdateError(f"{version} est déjà la version installée")
            target = self.paths.release(version)
            if target.exists():
                shutil.rmtree(target)
            out.rename(target)
            manifest = parse_manifest((target / f"rackloom-{version}.manifest.json").read_bytes())
            self.write_state(available=self._available_view(manifest, notes="", published_at=None, url=None))
            return version
        except (tarfile.TarError, OSError) as exc:
            raise UpdateError(f"archive illisible ({type(exc).__name__})") from exc
        finally:
            shutil.rmtree(staging, ignore_errors=True)
            with contextlib.suppress(OSError):
                src.unlink()

    # --- application ---------------------------------------------------------

    def install_payload(self, version: str) -> None:
        """Pose compose/, unités et scripts de la version. /opt/rackloom/compose est remplacé entièrement."""
        archive = self.paths.release(version) / f"rackloom-{version}-payload.tar.gz"
        with tarfile.open(archive, "r:gz") as tar:
            members = []
            for m in tar.getmembers():
                name = m.name.removeprefix("./")
                if name in ("", ".", "VERSION"):
                    continue
                if not payload_path_allowed(name.rstrip("/"), is_dir=m.isdir()):
                    raise UpdateError(f"payload refusé : {name[:80]}")
                if ".." in Path(name).parts or not (m.isfile() or m.isdir()):
                    raise UpdateError(f"payload refusé : {name[:80]}")
                members.append(m)
            if self.paths.compose_dir.exists():
                shutil.rmtree(self.paths.compose_dir)
            for m in members:
                name = m.name.removeprefix("./")
                dest = self.paths.root / name
                if m.isdir():
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                fh = tar.extractfile(m)
                if fh is None:
                    raise UpdateError("payload illisible")
                tmp = dest.with_name(f".{dest.name}.rlu")
                with fh, tmp.open("wb") as out:
                    shutil.copyfileobj(fh, out)
                os.chmod(tmp, m.mode & 0o755)
                tmp.replace(dest)
        self.set_version(version)

    def set_version(self, version: str) -> None:
        self.paths.version_file.write_text(version + "\n")
        lines = []
        with contextlib.suppress(OSError):
            lines = [ln for ln in self.paths.env_file.read_text().splitlines()
                     if not ln.startswith("RACKLOOM_IMAGE_TAG=")]
        lines.append(f"RACKLOOM_IMAGE_TAG={version}")
        self.paths.env_file.write_text("\n".join(lines) + "\n")

    def apply(self, version: str) -> None:
        cur = self.current_version()
        if cur is None:
            raise UpdateError("version installée inconnue (/etc/rackloom/VERSION)")
        manifest = verified_release(self.paths, version, require_files=True)
        if semver(version) <= semver(cur):
            raise UpdateError(f"{version} n'est pas plus récente que la version installée {cur}")
        if semver(manifest["min_from_version"]) > semver(cur):
            raise UpdateError(f"{version} exige au moins {manifest['min_from_version']} (installée : {cur})")
        if not (self.paths.release(cur) / f"rackloom-{cur}-payload.tar.gz").is_file():
            raise UpdateError(f"payload de la version {cur} absent : retour arrière impossible, mise à jour refusée")
        images = sum(f["size"] for f in manifest["files"] if "-images-" in f["name"])
        if self.host.free_bytes(self.paths.base) < 3 * images + 4 * 1024**3:
            raise UpdateError("place disque insuffisante (images, copie de la base et marge)")
        self.log(f"clé de release {manifest['_key_id']}, {cur} → {version}")
        active = self.host.active_jobs()
        if active:
            raise UpdateError(f"{active} job(s) en cours : attendre leur fin, rien n'a été modifié")
        for f in manifest["files"]:
            if "-images-" in f["name"]:
                self.log(f"chargement de {f['name']}")
                self.host.docker_load(self.paths.release(version) / f["name"])

        self.log("arrêt de la pile")
        self.host.stop_stack()
        snapshot = self.paths.snapshots / cur / "pgdata.tar"
        self.log(f"copie de la base (version {cur})")
        if snapshot.exists():
            snapshot.unlink()
        self.host.snapshot_pgdata(snapshot)
        try:
            self.log(f"installation des fichiers de {version}")
            self.install_payload(version)
            self.log("démarrage de PostgreSQL")
            self.host.start_postgres()
            self.log("migrations et catalogue")
            self.host.migrate()
            self.log("démarrage de la pile et contrôle de santé")
            self.host.start_stack()
        except UpdateError as exc:
            self.log(f"échec : {exc}")
            self.log(f"retour arrière automatique vers {cur}")
            self.restore(cur, snapshot)
            raise RolledBack(f"mise à jour vers {version} en échec, revenu à {cur} : {exc}") from exc
        self.log(f"Rackloom {version} démarré")
        self.prune(keep={version, cur})

    def restore(self, version: str, snapshot: Path) -> None:
        try:
            with contextlib.suppress(UpdateError):
                self.host.stop_stack()
            self.host.restore_pgdata(snapshot)
            self.install_payload(version)
            self.host.start_stack()
        except Exception as exc:
            self.write_state(broken={"at": now(), "version": version, "message": str(exc)[:500]})
            raise UpdateError(f"retour arrière vers {version} en échec : appliance arrêtée, "
                              f"procédure de restauration (ADR-0004 §9). Détail : {exc}") from exc

    def rollback(self) -> str:
        target = self.rollback_target()
        cur = self.current_version()
        if target is None or cur is None:
            raise UpdateError("aucune version précédente conservée")
        self.log(f"retour arrière manuel {cur} → {target} (les données écrites depuis la mise à jour sont perdues)")
        self.restore(target, self.paths.snapshots / target / "pgdata.tar")
        # L'instantané consommé n'autorise pas un second retour arrière sur des données plus récentes.
        (self.paths.snapshots / target / "pgdata.tar").unlink(missing_ok=True)
        return target

    def prune(self, keep: set[str]) -> None:
        versions = self.local_versions()
        cur = self.current_version()
        kept = {v for v in versions if cur and semver(v) <= semver(cur)}
        kept = set(sorted(kept, key=semver)[-KEEP_VERSIONS:]) | keep
        newer = {v for v in versions if cur and semver(v) > semver(cur)}
        for v in versions:
            if v not in kept and v not in newer:
                shutil.rmtree(self.paths.release(v), ignore_errors=True)
                shutil.rmtree(self.paths.snapshots / v, ignore_errors=True)
        if self.paths.snapshots.is_dir():
            for d in self.paths.snapshots.iterdir():
                if d.name not in kept:
                    shutil.rmtree(d, ignore_errors=True)
        with contextlib.suppress(UpdateError):
            self.host.prune_images(kept)

    # --- demandes de l'API -------------------------------------------------

    def process_requests(self) -> int:
        handled = 0
        if not self.paths.requests.is_dir():
            return 0
        for entry in sorted(self.paths.requests.iterdir()):
            if not entry.name.endswith(".json"):
                continue
            try:
                req = read_request(entry)
            except UpdateError as exc:
                self.begin(None, "invalid", None)
                self.finish("refused", f"demande refusée : {exc}")
                continue
            finally:
                with contextlib.suppress(OSError):
                    entry.unlink()
            self.execute(req["action"], req.get("version"), req["request_id"])
            handled += 1
        return handled

    def execute(self, action: str, version: str | None, request_id: str | None) -> bool:
        self.begin(request_id, action, version)
        try:
            if action == "check":
                found = self.check()
                msg = f"dernière release : {found}"
            elif action == "download":
                assert version is not None
                self.download(version)
                msg = f"release {version} téléchargée et vérifiée"
            elif action == "import":
                found = self.import_upload()
                msg = f"archive {found} importée et vérifiée"
            elif action == "apply":
                assert version is not None
                self.apply(version)
                msg = f"Rackloom {version} installé"
            elif action == "rollback":
                found = self.rollback()
                msg = f"revenu à {found}"
            else:
                raise UpdateError("action inconnue")
        except RolledBack as exc:
            self.finish("rolled_back", str(exc))
            return False
        except UpdateError as exc:
            self.finish("failed", str(exc))
            return False
        except Exception as exc:  # noqa: BLE001 : l'état doit toujours refléter l'échec
            self.finish("failed", f"erreur inattendue ({type(exc).__name__})")
            raise
        self.finish("succeeded", msg)
        return True


class RolledBack(UpdateError):
    pass


PAYLOAD_ROOTS = ("opt/rackloom", "usr/lib/systemd", "usr/local/sbin", "usr/local/lib/rackloom", "usr/share/rackloom")


def payload_path_allowed(name: str, *, is_dir: bool) -> bool:
    """Fichiers sous les racines du payload ; dossiers sous une racine ou parents d'une racine."""
    if any(name.startswith(root + "/") for root in PAYLOAD_ROOTS):
        return True
    return is_dir and any(root == name or root.startswith(name + "/") for root in PAYLOAD_ROOTS)


def count_active(jobs_list: str) -> int:
    """Lignes « <id> <kind> <state> … » de « rackloom jobs list » dont l'état est en cours."""
    return sum(1 for line in jobs_list.splitlines()
               if len(line.split()) >= 3 and line.split()[2] in ("leased", "running"))


def read_request(entry: Path) -> dict[str, Any]:
    """Lit une demande déposée par l'API : fichier régulier, sans lien, borné, schéma fermé."""
    try:
        fd = os.open(entry, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise UpdateError("demande illisible") from exc
    with os.fdopen(fd, "rb") as fh:
        st = os.fstat(fh.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > REQUEST_MAX_BYTES:
            raise UpdateError("demande refusée (fichier non régulier ou trop gros)")
        raw = fh.read(REQUEST_MAX_BYTES + 1)
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise UpdateError("demande illisible") from exc
    if not isinstance(data, dict):
        raise UpdateError("demande illisible")
    allowed = {"request_id", "action", "version", "requested_by", "audit_id", "requested_at"}
    if set(data) - allowed or not {"request_id", "action"} <= set(data):
        raise UpdateError("champs de demande refusés")
    if not isinstance(data["request_id"], str) or not REQUEST_ID_RE.match(data["request_id"]):
        raise UpdateError("identifiant de demande invalide")
    if data["action"] not in ACTIONS:
        raise UpdateError("action inconnue")
    needs_version = data["action"] in ("download", "apply")
    version = data.get("version")
    if needs_version:
        if not isinstance(version, str):
            raise UpdateError("version requise")
        semver(version)
    elif version is not None:
        raise UpdateError("version inattendue pour cette action")
    return data


def copy_untrusted(src: Path, dst: Path) -> None:
    try:
        fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise UpdateError("archive déposée introuvable") from exc
    with os.fdopen(fd, "rb") as fh, dst.open("wb") as out:
        st = os.fstat(fh.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise UpdateError("archive déposée refusée (fichier non régulier)")
        copied = 0
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            copied += len(chunk)
            if copied > 16 * FILE_MAX_BYTES:
                raise UpdateError("archive trop volumineuse")
            out.write(chunk)


def prepare_dirs(paths: Paths, api_uid: int = API_UID) -> None:
    """Arborescence d'échange avec l'API (appelée par firstboot et à chaque exécution)."""
    paths.base.mkdir(parents=True, exist_ok=True)
    os.chmod(paths.base, 0o755)
    for d, mode, owner in ((paths.requests, 0o770, api_uid), (paths.incoming, 0o770, api_uid),
                           (paths.status_dir, 0o755, 0), (paths.snapshots, 0o700, 0)):
        d.mkdir(exist_ok=True)
        if os.geteuid() == 0:
            os.chown(d, 0, owner)
        os.chmod(d, mode)
    paths.releases.mkdir(parents=True, exist_ok=True)


@contextlib.contextmanager
def locked(paths: Paths) -> Iterator[None]:
    paths.base.mkdir(parents=True, exist_ok=True)
    with paths.lock.open("w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rackloom-update", description="Mise à jour de l'appliance (ADR-0012)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="affiche l'état publié")
    sub.add_parser("check", help="cherche la dernière release (manifeste signé seulement)")
    d = sub.add_parser("download", help="télécharge et vérifie une release")
    d.add_argument("version")
    i = sub.add_parser("import", help="importe une archive -update.tar (sites sans Internet)")
    i.add_argument("archive")
    a = sub.add_parser("apply", help="applique une release téléchargée")
    a.add_argument("version")
    sub.add_parser("rollback", help="revient à la version précédente conservée")
    sub.add_parser("process-requests", help="traite les demandes déposées par l'API")
    sub.add_parser("prepare", help="crée l'arborescence d'échange avec l'API")
    args = parser.parse_args(argv)

    paths = Paths(Path(os.environ.get("RACKLOOM_UPDATE_ROOT", "/")))
    if os.geteuid() != 0 and "RACKLOOM_UPDATE_ROOT" not in os.environ:
        print("rackloom-update : exécuter avec sudo", file=sys.stderr)
        return 1
    updater = Updater(paths, Host(paths))
    if args.cmd == "status":
        print(json.dumps(updater.read_state(), ensure_ascii=False, indent=1))
        return 0
    prepare_dirs(paths)
    if args.cmd == "prepare":
        updater.write_state()
        return 0
    with locked(paths):
        if args.cmd == "process-requests":
            updater.process_requests()
            return 0
        if args.cmd == "import":
            dst = paths.incoming / UPLOAD_NAME
            shutil.copyfile(args.archive, dst)
            ok = updater.execute("import", None, None)
        else:
            ok = updater.execute(args.cmd, getattr(args, "version", None), None)
    state = updater.read_state()
    print(f"rackloom-update : {(state.get('operation') or {}).get('message', '')}",
          file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
