#!/usr/bin/env bash
# Remet l'appliance de test à l'état neuf : aucun compte. N'affiche pas « prête ».
set -euo pipefail

RACINE="${RACKLOOM_WORKTREE:-}"
if [[ -z "$RACINE" ]]; then
  RACINE="$(pwd)"
fi
RACINE="$(cd "$RACINE" && pwd)"
cd "$RACINE"

if [[ ! -f "$RACINE/.env" ]]; then
  echo "Environnement du worktree absent. Relancer la préparation." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1091
source "$RACINE/.env"
set +a

ETAT="$RACINE/.rackloom-worktree"

docker_cmd() {
  if docker info >/dev/null 2>&1; then
    docker "$@"
  else
    sudo docker "$@"
  fi
}

appartient_au_worktree() {
  local pid="$1"
  local cwd cmd
  cwd="$(readlink "/proc/$pid/cwd" 2>/dev/null || true)"
  cmd="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null || true)"
  [[ "$cwd" == "$RACINE" || "$cwd" == "$RACINE/"* || "$cmd" == *"$RACINE"* ]]
}

pids_ecoute() {
  local port="$1"
  python3 - "$port" <<'PY'
import re, subprocess, sys
port = sys.argv[1]
try:
    sortie = subprocess.check_output(["ss", "-ltnp"], text=True)
except Exception:
    sys.exit(0)
pids = []
for ligne in sortie.splitlines():
    if re.search(rf":{port}\s", ligne):
        pids.extend(re.findall(r"pid=(\d+)", ligne))
vus = []
for pid in pids:
    if pid not in vus:
        vus.append(pid)
print(" ".join(vus))
PY
}

arreter_pid() {
  local pid="$1"
  if [[ -z "$pid" ]] || ! kill -0 "$pid" 2>/dev/null; then
    return 0
  fi
  pkill -P "$pid" 2>/dev/null || true
  kill "$pid" 2>/dev/null || true
  sleep 1
  if kill -0 "$pid" 2>/dev/null; then
    pkill -9 -P "$pid" 2>/dev/null || true
    kill -9 "$pid" 2>/dev/null || true
  fi
}

arreter_ecoute() {
  local port="$1"
  local pid
  for pid in $(pids_ecoute "$port"); do
    if appartient_au_worktree "$pid"; then
      arreter_pid "$pid"
    fi
  done
  for _ in $(seq 1 25); do
    if [[ -z "$(pids_ecoute "$port")" ]]; then
      return 0
    fi
    sleep 0.2
  done
  echo "Le port ${port} du worktree reste occupé. Le serveur n'a pas pu être relancé." >&2
  return 1
}

PG_DB="${RACKLOOM_PG_DB:?}"

docker_cmd compose -f "$RACINE/compose/compose.yaml" --env-file "$RACINE/.env" exec -T postgres \
  psql -U rackloom -d postgres -v ON_ERROR_STOP=1 <<SQL
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${PG_DB}' AND pid <> pg_backend_pid();
DROP DATABASE IF EXISTS ${PG_DB};
CREATE DATABASE ${PG_DB} OWNER rackloom;
SQL

(
  cd "$RACINE"
  # shellcheck disable=SC1091
  source "$RACINE/serveur/.venv/bin/activate"
  export PYTHONPATH="$RACINE/serveur/src:$RACINE/integrations/src${PYTHONPATH:+:$PYTHONPATH}"
  python -m rackloom.cli migrer
)

if [[ -f "$ETAT/pid-serveur" ]]; then
  arreter_pid "$(cat "$ETAT/pid-serveur")"
fi
arreter_ecoute "${RACKLOOM_PORT}"

nohup "$RACINE/appliance/demarrage-serveur.sh" > "$ETAT/serveur.log" 2>&1 &
echo $! > "$ETAT/pid-serveur"

for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${RACKLOOM_PORT}/api/sante" >/dev/null 2>&1; then
    accueil="$(curl -fsS "http://127.0.0.1:${RACKLOOM_PORT}/api/accueil")"
    if printf '%s' "$accueil" | grep -q 'Créer le premier compte'; then
      echo "Appliance neuve : aucun compte."
      exit 0
    fi
  fi
  sleep 1
done

echo "L'appliance n'est pas revenue à l'état neuf." >&2
exit 1
