#!/usr/bin/env bash
# Démarrage I01 des intégrations. Aucune sortie réseau. Aucun secret affiché.
set -euo pipefail
racine="$(cd "$(dirname "$0")/.." && pwd)"
cd "$racine"

if [[ -f "$racine/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$racine/.env"
  set +a
fi

if [[ -z "${RACKLOOM_WORKTREE:-}" ]]; then
  export RACKLOOM_WORKTREE="$racine"
fi

exec python3 "$racine/appliance/demarrage-integrations.py" "$@"
