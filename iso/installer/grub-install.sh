#!/usr/bin/env bash
# Étape 2c — GRUB EFI sur le disque cible.
# shellcheck shell=bash
set -euo pipefail

SELF_DIR=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=lib.sh
source "$SELF_DIR/lib.sh"

DISK=${1:?disque requis}
TARGET_ROOT=${RACKLOOM_TARGET_ROOT:-/mnt/rackloom-target}

ESP=$(cat "${RACKLOOM_INSTALLER_ANSWERS_DIR:-/run/rackloom-installer}/esp" 2>/dev/null || true)
[ -n "$ESP" ] || ESP=$(findmnt -n -o SOURCE --target "$TARGET_ROOT/boot/efi" 2>/dev/null || true)
# Remonter l'ESP si mmdebstrap / hooks l'ont démonté.
if ! mountpoint -q "$TARGET_ROOT/boot/efi"; then
  [ -n "$ESP" ] && [ -b "$ESP" ] || die "ESP non montée et périphérique inconnu"
  mkdir -p "$TARGET_ROOT/boot/efi"
  mount "$ESP" "$TARGET_ROOT/boot/efi" || die "remontage ESP échoué: $ESP"
  log "ESP remontée: $ESP → $TARGET_ROOT/boot/efi"
fi
mountpoint -q "$TARGET_ROOT/boot/efi" || die "ESP non montée sous $TARGET_ROOT/boot/efi"

for fs in proc sys dev dev/pts run; do
  mkdir -p "$TARGET_ROOT/$fs"
  mount --bind "/$fs" "$TARGET_ROOT/$fs" 2>/dev/null || true
done

log "installation GRUB EFI sur $DISK"
# --removable : pose EFI/BOOT/BOOTX64.EFI (OVMF sans NVRAM efivars).
chroot "$TARGET_ROOT" grub-install \
  --target=x86_64-efi \
  --efi-directory=/boot/efi \
  --bootloader-id=Rackloom \
  --removable \
  --recheck \
  "$DISK" || die "grub-install a échoué"
# Aussi l'entrée nommée Rackloom si possible.
chroot "$TARGET_ROOT" grub-install \
  --target=x86_64-efi \
  --efi-directory=/boot/efi \
  --bootloader-id=Rackloom \
  --recheck \
  "$DISK" 2>/dev/null || true

# Console série pour QEMU / headless (sinon GRUB gfxterm reste muet sous -display none).
if [ -f "$TARGET_ROOT/etc/default/grub" ]; then
  sed -i \
    -e 's/^GRUB_CMDLINE_LINUX_DEFAULT=.*/GRUB_CMDLINE_LINUX_DEFAULT=""/' \
    -e 's/^GRUB_CMDLINE_LINUX=.*/GRUB_CMDLINE_LINUX="console=ttyS0,115200 console=tty0"/' \
    -e 's/^#GRUB_TERMINAL=.*/GRUB_TERMINAL="serial console"/' \
    -e 's/^GRUB_TERMINAL=.*/GRUB_TERMINAL="serial console"/' \
    "$TARGET_ROOT/etc/default/grub"
  if ! grep -q '^GRUB_SERIAL_COMMAND=' "$TARGET_ROOT/etc/default/grub"; then
    printf '\nGRUB_SERIAL_COMMAND="serial --unit=0 --speed=115200"\n' >>"$TARGET_ROOT/etc/default/grub"
  fi
  if ! grep -q '^GRUB_TERMINAL=' "$TARGET_ROOT/etc/default/grub"; then
    printf 'GRUB_TERMINAL="serial console"\n' >>"$TARGET_ROOT/etc/default/grub"
  fi
fi

chroot "$TARGET_ROOT" update-grub || true
# Garantir le chemin amovible même si grub-install --removable a partiellement échoué.
if [ -f "$TARGET_ROOT/boot/efi/EFI/Rackloom/grubx64.efi" ] && [ ! -f "$TARGET_ROOT/boot/efi/EFI/BOOT/BOOTX64.EFI" ]; then
  mkdir -p "$TARGET_ROOT/boot/efi/EFI/BOOT"
  cp -a "$TARGET_ROOT/boot/efi/EFI/Rackloom/grubx64.efi" "$TARGET_ROOT/boot/efi/EFI/BOOT/BOOTX64.EFI"
fi
# Copier aussi grub.cfg si présent sous Rackloom.
if [ -f "$TARGET_ROOT/boot/efi/EFI/Rackloom/grub.cfg" ] && [ ! -f "$TARGET_ROOT/boot/efi/EFI/BOOT/grub.cfg" ]; then
  mkdir -p "$TARGET_ROOT/boot/efi/EFI/BOOT"
  cp -a "$TARGET_ROOT/boot/efi/EFI/Rackloom/grub.cfg" "$TARGET_ROOT/boot/efi/EFI/BOOT/grub.cfg"
fi
sync
[ -f "$TARGET_ROOT/boot/efi/EFI/BOOT/BOOTX64.EFI" ] \
  || [ -f "$TARGET_ROOT/boot/efi/EFI/BOOT/bootx64.efi" ] \
  || die "BOOTX64.EFI absent sur l'ESP après grub-install"

# Unité + message « Installation Rackloom terminee »
cat >"$TARGET_ROOT/etc/systemd/system/rackloom-install-done.service" <<'EOF'
[Unit]
Description=Rackloom install complete banner
After=multi-user.target
ConditionPathExists=!/var/lib/rackloom/install-done.shown

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/rackloom-install-done
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

cat >"$TARGET_ROOT/usr/local/sbin/rackloom-install-done" <<'EOF'
#!/bin/bash
set -euo pipefail
MSG="Installation Rackloom terminee"
{
  printf '\n========================================\n'
  printf '  %s\n' "$MSG"
  printf '========================================\n\n'
} > /dev/console 2>/dev/null || true
printf '%s\n' "$MSG" > /etc/motd
printf '%s\n\n' "$MSG" > /etc/issue
mkdir -p /var/lib/rackloom
date -u +%Y-%m-%dT%H:%M:%SZ > /var/lib/rackloom/install-done.shown
EOF
chmod 0755 "$TARGET_ROOT/usr/local/sbin/rackloom-install-done"
chroot "$TARGET_ROOT" systemctl enable rackloom-install-done.service

printf '%s\n' "Installation Rackloom terminee" >"$TARGET_ROOT/etc/motd"

for fs in run dev/pts dev sys proc; do
  umount "$TARGET_ROOT/$fs" 2>/dev/null || true
done

log "GRUB installé"
