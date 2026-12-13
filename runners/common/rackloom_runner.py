"""Runner Rackloom : actions fermées sur Terraform CLI et Ansible Runner.

Chemins logiques fournis par le launcher via l'environnement :
  RACKLOOM_WORK   espace de travail jetable du job (lecture/écriture)
  RACKLOOM_STATE  dossier du state Terraform du stack (actions terraform)
  RACKLOOM_INFRA  dossier jetable des VM simulées du stack (démo)
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ACTIONS = {"tf_plan", "tf_apply", "tf_inspect", "ansible_play", "http_probe", "ssh_discover"}

MAX_LOG_BYTES = 256 * 1024


def _env_path(name: str) -> Path:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"variable {name} absente")
    return Path(value)


def _emit(out: Path, step: str, status: str, detail: str = "", **data) -> None:
    """Étapes structurées lues par le worker (jamais de sortie brute dans les événements)."""
    record = {"ts": time.time(), "step": step, "status": status, "detail": detail[:500], **data}
    with (out / "steps.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


_CURRENT: subprocess.Popen | None = None


def _forward(signum: int, _frame) -> None:
    """Relaie l'annulation à l'outil en cours (Terraform s'arrête proprement sur SIGINT)."""
    if _CURRENT is not None and _CURRENT.poll() is None:
        _CURRENT.send_signal(signum)


def _run(cmd: list[str], cwd: Path, log: Path, env: dict[str, str], timeout: int) -> int:
    global _CURRENT
    with log.open("ab") as fh:
        fh.write(f"$ {' '.join(cmd)}\n".encode())
        fh.flush()
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT)
        _CURRENT = proc
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            fh.write("\n[rackloom] délai d'exécution dépassé\n".encode())
            rc = 124
        finally:
            _CURRENT = None
    if log.stat().st_size > MAX_LOG_BYTES:
        data = log.read_bytes()
        log.write_bytes(data[:MAX_LOG_BYTES // 2] + "\n[...tronqué...]\n".encode() + data[-MAX_LOG_BYTES // 2:])
    return rc


def _tf_env(work: Path) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(work / "home"),
        "TF_IN_AUTOMATION": "1",
        "TF_INPUT": "0",
        "CHECKPOINT_DISABLE": "1",
        "TF_DATA_DIR": str(work / "tf" / ".terraform"),
    }
    for key in ("TF_CLI_CONFIG_FILE", "TF_PLUGIN_CACHE_DIR"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    (work / "home").mkdir(exist_ok=True)
    return env


def _tf_init(job: dict, work: Path, out: Path, env: dict[str, str], timeout: int) -> int:
    state = _env_path("RACKLOOM_STATE")
    tfdir = work / "tf"
    override = tfdir / "zz_rackloom_backend_override.tf"
    override.write_text('terraform {\n  backend "local" {}\n}\n', encoding="utf-8")
    rc = _run(
        [job["terraform_bin"], "init", "-input=false", "-lockfile=readonly",
         f"-backend-config=path={state / 'terraform.tfstate'}"],
        tfdir, out / "terraform.log", env, timeout,
    )
    _emit(out, "terraform_init", "ok" if rc == 0 else "error", exit_code=rc)
    return rc


def _tf_show_state(job: dict, work: Path, out: Path, env: dict[str, str], timeout: int) -> dict | None:
    state_file = _env_path("RACKLOOM_STATE") / "terraform.tfstate"
    if not state_file.exists():
        return {"exists": False, "lineage": None, "serial": None, "resources": []}
    raw = json.loads(state_file.read_text(encoding="utf-8"))
    resources = []
    for res in raw.get("resources", []):
        if res.get("mode") != "managed":
            continue
        for inst in res.get("instances", []):
            attrs = inst.get("attributes", {})
            address = f"{res['type']}.{res['name']}"
            if "index_key" in inst:
                address += f'["{inst["index_key"]}"]'
            resources.append({
                "address": address,
                "type": res["type"],
                "id": attrs.get("id"),
                "filename": attrs.get("filename"),
                "content_sha256": attrs.get("content_sha256"),
            })
    return {"exists": True, "lineage": raw.get("lineage"), "serial": raw.get("serial"), "resources": resources}


def action_tf_plan(job: dict, work: Path, out: Path, timeout: int, secret: dict) -> int:
    env = _tf_env(work)
    rc = _tf_init(job, work, out, env, timeout)
    if rc != 0:
        return rc
    infra = _env_path("RACKLOOM_INFRA")
    variables = dict(job["variables"])
    variables["labvms_dir"] = str(infra)
    (work / "tf" / "rackloom.auto.tfvars.json").write_text(json.dumps(variables), encoding="utf-8")
    state_before = _tf_show_state(job, work, out, env, timeout)
    (out / "state_before.json").write_text(json.dumps(state_before), encoding="utf-8")
    rc = _run(
        [job["terraform_bin"], "plan", "-input=false", "-lock-timeout=30s", "-detailed-exitcode",
         f"-out={out / 'plan.bin'}"],
        work / "tf", out / "terraform.log", env, timeout,
    )
    # -detailed-exitcode : 0 = aucun changement, 2 = changements, 1 = erreur
    if rc not in (0, 2):
        _emit(out, "terraform_plan", "error", exit_code=rc)
        return rc
    _emit(out, "terraform_plan", "ok", changes=(rc == 2))
    with (out / "plan.json").open("wb") as fh:
        show = subprocess.run(
            [job["terraform_bin"], "show", "-json", str(out / "plan.bin")],
            cwd=work / "tf", env=env, stdout=fh, stderr=subprocess.PIPE, timeout=timeout,
        )
    if show.returncode != 0:
        _emit(out, "terraform_show", "error", exit_code=show.returncode)
        return show.returncode
    _emit(out, "terraform_show", "ok")
    return 0


def action_tf_apply(job: dict, work: Path, out: Path, timeout: int, secret: dict) -> int:
    env = _tf_env(work)
    rc = _tf_init(job, work, out, env, timeout)
    if rc != 0:
        return rc
    plan = work / "in" / "plan.bin"
    if not plan.exists():
        _emit(out, "terraform_apply", "error", "fichier de plan approuvé absent")
        return 3
    _emit(out, "terraform_apply", "started")
    rc = _run(
        [job["terraform_bin"], "apply", "-input=false", "-lock-timeout=30s", str(plan)],
        work / "tf", out / "terraform.log", env, timeout,
    )
    _emit(out, "terraform_apply", "ok" if rc == 0 else "error", exit_code=rc)
    state_after = _tf_show_state(job, work, out, env, timeout)
    (out / "state_after.json").write_text(json.dumps(state_after), encoding="utf-8")
    return rc


def action_tf_inspect(job: dict, work: Path, out: Path, timeout: int, secret: dict) -> int:
    """Lecture seule : state courant et présence réelle des ressources simulées."""
    env = _tf_env(work)
    state = _tf_show_state(job, work, out, env, timeout)
    infra = _env_path("RACKLOOM_INFRA")
    observed = []
    for res in (state or {}).get("resources", []):
        filename = res.get("filename")
        present = False
        sha = None
        if filename:
            path = infra / Path(filename).name
            if path.exists():
                present = True
                sha = hashlib.sha256(path.read_bytes()).hexdigest()
        observed.append({"address": res["address"], "present": present, "content_sha256": sha})
    (out / "inspect.json").write_text(json.dumps({"state": state, "observed": observed}), encoding="utf-8")
    _emit(out, "terraform_inspect", "ok", resources=len(observed))
    return 0


def _start_agent(private_key: str, certificate: str | None = None) -> tuple[dict[str, str], int, Path]:
    """Agent SSH éphémère. F15 : charge aussi le certificat court ; jamais la clé de CA."""
    agent_dir = Path(tempfile.mkdtemp(prefix="rl-agent-"))
    sock = agent_dir / "agent.sock"
    proc = subprocess.run(["ssh-agent", "-s", "-a", str(sock)], capture_output=True, text=True, timeout=10,
                          check=True)
    pid = int(proc.stdout.split("SSH_AGENT_PID=", 1)[1].split(";", 1)[0])
    env = {"SSH_AUTH_SOCK": str(sock)}
    key_path = agent_dir / "id_ed25519"
    key = private_key if private_key.endswith("\n") else private_key + "\n"
    key_path.write_text(key, encoding="utf-8")
    key_path.chmod(0o600)
    cert_path = agent_dir / "id_ed25519-cert.pub"
    if certificate:
        cert = certificate if certificate.endswith("\n") else certificate + "\n"
        cert_path.write_text(cert, encoding="utf-8")
        cert_path.chmod(0o644)
    try:
        # ssh-add charge id_ed25519 et id_ed25519-cert.pub s'il est présent à côté.
        subprocess.run(
            ["ssh-add", "-q", str(key_path)],
            text=True,
            env={**os.environ, **env},
            timeout=10,
            check=True,
            capture_output=True,
        )
    finally:
        # La clé privée ne reste pas sur le disque du runner après chargement dans l'agent.
        key_path.unlink(missing_ok=True)
    return env, pid, cert_path if certificate else agent_dir


def action_ansible_play(job: dict, work: Path, out: Path, timeout: int, secret: dict) -> int:
    """Ansible Runner sur un playbook approuvé, inventaire limité, clé d'hôte ancrée.

    F15 : certificat utilisateur à courte durée (CertificateFile) ; la CA ne voyage pas.
    """
    private = work / "ansible"
    home = work / "home"
    home.mkdir(exist_ok=True)
    identity = home / "identity.pub"
    identity.write_text(job["ssh_public_key"] + "\n", encoding="utf-8")
    certificate = secret.get("ssh_certificate") or job.get("ssh_certificate")
    cert_file = home / "identity-cert.pub"
    ssh_args = (
        f"-o UserKnownHostsFile={private / 'env' / 'known_hosts'} -o StrictHostKeyChecking=yes "
        f"-o GlobalKnownHostsFile=/dev/null -o ControlMaster=no -o IdentitiesOnly=yes "
        f"-o IdentityFile={identity} -o ConnectTimeout=10"
    )
    if certificate:
        cert_file.write_text(
            certificate if certificate.endswith("\n") else certificate + "\n", encoding="utf-8"
        )
        ssh_args += f" -o CertificateFile={cert_file}"
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(home),
        "ANSIBLE_HOST_KEY_CHECKING": "True",
        "ANSIBLE_NOCOLOR": "1",
        "ANSIBLE_RETRY_FILES_ENABLED": "False",
        "ANSIBLE_LOCAL_TEMP": str(home / ".ansible-tmp"),
        "ANSIBLE_SSH_ARGS": ssh_args,
    }
    agent_pid = None
    if secret.get("ssh_private_key"):
        agent_env, agent_pid, _ = _start_agent(secret["ssh_private_key"], certificate)
        env.update(agent_env)
    cmd = [
        job.get("ansible_runner_bin", "ansible-runner"), "run", str(private),
        "-p", job["playbook"], "--ident", "run", "--rotate-artifacts", "1",
    ]
    if job.get("check_mode"):
        cmd += ["--cmdline", "--check --diff"]
    _emit(out, "ansible_play", "started", playbook=job["playbook"], check_mode=bool(job.get("check_mode")))
    try:
        rc = _run(cmd, work, out / "ansible.log", env, timeout)
    finally:
        if agent_pid:
            try:
                os.kill(agent_pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
    summary = _ansible_summary(private / "artifacts" / "run")
    (out / "ansible_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    shutil.rmtree(private / "artifacts", ignore_errors=True)
    _emit(out, "ansible_play", "ok" if rc == 0 else "error", exit_code=rc)
    return rc


def _ansible_summary(artifacts: Path) -> dict:
    hosts: dict[str, dict] = {}
    facts: dict[str, dict] = {}
    events_dir = artifacts / "job_events"
    if events_dir.exists():
        for path in sorted(events_dir.glob("*.json")):
            try:
                ev = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            data = ev.get("event_data", {})
            host = data.get("host")
            name = ev.get("event", "")
            if ev.get("event") == "playbook_on_stats":
                for key in ("ok", "changed", "failures", "dark", "skipped"):
                    for h, n in (data.get(key) or {}).items():
                        hosts.setdefault(h, {})[key] = n
            if host and name in ("runner_on_ok", "runner_on_failed", "runner_on_unreachable"):
                result = data.get("res", {}) or {}
                task = data.get("task", "")
                hosts.setdefault(host, {}).setdefault("tasks", []).append({
                    "task": task[:120],
                    "status": name.removeprefix("runner_on_"),
                    "changed": bool(result.get("changed")),
                    "msg": str(result.get("msg", ""))[:300],
                })
                rk = result.get("ansible_facts", {}).get("rackloom_report")
                if isinstance(rk, dict):
                    facts[host] = rk
    status = None
    status_file = artifacts / "status"
    if status_file.exists():
        status = status_file.read_text(encoding="utf-8").strip()
    return {"status": status, "hosts": hosts, "reports": facts}


def action_http_probe(job: dict, work: Path, out: Path, timeout: int, secret: dict) -> int:
    import urllib.error
    import urllib.request

    results = []
    for target in job["targets"]:
        url = f"http://{target['address']}:{int(target['port'])}{target.get('path', '/')}"
        started = time.time()
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:  # noqa: S310 - cible enrôlée, réseau rn-lab
                results.append({"host": target["host"], "status": resp.status, "ok": resp.status == 200,
                                "latency_ms": int((time.time() - started) * 1000)})
        except (urllib.error.URLError, OSError) as exc:
            results.append({"host": target["host"], "status": None, "ok": False, "error": type(exc).__name__})
    (out / "probe.json").write_text(json.dumps(results), encoding="utf-8")
    _emit(out, "http_probe", "ok" if all(r["ok"] for r in results) else "error")
    return 0 if all(r["ok"] for r in results) else 1


# ── ADR-0024 : découverte SSH en lecture seule ─────────────────────────────────────────────────────────────

DISCOVER_MAX_BYTES = 4 * 1024 * 1024
_SSH_FAILURES = (
    ("rackloom-proxy: 403", "proxy_refused"),
    ("rackloom-proxy: 502", "unreachable"),
    ("rackloom-proxy:", "unreachable"),
    ("REMOTE HOST IDENTIFICATION HAS CHANGED", "host_key"),
    ("Host key verification failed", "host_key"),
    ("host key is known", "host_key"),
    ("sudo:", "sudo_refused"),
    ("Permission denied", "auth_refused"),
    ("Connection timed out", "unreachable"),
    ("Operation timed out", "unreachable"),
    ("No route to host", "unreachable"),
    ("Connection refused", "unreachable"),
    ("Could not resolve", "unreachable"),
    ("Name or service not known", "unreachable"),
    ("Network is unreachable", "unreachable"),
)


def proxy_connect(proxy: str, host: str, port: str) -> int:
    """ProxyCommand d'OpenSSH : tunnel `CONNECT hôte:port` par le relais de sortie, puis copie d'octets."""
    import select
    import socket

    phost, _, pport = proxy.rpartition(":")
    try:
        sock = socket.create_connection((phost, int(pport)), timeout=15)
        sock.sendall(f"CONNECT {host}:{int(port)} HTTP/1.1\r\nHost: {host}:{int(port)}\r\n\r\n".encode())
        head = b""
        while b"\r\n\r\n" not in head and len(head) < 8192:
            chunk = sock.recv(1024)
            if not chunk:
                break
            head += chunk
    except OSError:
        sys.stderr.write("rackloom-proxy: 502 relais injoignable\n")
        return 1
    status = head.split(b"\r\n", 1)[0].split(b" ")
    code = status[1].decode("ascii", "replace") if len(status) > 1 else "000"
    if code != "200":
        sys.stderr.write(f"rackloom-proxy: {code} refusé par le relais\n")
        return 1
    rest = head.split(b"\r\n\r\n", 1)[1]
    out = sys.stdout.buffer
    if rest:
        out.write(rest)
        out.flush()
    sock.settimeout(None)
    stdin_fd = sys.stdin.fileno()
    open_in = True
    while True:
        rlist = [sock] + ([stdin_fd] if open_in else [])
        ready, _, _ = select.select(rlist, [], [], 300)
        if not ready:
            return 0
        if sock in ready:
            data = sock.recv(65536)
            if not data:
                return 0
            out.write(data)
            out.flush()
        if open_in and stdin_fd in ready:
            data = os.read(stdin_fd, 65536)
            if not data:
                open_in = False
                try:
                    sock.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
            else:
                sock.sendall(data)


def _classify(stderr: str, rc: int) -> str:
    for needle, code in _SSH_FAILURES:
        if needle in stderr:
            return code
    return "timeout" if rc == 124 else "ssh_error"


def _drop_option(args: list[str], name: str) -> list[str]:
    out: list[str] = []
    skip = False
    for i, a in enumerate(args):
        if skip:
            skip = False
            continue
        if a == "-o" and i + 1 < len(args) and args[i + 1].split("=", 1)[0] == name:
            skip = True
            continue
        out.append(a)
    return out


class _VaultAccounts:
    """Comptes du coffre (ADR-0025) : un agent par clé, un fichier de mot de passe par compte dans /run/secrets."""

    def __init__(self, accounts: dict, secrets: dict) -> None:
        self.accounts = accounts
        self.secrets = secrets
        self.agents: dict[str, tuple[dict[str, str], int]] = {}
        self.dirs: list[Path] = []
        self.pass_files: dict[str, Path] = {}

    def _secret_dir(self) -> Path:
        base = Path("/run/secrets")
        parent = base if base.is_dir() and os.access(base, os.W_OK) else None
        d = Path(tempfile.mkdtemp(prefix="rl-ssh-", dir=parent))
        d.chmod(0o700)
        self.dirs.append(d)
        return d

    def prepare(self, aid: str, known: Path, home: Path) -> tuple[list[str], dict[str, str], bytes | None, str, str] | None:
        acc, sec = self.accounts.get(aid), self.secrets.get(aid) or {}
        if not acc or not acc.get("command") or not acc.get("user"):
            return None
        strict = ["-o", f"UserKnownHostsFile={known}", "-o", "StrictHostKeyChecking=yes", "-o", "GSSAPIAuthentication=no",
                  "-o", "HostbasedAuthentication=no"]
        stdin_data = None
        if acc.get("auth") == "password" and sec.get("password"):
            path = self.pass_files.get(aid)
            if path is None:
                path = self._secret_dir() / "password"
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(sec["password"])
                self.pass_files[aid] = path
            args = ["-o", "BatchMode=no", "-o", "PubkeyAuthentication=no", "-o", "PasswordAuthentication=yes",
                    "-o", "KbdInteractiveAuthentication=yes",
                    "-o", "PreferredAuthentications=keyboard-interactive,password",
                    "-o", "NumberOfPasswordPrompts=1", "-o", "IdentityAgent=none", "-o", "IdentitiesOnly=yes", *strict]
            env = {"SSH_ASKPASS": os.environ.get("RACKLOOM_ASKPASS_BIN") or "/opt/rackloom/rackloom-askpass",
                   "SSH_ASKPASS_REQUIRE": "force", "DISPLAY": "rackloom:0", "RACKLOOM_ASKPASS_FILE": str(path)}
            if acc.get("sudo_password"):
                stdin_data = (sec["password"] + "\n").encode()
        elif acc.get("auth") == "key" and sec.get("private_key"):
            if aid not in self.agents:
                agent_env, pid, _ = _start_agent(sec["private_key"])
                self.agents[aid] = (agent_env, pid)
            env = dict(self.agents[aid][0])
            args = ["-o", "BatchMode=yes", "-o", "PubkeyAuthentication=yes", "-o", "PasswordAuthentication=no",
                    "-o", "KbdInteractiveAuthentication=no", "-o", "PreferredAuthentications=publickey", *strict]
        else:
            return None
        return args, env, stdin_data, str(acc["user"]), str(acc["command"])

    def close(self) -> None:
        for _env, pid in self.agents.values():
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for path in self.pass_files.values():
            try:
                path.write_bytes(b"\0" * 64)
            except OSError:
                pass
            path.unlink(missing_ok=True)
        for d in self.dirs:
            shutil.rmtree(d, ignore_errors=True)
        self.secrets.clear()


def action_ssh_discover(job: dict, work: Path, out: Path, timeout: int, secret: dict) -> int:
    """Relevé de clé (sans authentification) ou lecture par le compte de découverte, machine par machine.

    Clé d'hôte toujours vérifiée contre l'ancre confirmée (StrictHostKeyChecking=yes) ; le relevé écrit la clé
    présentée dans un fichier jetable sans jamais s'authentifier. Compte à certificat : aucune commande n'est
    envoyée, la connexion est forcée côté machine sur le script de lecture. Compte du coffre (ADR-0025) : mot de
    passe remis par SSH_ASKPASS depuis /run/secrets, ou clé chargée dans un agent éphémère ; la commande envoyée
    est le script de lecture fourni par Rackloom.
    """
    ssh_bin = os.environ.get("RACKLOOM_SSH_BIN") or "ssh"
    home = work / "home"
    home.mkdir(exist_ok=True)
    base = work / "discover"
    known = base / "known_hosts"
    common = [
        "-F", "/dev/null", "-T", "-n",
        "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15",
        "-o", "GlobalKnownHostsFile=/dev/null", "-o", "HostKeyAlgorithms=ssh-ed25519", "-o", "HashKnownHosts=no",
        "-o", "UpdateHostKeys=no", "-o", "ControlMaster=no", "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes",
        "-o", "LogLevel=ERROR",
    ]
    proxy = job.get("proxy")
    if proxy:
        common += ["-o", f"ProxyCommand={sys.executable} {Path(__file__).resolve()} proxy-connect {proxy} %h %p"]
    agent_pid = None
    env = {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"), "HOME": str(home)}
    discover_args: list[str] = []
    if secret.get("ssh_private_key"):
        agent_env, agent_pid, cert_path = _start_agent(secret["ssh_private_key"], secret.get("ssh_certificate"))
        env.update(agent_env)
        identity = home / "identity.pub"
        identity.write_text(str(job.get("ssh_public_key") or "") + "\n", encoding="utf-8")
        discover_args = ["-o", "IdentitiesOnly=yes", "-o", f"IdentityFile={identity}", "-o", "PubkeyAuthentication=yes",
                         "-o", "PasswordAuthentication=no", "-o", "KbdInteractiveAuthentication=no",
                         "-o", f"UserKnownHostsFile={known}", "-o", "StrictHostKeyChecking=yes"]
        if isinstance(cert_path, Path) and cert_path.is_file():
            discover_args += ["-o", f"CertificateFile={cert_path}"]
    vault = _VaultAccounts(job.get("accounts") or {}, secret.get("accounts") or {})
    results = []
    deadline = time.time() + timeout
    try:
        for i, t in enumerate(job.get("targets", [])):
            remaining = int(deadline - time.time())
            if remaining < 15:
                results.append({"id": t["id"], "mode": t["mode"], "code": "timeout"})
                continue
            per = min(remaining, 120)
            host = str(t["address"])
            port = str(int(t.get("port", 22)))
            dest = f"{job['user']}@{host}"
            if t["mode"] == "keyscan":
                scan = base / f"scan-{i}"
                scan.write_text("", encoding="utf-8")
                cmd = [ssh_bin, *common, "-p", port, "-o", f"UserKnownHostsFile={scan}",
                       "-o", "StrictHostKeyChecking=accept-new", "-o", "PubkeyAuthentication=no",
                       "-o", "PasswordAuthentication=no", "-o", "KbdInteractiveAuthentication=no",
                       "-o", "GSSAPIAuthentication=no", "-o", "HostbasedAuthentication=no", "-o", "IdentityAgent=none",
                       "-o", "IdentitiesOnly=yes", "-o", "IdentityFile=/dev/null", dest]
                try:
                    proc = subprocess.run(cmd, env=env, capture_output=True, timeout=per, check=False)
                    stderr = proc.stderr.decode("utf-8", "replace")[-4000:]
                    rc = proc.returncode
                except subprocess.TimeoutExpired:
                    stderr, rc = "", 124
                key = None
                for line in scan.read_text(encoding="utf-8").splitlines():
                    parts = line.split()
                    if len(parts) >= 3 and parts[1] == "ssh-ed25519":
                        key = f"{parts[1]} {parts[2]}"
                        break
                if key:
                    results.append({"id": t["id"], "mode": "keyscan", "code": "ok", "key": key})
                else:
                    code = _classify(stderr, rc)
                    results.append({"id": t["id"], "mode": "keyscan",
                                    "code": "no_key" if code in ("auth_refused", "ssh_error") else code})
                continue
            out_name = f"t-{i}.out"
            run_env, stdin_data = env, None
            if t.get("account"):
                prepared = vault.prepare(str(t["account"]), known, home)
                if prepared is None:
                    results.append({"id": t["id"], "mode": "discover", "code": "auth_refused"})
                    continue
                acc_args, acc_env, stdin_data, user, command = prepared
                run_env = {**env, **acc_env}
                # OpenSSH garde la première valeur d'une option : BatchMode=yes de `common` couperait SSH_ASKPASS.
                base_opts = _drop_option([a for a in common if a != "-n"], "BatchMode")
                cmd = [ssh_bin, *base_opts, *acc_args, "-p", port, f"{user}@{host}", command]
                if stdin_data is None:
                    cmd.insert(1, "-n")
            elif not discover_args:
                results.append({"id": t["id"], "mode": "discover", "code": "auth_refused"})
                continue
            else:
                cmd = [ssh_bin, *common, *discover_args, "-p", port, dest]
            try:
                proc = subprocess.run(cmd, env=run_env, capture_output=True, timeout=per, check=False,
                                      input=stdin_data)
                data, rc = proc.stdout[:DISCOVER_MAX_BYTES + 1], proc.returncode
                stderr = proc.stderr.decode("utf-8", "replace")[-4000:]
            except subprocess.TimeoutExpired:
                data, rc, stderr = b"", 124, ""
            if rc == 0 and data:
                (out / out_name).write_bytes(data)
                results.append({"id": t["id"], "mode": "discover", "code": "ok", "file": out_name, "bytes": len(data)})
            else:
                code = "sudo_refused" if rc != 0 and "sudo:" in stderr else _classify(stderr, rc)
                results.append({"id": t["id"], "mode": "discover", "code": code})
    finally:
        vault.close()
        if agent_pid:
            try:
                os.kill(agent_pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
    (out / "discover.json").write_text(json.dumps({"results": results}), encoding="utf-8")
    failed = sum(1 for r in results if r["code"] != "ok")
    _emit(out, "ssh_discover", "ok" if not failed else "error", targets=len(results), failed=failed)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) == 4 and args[0] == "proxy-connect":
        return proxy_connect(args[1], args[2], args[3])
    signal.signal(signal.SIGINT, _forward)
    signal.signal(signal.SIGTERM, _forward)
    work = _env_path("RACKLOOM_WORK")
    out = work / "out"
    out.mkdir(exist_ok=True)
    secret: dict = {}
    if os.environ.get("RACKLOOM_STDIN_SECRET") == "1":
        secret = json.loads(sys.stdin.read() or "{}")
    job = json.loads((work / "job.json").read_text(encoding="utf-8"))
    action = job.get("action")
    if action not in ACTIONS:
        _emit(out, "runner", "error", f"action refusée : {action!r}")
        return 64
    timeout = min(int(job.get("timeout_seconds", 600)), int(os.environ.get("RACKLOOM_TIMEOUT", "3600")))
    _emit(out, "runner", "started", action=action)
    handler = globals()[f"action_{action}"]
    try:
        rc = handler(job, work, out, timeout, secret)
    except Exception as exc:  # noqa: BLE001 - toute erreur devient un code et une étape lisible
        _emit(out, "runner", "error", f"{type(exc).__name__}")
        rc = 70
    finally:
        secret.clear()
    (out / "exit_code").write_text(str(rc), encoding="utf-8")
    _emit(out, "runner", "finished", exit_code=rc)
    # Ménage du cache provider/plugins : le dossier de travail reste jetable.
    shutil.rmtree(work / "tf" / ".terraform", ignore_errors=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
