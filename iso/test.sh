#!/usr/bin/env bash
# Test de démarrage de l'ISO de test (./iso/build.sh --test-unattended) dans QEMU :
#
#   ./iso/test.sh [ISO] [RÉPERTOIRE_DE_TRAVAIL]
#
# 1. Installation : la VM (UEFI OVMF par défaut, 2 vCPU, 6 Gio, disque jetable
#    de 48 Go) démarre l'ISO ; l'entrée par défaut lance l'autoinstall, qui
#    éteint la machine à la fin.
# 2. Premier démarrage sur le disque, sans l'ISO : l'assistant lit les réponses
#    de test, rackloom-firstboot démarre la pile et écrit sur le port série
#    « RACKLOOM-FIRSTBOOT-END ok ». Contrôle : /api/v1/health/ready (via le
#    443 de la VM redirigé sur 127.0.0.1:RACKLOOM_ISO_TEST_HTTPS_PORT) et page
#    d'accueil de la WebUI.
# 3. Redémarrage : arrêt ACPI, nouveau démarrage, la pile revient seule
#    (rackloom.service) avec ses données.
#
# Variables : RACKLOOM_ISO_TEST_FIRMWARE=uefi|bios, RACKLOOM_ISO_TEST_INSTALL_TIMEOUT
# (défaut 3600 s, 10800 s sans KVM), RACKLOOM_ISO_TEST_BOOT_TIMEOUT (défaut 1800 s),
# RACKLOOM_ISO_TEST_HTTPS_PORT (défaut 8443), RACKLOOM_ISO_TEST_MEM (Mio, défaut 6144).
# Journaux série et captures d'écran : RÉPERTOIRE_DE_TRAVAIL/logs.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
log() { echo "iso-test: $*"; }
die() {
  echo "iso-test: ÉCHEC : $*" >&2
  for f in "${WORK:-/nonexistent}"/logs/*-serial.log; do
    [ -s "$f" ] || continue
    echo "----- $(basename "$f") (120 dernières lignes)" >&2
    tail -n 120 "$f" | tr -d '\r' | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' >&2
  done
  exit 1
}

ISO=${1:-$(ls -1t "$ROOT"/dist/rackloom-*-test-amd64.iso 2>/dev/null | head -1 || true)}
[ -n "$ISO" ] && [ -f "$ISO" ] || die "ISO de test absente : lancer ./iso/build.sh --test-unattended"
ISO=$(realpath "$ISO")
WORK=${2:-${TMPDIR:-/tmp}/rackloom-iso-test}
mkdir -p "$WORK/logs"
WORK=$(realpath "$WORK")
DISK="$WORK/disk.qcow2"
MON="$WORK/monitor.sock"
PIDFILE="$WORK/qemu.pid"
PORT=${RACKLOOM_ISO_TEST_HTTPS_PORT:-8443}
FIRMWARE=${RACKLOOM_ISO_TEST_FIRMWARE:-uefi}
FQDN=rackloom-test.exemple.test

command -v qemu-system-x86_64 >/dev/null || die "qemu-system-x86_64 absent (paquet qemu-system-x86)"
command -v qemu-img >/dev/null || die "qemu-img absent (paquet qemu-utils)"
command -v socat >/dev/null || die "socat absent"

# shellcheck disable=SC2054
ACCEL=(-machine q35,accel=tcg -cpu max)
INSTALL_TIMEOUT_DEFAULT=10800
if [ -c /dev/kvm ] && [ -w /dev/kvm ]; then
  # shellcheck disable=SC2054
  ACCEL=(-machine q35,accel=kvm -cpu host)
  INSTALL_TIMEOUT_DEFAULT=3600
else
  log "KVM indisponible : émulation TCG, beaucoup plus lente"
fi
INSTALL_TIMEOUT=${RACKLOOM_ISO_TEST_INSTALL_TIMEOUT:-$INSTALL_TIMEOUT_DEFAULT}
BOOT_TIMEOUT=${RACKLOOM_ISO_TEST_BOOT_TIMEOUT:-1800}

FW=()
if [ "$FIRMWARE" = uefi ]; then
  OVMF_CODE=${OVMF_CODE:-/usr/share/OVMF/OVMF_CODE_4M.fd}
  OVMF_VARS=${OVMF_VARS:-/usr/share/OVMF/OVMF_VARS_4M.fd}
  [ -f "$OVMF_CODE" ] && [ -f "$OVMF_VARS" ] || die "OVMF absent (paquet ovmf)"
  cp "$OVMF_VARS" "$WORK/OVMF_VARS.fd"
  FW=(-drive "if=pflash,format=raw,readonly=on,file=$OVMF_CODE" -drive "if=pflash,format=raw,file=$WORK/OVMF_VARS.fd")
fi

vm_running() { [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; }
monitor() { printf '%s\n' "$1" | socat - "UNIX-CONNECT:$MON" >/dev/null 2>&1 || true; }
screenshot() {
  monitor "screendump $WORK/logs/$1.ppm"
  sleep 1
  if command -v pnmtopng >/dev/null && [ -f "$WORK/logs/$1.ppm" ]; then
    pnmtopng "$WORK/logs/$1.ppm" >"$WORK/logs/$1.png" 2>/dev/null && rm -f "$WORK/logs/$1.ppm"
  fi
}
stop_vm() {
  if vm_running; then
    kill "$(cat "$PIDFILE")" 2>/dev/null || true
    sleep 2
    kill -9 "$(cat "$PIDFILE")" 2>/dev/null || true
  fi
  rm -f "$PIDFILE"
}
trap 'stop_vm; rm -f "$MON"' EXIT

# shellcheck disable=SC2054
QEMU=(qemu-system-x86_64 -name rackloom-test "${ACCEL[@]}" -smp 2 -m "${RACKLOOM_ISO_TEST_MEM:-6144}"
  "${FW[@]}" -display none -vga std
  -drive "file=$DISK,if=virtio,format=qcow2,cache=unsafe"
  -netdev "user,id=n0,net=192.0.2.0/24,host=192.0.2.2,dhcpstart=192.0.2.15,dns=192.0.2.3,hostfwd=tcp:127.0.0.1:$PORT-:443"
  -device virtio-net-pci,netdev=n0
  -monitor "unix:$MON,server,nowait" -daemonize -pidfile "$PIDFILE")

# wait_until DÉLAI ÉTIQUETTE JOURNAL MOTIF : 0 motif vu, 1 délai, 2 erreur, 3 VM arrêtée
wait_for() {
  local deadline=$((SECONDS + $1)) label=$2 serial=$3 pattern=$4 n=0
  while :; do
    if [ -n "$pattern" ] && grep -aq "$pattern" "$serial" 2>/dev/null; then return 0; fi
    if grep -aqE 'An error occurred|install_fail|RACKLOOM-FIRSTBOOT-END error|Installation refusée' "$serial" 2>/dev/null; then
      screenshot "$label-error"; return 2
    fi
    vm_running || return 3
    [ $SECONDS -lt "$deadline" ] || { screenshot "$label-timeout"; return 1; }
    sleep 15
    n=$((n + 1))
    if ((n % 20 == 0)); then screenshot "$label-$((n / 4))min"; log "$label : $((n / 4)) min"; fi
  done
}

https_get() { # chemin → code HTTP
  curl -sk --noproxy '*' --max-time 10 --resolve "$FQDN:$PORT:127.0.0.1" -o "$WORK/logs/last-body" \
    -w '%{http_code}' "https://$FQDN:$PORT$1" 2>/dev/null || true
}
check_stack() {
  local deadline=$((SECONDS + 600)) code=""
  while [ $SECONDS -lt "$deadline" ]; do
    code=$(https_get /api/v1/health/ready)
    [ "$code" = 200 ] && break
    sleep 10
  done
  [ "$code" = 200 ] || die "$1 : /api/v1/health/ready répond « $code »"
  log "$1 : health/ready → $(cat "$WORK/logs/last-body")"
  code=$(https_get /)
  [ "$code" = 200 ] && grep -q '<title>Rackloom</title>' "$WORK/logs/last-body" || die "$1 : WebUI absente (HTTP $code)"
  log "$1 : WebUI servie"
}

# --- 1. Installation ------------------------------------------------------------
rm -f "$DISK" "$WORK"/logs/*
qemu-img create -q -f qcow2 "$DISK" 48G
log "installation de $(basename "$ISO") (firmware $FIRMWARE, délai ${INSTALL_TIMEOUT}s)"
"${QEMU[@]}" -drive "file=$ISO,media=cdrom,readonly=on" -boot order=d -serial "file:$WORK/logs/install-serial.log"
start=$SECONDS
rc=0
wait_for "$INSTALL_TIMEOUT" install "$WORK/logs/install-serial.log" "" || rc=$?
elapsed=$(((SECONDS - start) / 60))
case $rc in
  3) log "installation terminée en $elapsed min (machine éteinte)" ;;
  2) die "l'installateur signale une erreur" ;;
  *) die "installation non terminée dans le délai" ;;
esac
grep -aq 'rackloom-install: terminé' "$WORK/logs/install-serial.log" || die "late-install n'a pas terminé"

# --- 2. Premier démarrage ----------------------------------------------------------
log "premier démarrage sur le disque, sans l'ISO"
"${QEMU[@]}" -boot order=c -serial "file:$WORK/logs/firstboot-serial.log"
start=$SECONDS
rc=0
wait_for "$BOOT_TIMEOUT" firstboot "$WORK/logs/firstboot-serial.log" 'RACKLOOM-FIRSTBOOT-END ok' || rc=$?
[ $rc -eq 0 ] || die "premier démarrage en échec (code $rc)"
log "premier démarrage terminé en $(((SECONDS - start) / 60)) min"
check_stack "premier démarrage"
screenshot firstboot-done

# --- 3. Redémarrage -------------------------------------------------------------------
log "arrêt ACPI puis redémarrage"
monitor system_powerdown
for _ in $(seq 1 60); do vm_running || break; sleep 5; done
vm_running && die "la VM ne s'arrête pas (arrêt ACPI)"
"${QEMU[@]}" -boot order=c -serial "file:$WORK/logs/reboot-serial.log"
check_stack "redémarrage"
grep -aq 'RACKLOOM-FIRSTBOOT-END' "$WORK/logs/reboot-serial.log" && die "rackloom-firstboot a été relancé au redémarrage"
screenshot reboot-done
log "OK : installation, premier démarrage et redémarrage vérifiés"
