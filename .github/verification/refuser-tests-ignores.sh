#!/usr/bin/env bash
# Un test skip, fixme, todo ou xfail fait échouer la vérification. Aucun secret n'est lu.
set -euo pipefail

journal="${1:-}"
if [[ -z "$journal" || ! -f "$journal" ]]; then
  echo "Journal de tests absent. Le contrôle des tests ignorés s'arrête." >&2
  exit 1
fi

if grep -Eiq \
  '(^|[[:space:]=,|])([0-9]+[[:space:]]+)?(skipped|skip|fixme|todo|xfailed|xpassed|xfail)([[:space:]=,|:]|$)|[[:space:]](SKIPPED|XFAIL|XPASS|FIXME)[[:space:]:]' \
  "$journal"; then
  echo "Un test skip, fixme, todo ou xfail a été observé. Le job s'arrête." >&2
  grep -Ein \
    'skipped|skip|fixme|todo|xfailed|xpassed|xfail|SKIPPED|XFAIL|XPASS|FIXME' \
    "$journal" >&2 || true
  exit 1
fi
