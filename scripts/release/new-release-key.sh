#!/usr/bin/env bash
# Crée une paire Ed25519 de release (ADR-0012 §1), à lancer sur le poste de
# l'éditeur, jamais dans la CI ni sur une appliance (Windows : new-release-key.ps1).
#
#   ./scripts/release/new-release-key.sh NOM     (ex. rackloom-release-2026)
#
# Produit deploy/release-keys/NOM.pem (clé publique, à committer) et
# NOM.private.pem dans le dossier courant, à mettre aussitôt dans le secret
# RACKLOOM_RELEASE_SIGNING_KEY de l'environnement GitHub « release », puis à
# effacer ou à ranger hors ligne :
#   gh secret set RACKLOOM_RELEASE_SIGNING_KEY --env release < NOM.private.pem
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
NAME=${1:-}
[[ "$NAME" =~ ^[a-z0-9][a-z0-9-]{2,40}$ ]] || { echo "nom attendu : [a-z0-9-]" >&2; exit 1; }
PRIV="$PWD/$NAME.private.pem"
PUB="$ROOT/deploy/release-keys/$NAME.pem"
[ -e "$PRIV" ] || [ -e "$PUB" ] && { echo "$NAME existe déjà" >&2; exit 1; }
(umask 077; openssl genpkey -algorithm ed25519 -out "$PRIV")
openssl pkey -in "$PRIV" -pubout -out "$PUB"
echo "clé publique : $PUB (à committer)"
echo "clé privée   : $PRIV (secret GitHub, puis hors ligne)"
