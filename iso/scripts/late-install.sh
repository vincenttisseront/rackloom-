#!/usr/bin/env bash
# Fin d'installation (autoinstall, late-commands), lancée dans l'environnement
# de l'installateur : système installé monté sur /target, support sur /cdrom.
#   1. contrôle d'intégrité des fichiers ajoutés au support (SHA256SUMS) ;
#   2. paquets de l'appliance depuis le dépôt embarqué (hors ligne) ;
#   3. charge utile Rackloom (unités systemd, Compose, scripts) ;
#   4. images Docker copiées sur le disque (chargées au premier démarrage) ;
#   5. assistant et premier démarrage activés.
# Aucun service n'est démarré ici (chroot) : le premier démarrage s'en charge.
set -euo pipefail

SRC=${RACKLOOM_ISO_SRC:-/cdrom/rackloom}
T=${RACKLOOM_TARGET:-/target}
LOG="$T/var/log/rackloom-install.log"

log() {
  printf 'rackloom-install: %s\n' "$*"
  printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >>"$LOG" 2>/dev/null || true
}
die() {
  log "ERREUR : $*"
  exit 1
}
trap 'log "ERREUR : ligne $LINENO : $BASH_COMMAND"' ERR
# Recopie sur le port série quand il existe : seul journal lisible d'une
# installation automatisée (test QEMU, console série d'hyperviseur).
if [[ -w /dev/ttyS0 ]] && stty -F /dev/ttyS0 >/dev/null 2>&1; then
  exec > >(tee -a /dev/ttyS0 2>/dev/null) 2>&1
fi
in_target() { curtin in-target --target="$T" -- "$@"; }

[[ -d "$SRC" && -d "$T" ]] || die "support ou cible absent"
install -d -m 0755 "$T/var/log"
: >"$LOG"
chmod 0600 "$LOG"
log "appliance $(cat "$SRC/VERSION")"

# --- 1. Intégrité du support ------------------------------------------------
log "contrôle du support"
(cd "$SRC" && sha256sum --check --quiet --strict SHA256SUMS) || die "support corrompu"

# --- 2. Paquets depuis le dépôt embarqué ------------------------------------
log "paquets hors ligne"
POOL=/var/cache/rackloom/pool
install -d -m 0755 "$T$POOL"
cp -a "$SRC/pool/." "$T$POOL/"
# Liste de sources dédiée : n'altère pas la configuration apt du système. Le
# dépôt est marqué trusted : chaque paquet a été vérifié par apt (signature de
# l'archive Ubuntu) à la construction, et le support est vérifié ci-dessus.
printf 'deb [trusted=yes] file:%s ./\n' "$POOL" >"$T/etc/apt/rackloom-local.list"
APT_OPTS=(-o Dir::Etc::SourceList=/etc/apt/rackloom-local.list
  -o Dir::Etc::SourceParts=- -o APT::Get::List-Cleanup=0)
mapfile -t PACKAGES < <(grep -Ev '^[[:space:]]*(#|$)' "$SRC/packages.list")
for p in "${PACKAGES[@]}"; do
  [[ "$p" =~ ^[a-z0-9][a-z0-9.+-]+$ ]] || die "nom de paquet invalide : $p"
done
in_target apt-get "${APT_OPTS[@]}" update
in_target env DEBIAN_FRONTEND=noninteractive \
  apt-get "${APT_OPTS[@]}" install -y --no-install-recommends "${PACKAGES[@]}"
rm -f "$T/etc/apt/rackloom-local.list"
rm -rf "${T:?}$POOL"
in_target docker --version >>"$LOG"
in_target docker compose version >>"$LOG"

# --- 3. Charge utile Rackloom -------------------------------------------------
log "charge utile Rackloom"
# --keep-directory-symlink : /lib, /bin… sont des liens vers /usr (usrmerge).
tar -C "$T" --no-same-owner --keep-directory-symlink -xzf "$SRC/payload.tar.gz"
install -d -m 0750 "$T/etc/rackloom" "$T/var/lib/rackloom"
install -m 0644 "$SRC/VERSION" "$T/etc/rackloom/VERSION"
# Payload de la version installée conservé : retour arrière après une mise à
# jour (ADR-0012 §5).
V=$(cat "$SRC/VERSION")
install -d -m 0755 "$T/opt/rackloom/releases/$V"
install -m 0644 "$SRC/payload.tar.gz" "$T/opt/rackloom/releases/$V/rackloom-$V-payload.tar.gz"
# Banc de test uniquement : réponses de l'assistant (aucune question).
if [[ -f "$SRC/setup.env" ]]; then
  log "réponses de test de l'assistant présentes (ISO de test)"
  install -m 0600 "$SRC/setup.env" "$T/etc/rackloom/setup.env"
fi

# --- 4. Images Docker -----------------------------------------------------------
log "images Docker"
install -d -m 0750 "$T/opt/rackloom/images"
cp "$SRC/images/"* "$T/opt/rackloom/images/"

# --- 5. Services ------------------------------------------------------------------
log "activation des services"
cat >"$T/etc/docker/daemon.json" <<'EOF'
{
  "log-driver": "local",
  "log-opts": {"max-size": "20m", "max-file": "5"},
  "live-restore": true
}
EOF
in_target systemctl enable docker.service rackloom-setup.service rackloom-firstboot.service rackloom.service \
  rackloom-update.path rackloom-update-check.timer
# Le lien d'activation de qemu-guest-agent / open-vm-tools dépend du matériel
# détecté au démarrage : rien à faire ici.

# Présentation neutre de la console (pas de publicité Ubuntu dans le motd).
in_target chmod -x /etc/update-motd.d/10-help-text /etc/update-motd.d/50-motd-news 2>/dev/null || true
log "terminé"
# Consigne à l'écran : la machine s'éteint ensuite (shutdown: poweroff).
for tty in /dev/tty1 /dev/console; do
  [[ -w "$tty" ]] || continue
  printf '\033[2J\033[H\n%s\n' "  ==================================================================
    Installation de Rackloom terminée : la machine va s'éteindre.

    1. Retirez (déconnectez) l'ISO du lecteur.
    2. Rallumez la machine : l'assistant de configuration s'affiche
       sur cette console (nom, réseau, mot de passe de maintenance).
  ==================================================================" >"$tty" 2>/dev/null || true
done
sleep 15
