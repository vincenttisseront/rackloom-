# ISO d'installation de l'appliance Rackloom

Même approche que pxebuntu, voipbuntu et scanoria (ADR-0011) : l'ISO Ubuntu
Server 24.04.5 LTS officielle, vérifiée, à laquelle on ajoute une graine
**autoinstall sans aucune question**, un dépôt de paquets hors ligne, les images
Docker de Rackloom et la charge utile de l'appliance. Rien n'est téléchargé
pendant l'installation ni au premier démarrage.

## Parcours de l'opérateur

1. Démarrer la VM (ou le serveur) sur l'ISO. Menu GRUB Rackloom, entrée par
   défaut au bout de 30 s : **Installer Rackloom 0.4.1 (efface le disque)**.
2. Installation automatique (10 à 20 min) : contrôle du plancher matériel
   (2 vCPU, 4 Go, 40 Go), disque le plus grand en LVM, paquets Docker depuis
   l'ISO, charge utile Rackloom. **La machine s'éteint à la fin.**
3. Retirer l'ISO, rallumer. Sur la console (tty1), l'**assistant Rackloom**
   demande trois choses : nom complet (FQDN), réseau (DHCP ou statique),
   mot de passe du compte de maintenance `rackloom`.
4. Le premier démarrage génère secrets PostgreSQL, clés, certificat TLS
   autosigné, charge les images, migre la base, charge le catalogue et démarre
   la pile. La console affiche l'URL `https://<fqdn>` et un **jeton d'amorçage**
   à usage unique (30 min) : page de connexion, lien « Créer l'administrateur »
   (`/amorcage`), qui crée l'administrateur de plateforme.
5. Redémarrages suivants : `rackloom.service` relance la pile, données conservées.

Commandes sur l'appliance (compte `rackloom`, `sudo`) :

| Commande | Rôle |
|---|---|
| `sudo rackloom-token` | nouveau jeton d'amorçage, tant qu'aucun administrateur n'existe |
| `sudo rackloom-admin-reset` | nouvel e-mail et mot de passe de l'administrateur de plateforme (sessions révoquées, audit) |
| `sudo rackloom-setup` puis `sudo rackloom-firstboot --reconfigure` | changer nom ou réseau ; certificat et origine régénérés, données conservées |
| `/etc/rackloom/tls/admin.{crt,key}` puis `sudo rackloom-firstboot --reconfigure` | installer votre propre certificat |
| `sudo rackloom-update check`, `download X.Y.Z`, `apply X.Y.Z`, `rollback`, `status` | mise à jour (ADR-0012), comme le bouton de la WebUI |
| `sudo rackloom-update import rackloom-X.Y.Z-update.tar` | mise à jour d'un site sans Internet |
| `systemctl status rackloom-setup rackloom-firstboot rackloom` | état ; journaux : `journalctl -u rackloom-firstboot`, `/var/log/rackloom-install.log` |

## Construire

Linux avec Docker, xorriso, gpgv, dpkg-dev et ubuntu-keyring (sans ces outils,
la reconstruction bascule seule dans un conteneur `ubuntu:24.04`) :

```bash
make iso          # ./iso/build.sh            → dist/rackloom-0.4.1-amd64.iso
make iso-test     # ./iso/build.sh --test-unattended → dist/rackloom-0.4.1-test-amd64.iso
```

Windows (Docker Desktop) : `iso\build.cmd` ou `iso\build.cmd -TestUnattended`.

Options : `--iso FICHIER` (ISO Ubuntu déjà téléchargée), `--out DOSSIER`,
`--cache DOSSIER` (défaut `dist/cache`, ISO amont conservée entre deux
constructions). `RACKLOOM_ISO_IMAGE_DIR=DOSSIER` réutilise des images déjà
sauvées (`*.tar.gz` + `images.sha256`) au lieu de `docker build`.

Étapes de `build.sh` :

1. `SHA256SUMS` d'Ubuntu vérifié avec la clé CD Image 2012 versionnée
   (`iso/keys/`, empreinte dans `versions.env`), puis SHA-256 de l'ISO amont.
2. Dépôt hors ligne : `iso/packages.list` (docker.io, docker-compose-v2, outils
   invités vSphere et QEMU) et toutes ses dépendances, téléchargés par apt avec
   vérification de signature, indexés par `dpkg-scanpackages`.
3. Images : `backend`, `launcher`, `web`, `runner-ansible`, `runner-terraform`
   (étiquette = version de l'appliance, ADR-0012) et `postgres`, sauvées en `*.tar.gz` + `images.sha256`.
4. Charge utile `iso/payload/` (unités systemd, Compose, assistant, scripts),
   `SHA256SUMS` de tout le répertoire `/rackloom` du support.
5. `xorriso -boot_image any replay` : démarrage BIOS et UEFI de l'ISO amont
   repris tel quel, seuls `/nocloud`, `/rackloom`, `/rackloom-theme` et
   `/boot/grub/grub.cfg` sont ajoutés ou remplacés. Contrôle El Torito BIOS et
   UEFI, relecture des fichiers ajoutés, `.sha256` et `.manifest.txt`
   (versions des paquets et images).

L'ISO de test (`--test-unattended`) ne diffère que par un délai GRUB de 3 s et
`/rackloom/setup.env` : réponses de l'assistant (FQDN `rackloom-test.exemple.test`,
DHCP, mot de passe de test public `Rackloom-Test-2026!`). **Ne jamais la
distribuer.**

## Tester

```bash
make iso-test && make test-iso     # ./iso/test.sh [ISO] [DOSSIER]
```

`iso/test.sh` (QEMU, KVM si disponible, UEFI OVMF ; `RACKLOOM_ISO_TEST_FIRMWARE=bios`
pour le BIOS) :

1. installe l'ISO de test sur un disque virtuel jetable de 48 Go et attend
   l'extinction ;
2. redémarre sur le disque sans l'ISO, attend `RACKLOOM-FIRSTBOOT-END ok` sur
   le port série, vérifie `GET /api/v1/health/ready` (200) et la page de la
   WebUI via le port 443 de la VM redirigé sur `127.0.0.1:8443` ;
3. arrêt ACPI, redémarrage, la pile revient seule et le premier démarrage ne
   se relance pas.

Journaux série et captures d'écran dans `DOSSIER/logs`. Paquets :
`qemu-system-x86 qemu-utils ovmf socat` (`netpbm` pour les captures PNG).
Sans KVM, l'émulation est très lente (plusieurs heures).

Essai manuel dans une VM avec interface : démarrer l'ISO de production, puis
répondre à l'assistant sur la console.

## CI

`.github/workflows/iso.yml` : contrôles statiques (`iso/scripts/check-static.sh`)
sur chaque PR qui touche l'ISO ; construction + test QEMU/KVM complet sur `main`,
chaque semaine et à la demande (`workflow_dispatch`). L'option « publier » de
`workflow_dispatch` construit aussi l'ISO de production et la publie comme
artefact avec son SHA-256 et son manifeste.

## Contenu de l'ISO

```
/boot/grub/grub.cfg        menu Rackloom (iso/grub/grub.cfg), ASCII
/rackloom-theme/           thème GRUB (iso/branding/)
/nocloud/user-data         graine autoinstall (iso/autoinstall/user-data)
/rackloom/
  check-hardware.sh        plancher matériel (early-commands)
  late-install.sh          fin d'installation (late-commands)
  pool/ + packages.list    dépôt de paquets hors ligne
  payload.tar.gz           arborescence iso/payload/ posée sur le système
  images/                  images Docker *.tar.gz + images.sha256
  VERSION, SHA256SUMS      (setup.env : ISO de test seulement)
```

Sur le système installé : `/opt/rackloom/compose/compose.yaml` (aligné sur
`compose/compose.yaml`, sans `build:`), `/etc/rackloom/` (fqdn, appliance.env,
Caddyfile, secrets, tls), unités `rackloom-setup`, `rackloom-firstboot`,
`rackloom`. Seul Caddy publie un port : 443 (8443 dans le conteneur).

## Limites connues

- Certificat autosigné par défaut ; accès par le FQDN (contrôle d'origine
  de l'API pour les écritures).
- D3 (redistribution de Terraform, BSL 1.1) reste ouverte : le runner Terraform
  est embarqué comme avant.
- Secure Boot : non testé (le shim et GRUB signés d'Ubuntu sont conservés).

## Mise à jour (ADR-0012)

Une release GitHub (`vX.Y.Z`, workflow `release.yml`) publie un manifeste signé
Ed25519, une archive par image, le payload hôte et `rackloom-X.Y.Z-update.tar`
pour les sites sans Internet. Sur l'appliance, `rackloom-update` (root) vérifie
la signature avec les clés de `/usr/share/rackloom/release-keys/`, charge les
images `rackloom/*:X.Y.Z` à côté des actuelles, copie `pgdata` pile arrêtée,
installe le payload, migre et redémarre ; en cas d'échec il rétablit la version
précédente et sa base. La WebUI (Administration › Mise à jour de l'appliance)
dépose seulement des demandes dans `/var/lib/rackloom/update/requests/`
(`rackloom-update.path`) et lit `status/state.json`. Vérification quotidienne :
`rackloom-update-check.timer` (désactivable : `CHECK=0` dans
`/etc/rackloom/update.conf`). Deux versions sont conservées.

Tests : `python3 -m unittest discover -s iso/tests` (hôte simulé, inclus dans
`make validate`).
