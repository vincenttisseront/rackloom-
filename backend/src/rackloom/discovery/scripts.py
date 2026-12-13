"""Scripts posés sur les machines Linux (ADR-0024).

`setup_script` : à lancer une fois en root sur chaque machine (à la main, par AWX, par cloud-init). Il crée le
compte `rackloom-discover` sans mot de passe ni clé, approuve la CA de découverte pour ce seul compte, force sa
connexion sur le script de lecture et, si `--kubernetes` est donné sur un nœud qui administre la grappe, crée un
compte de service Kubernetes limité à la lecture des pods. `--remove` retire tout.

`DISCOVER_SCRIPT` : la seule commande que le compte peut lancer. Elle n'écrit rien et ne renvoie que des noms,
images, états, ports et propriétaires : jamais de variables d'environnement, de commandes, de montages, de
journaux ni de secrets. Une ligne par objet (JSON, ou champs séparés par des tabulations pour les pods).
"""

from __future__ import annotations

SCRIPT_VERSION = 1
ACCOUNT = "rackloom-discover"
DISCOVER_PATH = "/usr/local/libexec/rackloom-discover"
KUBECONFIG_PATH = "/etc/rackloom/discover.kubeconfig"

_C_FORMAT = (
    '{"t":"c","id":{{json .ID}},"name":{{json .Names}},"image":{{json .Image}},"state":{{json .State}},'
    '"status":{{json .Status}},"ports":{{json .Ports}},"project":{{json (.Label "com.docker.compose.project")}},'
    '"service":{{json (.Label "com.docker.compose.service")}}}'
)
_CI_FORMAT = (
    '{"t":"ci","id":{{json .Id}},"restarts":{{.RestartCount}},'
    '"health":{{if .State.Health}}{{json .State.Health.Status}}{{else}}null{{end}},"image_id":{{json .Image}}}'
)
_IMG_FORMAT = '{"t":"img","id":{{json .Id}},"digests":{{json .RepoDigests}}}'
_POD_JSONPATH = (
    '{range .items[*]}pod{"\\t"}{.metadata.namespace}{"\\t"}{.metadata.name}{"\\t"}{.status.phase}{"\\t"}'
    '{.spec.nodeName}{"\\t"}{.spec.containers[*].image}{"\\t"}{.status.containerStatuses[*].restartCount}{"\\t"}'
    '{.status.containerStatuses[*].ready}{"\\t"}{.status.containerStatuses[*].imageID}{"\\t"}'
    '{.metadata.ownerReferences[0].kind}/{.metadata.ownerReferences[0].name}{"\\n"}{end}'
)

_DISCOVER_TEMPLATE = f"""#!/bin/sh
# Rackloom : découverte en lecture seule (version {SCRIPT_VERSION}). Posé par le script d'installation Rackloom.
# Ne lit ni variables d'environnement, ni commandes, ni montages, ni journaux, ni secrets.
set -u
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
LC_ALL=C
export PATH LC_ALL
h=$(hostname 2>/dev/null | tr -cd 'A-Za-z0-9.-' | cut -c1-120)
printf '{{"t":"host","v":{SCRIPT_VERSION},"hostname":"%s"}}\\n' "$h"
if command -v docker >/dev/null 2>&1; then
  if docker info >/dev/null 2>&1; then
    v=$(docker version --format '{{{{json .Server.Version}}}}' 2>/dev/null)
    printf '{{"t":"docker","version":%s}}\\n' "${{v:-null}}"
    docker ps -a --no-trunc --format '{_C_FORMAT}' 2>/dev/null | head -n 2000
    ids=$(docker ps -aq --no-trunc 2>/dev/null | head -n 2000)
    if [ -n "$ids" ]; then
      # shellcheck disable=SC2086
      docker inspect --format '{_CI_FORMAT}' $ids 2>/dev/null
      # shellcheck disable=SC2086
      imgs=$(docker inspect --format '{{{{.Image}}}}' $ids 2>/dev/null | sort -u)
      # shellcheck disable=SC2086
      [ -n "$imgs" ] && docker image inspect --format '{_IMG_FORMAT}' $imgs 2>/dev/null
    fi
  else
    printf '{{"t":"docker","error":"daemon"}}\\n'
  fi
else
  printf '{{"t":"docker","absent":true}}\\n'
fi
{{KC_BLOCK}}
if [ -n "$KC" ] && [ -r "$KC" ]; then
  K=""
  if command -v kubectl >/dev/null 2>&1; then K="kubectl"
  elif command -v k3s >/dev/null 2>&1; then K="k3s kubectl"; fi
  if [ -n "$K" ]; then
    v=$($K --kubeconfig "$KC" --request-timeout=20s get --raw /version 2>/dev/null | tr -d '\\n' | head -c 2000)
    if [ -n "$v" ]; then
      printf '{{"t":"k8s","version":%s}}\\n' "$v"
      $K --kubeconfig "$KC" --request-timeout=60s get pods -A -o jsonpath='{_POD_JSONPATH}' 2>/dev/null | head -n 5000
    else
      printf '{{"t":"k8s","error":"api"}}\\n'
    fi
  else
    printf '{{"t":"k8s","error":"kubectl"}}\\n'
  fi
else
  printf '{{"t":"k8s","absent":true}}\\n'
fi
printf '{{"t":"end"}}\\n'
"""


DISCOVER_SCRIPT = _DISCOVER_TEMPLATE.replace("{KC_BLOCK}", f"KC={KUBECONFIG_PATH}")

# ADR-0025 : compte du coffre (mot de passe ou clé). Même lecture, envoyée par Rackloom à chaque connexion au lieu
# d'être posée sur la machine. Kubernetes : le kubeconfig posé par le script d'installation s'il existe, sinon celui
# que le compte (ou root, avec sudo) lit déjà ; seules des commandes get et list sont lancées.
VAULT_KUBECONFIGS = (KUBECONFIG_PATH, "/etc/rancher/k3s/k3s.yaml", "$HOME/.kube/config", "/etc/kubernetes/admin.conf")
VAULT_DISCOVER_SCRIPT = _DISCOVER_TEMPLATE.replace(
    "{KC_BLOCK}",
    'KC=""\nfor c in ' + " ".join(f'"{c}"' for c in VAULT_KUBECONFIGS) + '; do\n'
    '  if [ -r "$c" ]; then KC="$c"; break; fi\ndone',
).replace("Posé par le script d'installation Rackloom.", "Envoyé par Rackloom (compte du coffre).")


def remote_command(elevation: str) -> str:
    """Commande envoyée au compte du coffre : le script de lecture, encodé, lancé par sh (sudo si demandé).

    Construite par Rackloom seul (alphabet base64 et options fixes) : aucune valeur saisie n'y entre.
    """
    import base64

    payload = base64.b64encode(VAULT_DISCOVER_SCRIPT.encode()).decode()
    inner = f'sh -c "$(printf %s {payload} | base64 -d)"'
    if elevation == "sudo":
        return f"sudo -n {inner}"
    if elevation == "sudo_password":
        return f"sudo -S -p '' {inner}"
    return inner


def setup_script(ca_public_key: str) -> str:
    """Script d'installation idempotent, à lancer en root. N'embarque que la clé publique de la CA."""
    ca = ca_public_key.strip()
    if "\n" in ca or "'" in ca:
        raise ValueError("clé publique de CA invalide")
    return f"""#!/bin/sh
# Rackloom : installation du compte de découverte (lecture seule), version {SCRIPT_VERSION}.
# Usage (root) : sh rackloom-discover-setup.sh [--kubernetes] [--remove]
#   --kubernetes  sur un nœud qui administre la grappe : compte de service Kubernetes en lecture des pods
#   --remove      retire le compte, la configuration SSH, sudo et Kubernetes posés par ce script
set -eu
ACCOUNT={ACCOUNT}
CA_FILE=/etc/ssh/rackloom_discovery_ca.pub
PRINCIPALS_DIR=/etc/ssh/rackloom_principals
SSHD_DROPIN=/etc/ssh/sshd_config.d/60-rackloom-discover.conf
SUDOERS=/etc/sudoers.d/rackloom-discover
DISCOVER={DISCOVER_PATH}
KC={KUBECONFIG_PATH}
K8S=0
REMOVE=0
for a in "$@"; do
  case "$a" in
    --kubernetes) K8S=1 ;;
    --remove) REMOVE=1 ;;
    *) echo "option inconnue : $a" >&2; exit 2 ;;
  esac
done
[ "$(id -u)" -eq 0 ] || {{ echo "à lancer en root" >&2; exit 1; }}

kube() {{
  if command -v kubectl >/dev/null 2>&1; then kubectl "$@"
  elif command -v k3s >/dev/null 2>&1; then k3s kubectl "$@"
  else return 127; fi
}}

reload_sshd() {{
  if command -v systemctl >/dev/null 2>&1; then
    systemctl reload ssh 2>/dev/null || systemctl reload sshd 2>/dev/null || true
  else
    service ssh reload 2>/dev/null || service sshd reload 2>/dev/null || true
  fi
}}

if [ "$REMOVE" -eq 1 ]; then
  rm -f "$SSHD_DROPIN" "$SUDOERS" "$CA_FILE" "$DISCOVER" "$KC"
  rm -rf "$PRINCIPALS_DIR"
  reload_sshd
  if [ "$K8S" -eq 1 ]; then
    kube delete clusterrolebinding rackloom-discover-read --ignore-not-found
    kube delete clusterrole rackloom-discover-read --ignore-not-found
    kube -n kube-system delete secret rackloom-discover-token --ignore-not-found
    kube -n kube-system delete serviceaccount rackloom-discover --ignore-not-found
  fi
  if id "$ACCOUNT" >/dev/null 2>&1; then userdel "$ACCOUNT"; fi
  echo "Rackloom : compte de découverte retiré."
  exit 0
fi

grep -Eqi '^[[:space:]]*Include[[:space:]]+/etc/ssh/sshd_config.d/' /etc/ssh/sshd_config || {{
  echo "sshd_config n'inclut pas /etc/ssh/sshd_config.d/ : ajoutez la ligne Include puis relancez." >&2; exit 1; }}
command -v sudo >/dev/null 2>&1 || {{ echo "sudo est requis" >&2; exit 1; }}

# Compte système sans mot de passe, sans clé, sans dossier personnel.
if ! id "$ACCOUNT" >/dev/null 2>&1; then
  useradd --system --no-create-home --home-dir /nonexistent --shell /bin/sh \\
    --comment "Rackloom (lecture seule)" "$ACCOUNT"
fi
passwd -l "$ACCOUNT" >/dev/null 2>&1 || true
# Lecture de Docker par sudo restreint au seul script, jamais par le groupe docker (équivalent root).
if getent group docker >/dev/null 2>&1; then gpasswd -d "$ACCOUNT" docker >/dev/null 2>&1 || true; fi

install -d -m 0755 /usr/local/libexec
cat > "$DISCOVER.tmp" <<'RACKLOOM_DISCOVER_EOF'
{DISCOVER_SCRIPT}RACKLOOM_DISCOVER_EOF
chown root:root "$DISCOVER.tmp"; chmod 0755 "$DISCOVER.tmp"; mv "$DISCOVER.tmp" "$DISCOVER"

printf '%s\\n' '{ca}' > "$CA_FILE"
chmod 0644 "$CA_FILE"

# Principaux acceptés : le compte sur chacune des adresses et sur le nom de la machine. Connexion forcée sur le
# script, sans terminal ni redirection.
install -d -m 0755 "$PRINCIPALS_DIR"
{{
  for addr in $(hostname -I 2>/dev/null) $(hostname -f 2>/dev/null) $(hostname 2>/dev/null); do
    printf 'restrict,command="sudo -n %s" %s@%s\\n' "$DISCOVER" "$ACCOUNT" "$addr"
  done
}} | sort -u > "$PRINCIPALS_DIR/$ACCOUNT"
chmod 0644 "$PRINCIPALS_DIR/$ACCOUNT"

cat > "$SSHD_DROPIN.tmp" <<RACKLOOM_SSHD_EOF
# Rackloom : compte de découverte (lecture seule). Retrait : sh rackloom-discover-setup.sh --remove
Match User $ACCOUNT
    TrustedUserCAKeys $CA_FILE
    AuthorizedPrincipalsFile $PRINCIPALS_DIR/%u
    AuthorizedKeysFile none
    PubkeyAuthentication yes
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    AllowTcpForwarding no
    AllowAgentForwarding no
    X11Forwarding no
    PermitTTY no
    ForceCommand sudo -n $DISCOVER
RACKLOOM_SSHD_EOF
mv "$SSHD_DROPIN.tmp" "$SSHD_DROPIN"
chmod 0644 "$SSHD_DROPIN"
if ! sshd -t 2>/dev/null && ! /usr/sbin/sshd -t; then
  rm -f "$SSHD_DROPIN"; echo "configuration sshd refusée : rien n'a été rechargé" >&2; exit 1
fi

printf 'Defaults:%s !requiretty\\n%s ALL=(root) NOPASSWD: %s ""\\n' "$ACCOUNT" "$ACCOUNT" "$DISCOVER" > "$SUDOERS.tmp"
chmod 0440 "$SUDOERS.tmp"
if ! visudo -cf "$SUDOERS.tmp" >/dev/null; then rm -f "$SUDOERS.tmp"; echo "règle sudo refusée" >&2; exit 1; fi
mv "$SUDOERS.tmp" "$SUDOERS"

if [ "$K8S" -eq 1 ]; then
  kube -n kube-system create serviceaccount rackloom-discover --dry-run=client -o yaml | kube apply -f -
  kube apply -f - <<'RACKLOOM_K8S_EOF'
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata:
  name: rackloom-discover-read
rules:
  - apiGroups: [""]
    resources: ["pods", "namespaces", "nodes"]
    verbs: ["get", "list"]
  - apiGroups: ["apps"]
    resources: ["deployments", "statefulsets", "daemonsets", "replicasets"]
    verbs: ["get", "list"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata:
  name: rackloom-discover-read
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: ClusterRole
  name: rackloom-discover-read
subjects:
  - kind: ServiceAccount
    name: rackloom-discover
    namespace: kube-system
---
apiVersion: v1
kind: Secret
metadata:
  name: rackloom-discover-token
  namespace: kube-system
  annotations:
    kubernetes.io/service-account.name: rackloom-discover
type: kubernetes.io/service-account-token
RACKLOOM_K8S_EOF
  i=0; TOKEN=""
  while [ $i -lt 30 ] && [ -z "$TOKEN" ]; do
    TOKEN=$(kube -n kube-system get secret rackloom-discover-token -o jsonpath='{{.data.token}}' 2>/dev/null \\
      | base64 -d 2>/dev/null || true)
    [ -n "$TOKEN" ] || sleep 1; i=$((i+1))
  done
  [ -n "$TOKEN" ] || {{ echo "jeton du compte de service Kubernetes indisponible" >&2; exit 1; }}
  SERVER=$(kube config view --minify --raw -o jsonpath='{{.clusters[0].cluster.server}}')
  CA_DATA=$(kube config view --minify --raw -o jsonpath='{{.clusters[0].cluster.certificate-authority-data}}')
  if [ -z "$CA_DATA" ]; then
    CA_PATH=$(kube config view --minify --raw -o jsonpath='{{.clusters[0].cluster.certificate-authority}}')
    [ -n "$CA_PATH" ] && CA_DATA=$(base64 -w0 < "$CA_PATH")
  fi
  install -d -m 0700 /etc/rackloom
  umask 077
  cat > "$KC.tmp" <<RACKLOOM_KC_EOF
apiVersion: v1
kind: Config
clusters:
  - name: local
    cluster:
      server: $SERVER
      certificate-authority-data: $CA_DATA
users:
  - name: rackloom-discover
    user:
      token: $TOKEN
contexts:
  - name: rackloom-discover
    context:
      cluster: local
      user: rackloom-discover
current-context: rackloom-discover
RACKLOOM_KC_EOF
  chmod 0600 "$KC.tmp"; mv "$KC.tmp" "$KC"
  kube --kubeconfig "$KC" auth can-i list pods -A >/dev/null \\
    || {{ echo "le compte de service ne lit pas les pods" >&2; exit 1; }}
fi

reload_sshd
echo "Rackloom : compte de découverte prêt (lecture seule)."
echo "Empreintes des clés de cette machine, à comparer à celles affichées dans Rackloom :"
for k in /etc/ssh/ssh_host_ed25519_key.pub /etc/ssh/ssh_host_ecdsa_key.pub; do
  [ -r "$k" ] && ssh-keygen -lf "$k"
done
exit 0
"""
