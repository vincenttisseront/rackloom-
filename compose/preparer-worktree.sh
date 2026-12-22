#!/usr/bin/env bash
# Préparation d'un worktree I01. Aucun secret réel. Aucun message « prête ».
set -euo pipefail

RACINE="${RACKLOOM_WORKTREE:-}"
if [[ -z "$RACINE" ]]; then
  RACINE="$(pwd)"
fi
RACINE="$(cd "$RACINE" && pwd)"
cd "$RACINE"

if [[ ! -d serveur || ! -d interface || ! -d integrations || ! -d tests/e2e ]]; then
  echo "Socle absent : rien à installer. La préparation complète commencera lorsque I01 aura livré le socle."
  exit 0
fi

export PATH="${HOME}/.nvm/versions/node/v22.23.4/bin:${HOME}/.local/bin:/usr/local/bin:/usr/bin:${PATH}"
unset npm_config_prefix || true

ETAT="$RACINE/.rackloom-worktree"
mkdir -p "$ETAT" "$RACINE/tests/jeux/.local" "$RACINE/integrations/.donnees"

IDENTITE="$(printf '%s' "$RACINE" | sha256sum | awk '{print $1}')"
COURT="${IDENTITE:0:8}"
DECALAGE=$((16#${IDENTITE:0:4} % 400))

PORT_PG=$((15432 + DECALAGE))
PORT_API=$((18000 + DECALAGE))
PORT_IFACE=$((15173 + DECALAGE))

port_libre() {
  local port="$1"
  python3 - "$port" <<'PY'
import socket, sys
port = int(sys.argv[1])
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try:
    s.bind(("127.0.0.1", port))
except OSError:
    sys.exit(1)
finally:
    s.close()
PY
}

notre_port() {
  local fichier="$1"
  local port="$2"
  [[ -f "$fichier" ]] && grep -qx "$port" "$fichier"
}

choisir_port() {
  local souhaite="$1"
  local fichier_reserve="$2"
  if notre_port "$fichier_reserve" "$souhaite"; then
    echo "$souhaite"
    return 0
  fi
  if port_libre "$souhaite"; then
    echo "$souhaite"
    return 0
  fi
  echo "Collision de port : ${souhaite} est déjà pris. La préparation du worktree s'arrête." >&2
  exit 1
}

PORT_PG="$(choisir_port "$PORT_PG" "$ETAT/port-pg")"
PORT_API="$(choisir_port "$PORT_API" "$ETAT/port-api")"
PORT_IFACE="$(choisir_port "$PORT_IFACE" "$ETAT/port-interface")"

if [[ ! -f "$ETAT/pg-password" ]]; then
  python3 - <<'PY' > "$ETAT/pg-password"
import secrets
print(secrets.token_urlsafe(18))
PY
  chmod 600 "$ETAT/pg-password"
fi
PG_PASSWORD="$(tr -d '\n' < "$ETAT/pg-password")"
PG_DB="rackloom_${COURT}"
PROJET="rackloom-${COURT}"

DONNEES="$RACINE/integrations/.donnees"
COFFRE="$DONNEES/coffre"
CLES="$DONNEES/cles"
SECRETS_DEMO="$RACINE/tests/jeux/.local/secrets-demonstration-socle.json"

cat > "$RACINE/.env" <<EOF
# Environnement local du worktree. Aucun secret réel.
RACKLOOM_WORKTREE=$RACINE
RACKLOOM_HOTE=127.0.0.1
RACKLOOM_PORT=$PORT_API
RACKLOOM_INTERFACE_PORT=$PORT_IFACE
RACKLOOM_ORIGINE_INTERFACE=http://127.0.0.1:$PORT_IFACE
RACKLOOM_INTERFACE_URL=http://127.0.0.1:$PORT_IFACE
RACKLOOM_API=http://127.0.0.1:$PORT_API
RACKLOOM_PG_PORT=$PORT_PG
RACKLOOM_PG_DB=$PG_DB
RACKLOOM_PG_PASSWORD=$PG_PASSWORD
COMPOSE_PROJECT_NAME=$PROJET
RACKLOOM_BASE=postgresql+psycopg://rackloom:${PG_PASSWORD}@127.0.0.1:${PORT_PG}/${PG_DB}
RACKLOOM_BASE_TEST=postgresql+psycopg://rackloom:${PG_PASSWORD}@127.0.0.1:${PORT_PG}/${PG_DB}_test
RACKLOOM_SESSION_INACTIVITE_MINUTES=30
RACKLOOM_DONNEES=$DONNEES
RACKLOOM_COFFRE=$COFFRE
RACKLOOM_CLES=$CLES
RACKLOOM_ETAT_DEMONSTRATION=$DONNEES/demonstration.json
RACKLOOM_FICHIER_SECRETS_DEMONSTRATION=$SECRETS_DEMO
EOF
chmod 600 "$RACINE/.env"
cp "$RACINE/.env" "$RACINE/tests/jeux/.local/environnement-worktree.env"
chmod 600 "$RACINE/tests/jeux/.local/environnement-worktree.env"

printf '%s\n' "$PORT_PG" > "$ETAT/port-pg"
printf '%s\n' "$PORT_API" > "$ETAT/port-api"
printf '%s\n' "$PORT_IFACE" > "$ETAT/port-interface"

docker_cmd() {
  if docker info >/dev/null 2>&1; then
    docker "$@"
  else
    sudo docker "$@"
  fi
}

if ! docker_cmd info >/dev/null 2>&1; then
  echo "Le moteur de conteneurs ne répond pas. Docker Compose est requis pour le worktree." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1091
source "$RACINE/.env"
set +a

docker_cmd compose -f "$RACINE/compose/compose.yaml" --env-file "$RACINE/.env" up -d

for _ in $(seq 1 40); do
  if docker_cmd compose -f "$RACINE/compose/compose.yaml" --env-file "$RACINE/.env" exec -T postgres pg_isready -U rackloom -d "$PG_DB" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
if ! docker_cmd compose -f "$RACINE/compose/compose.yaml" --env-file "$RACINE/.env" exec -T postgres pg_isready -U rackloom -d "$PG_DB" >/dev/null 2>&1; then
  echo "Base indisponible. PostgreSQL locale ne répond pas." >&2
  exit 1
fi

docker_cmd compose -f "$RACINE/compose/compose.yaml" --env-file "$RACINE/.env" exec -T postgres \
  psql -U rackloom -d postgres -v ON_ERROR_STOP=1 \
  -c "SELECT 1 FROM pg_database WHERE datname='${PG_DB}_test'" | grep -q 1 \
  || docker_cmd compose -f "$RACINE/compose/compose.yaml" --env-file "$RACINE/.env" exec -T postgres \
    psql -U rackloom -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE ${PG_DB}_test OWNER rackloom;"

installer_python() {
  local projet="$1"
  if [[ ! -x "$projet/.venv/bin/python" ]]; then
    if command -v uv >/dev/null 2>&1; then
      uv venv --python 3.12 "$projet/.venv"
    else
      python3 -m venv "$projet/.venv"
    fi
  fi
  if command -v uv >/dev/null 2>&1; then
    uv pip install --python "$projet/.venv/bin/python" -e "$projet[dev]"
  elif "$projet/.venv/bin/python" -m pip --version >/dev/null 2>&1; then
    "$projet/.venv/bin/python" -m pip install -q -e "$projet[dev]"
  else
    echo "Les dépendances Python de ${projet} ne peuvent pas être installées." >&2
    exit 1
  fi
}

echo "Installation des dépendances du serveur."
installer_python "$RACINE/serveur"

echo "Installation des dépendances des intégrations."
installer_python "$RACINE/integrations"

echo "Installation des dépendances de l'interface."
(cd "$RACINE/interface" && pnpm install --frozen-lockfile)

echo "Installation des dépendances des tests de bout en bout."
(cd "$RACINE/tests/e2e" && npm ci)
(cd "$RACINE/tests/e2e" && npx playwright install chromium)

echo "Initialisation du coffre de test isolé."
"$RACINE/appliance/demarrage-integrations.sh" >/dev/null

echo "Application des migrations non destructives."
(
  cd "$RACINE"
  # shellcheck disable=SC1091
  source "$RACINE/serveur/.venv/bin/activate"
  export PYTHONPATH="$RACINE/serveur/src:$RACINE/integrations/src${PYTHONPATH:+:$PYTHONPATH}"
  python -m rackloom.cli migrer
)

echo "Chargement des données de démonstration du socle."
(
  cd "$RACINE"
  # shellcheck disable=SC1091
  source "$RACINE/serveur/.venv/bin/activate"
  export PYTHONPATH="$RACINE/serveur/src:$RACINE/integrations/src${PYTHONPATH:+:$PYTHONPATH}"
  python -m rackloom.cli demonstration
)

if [[ ! -f "$SECRETS_DEMO" ]]; then
  echo "Les secrets de démonstration n'ont pas été générés hors Git." >&2
  exit 1
fi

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

arreter_un_pid() {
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

arreter_pid() {
  local fichier="$1"
  if [[ -f "$fichier" ]]; then
    arreter_un_pid "$(cat "$fichier")"
    rm -f "$fichier"
  fi
}

arreter_ecoute() {
  local port="$1"
  local pid
  for pid in $(pids_ecoute "$port"); do
    if appartient_au_worktree "$pid"; then
      arreter_un_pid "$pid"
    fi
  done
  for _ in $(seq 1 25); do
    if [[ -z "$(pids_ecoute "$port")" ]]; then
      return 0
    fi
    sleep 0.2
  done
  echo "Le port ${port} du worktree reste occupé. La préparation s'arrête." >&2
  exit 1
}

arreter_pid "$ETAT/pid-serveur"
arreter_pid "$ETAT/pid-interface"
arreter_ecoute "$PORT_API"
arreter_ecoute "$PORT_IFACE"

(
  cd "$RACINE"
  # shellcheck disable=SC1091
  source "$RACINE/.env"
  nohup "$RACINE/appliance/demarrage-serveur.sh" > "$ETAT/serveur.log" 2>&1 &
  echo $! > "$ETAT/pid-serveur"
)

(
  cd "$RACINE/interface"
  # shellcheck disable=SC1091
  source "$RACINE/.env"
  nohup pnpm exec vite --host 127.0.0.1 --port "$PORT_IFACE" --strictPort > "$ETAT/interface.log" 2>&1 &
  echo $! > "$ETAT/pid-interface"
)

ok_api=0
ok_iface=0
for _ in $(seq 1 40); do
  if curl -fsS "http://127.0.0.1:${PORT_API}/api/sante" >/dev/null 2>&1; then
    ok_api=1
  fi
  if curl -fsS "http://127.0.0.1:${PORT_IFACE}/" >/dev/null 2>&1; then
    ok_iface=1
  fi
  if [[ "$ok_api" -eq 1 && "$ok_iface" -eq 1 ]]; then
    break
  fi
  sleep 1
done

if [[ "$ok_api" -ne 1 ]]; then
  echo "Le serveur du worktree ne répond pas." >&2
  exit 1
fi
if [[ "$ok_iface" -ne 1 ]]; then
  echo "L'interface du worktree ne répond pas." >&2
  exit 1
fi

echo "Le worktree de test a démarré. Interface : http://127.0.0.1:${PORT_IFACE}"
