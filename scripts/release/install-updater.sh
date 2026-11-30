#!/usr/bin/env bash
# Amorçage de la mise à jour sur une appliance installée avant ADR-0012
# (0.3.0 et antérieures, sans rackloom-update). Publié avec chaque release
# sous le nom rackloom-install-updater.sh.
#
#   sudo bash rackloom-install-updater.sh rackloom-X.Y.Z-update.tar
#
# 1. vérifie l'archive (signature Ed25519 et SHA-256) avec le code et les clés
#    qu'elle contient, et affiche l'empreinte des clés : la comparer à
#    deploy/release-keys/ sur GitHub, seule ancre de confiance à cette étape ;
# 2. conserve la version installée pour le retour arrière (payload reconstitué
#    depuis les fichiers en place, images :appliance réétiquetées) ;
# 3. installe rackloom-update, ses unités et les clés publiques ;
# 4. importe l'archive puis applique la version (instantané de la base et
#    retour arrière automatique en cas d'échec, comme depuis la WebUI).
set -euo pipefail

die() { printf 'install-updater : ERREUR : %s\n' "$*" >&2; exit 1; }
say() { printf 'install-updater : %s\n' "$*"; }

[ "$(id -u)" -eq 0 ] || die "exécuter avec sudo"
TAR=${1:-}
[ -f "$TAR" ] || die "usage : sudo bash $0 rackloom-X.Y.Z-update.tar"
[ -f /var/lib/rackloom/firstboot.done ] || die "appliance non initialisée (premier démarrage absent)"
CUR=$(tr -d '[:space:]' </etc/rackloom/VERSION 2>/dev/null || true)
[[ "$CUR" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "version installée illisible (/etc/rackloom/VERSION)"

WORK=$(mktemp -d /var/tmp/rackloom-install-updater.XXXXXX)
trap 'rm -rf "$WORK"' EXIT

# --- 1. Vérification de l'archive ------------------------------------------
while read -r name; do
  [[ "$name" =~ ^rackloom-[0-9]+\.[0-9]+\.[0-9]+(\.manifest\.(json|sig)|-images-[a-z0-9-]+\.tar\.gz|-payload\.tar\.gz)$ ]] \
    || die "archive refusée : entrée inattendue ${name:0:80}"
done < <(tar -tf "$TAR")
tar -C "$WORK" --no-same-owner -xf "$TAR"
MANIFEST=$(cd "$WORK" && ls rackloom-*.manifest.json)
V=${MANIFEST#rackloom-}
V=${V%.manifest.json}
[ "$V" != "$CUR" ] || die "$V est déjà installée"
mkdir "$WORK/p"
tar -C "$WORK/p" --no-same-owner -xzf "$WORK/rackloom-$V-payload.tar.gz" \
  ./usr/local/lib/rackloom/rackloom_update.py ./usr/local/sbin/rackloom-update \
  ./usr/share/rackloom/release-keys \
  ./usr/lib/systemd/system/rackloom-update.path ./usr/lib/systemd/system/rackloom-update.service \
  ./usr/lib/systemd/system/rackloom-update-check.service ./usr/lib/systemd/system/rackloom-update-check.timer \
  || die "payload sans rackloom-update"
KEY_ID=$(python3 -I - "$WORK" "$V" <<'EOF'
import sys
from pathlib import Path
work, version = Path(sys.argv[1]), sys.argv[2]
sys.path.insert(0, str(work / "p/usr/local/lib/rackloom"))
import rackloom_update as ru
try:
    m = ru.verify_dir(work, version, work / "p/usr/share/rackloom/release-keys", require_files=True)
except ru.UpdateError as exc:
    sys.exit(f"install-updater : ERREUR : {exc}")
print(m["_key_id"])
EOF
) || exit 1
say "archive $V vérifiée (clé $KEY_ID)"
for k in "$WORK"/p/usr/share/rackloom/release-keys/*.pem; do
  say "  empreinte $(basename "$k") : $(sha256sum "$k" | awk '{print $1}')"
done
say "  à comparer avec : sha256sum deploy/release-keys/*.pem (dépôt GitHub)"
if [ -t 0 ] && [ "${RACKLOOM_YES:-0}" != 1 ]; then
  read -r -p "Les empreintes correspondent et vous voulez passer de $CUR à $V ? [o/N] " ok
  [[ "$ok" =~ ^[oOyY]$ ]] || die "abandon, rien n'a été modifié"
fi

# --- 2. Version installée conservée pour le retour arrière -----------------
REL="/opt/rackloom/releases/$CUR"
if [ ! -s "$REL/rackloom-$CUR-payload.tar.gz" ]; then
  say "conservation de la version $CUR pour le retour arrière"
  install -d -m 0755 "$REL"
  (cd / && shopt -s nullglob && tar --owner=0 --group=0 --numeric-owner -czf "$REL/rackloom-$CUR-payload.tar.gz" \
    ./opt/rackloom/compose ./opt/rackloom/README.md \
    ./usr/local/sbin/rackloom-* ./usr/local/lib/rackloom \
    ./usr/lib/systemd/system/rackloom*.service ./usr/lib/systemd/system.conf.d/10-rackloom.conf)
fi
for name in backend launcher web runner-ansible runner-terraform; do
  if docker image inspect "rackloom/$name:appliance" >/dev/null 2>&1; then
    docker tag "rackloom/$name:appliance" "rackloom/$name:$CUR"
  fi
done

# --- 3. rackloom-update et ses unités --------------------------------------
say "installation de rackloom-update"
install -d -m 0755 /usr/share/rackloom/release-keys /usr/local/lib/rackloom
install -m 0644 "$WORK"/p/usr/share/rackloom/release-keys/*.pem /usr/share/rackloom/release-keys/
install -m 0644 "$WORK/p/usr/local/lib/rackloom/rackloom_update.py" /usr/local/lib/rackloom/
install -m 0755 "$WORK/p/usr/local/sbin/rackloom-update" /usr/local/sbin/
install -m 0644 "$WORK"/p/usr/lib/systemd/system/rackloom-update* /usr/lib/systemd/system/
systemctl daemon-reload
/usr/local/sbin/rackloom-update prepare
systemctl enable --now rackloom-update.path rackloom-update-check.timer

# --- 4. Import et application ----------------------------------------------
say "import de l'archive $V"
/usr/local/sbin/rackloom-update import "$TAR"
say "mise à jour $CUR → $V (quelques minutes d'indisponibilité)"
/usr/local/sbin/rackloom-update apply "$V"
say "terminé : les prochaines mises à jour se font depuis la WebUI (Administration › Mise à jour de l'appliance)"
