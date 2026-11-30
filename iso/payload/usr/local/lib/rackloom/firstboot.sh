#!/usr/bin/env bash
# Premier démarrage de l'appliance, après rackloom-setup : secrets PostgreSQL,
# certificat TLS, Caddyfile, images Docker, clés, migrations, démarrage de la
# pile et jeton d'amorçage. Aucun secret n'est lu depuis l'ISO (ADR-0004 §6).
#
#   rackloom-firstboot                 premier démarrage (une seule fois)
#   rackloom-firstboot --reconfigure   après « rackloom-setup » : nouveau nom,
#                                      certificat local et origine ; secrets,
#                                      clés et données conservés
#
# Marqueurs sur le port série (test QEMU, consoles d'hyperviseur) :
#   RACKLOOM-FIRSTBOOT-END ok|error
set -euo pipefail

STATE_DIR=/var/lib/rackloom
CONF_DIR=/etc/rackloom
SECRETS_DIR="$CONF_DIR/secrets"
TLS_DIR="$CONF_DIR/tls"
COMPOSE_DIR=/opt/rackloom/compose
MARKER="$STATE_DIR/firstboot.done"
ENV_FILE="$CONF_DIR/appliance.env"
CADDY_UID=10001

serial() { [ -w /dev/ttyS0 ] && printf '%s\n' "$*" >/dev/ttyS0 2>/dev/null || true; }
log() { printf 'rackloom-firstboot: %s\n' "$*"; serial "rackloom-firstboot: $*"; }
die() { log "ERREUR : $*"; exit 1; }
host_ipv4() { # adresses IPv4 globales, hors ponts Docker
  ip -4 -o addr show scope global 2>/dev/null \
    | awk '$2 !~ /^(docker|br-|veth)/ {sub(/\/.*/, "", $4); print $4}'
}
on_exit() {
  local rc=$?
  if [ "$rc" -eq 0 ]; then serial "RACKLOOM-FIRSTBOOT-END ok"; else serial "RACKLOOM-FIRSTBOOT-END error"; fi
}

[ "$(id -u)" -eq 0 ] || die "exécuter en root"

RECONFIGURE=0
[ "${1:-}" = "--reconfigure" ] && RECONFIGURE=1
if [ -f "$MARKER" ] && [ "$RECONFIGURE" -eq 0 ]; then
  log "déjà effectué ($(cat "$MARKER")), rien à faire"
  exit 0
fi
trap on_exit EXIT
[ -f "$STATE_DIR/setup.done" ] || die "assistant non terminé : lancer « sudo rackloom-setup »"
install -d -m 0750 "$STATE_DIR" "$CONF_DIR" "$TLS_DIR"
install -d -m 0700 "$SECRETS_DIR"

# --- Nom ---------------------------------------------------------------------
FQDN=$(tr -d '[:space:]' <"$CONF_DIR/fqdn" 2>/dev/null || true)
[ -n "$FQDN" ] || FQDN=$(hostname -f 2>/dev/null || hostname)
[ -n "$FQDN" ] || die "FQDN introuvable"
log "appliance $(cat "$CONF_DIR/VERSION" 2>/dev/null || echo '?'), nom $FQDN"

# --- Réseau (tolère le mode déconnecté) --------------------------------------
for _ in $(seq 1 30); do
  ip -4 route show default | grep -q . && break
  sleep 2
done
ip -4 route show default | grep -q . || log "avertissement : aucune route par défaut IPv4"
timedatectl set-ntp true 2>/dev/null || true

# --- Secrets PostgreSQL (fichiers 0400, jamais affichés) ---------------------
gen_secret() {
  [ -s "$1" ] && return 0
  (umask 077; head -c 32 /dev/urandom | base64 | tr -d '/+=\n' >"$1")
  chmod 0400 "$1"
}
gen_secret "$SECRETS_DIR/pg_owner"
gen_secret "$SECRETS_DIR/pg_api"
gen_secret "$SECRETS_DIR/pg_worker"
# Les conteneurs (UID 999 et 10001) lisent les secrets Compose « file: » :
# lecture pour tous, répertoire non listable, seul compte local : rackloom (sudo).
chmod 0444 "$SECRETS_DIR"/pg_*
chmod 0711 "$SECRETS_DIR"

# --- TLS : certificat de l'administrateur, sinon autosigné local --------------
# Pour fournir le vôtre : /etc/rackloom/tls/admin.{crt,key}, puis
# « rackloom-firstboot --reconfigure ».
if [ -s "$TLS_DIR/admin.crt" ] && [ -s "$TLS_DIR/admin.key" ]; then
  install -m 0644 "$TLS_DIR/admin.crt" "$TLS_DIR/server.crt"
  install -m 0640 -g "$CADDY_UID" "$TLS_DIR/admin.key" "$TLS_DIR/server.key"
  log "TLS : certificat administrateur repris"
elif [ "$RECONFIGURE" -eq 1 ] || [ ! -s "$TLS_DIR/server.crt" ]; then
  san="DNS:$FQDN,DNS:${FQDN%%.*},DNS:localhost,IP:127.0.0.1"
  for ip in $(host_ipv4); do san="$san,IP:$ip"; done
  (umask 077; openssl req -x509 -newkey rsa:3072 -sha256 -days 825 -nodes \
    -keyout "$TLS_DIR/server.key" -out "$TLS_DIR/server.crt" \
    -subj "/CN=$FQDN/O=Rackloom appliance" -addext "subjectAltName=$san" >/dev/null 2>&1)
  log "TLS : certificat local autosigné pour $FQDN"
fi
chown root:"$CADDY_UID" "$TLS_DIR/server.key"
chmod 0640 "$TLS_DIR/server.key"
chmod 0644 "$TLS_DIR/server.crt"
chmod 0755 "$TLS_DIR"

# --- Caddyfile ----------------------------------------------------------------
sed "s/__RACKLOOM_FQDN__/$FQDN/g" "$COMPOSE_DIR/caddy/Caddyfile.template" >"$CONF_DIR/Caddyfile"
chmod 0644 "$CONF_DIR/Caddyfile"

# --- Environnement Compose --------------------------------------------------------
(umask 027; cat >"$ENV_FILE" <<EOF
RACKLOOM_PUBLIC_ORIGIN=https://$FQDN
RACKLOOM_CHAT_ADAPTER=${RACKLOOM_CHAT_ADAPTER:-disabled}
RACKLOOM_WORKER_SLOTS=${RACKLOOM_WORKER_SLOTS:-2}
RACKLOOM_IMAGE_TAG=$(tr -d '[:space:]' <"$CONF_DIR/VERSION")
EOF
)
# Dossiers d'échange avec l'API pour la mise à jour (ADR-0012), avant tout montage.
/usr/local/sbin/rackloom-update prepare >/dev/null || die "préparation de rackloom-update échouée"
chmod 0755 "$CONF_DIR"
COMPOSE=(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_DIR/compose.yaml")

# --- Images Docker embarquées -------------------------------------------------------
/usr/local/lib/rackloom/load-images.sh || die "chargement des images Docker échoué"

if [ "$RECONFIGURE" -eq 1 ]; then
  log "redémarrage de la pile avec le nouveau nom"
  "${COMPOSE[@]}" up -d --wait --wait-timeout 1500 --force-recreate
  log "reconfiguration terminée : https://$FQDN"
  exit 0
fi

# --- Démarrage : postgres → clés → migrations → catalogue → services --------
log "démarrage de PostgreSQL"
"${COMPOSE[@]}" up -d --wait postgres
log "initialisation des clés (hors base)"
"${COMPOSE[@]}" run --rm --no-deps init
log "migrations"
"${COMPOSE[@]}" run --rm cli migrate
log "chargement du catalogue"
"${COMPOSE[@]}" run --rm cli catalog load
log "démarrage des services"
if ! "${COMPOSE[@]}" up -d --wait --wait-timeout 1500; then
  # Diagnostic lisible sur la console série (aucun secret dans ces journaux).
  "${COMPOSE[@]}" ps -a 2>&1 | while IFS= read -r l; do serial "ps: $l"; done
  "${COMPOSE[@]}" logs --no-color --tail 40 api worker caddy 2>&1 \
    | while IFS= read -r l; do serial "logs: $l"; done
  die "la pile n'a pas démarré (voir « docker compose ps » et « journalctl -u rackloom-firstboot »)"
fi

# --- Jeton d'amorçage (affiché une fois, jamais écrit sur disque) --------------
TOKEN=$("${COMPOSE[@]}" run --rm -T cli bootstrap-token 2>/dev/null) \
  || TOKEN="(administrateur déjà présent : aucun jeton)"

date -u +%Y-%m-%dT%H:%M:%SZ >"$MARKER"
chmod 0644 "$MARKER"

IPS=$(host_ipv4 | paste -sd' ' - || true)
# Bannière de la console de connexion (agetty lit /etc/issue.d, absent par défaut).
install -d -m 0755 /etc/issue.d
{ cat /usr/local/lib/rackloom/banner.txt 2>/dev/null || true; cat <<EOF

  Rackloom $(cat "$CONF_DIR/VERSION" 2>/dev/null) : https://$FQDN  (adresses : ${IPS:-aucune})
  Compte de maintenance : rackloom. Nouveau jeton d'amorçage : sudo rackloom-token

EOF
} >/etc/issue.d/rackloom.issue
BANNER=$(cat /usr/local/lib/rackloom/banner.txt 2>/dev/null; cat <<EOF

========================================================================
  Appliance prête
  URL     : https://$FQDN   (adresses : ${IPS:-aucune})
  Jeton   : $TOKEN
            à saisir dans la WebUI pour créer l'administrateur de
            plateforme (usage unique, 30 minutes, jamais enregistré).
            Nouveau jeton : sudo rackloom-token
========================================================================

EOF
)
# Le jeton ne s'affiche que sur la console locale (tty1) : ni journal, ni port
# série (souvent capturé par l'hyperviseur).
[ -w /dev/tty1 ] && printf '\033[2J\033[H%s\n' "$BANNER" >/dev/tty1 2>/dev/null || true
unset TOKEN BANNER
log "appliance prête : https://$FQDN (jeton affiché sur la console locale)"
serial "RACKLOOM-URL https://$FQDN"
