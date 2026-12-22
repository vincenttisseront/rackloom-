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
  pid="$(cat "$ETAT/pid-serveur")"
  if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
    kill "$pid" 2>/dev/null || true
    sleep 1
  fi
fi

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
