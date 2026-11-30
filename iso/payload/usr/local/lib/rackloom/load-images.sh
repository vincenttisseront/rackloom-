#!/usr/bin/env bash
# Charge les images Docker embarquées (/opt/rackloom/images/*.tar.gz), contrôlées
# par images.sha256 écrit à la construction de l'ISO. Idempotent.
set -euo pipefail

IMG_DIR=/opt/rackloom/images
cd "$IMG_DIR" || { echo "load-images : $IMG_DIR absent" >&2; exit 1; }
[ -s images.sha256 ] || { echo "load-images : images.sha256 absent" >&2; exit 1; }

for _ in $(seq 1 60); do
  docker info >/dev/null 2>&1 && break
  sleep 1
done
docker info >/dev/null 2>&1 || { echo "load-images : démon Docker injoignable" >&2; exit 1; }

sha256sum --check --quiet --strict images.sha256
while read -r _ file; do
  echo "load-images : $file"
  docker load --quiet -i "$file"
done < images.sha256
echo "load-images : terminé"
