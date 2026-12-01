#!/usr/bin/env bash
# Oriente l'apt de l'exécuteur vers UBUNTU_MIRROR (s'il est défini), puis apt-get update.
# archive.ubuntu.com et security.ubuntu.com renvoient par moments des 503 ou refusent
# la connexion depuis les exécuteurs ; leurs paquets restent vérifiés par la clé Ubuntu.
set -euo pipefail
if [ -n "${UBUNTU_MIRROR:-}" ]; then
  if [ -f /etc/apt/apt-mirrors.txt ]; then
    printf '%s\n' "$UBUNTU_MIRROR" | sudo tee /etc/apt/apt-mirrors.txt >/dev/null
  fi
  for f in /etc/apt/sources.list.d/ubuntu.sources /etc/apt/sources.list; do
    if [ -f "$f" ]; then
      sudo sed -i -E "s#https?://([a-z0-9.-]+\.)?(archive|security)\.ubuntu\.com/ubuntu/?#${UBUNTU_MIRROR}#g" "$f"
    fi
  done
fi
sudo apt-get update -q
