#!/bin/bash
# Point d'entrée console (remplace Subiquity sur getty/serial-getty).
# Un seul installateur à la fois (tty1 et ttyS0 ne doivent pas se concurrencer).
set -uo pipefail

announce() {
  printf '%s\n' "$*" || true
  printf '%s\n' "$*" >/dev/console 2>/dev/null || true
  printf '%s\n' "$*" >/dev/ttyS0 2>/dev/null || true
}

announce "rackloom-installer: console-entry démarré sur $(tty 2>/dev/null || echo '?')"

# Attendre le média casper (parfois après getty sur boot lent).
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do
  if [ -x /rackloom/installer/run.sh ]; then
    break
  fi
  sleep 1
done
if [ ! -x /rackloom/installer/run.sh ]; then
  announce "rackloom-installer: ERREUR run.sh absent sous /rackloom/installer"
  exec /bin/bash -l
fi

for envfile in /cdrom/rackloom/installer.env /rackloom/installer.env; do
  if [ -f "$envfile" ]; then
    set -a
    # shellcheck disable=SC1091
    . "$envfile"
    set +a
    announce "rackloom-installer: $envfile chargé (AUTO=${RACKLOOM_INSTALLER_AUTO:-0})"
    break
  fi
done
# Secours test-seed : paramètres noyau rackloom.auto=1 rackloom.disk=/dev/vda
if [ "${RACKLOOM_INSTALLER_AUTO:-0}" != 1 ] && grep -qw 'rackloom.auto=1' /proc/cmdline 2>/dev/null; then
  export RACKLOOM_INSTALLER_AUTO=1
  disk_arg=$(tr ' ' '\n' </proc/cmdline | sed -n 's/^rackloom\.disk=//p' | head -1)
  if [ -n "$disk_arg" ]; then
    export RACKLOOM_DISK=$disk_arg
  fi
  announce "rackloom-installer: mode auto via cmdline (DISK=${RACKLOOM_DISK:-})"
fi
if grep -qw 'rackloom.noreboot=1' /proc/cmdline 2>/dev/null; then
  export RACKLOOM_INSTALLER_NO_REBOOT=1
fi
mkdir -p /var/lib/rackloom /run/rackloom-installer
exec 9>/run/rackloom-installer/lock
if ! flock -n 9; then
  announce "rackloom-installer: une autre console conduit l'install — attente"
  # Une autre console conduit l'install : attendre la fin puis shell.
  while [ ! -f /var/lib/rackloom/installer.ran ]; do sleep 2; done
  exec /bin/bash -l
fi
if [ ! -f /var/lib/rackloom/installer.ran ] && [ ! -f /var/lib/rackloom/installer.failed ]; then
  announce "rackloom-installer: lancement de run.sh"
  if /bin/bash /rackloom/installer/run.sh; then
    touch /var/lib/rackloom/installer.ran
  else
    rc=$?
    announce "rackloom-installer: échec (code ${rc})"
    if [ "${RACKLOOM_INSTALLER_AUTO:-0}" = 1 ]; then
      # Évite une boucle getty qui re-zap le disque indéfiniment.
      touch /var/lib/rackloom/installer.failed
      sleep 30
      exit 1
    fi
  fi
fi
exec /bin/bash -l
