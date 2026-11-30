#!/usr/bin/env bash
# Test de mise à jour de la base (ADR-0012) : une appliance installée depuis une
# version antérieure applique les migrations et le `catalog load` de la version
# courante, exactement comme `rackloom-update apply` (Host.migrate).
#
#   ./scripts/test-upgrade.sh [ref-de-départ]
#
# Deux bases de départ, chacune migrée et chargée par l'image construite depuis la
# référence de départ (défaut : base de l'appliance 0.3.0) :
#   lf   : catalogue en LF (image construite sous Linux, cas de la CI) ;
#   crlf : catalogue en CRLF (image construite depuis une copie Windows,
#          core.autocrlf, cas de l'appliance 0.3.0 réelle).
# Puis l'image courante migre et recharge le catalogue : aucune version enregistrée
# ne doit être refusée ni réécrite. Pile jetable, aucun réseau externe hormis les
# images de base.
set -euo pipefail

# Dernier main avant ADR-0012 : source de l'appliance 0.3.0.
FROM_REF=${1:-beca3d1c972aea69c1de6624c6f02617e634d084}
PG_IMAGE=postgres:16.11-bookworm
ROOT=$(cd "$(dirname "$0")/.." && pwd)
ID=rl-upgrade-$$
WORK=$(mktemp -d)
NET=$ID-net
PG=$ID-pg

say() { printf 'test-upgrade : %s\n' "$*"; }
cleanup() {
  docker rm -f "$PG" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  git -C "$ROOT" worktree remove --force "$WORK/old" >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

git -C "$ROOT" rev-parse --verify -q "$FROM_REF^{commit}" >/dev/null \
  || { echo "référence de départ $FROM_REF introuvable (checkout complet requis : fetch-depth: 0)" >&2; exit 1; }
git -C "$ROOT" worktree add -q --detach "$WORK/old" "$FROM_REF"

# Catalogue tel qu'une copie Windows le livre (core.autocrlf=true : fichiers texte en CRLF).
cp -a "$WORK/old/catalog" "$WORK/catalog-lf"
python3 -I - "$WORK/old/catalog" <<'EOF'
import sys
from pathlib import Path
for p in Path(sys.argv[1]).rglob("*"):
    if p.is_file():
        d = p.read_bytes()
        if b"\0" not in d[:8000]:
            p.write_bytes(d.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
EOF

# RACKLOOM_UPGRADE_BUILD_ARGS : options de `docker build` propres au poste (proxy, autorité locale).
read -r -a BUILD_ARGS <<<"${RACKLOOM_UPGRADE_BUILD_ARGS:-}"
say "image de départ ($FROM_REF, catalogue CRLF)"
docker build -q "${BUILD_ARGS[@]}" -t "rackloom/backend:$ID-from" -f "$WORK/old/backend/Dockerfile" "$WORK/old" >/dev/null
say "image courante"
docker build -q "${BUILD_ARGS[@]}" -t "rackloom/backend:$ID-to" -f "$ROOT/backend/Dockerfile" "$ROOT" >/dev/null

docker pull -q "$PG_IMAGE" >/dev/null
docker network create --internal "$NET" >/dev/null
docker run -d --name "$PG" --network "$NET" -e POSTGRES_HOST_AUTH_METHOD=trust "$PG_IMAGE" >/dev/null
for _ in $(seq 60); do docker exec "$PG" pg_isready -U postgres -q && break; sleep 1; done
docker exec "$PG" pg_isready -U postgres -q
sleep 2
psql() { docker exec -i "$PG" psql -v ON_ERROR_STOP=1 -U postgres -Atq "$@"; }
psql -c "CREATE ROLE rackloom_api LOGIN; CREATE ROLE rackloom_worker LOGIN;"

cli() { # cli <image> <base> <args...>
  local image=$1 db=$2; shift 2
  docker run --rm --network "$NET" --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges \
    -v "$WORK/catalog-lf:/catalog-lf:ro" \
    -e RACKLOOM_PROFILE=production \
    -e "RACKLOOM_DATABASE_URL=postgresql://postgres@$PG:5432/$db" \
    -e "RACKLOOM_MIGRATOR_URL=postgresql://postgres@$PG:5432/$db" \
    --entrypoint rackloom "rackloom/backend:$image" "$@"
}
snapshot() {
  psql -d "$1" -c "SELECT kind || ' ' || slug || '@' || version || ' ' || digest FROM catalog_artifacts
                   UNION ALL SELECT 'component ' || slug || '@' || version || ' ' || digest FROM component_versions
                   UNION ALL SELECT 'template ' || slug || '@' || version || ' ' || digest FROM template_versions
                   ORDER BY 1"
}

for mode in lf crlf; do
  db=rackloom_$mode
  psql -c "CREATE DATABASE $db"
  say "[$mode] installation de départ : migrate + catalog load"
  cli "$ID-from" "$db" migrate >/dev/null
  if [ "$mode" = lf ]; then
    cli "$ID-from" "$db" catalog load --dir /catalog-lf >/dev/null
  else
    cli "$ID-from" "$db" catalog load >/dev/null
  fi
  snapshot "$db" >"$WORK/$mode.before"
  [ -s "$WORK/$mode.before" ] || { echo "[$mode] catalogue de départ vide" >&2; exit 1; }

  say "[$mode] mise à jour : migrate + catalog load (image courante)"
  cli "$ID-to" "$db" migrate
  cli "$ID-to" "$db" catalog load
  cli "$ID-to" "$db" catalog load >/dev/null
  snapshot "$db" >"$WORK/$mode.after"
  # Toute version présente au départ est conservée telle quelle (empreinte comprise).
  missing=$(comm -23 "$WORK/$mode.before" "$WORK/$mode.after")
  [ -z "$missing" ] || { printf '[%s] versions réécrites ou perdues :\n%s\n' "$mode" "$missing" >&2; exit 1; }
  say "[$mode] OK : $(wc -l <"$WORK/$mode.before") versions conservées, $(($(wc -l <"$WORK/$mode.after") - $(wc -l <"$WORK/$mode.before"))) ajoutées"
done
docker image rm -f "rackloom/backend:$ID-from" "rackloom/backend:$ID-to" >/dev/null 2>&1 || true
say "mise à jour depuis $FROM_REF : OK"
