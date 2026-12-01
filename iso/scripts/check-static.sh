#!/usr/bin/env bash
# Contrôles statiques de l'ISO, sans réseau ni ISO amont (make test, CI) :
# syntaxe et shellcheck des scripts, graine autoinstall, menu GRUB ASCII,
# Compose de l'appliance, unités systemd, plancher matériel.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT"
fail=0
ok() { printf '  ok  %s\n' "$*"; }
ko() { printf '  KO  %s\n' "$*" >&2; fail=1; }

scripts=(iso/build.sh iso/test.sh iso/scripts/*.sh scripts/release/*.sh iso/payload/usr/local/sbin/* iso/payload/usr/local/lib/rackloom/*.sh)
for f in "${scripts[@]}"; do
  if [ "$(head -c2 "$f")" = '#!' ] && head -1 "$f" | grep -q 'sh'; then
    sh_kind=bash
    head -1 "$f" | grep -q 'bin/sh$' && sh_kind="sh"
    $sh_kind -n "$f" && ok "syntaxe $f" || ko "syntaxe $f"
    [ -x "$f" ] && ok "exécutable $f" || ko "non exécutable : $f"
  fi
done
if command -v shellcheck >/dev/null; then
  shellcheck -S warning -x "${scripts[@]}" && ok "shellcheck" || ko "shellcheck"
else
  echo "  --  shellcheck absent, ignoré"
fi

# Graine autoinstall : YAML valide, aucune question, aucun secret.
python3 - iso/autoinstall/user-data <<'EOF' && ok "graine autoinstall" || ko "graine autoinstall"
import sys, yaml
text = open(sys.argv[1]).read()
assert text.startswith("#cloud-config\n"), "première ligne #cloud-config attendue"
ai = yaml.safe_load(text)["autoinstall"]
assert ai["version"] == 1
assert ai.get("interactive-sections") == [], "interactive-sections doit être vide"
assert ai["shutdown"] == "poweroff", "arrêt attendu en fin d'installation"
assert "identity" not in ai and "password" not in text, "aucun mot de passe dans la graine"
assert any("late-install.sh" in " ".join(c) for c in ai["late-commands"])
assert any("check-hardware.sh" in " ".join(c) for c in ai["early-commands"])
EOF

# Menu GRUB : ASCII (BIOS), entrée par défaut autoinstall + nocloud.
if LC_ALL=C grep -q "$(printf '[^\t -~]')" iso/grub/grub.cfg; then ko "grub.cfg non ASCII"; else ok "grub.cfg ASCII"; fi
grep -q 'autoinstall ds=nocloud\\;s=/cdrom/nocloud/' iso/grub/grub.cfg && ok "grub.cfg autoinstall" || ko "grub.cfg sans autoinstall"

# Paquets hors ligne : noms valides.
grep -Ev '^[[:space:]]*(#|$)' iso/packages.list | grep -Evq '^[a-z0-9][a-z0-9.+-]+$' \
  && ko "packages.list : nom invalide" || ok "packages.list"

# Compose de l'appliance : images étiquetées par version (ADR-0012), aucun build, seul Caddy publie.
python3 - iso/payload/opt/rackloom/compose/compose.yaml <<'EOF' && ok "compose appliance" || ko "compose appliance"
import sys, yaml
c = yaml.safe_load(open(sys.argv[1]))
for name, s in c["services"].items():
    assert "build" not in s, f"{name} : build interdit"
    assert s["image"].endswith(":${RACKLOOM_IMAGE_TAG:?}") or s["image"].startswith("postgres:"), f"{name} : image {s['image']}"
    assert not s.get("privileged"), f"{name} : privileged"
    assert s.get("network_mode") != "host", f"{name} : network_mode host"
    if name != "caddy":
        assert not s.get("ports"), f"{name} : port publié"
    socks = [v for v in s.get("volumes", []) if "docker.sock" in str(v)]
    assert not socks or name == "launcher", f"{name} : socket Docker"
    upd = [str(v) for v in s.get("volumes", []) if "/var/lib/rackloom/update" in str(v)]
    if name == "api":
        assert sorted(upd) == sorted([
            "/var/lib/rackloom/update/requests:/var/lib/rackloom/update/requests",
            "/var/lib/rackloom/update/incoming:/var/lib/rackloom/update/incoming",
            "/var/lib/rackloom/update/status:/var/lib/rackloom/update/status:ro"]), f"api : montages de mise à jour {upd}"
    else:
        assert not upd, f"{name} : accès au canal de mise à jour réservé à l'API"
assert c["services"]["caddy"]["ports"] == ["443:8443"]
# ADR-0013 : seul le relais rejoint le réseau routé egress ; API et worker y passent par HTTPS_PROXY.
for name, s in c["services"].items():
    nets = s.get("networks") or []
    assert ("egress" in nets) == (name == "egress"), f"{name} : réseau egress réservé au relais"
assert not c["networks"]["egress"].get("internal"), "egress doit être routé"
assert c["networks"]["core"].get("internal"), "core doit rester interne"
for name in ("api", "worker"):
    env = c["services"][name]["environment"]
    assert env.get("HTTPS_PROXY") == "http://egress:3128", f"{name} : HTTPS_PROXY vers le relais"
EOF
if command -v docker >/dev/null && docker compose version >/dev/null 2>&1; then
  tmp=$(mktemp -d)
  printf 'RACKLOOM_PUBLIC_ORIGIN=https://rackloom.exemple.test\nRACKLOOM_IMAGE_TAG=0.0.0\n' >"$tmp/env"
  sed "s|/etc/rackloom/secrets/|$tmp/|" iso/payload/opt/rackloom/compose/compose.yaml >"$tmp/compose.yaml"
  touch "$tmp/pg_owner" "$tmp/pg_api" "$tmp/pg_worker"
  docker compose --env-file "$tmp/env" -f "$tmp/compose.yaml" config -q && ok "docker compose config" || ko "docker compose config"
  rm -rf "$tmp"
fi

# Unités systemd.
if command -v systemd-analyze >/dev/null; then
  for u in iso/payload/usr/lib/systemd/system/*.service; do
    out=$(systemd-analyze verify "$u" 2>&1 | grep -v -e 'not executable' -e 'No such file' -e 'Unit .* not found' -e 'is not a valid' || true)
    [ -z "$out" ] && ok "systemd $u" || { printf '%s\n' "$out" >&2; ko "systemd $u"; }
  done
fi
cmp -s iso/payload/usr/lib/systemd/system/rackloom.service deploy/systemd/rackloom.service \
  && ok "deploy/systemd/rackloom.service aligné" || ko "deploy/systemd/rackloom.service diffère de la charge utile"
grep -q '^ExecStartPre=.* run --rm --no-deps init$' iso/payload/usr/lib/systemd/system/rackloom.service \
  && ok "rackloom.service crée les clés manquantes au démarrage" || ko "rackloom.service sans ExecStartPre init (clés d'une nouvelle version)"

# Charge utile : jamais /lib, /bin ou /sbin à la racine (liens usrmerge du système cible).
for d in lib lib64 bin sbin; do
  [ -e "iso/payload/$d" ] && ko "iso/payload/$d : utiliser usr/$d (usrmerge)"
done
grep -q -- '--keep-directory-symlink' iso/scripts/late-install.sh && ok "late-install préserve les liens usrmerge" || ko "late-install sans --keep-directory-symlink"
U=iso/payload/usr/lib/systemd/system/rackloom-setup.service
grep -qx 'StandardInput=tty' "$U" && grep -qx 'StandardOutput=tty' "$U" && grep -qx 'StandardError=tty' "$U" \
  && grep -qx 'TTYPath=/dev/tty1' "$U" && ok "assistant : questions (stderr) sur tty1" || ko "assistant : entrée/sorties pas toutes sur tty1"
grep -qx 'Restart=on-failure' "$U" && ok "assistant relancé après échec" || ko "assistant sans Restart=on-failure"

# Mise à jour de l'appliance (ADR-0012) : tests de rackloom-update (hôte simulé).
python3 -m unittest discover -s iso/tests >/dev/null 2>&1 && ok "rackloom-update : tests" || ko "rackloom-update : tests (python3 -m unittest discover -s iso/tests)"
grep -q 'rackloom-update.path rackloom-update-check.timer' iso/scripts/late-install.sh \
  && ok "unités de mise à jour activées" || ko "late-install n'active pas rackloom-update.path/.timer"
grep -q 'rackloom-update prepare' iso/payload/usr/local/lib/rackloom/firstboot.sh \
  && ok "firstboot prépare le canal de mise à jour" || ko "firstboot sans rackloom-update prepare"

if grep -lq 'PRIVATE KEY' deploy/release-keys/* 2>/dev/null; then ko "clé PRIVÉE dans deploy/release-keys"; else ok "deploy/release-keys : clés publiques seulement"; fi

# Catalogue livré en LF : une copie Windows (core.autocrlf) changerait les empreintes des versions.
if grep -rlIq $'\r' catalog/ 2>/dev/null; then ko "catalog/ contient des fins de ligne CRLF (voir .gitattributes)"; else ok "catalog/ en LF"; fi

# Plancher matériel.
hw() { RACKLOOM_HW_CPUS=$1 RACKLOOM_HW_MEM_KB=$2 RACKLOOM_HW_DISK_BYTES=$3 sh iso/scripts/check-hardware.sh >/dev/null 2>&1; }
hw 2 4000000 48000000000 && ok "plancher : machine suffisante acceptée" || ko "plancher : machine suffisante refusée"
hw 1 4000000 48000000000 && ko "plancher : 1 vCPU accepté" || ok "plancher : 1 vCPU refusé"
hw 2 2000000 48000000000 && ko "plancher : 2 Go accepté" || ok "plancher : 2 Go refusé"
hw 2 4000000 20000000000 && ko "plancher : 20 Go accepté" || ok "plancher : 20 Go refusé"

# Aucun reste de l'ancien installateur TUI.
grep -rqs --exclude=check-static.sh -e 'mmdebstrap' -e 'rackloom/installer' iso/ && ko "références à l'ancien installateur TUI" || ok "aucun reste de l'installateur TUI"

[ "$fail" -eq 0 ] && echo "check-static : OK" || { echo "check-static : ÉCHEC" >&2; exit 1; }
