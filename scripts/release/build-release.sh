#!/usr/bin/env bash
# Construit les fichiers d'une release d'appliance (ADR-0012) :
#   rackloom-X.Y.Z-images-<nom>.tar.gz   une archive par image, étiquette X.Y.Z
#   rackloom-X.Y.Z-payload.tar.gz        compose, unités systemd, scripts hôte
#   rackloom-X.Y.Z.manifest.json         version, min_from_version, SHA-256 de chaque fichier
# La signature (manifest.sig) et l'archive hors ligne (-update.tar) sont faites
# par sign-release.sh, seule étape qui voit la clé privée.
#
#   ./scripts/release/build-release.sh X.Y.Z DOSSIER
#
# Variables : RACKLOOM_MIN_FROM_VERSION (défaut : celle de release.env).
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
die() { printf '[rackloom-release] ERREUR : %s\n' "$*" >&2; exit 1; }
say() { printf '[rackloom-release] %s\n' "$*" >&2; }

VERSION=${1:-}
OUT=${2:-}
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "version X.Y.Z attendue"
[ -n "$OUT" ] || die "dossier de sortie attendu"
# shellcheck source=release.env
source "$ROOT/scripts/release/release.env"
# shellcheck source=../../iso/versions.env
source <(sed 's/\r$//' "$ROOT/iso/versions.env")
[ "$RACKLOOM_VERSION" = "$VERSION" ] || die "iso/versions.env annonce $RACKLOOM_VERSION, tag $VERSION"
MIN_FROM=${RACKLOOM_MIN_FROM_VERSION:-$MIN_FROM_VERSION}
[[ "$MIN_FROM" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "min_from_version invalide : $MIN_FROM"

mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
PREFIX="rackloom-$VERSION"

IMAGES=(
  "backend|backend/Dockerfile"
  "launcher|launcher/Dockerfile"
  "web|compose/caddy/Dockerfile"
  "runner-ansible|runners/ansible/Dockerfile"
  "runner-terraform|runners/terraform/Dockerfile"
)
for entry in "${IMAGES[@]}"; do
  IFS='|' read -r name df <<<"$entry"
  ref="rackloom/$name:$VERSION"
  say "construction de $ref"
  docker build --progress=plain -f "$ROOT/$df" -t "$ref" "$ROOT" >"$OUT/build-$name.log" 2>&1 \
    || { tail -n 60 "$OUT/build-$name.log" >&2; die "construction de $ref en échec"; }
  docker save "$ref" | gzip -1 >"$OUT/$PREFIX-images-$name.tar.gz"
  rm -f "$OUT/build-$name.log"
done
docker image inspect "$POSTGRES_IMAGE" >/dev/null 2>&1 || docker pull --quiet "$POSTGRES_IMAGE" >/dev/null
docker save "$POSTGRES_IMAGE" | gzip -1 >"$OUT/$PREFIX-images-postgres.tar.gz"

say "payload hôte"
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
cp -a "$ROOT/iso/payload/." "$STAGE/"
install -d -m 0755 "$STAGE/usr/share/rackloom/release-keys"
compgen -G "$ROOT/deploy/release-keys/*.pem" >/dev/null || die "aucune clé publique dans deploy/release-keys"
install -m 0644 "$ROOT"/deploy/release-keys/*.pem "$STAGE/usr/share/rackloom/release-keys/"
printf '%s\n' "$VERSION" >"$STAGE/VERSION"
tar --owner=0 --group=0 --numeric-owner --sort=name --mtime='@0' -C "$STAGE" \
  -czf "$OUT/$PREFIX-payload.tar.gz" .

say "manifeste"
python3 "$ROOT/scripts/release/manifest.py" build \
  --version "$VERSION" --min-from "$MIN_FROM" \
  --commit "$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)" \
  --postgres-image "$POSTGRES_IMAGE" \
  --dir "$OUT" --out "$OUT/$PREFIX.manifest.json"
say "terminé : $OUT"
