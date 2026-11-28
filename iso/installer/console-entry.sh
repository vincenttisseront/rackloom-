#!/bin/bash
# Point d'entrée console (remplace Subiquity sur getty/serial-getty).
# Un seul installateur à la fois (tty1 et ttyS0 ne doivent pas se concurrencer).
set -uo pipefail
if [ -f /cdrom/rackloom/installer.env ]; then
  set -a
  # shellcheck disable=SC1091
  . /cdrom/rackloom/installer.env
  set +a
fi
mkdir -p /var/lib/rackloom /run/rackloom-installer
exec 9>/run/rackloom-installer/lock
if ! flock -n 9; then
  # Une autre console conduit l'install : attendre la fin puis shell.
  while [ ! -f /var/lib/rackloom/installer.ran ]; do sleep 2; done
  exec /bin/bash -l
fi
if [ ! -f /var/lib/rackloom/installer.ran ]; then
  if /bin/bash /rackloom/installer/run.sh; then
    touch /var/lib/rackloom/installer.ran
  else
    printf 'rackloom-installer: échec (code %s)\n' "$?" >/dev/console 2>/dev/null || true
    if [ "${RACKLOOM_INSTALLER_AUTO:-0}" = 1 ]; then
      sleep 30
      exit 1
    fi
  fi
fi
exec /bin/bash -l
