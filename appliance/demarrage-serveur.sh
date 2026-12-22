#!/usr/bin/env bash
# Démarre le serveur Rackloom : PostgreSQL, migrations non destructives, puis l'application.
set -euo pipefail

RACINE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$RACINE"

if [[ -f "$RACINE/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$RACINE/.env"
  set +a
elif [[ -f "$RACINE/appliance/environnement.exemple" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$RACINE/appliance/environnement.exemple"
  set +a
fi

if [[ -z "${RACKLOOM_WORKTREE:-}" ]]; then
  export RACKLOOM_WORKTREE="$RACINE"
fi

BASE="${RACKLOOM_BASE:-}"
if [[ -z "$BASE" ]]; then
  echo "Base indisponible. La connexion PostgreSQL n'est pas configurée." >&2
  exit 1
fi
if [[ "$BASE" == *sqlite* ]]; then
  echo "Base indisponible. PostgreSQL locale est la seule base autorisée." >&2
  exit 1
fi

export PATH="${HOME}/.local/bin:${PATH}"
SERVEUR="$RACINE/serveur"
if [[ ! -d "$SERVEUR/.venv" ]]; then
  echo "Les dépendances du serveur ne sont pas installées." >&2
  exit 1
fi

# shellcheck disable=SC1091
source "$SERVEUR/.venv/bin/activate"
export PYTHONPATH="$SERVEUR/src:${RACINE}/integrations/src${PYTHONPATH:+:$PYTHONPATH}"

python -m rackloom.cli demarrer
