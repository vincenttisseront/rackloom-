#!/usr/bin/env bash
# Installe via l'installateur TUI Rackloom sur disque virtuel jetable (QEMU + OVMF),
# retire le média, redémarre et vérifie le message de fin (RAC-62).
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=versions.env
source "$ROOT/iso/versions.env"

need() { command -v "$1" >/dev/null 2>&1 || { echo "outil requis absent: $1" >&2; exit 1; }; }
need qemu-system-x86_64
need qemu-img

OVMF_CODE="${OVMF_CODE:-/usr/share/OVMF/OVMF_CODE_4M.fd}"
OVMF_VARS_TEMPLATE="${OVMF_VARS_TEMPLATE:-/usr/share/OVMF/OVMF_VARS_4M.fd}"
[ -f "$OVMF_CODE" ] || { echo "OVMF_CODE introuvable: $OVMF_CODE" >&2; exit 1; }
[ -f "$OVMF_VARS_TEMPLATE" ] || { echo "OVMF_VARS introuvable: $OVMF_VARS_TEMPLATE" >&2; exit 1; }

OUT_DIR="${RACKLOOM_ISO_OUT:-$ROOT/dist}"
ISO="${1:-}"
if [ -z "$ISO" ]; then
  ISO=$(ls -1t "$OUT_DIR"/rackloom-appliance-*-test-amd64.iso 2>/dev/null | head -1 || true)
  if [ -z "$ISO" ]; then
    ISO=$(ls -1t "$OUT_DIR"/rackloom-appliance-*-amd64.iso 2>/dev/null | head -1 || true)
  fi
fi
[ -n "$ISO" ] && [ -f "$ISO" ] || {
  echo "ISO absente. Lancez d'abord : ./iso/build.sh --test-seed" >&2
  exit 1
}

TEST_DIR="${RACKLOOM_ISO_TEST_DIR:-/tmp/rackloom-iso-test}"
MEM="${RACKLOOM_ISO_TEST_MEM:-4096}"
DISK_G="${RACKLOOM_ISO_TEST_DISK:-25}"
TIMEOUT="${RACKLOOM_ISO_TEST_TIMEOUT:-3600}"
mkdir -p "$TEST_DIR"
DISK="$TEST_DIR/disk.qcow2"
VARS="$TEST_DIR/OVMF_VARS.fd"
SERIAL_LOG="$TEST_DIR/serial.log"

say() { printf '\n== %s\n' "$*"; }

say "préparation disque et firmware UEFI"
rm -f "$DISK" "$VARS" "$SERIAL_LOG"
: >"$SERIAL_LOG"
qemu-img create -f qcow2 "$DISK" "${DISK_G}G"
cp "$OVMF_VARS_TEMPLATE" "$VARS"

QEMU_ACCEL=tcg
QEMU_CPU=max
if [ -r /dev/kvm ] && [ "${RACKLOOM_ISO_TEST_TCG:-0}" != 1 ]; then
  QEMU_ACCEL=kvm
  QEMU_CPU=host
fi

say "phase 1 : installateur Rackloom depuis l'ISO (accel=$QEMU_ACCEL, timeout ${TIMEOUT}s)"
qemu-system-x86_64 \
  -name rackloom-iso-test \
  -machine q35,accel="$QEMU_ACCEL" \
  -cpu "$QEMU_CPU" \
  -m "$MEM" \
  -smp 2 \
  -drive if=pflash,format=raw,readonly=on,file="$OVMF_CODE" \
  -drive if=pflash,format=raw,file="$VARS" \
  -drive file="$DISK",if=none,id=hd0,format=qcow2,cache=unsafe \
  -device virtio-blk-pci,drive=hd0,bootindex=2 \
  -drive file="$ISO",if=none,id=cd0,media=cdrom,readonly=on \
  -device ide-cd,drive=cd0,bootindex=1 \
  -netdev user,id=net0 \
  -device virtio-net-pci,netdev=net0 \
  -display none \
  -serial file:"$SERIAL_LOG" \
  -monitor none \
  &
QEMU_PID=$!

cleanup() { kill "$QEMU_PID" 2>/dev/null || true; }
trap cleanup EXIT

deadline=$((SECONDS + TIMEOUT))
installed=0
tui_seen=0
boot_banner_seen=0
while [ "$SECONDS" -lt "$deadline" ]; do
  if ! kill -0 "$QEMU_PID" 2>/dev/null; then
    break
  fi
  if grep -Fq 'Rackloom installer live (no Subiquity/snapd)' "$SERIAL_LOG" 2>/dev/null; then
    boot_banner_seen=1
  fi
  if grep -Fq 'Rackloom appliance installer' "$SERIAL_LOG" 2>/dev/null \
    || grep -Fq 'rackloom-installer: mode automatique' "$SERIAL_LOG" 2>/dev/null \
    || grep -Fq 'rackloom-installer: Étape 1' "$SERIAL_LOG" 2>/dev/null; then
    tui_seen=1
  fi
  # Échec si le live a encore monté/démarré Subiquity ou snapd (pas les masks cmdline).
  if tr -cd '\11\12\15\40-\176' <"$SERIAL_LOG" 2>/dev/null \
    | grep -Eiq '\[ *FAILED *\].*snapd\.service|Mounted snap-subiquity|Mounted snap-core22|Job snapd\.seeded\.service/start|snap\.subiquity\.hook'; then
    echo "boot live encore sur snapd/Subiquity ; voir $SERIAL_LOG" >&2
    tr -cd '\11\12\15\40-\176' <"$SERIAL_LOG" | tail -160 >&2 || true
    kill "$QEMU_PID" 2>/dev/null || true
    wait "$QEMU_PID" 2>/dev/null || true
    trap - EXIT
    exit 1
  fi
  # Succès Étape 1–2 (test-seed : NO_REBOOT — pas de « reboot » guest).
  if grep -Fq 'Installation Rackloom termin' "$SERIAL_LOG" 2>/dev/null \
    && {
      grep -Fq 'rackloom-installer: reboot' "$SERIAL_LOG" 2>/dev/null \
        || grep -Fq 'rackloom-installer: Étape 1–2 OK' "$SERIAL_LOG" 2>/dev/null \
        || grep -Fq 'rackloom-installer: GRUB install' "$SERIAL_LOG" 2>/dev/null
    }; then
    sleep 5
    installed=1
    break
  fi
  sleep 10
done

kill "$QEMU_PID" 2>/dev/null || true
wait "$QEMU_PID" 2>/dev/null || true
trap - EXIT

if [ "$installed" != 1 ]; then
  echo "installation non confirmée dans le délai ; voir $SERIAL_LOG" >&2
  tail -120 "$SERIAL_LOG" 2>/dev/null | tr -cd '\11\12\15\40-\176' >&2 || true
  exit 1
fi
if [ "$tui_seen" != 1 ] && [ "$boot_banner_seen" != 1 ]; then
  echo "TUI / bannière Rackloom absents du journal série (mauvaise ISO ?)" >&2
  exit 1
fi
say "boot live OK (pas de snapd/Subiquity ; TUI Rackloom vu)"

say "phase 2 : redémarrage sans ISO (message de fin)"
: >"$SERIAL_LOG"
qemu-system-x86_64 \
  -name rackloom-iso-test-reboot \
  -machine q35,accel="$QEMU_ACCEL" \
  -cpu "$QEMU_CPU" \
  -m "$MEM" \
  -smp 2 \
  -drive if=pflash,format=raw,readonly=on,file="$OVMF_CODE" \
  -drive if=pflash,format=raw,file="$VARS" \
  -drive file="$DISK",if=none,id=hd0,format=qcow2,cache=unsafe \
  -device virtio-blk-pci,drive=hd0,bootindex=1 \
  -netdev user,id=net0 \
  -device virtio-net-pci,netdev=net0 \
  -display none \
  -serial file:"$SERIAL_LOG" \
  -monitor none \
  &
QEMU_PID=$!
trap cleanup EXIT

deadline=$((SECONDS + 600))
booted=0
while [ "$SECONDS" -lt "$deadline" ]; do
  if grep -Eiq 'Installation Rackloom termin|Ubuntu 24.04|login:|Hostname set to <rackloom>|hostname set to .rackloom|Reached target .*multi-user|rackloom-install-done' "$SERIAL_LOG" 2>/dev/null; then
    booted=1
    break
  fi
  kill -0 "$QEMU_PID" 2>/dev/null || break
  sleep 5
done

kill "$QEMU_PID" 2>/dev/null || true
wait "$QEMU_PID" 2>/dev/null || true
trap - EXIT

if [ "$booted" != 1 ]; then
  echo "redémarrage sans ISO non confirmé ; voir $SERIAL_LOG" >&2
  tail -120 "$SERIAL_LOG" 2>/dev/null | tr -cd '\11\12\15\40-\176' >&2 || true
  exit 1
fi

say "test-iso OK"
echo "disk=$DISK"
echo "serial_log=$SERIAL_LOG"
echo "iso=$ISO"
exit 0
