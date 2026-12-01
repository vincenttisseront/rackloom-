#!/usr/bin/env bash
# Construit l'ISO d'installation de l'appliance Rackloom (ADR-0004, ADR-0011) :
# ISO Ubuntu Server 24.04 LTS vérifiée (SHA256SUMS signé par Canonical), plus
# une graine autoinstall sans question, un dépôt de paquets hors ligne (Docker),
# les images Docker de Rackloom et la charge utile de l'appliance.
#
#   ./iso/build.sh                     ISO de production dans dist/
#   ./iso/build.sh --test-unattended   ISO de banc de test : aucune question,
#                                      réponses de l'assistant embarquées
#   ./iso/build.sh --iso FICHIER       ISO Ubuntu déjà téléchargée
#   ./iso/build.sh --out DOSSIER       dossier de sortie (défaut : dist/)
#   ./iso/build.sh --cache DOSSIER     cache des téléchargements (défaut : dist/cache/)
#
# Variables : RACKLOOM_ISO_IMAGE_DIR=DOSSIER  images déjà sauvées (*.tar.gz +
#             images.sha256, chemin Windows / CI) au lieu de docker build.
#             UBUNTU_MIRROR=URL  miroir Ubuntu du dépôt embarqué (archive et
#             sécurité) au lieu des URL de versions.env ; paquets toujours
#             vérifiés par la clé de l'archive Ubuntu.
#
# Prérequis : Linux, docker (images), xorriso, gpgv, curl, apt-get,
# dpkg-scanpackages (dpkg-dev), ubuntu-keyring. Sans ces outils, la
# reconstruction de l'ISO tourne dans un conteneur ubuntu:24.04 (Docker).
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
ISO_DIR="$ROOT/iso"
# Filet CRLF (checkout Windows) : lecture sans CR.
# shellcheck source=versions.env
source <(sed 's/\r$//' "$ISO_DIR/versions.env")
if [ -n "${UBUNTU_MIRROR:-}" ]; then
  UBUNTU_ARCHIVE_URL=${UBUNTU_MIRROR%/}
  UBUNTU_SECURITY_URL=${UBUNTU_MIRROR%/}
fi

exec 5>&2
say() { printf '[rackloom-iso] %s\n' "$*" >&5; }
die() { printf '[rackloom-iso] ERREUR : %s\n' "$*" >&5; exit 1; }

OUT_DIR="$ROOT/dist"
CACHE_DIR=""
ISO_IN=""
TEST_UNATTENDED=0
IN_CONTAINER=0
while [ $# -gt 0 ]; do
  case "$1" in
    --iso) [ $# -ge 2 ] || die "--iso attend un fichier"; ISO_IN=$2; shift 2 ;;
    --out) [ $# -ge 2 ] || die "--out attend un dossier"; OUT_DIR=$2; shift 2 ;;
    --cache) [ $# -ge 2 ] || die "--cache attend un dossier"; CACHE_DIR=$2; shift 2 ;;
    --test-unattended) TEST_UNATTENDED=1; shift ;;
    --in-container) IN_CONTAINER=1; shift ;;
    -h|--help) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "option inconnue : $1 (voir --help)" ;;
  esac
done
mkdir -p "$OUT_DIR"
OUT_DIR=$(cd "$OUT_DIR" && pwd)
CACHE_DIR=${CACHE_DIR:-$OUT_DIR/cache}
mkdir -p "$CACHE_DIR"
CACHE_DIR=$(cd "$CACHE_DIR" && pwd)

GIT_SHA=${RACKLOOM_ISO_GIT_SHA:-$(git -C "$ROOT" rev-parse --short=12 HEAD 2>/dev/null || echo unknown)}
VERSION=$RACKLOOM_VERSION
# Images étiquetées par version (ADR-0012) : une mise à jour charge les siennes
# à côté, ce qui permet le retour arrière.
RACKLOOM_IMAGE_TAG=$VERSION
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "RACKLOOM_VERSION invalide : $VERSION"
NAME="rackloom-$VERSION-amd64"
[ "$TEST_UNATTENDED" -eq 1 ] && NAME="rackloom-$VERSION-test-amd64"
OUT_ISO="$OUT_DIR/$NAME.iso"

sha256_of() { sha256sum "$1" | awk '{print $1}'; }

need_tools() {
  local missing="" t
  for t in xorriso gpg gpgv openssl curl apt-get dpkg-scanpackages dpkg-deb gzip tar awk sha256sum; do
    command -v "$t" >/dev/null 2>&1 || missing="$missing $t"
  done
  [ -r /usr/share/keyrings/ubuntu-archive-keyring.gpg ] || missing="$missing ubuntu-keyring"
  printf '%s' "$missing"
}

# ------------------------------------------------------------------ images
# Sur l'hôte (le démon Docker y est) ; le reste peut tourner dans un conteneur.
IMAGES=(
  "rackloom/backend:$RACKLOOM_IMAGE_TAG|backend/Dockerfile|backend"
  "rackloom/launcher:$RACKLOOM_IMAGE_TAG|launcher/Dockerfile|launcher"
  "rackloom/web:$RACKLOOM_IMAGE_TAG|compose/caddy/Dockerfile|web"
  "rackloom/runner-ansible:$RACKLOOM_IMAGE_TAG|runners/ansible/Dockerfile|runner-ansible"
  "rackloom/runner-terraform:$RACKLOOM_IMAGE_TAG|runners/terraform/Dockerfile|runner-terraform"
  "$POSTGRES_IMAGE||postgres"
)

stage_images() {
  local dest=$1 entry ref df name
  mkdir -p "$dest"
  if [ -n "${RACKLOOM_ISO_IMAGE_DIR:-}" ]; then
    say "images pré-construites : $RACKLOOM_ISO_IMAGE_DIR"
    cp -a "$RACKLOOM_ISO_IMAGE_DIR/." "$dest/"
  else
    command -v docker >/dev/null 2>&1 || die "docker est requis pour construire les images"
    : >"$dest/images.list"
    for entry in "${IMAGES[@]}"; do
      IFS='|' read -r ref df name <<<"$entry"
      if [ -n "$df" ]; then
        if [ "${RACKLOOM_ISO_REUSE_IMAGES:-0}" = 1 ] && docker image inspect "$ref" >/dev/null 2>&1; then
          say "image réutilisée : $ref"
        else
          say "construction de $ref"
          # Journal complet conservé : --quiet masque la sortie de l'étape en échec.
          if ! docker build --progress=plain -f "$ROOT/$df" -t "$ref" "$ROOT" >"$WORK/build-$name.log" 2>&1; then
            tail -n 60 "$WORK/build-$name.log" >&5
            cp "$WORK/build-$name.log" "$OUT_DIR/build-$name.log" 2>/dev/null || true
            die "construction de $ref en échec (journal : $(basename "$OUT_DIR")/build-$name.log)"
          fi
        fi
      else
        docker image inspect "$ref" >/dev/null 2>&1 || docker pull --quiet "$ref" >/dev/null
      fi
      say "sauvegarde de $ref"
      docker save "$ref" | gzip -1 >"$dest/$name.tar.gz"
      printf '%s %s %s\n' "$name" "$ref" "$(docker image inspect --format '{{.Id}}' "$ref")" >>"$dest/images.list"
    done
  fi
  for name in backend launcher web runner-ansible runner-terraform postgres; do
    [ -s "$dest/$name.tar.gz" ] || die "image absente : $name.tar.gz"
  done
  (cd "$dest" && sha256sum ./*.tar.gz | sed 's| \./| |' >images.sha256)
}

run_in_container() {
  command -v docker >/dev/null 2>&1 || die "outils manquants :$(need_tools) (et docker absent pour les fournir)"
  local imgs="$OUT_DIR/.images-$NAME"
  rm -rf "$imgs"
  stage_images "$imgs"
  say "reconstruction de l'ISO dans un conteneur ubuntu:24.04"
  docker run --rm -v "$ROOT:/src:ro" -v "$OUT_DIR:/out" -v "$CACHE_DIR:/cache" \
    -e RACKLOOM_ISO_IMAGE_DIR="/out/.images-$NAME" -e RACKLOOM_ISO_GIT_SHA="$GIT_SHA" \
    ${ISO_IN:+-v "$(cd "$(dirname "$ISO_IN")" && pwd)/$(basename "$ISO_IN"):/base.iso:ro"} \
    ubuntu:24.04 bash -c '
      set -e
      export DEBIAN_FRONTEND=noninteractive
      apt-get update -qq && apt-get install -y -qq --no-install-recommends \
        xorriso gpg gpgv openssl curl ca-certificates dpkg-dev ubuntu-keyring gzip tar gawk coreutils git >/dev/null
      exec bash /src/iso/build.sh --in-container --out /out --cache /cache '"${ISO_IN:+--iso /base.iso} $([ "$TEST_UNATTENDED" -eq 1 ] && echo --test-unattended)"
  rm -rf "$imgs"
}

if [ "$IN_CONTAINER" -eq 0 ] && [ -n "$(need_tools)" ]; then
  run_in_container
  exit 0
fi
[ -z "$(need_tools)" ] || die "outils manquants :$(need_tools)"

WORK=$(mktemp -d "${TMPDIR:-/tmp}/rackloom-iso.XXXXXX")
cleanup() { rm -rf "$WORK"; }
trap cleanup EXIT
STAGE="$WORK/stage"
MEDIA="$STAGE/rackloom"
mkdir -p "$MEDIA"
say "Rackloom $VERSION ($GIT_SHA), base Ubuntu $UBUNTU_ISO_VERSION$([ "$TEST_UNATTENDED" -eq 1 ] && echo ', ISO de test')"

# ------------------------------------------------------------------ 1. ISO amont
fetch_iso() {
  local sums="$CACHE_DIR/SHA256SUMS" sig="$CACHE_DIR/SHA256SUMS.gpg" status expected actual
  say "sommes de contrôle Ubuntu $UBUNTU_ISO_VERSION"
  curl -fsSL -o "$sums" "$UBUNTU_BASE_URL/SHA256SUMS"
  curl -fsSL -o "$sig" "$UBUNTU_BASE_URL/SHA256SUMS.gpg"
  # Clé versionnée dans le dépôt : aucune dépendance à un serveur de clés.
  gpg --batch --quiet --dearmor <"$ISO_DIR/keys/ubuntu-cdimage-2012.asc" >"$WORK/cdimage.gpg"
  status=$(gpgv --status-fd 1 --keyring "$WORK/cdimage.gpg" "$sig" "$sums" 2>/dev/null) \
    || die "signature Canonical de SHA256SUMS invalide"
  printf '%s\n' "$status" | grep -q "VALIDSIG $UBUNTU_CD_SIGNING_KEY " \
    || die "SHA256SUMS n'est pas signé par la clé attendue $UBUNTU_CD_SIGNING_KEY"
  expected=$(awk -v f="*$UBUNTU_ISO_NAME" '$2==f {print $1}' "$sums")
  [ -n "$expected" ] || die "$UBUNTU_ISO_NAME absent de SHA256SUMS"
  if [ -n "$ISO_IN" ]; then
    BASE_ISO=$ISO_IN
  else
    BASE_ISO="$CACHE_DIR/$UBUNTU_ISO_NAME"
    if [ ! -s "$BASE_ISO" ] || [ "$(sha256_of "$BASE_ISO")" != "$expected" ]; then
      say "téléchargement de $UBUNTU_ISO_NAME (environ 3,8 Go)"
      curl -fSL --retry 3 -o "$BASE_ISO.part" "$UBUNTU_BASE_URL/$UBUNTU_ISO_NAME"
      mv "$BASE_ISO.part" "$BASE_ISO"
    fi
  fi
  actual=$(sha256_of "$BASE_ISO")
  [ "$actual" = "$expected" ] || die "empreinte SHA-256 de $BASE_ISO incorrecte ($actual)"
  BASE_SHA=$actual
  say "ISO Ubuntu vérifiée : $actual"
}

# ------------------------------------------------------------------ 2. dépôt hors ligne
build_pool() {
  local apt="$WORK/apt" pool="$MEDIA/pool" keyring=/usr/share/keyrings/ubuntu-archive-keyring.gpg pkgs
  mkdir -p "$apt/lists/partial" "$apt/cache/archives/partial" "$apt/etc/sources.list.d" \
    "$apt/etc/preferences.d" "$pool"
  : >"$apt/status"
  cat >"$apt/etc/sources.list" <<EOF
deb [arch=amd64 signed-by=$keyring] $UBUNTU_ARCHIVE_URL noble main universe
deb [arch=amd64 signed-by=$keyring] $UBUNTU_ARCHIVE_URL noble-updates main universe
deb [arch=amd64 signed-by=$keyring] $UBUNTU_SECURITY_URL noble-security main universe
EOF
  local opts=(-o "Dir::State=$apt" -o "Dir::State::Lists=$apt/lists" -o "Dir::State::status=$apt/status"
    -o "Dir::Cache=$apt/cache" -o "Dir::Etc::SourceList=$apt/etc/sources.list"
    -o "Dir::Etc::SourceParts=$apt/etc/sources.list.d" -o "Dir::Etc::Preferences=$apt/etc/preferences"
    -o "Dir::Etc::PreferencesParts=$apt/etc/preferences.d" -o APT::Architecture=amd64
    -o APT::Install-Recommends=false -o APT::Sandbox::User=root -o Debug::NoLocking=1 -o Acquire::Languages=none)
  pkgs=$(grep -Ev '^[[:space:]]*(#|$)' "$ISO_DIR/packages.list" | tr '\n' ' ')
  say "dépôt embarqué : $pkgs"
  apt-get "${opts[@]}" -qq update >&5
  # shellcheck disable=SC2086
  apt-get "${opts[@]}" -y -qq --download-only install $pkgs >&5
  cp "$apt/cache/archives/"*.deb "$pool/"
  (cd "$pool" && dpkg-scanpackages --multiversion . /dev/null 2>/dev/null >Packages && gzip -9nk Packages)
  (cd "$pool" && for d in *.deb; do
    printf '%s %s %s\n' "$(dpkg-deb -f "$d" Package)" "$(dpkg-deb -f "$d" Version)" "$(sha256_of "$d")"
  done) | sort >"$WORK/packages.lock"
  grep -E '^(docker\.io|docker-compose-v2) ' "$WORK/packages.lock" | sed 's/^/  /' >&5
  say "dépôt embarqué : $(find "$pool" -name '*.deb' | wc -l) paquets, $(du -sh "$pool" | awk '{print $1}')"
}

# ------------------------------------------------------------------ 3. charge utile
build_payload() {
  local root="$WORK/payload"
  mkdir -p "$root"
  cp -a "$ISO_DIR/payload/." "$root/"
  # Clés publiques de release (ADR-0012), versionnées une seule fois dans deploy/.
  install -d -m 0755 "$root/usr/share/rackloom/release-keys"
  if compgen -G "$ROOT/deploy/release-keys/*.pem" >/dev/null; then
    install -m 0644 "$ROOT"/deploy/release-keys/*.pem "$root/usr/share/rackloom/release-keys/"
  else
    say "AVERTISSEMENT : aucune clé de release dans deploy/release-keys : cette ISO refusera toute mise à jour"
  fi
  rm -f "$root/etc/rackloom/VERSION"
  find "$root" -type f \( -name '*.sh' -o -path '*/sbin/*' \) -exec chmod 0755 {} +
  tar --owner=0 --group=0 --numeric-owner --sort=name --mtime='@0' -C "$root" -czf "$MEDIA/payload.tar.gz" .
  printf '%s\n' "$VERSION" >"$MEDIA/VERSION"
  install -m 0755 "$ISO_DIR/scripts/late-install.sh" "$MEDIA/late-install.sh"
  install -m 0755 "$ISO_DIR/scripts/check-hardware.sh" "$MEDIA/check-hardware.sh"
  grep -Ev '^[[:space:]]*(#|$)' "$ISO_DIR/packages.list" >"$MEDIA/packages.list"
  stage_images "$MEDIA/images"
  if [ "$TEST_UNATTENDED" -eq 1 ]; then
    # Banc de test uniquement : réponses publiques, mot de passe de test connu.
    cat >"$MEDIA/setup.env" <<EOF
RACKLOOM_SETUP_FQDN=rackloom-test.exemple.test
RACKLOOM_SETUP_NET=dhcp
RACKLOOM_SETUP_PASSWORD_HASH=$(openssl passwd -6 -salt rackloomtest 'Rackloom-Test-2026!')
EOF
  fi
  (cd "$MEDIA" && find . -type f ! -name SHA256SUMS | LC_ALL=C sort | sed 's|^\./||' \
    | while read -r f; do sha256sum "$f"; done >"$WORK/SHA256SUMS")
  mv "$WORK/SHA256SUMS" "$MEDIA/SHA256SUMS"
  say "charge utile : $(du -sh "$MEDIA" | awk '{print $1}') (dont images $(du -sh "$MEDIA/images" | awk '{print $1}'))"
}

# ------------------------------------------------------------------ 4. démarrage
build_boot_config() {
  local timeout=30
  [ "$TEST_UNATTENDED" -eq 1 ] && timeout=3
  mkdir -p "$STAGE/nocloud" "$STAGE/boot/grub"
  sed "s/@VERSION@/$VERSION/g" "$ISO_DIR/autoinstall/user-data" >"$STAGE/nocloud/user-data"
  cp "$ISO_DIR/autoinstall/meta-data" "$STAGE/nocloud/meta-data"
  rm -rf "$STAGE/rackloom-theme"
  mkdir -p "$STAGE/rackloom-theme"
  cp "$ISO_DIR/branding/theme.txt" "$ISO_DIR/branding/splash.png" "$ISO_DIR/branding/logo.png" "$STAGE/rackloom-theme/"
  sed -e "s/@VERSION@/$VERSION/g" -e "s/@TIMEOUT@/$timeout/g" "$ISO_DIR/grub/grub.cfg" >"$STAGE/boot/grub/grub.cfg"
  if LC_ALL=C grep -q "$(printf '[^\t -~]')" "$STAGE/boot/grub/grub.cfg"; then
    die "grub.cfg contient des caractères non ASCII (illisibles en mode BIOS)"
  fi
  # Le noyau et l'initrd référencés doivent exister sur l'ISO amont.
  xorriso -indev "$BASE_ISO" -find /casper -name vmlinuz 2>/dev/null | grep -q vmlinuz \
    || die "/casper/vmlinuz absent de l'ISO amont"
}

# ------------------------------------------------------------------ 5. ISO
build_iso() {
  rm -f "$OUT_ISO"
  say "assemblage de l'ISO hybride BIOS + UEFI"
  # « replay » reprend tel quel le démarrage El Torito et la partition EFI de
  # l'ISO amont ; seuls les fichiers ajoutés ou remplacés changent.
  xorriso -indev "$BASE_ISO" -outdev "$OUT_ISO" \
    -volid "RACKLOOM_${VERSION//./_}" \
    -map "$STAGE/nocloud" /nocloud \
    -map "$STAGE/rackloom" /rackloom \
    -map "$STAGE/rackloom-theme" /rackloom-theme \
    -map "$STAGE/boot/grub/grub.cfg" /boot/grub/grub.cfg \
    -boot_image any replay >"$WORK/xorriso.log" 2>&1 \
    || { cat "$WORK/xorriso.log" >&5; die "xorriso a échoué"; }
}

verify_iso() {
  local report f
  report=$(xorriso -indev "$OUT_ISO" -report_el_torito plain 2>/dev/null)
  printf '%s\n' "$report" | grep -Eq 'El Torito boot img : +1 +BIOS' || die "image de démarrage BIOS absente"
  printf '%s\n' "$report" | grep -Eq 'El Torito boot img : +2 +UEFI' || die "image de démarrage UEFI absente"
  mkdir -p "$WORK/check"
  for f in /nocloud/user-data /boot/grub/grub.cfg /rackloom/SHA256SUMS /rackloom/payload.tar.gz \
    /rackloom/late-install.sh /rackloom/images/images.sha256 /rackloom-theme/theme.txt; do
    xorriso -osirrox on -indev "$OUT_ISO" -extract "$f" "$WORK/check/x" >/dev/null 2>&1 || die "$f absent de l'ISO"
    [ "$(sha256_of "$WORK/check/x")" = "$(sha256_of "$STAGE$f")" ] || die "$f diffère dans l'ISO"
    rm -f "$WORK/check/x"
  done
  (cd "$OUT_DIR" && sha256sum "$(basename "$OUT_ISO")" >"$(basename "$OUT_ISO").sha256")
  {
    echo "name: $(basename "$OUT_ISO")"
    echo "rackloom_version: $VERSION"
    echo "git: $GIT_SHA"
    echo "test_unattended: $TEST_UNATTENDED"
    echo "ubuntu_iso: $UBUNTU_ISO_NAME"
    echo "ubuntu_iso_sha256: $BASE_SHA"
    echo "built_at_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "images:"
    sed 's/^/  /' "$MEDIA/images/images.list" 2>/dev/null || true
    echo "packages:"
    sed 's/^/  /' "$WORK/packages.lock"
  } >"$OUT_DIR/$NAME.manifest.txt"
  say "ISO vérifiée : démarrage BIOS et UEFI présents, fichiers ajoutés identiques"
  say "résultat : $OUT_ISO ($(du -h "$OUT_ISO" | awk '{print $1}'))"
}

fetch_iso
build_pool
build_payload
build_boot_config
build_iso
verify_iso
echo "ISO=$OUT_ISO"
