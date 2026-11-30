#!/usr/bin/env bash
# Signe le manifeste d'une release (Ed25519, OpenSSL) et assemble l'archive
# hors ligne -update.tar (ADR-0012 §1). La clé privée est lue sur l'entrée
# standard (PEM) et ne touche jamais le disque.
#
#   ./scripts/release/sign-release.sh X.Y.Z DOSSIER < cle-privee.pem
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
die() { printf '[rackloom-release] ERREUR : %s\n' "$*" >&2; exit 1; }
VERSION=${1:-}
DIR=${2:-}
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "version X.Y.Z attendue"
[ -d "$DIR" ] || die "dossier attendu"
PREFIX="rackloom-$VERSION"
MANIFEST="$DIR/$PREFIX.manifest.json"
[ -s "$MANIFEST" ] || die "manifeste absent"

KEY=$(cat)
[ -n "$KEY" ] || die "clé privée attendue sur l'entrée standard"
openssl pkeyutl -sign -rawin -inkey <(printf '%s\n' "$KEY") -in "$MANIFEST" -out "$DIR/$PREFIX.manifest.sig"
unset KEY

# Vérification avec une clé publique versionnée, comme le fera l'appliance.
python3 "$ROOT/scripts/release/manifest.py" verify \
  --manifest "$MANIFEST" --sig "$DIR/$PREFIX.manifest.sig" \
  --keys "$ROOT/deploy/release-keys" --dir "$DIR"

files=("$PREFIX.manifest.json" "$PREFIX.manifest.sig")
while read -r f; do files+=("$f"); done < <(python3 -c '
import json,sys
for f in json.load(open(sys.argv[1]))["files"]: print(f["name"])' "$MANIFEST")
tar --owner=0 --group=0 --numeric-owner --mtime='@0' -C "$DIR" -cf "$DIR/$PREFIX-update.tar" "${files[@]}"
(cd "$DIR" && sha256sum "$PREFIX-update.tar" >"$PREFIX-update.tar.sha256")
echo "[rackloom-release] signé : $PREFIX"
