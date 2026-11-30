#!/usr/bin/env bash
# Libère de la place sur un exécuteur GitHub standard avant la construction de
# l'ISO (ISO amont ~4 Gio, images, ISO produite, disque virtuel du test).
set -euo pipefail
df -h / | tail -n 1
for d in /usr/share/dotnet /usr/local/lib/android /opt/ghc /usr/local/.ghcup \
  /opt/hostedtoolcache/CodeQL /usr/share/swift /usr/local/share/powershell \
  /usr/local/share/chromium /usr/local/lib/node_modules/@angular; do
  [ -d "$d" ] && sudo rm -rf "$d"
done
sudo docker image prune --all --force >/dev/null 2>&1 || true
df -h / | tail -n 1
