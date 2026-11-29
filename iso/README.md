# ISO appliance Rackloom (Lot 3)

ISO Ubuntu Server 24.04 LTS amd64 remasterée avec un **installateur TUI Rackloom**.

Contrainte produit : **pas** Subiquity / Curtin UI / autoinstall comme parcours d'installation.
Ubuntu 24.04 est posé par **mmdebstrap/debootstrap** après partitionnement GPT.

## Commandes

```bash
make validate
make build-iso                 # ou make iso ; Windows : .\iso\build.ps1
make test-iso                  # QEMU/OVMF — Étape 1–2
make test-qemu-install
```

Graine test : `./iso/build.sh --test-seed` (mode auto `/dev/vda`).

## Parcours opérateur

1. GRUB **Install Rackloom appliance**
2. TUI Rackloom — Étape 1 : disque (confirmation)
3. Étape 2 : partition + bootstrap Ubuntu 24.04 + GRUB
4. Message **Installation Rackloom terminée** → reboot (retirer l'ISO)
5. Étapes suivantes (réseau, hostname, mot de passe, payload) : à enchaîner

## Contenu

- `/rackloom/installer/` — TUI réel (pas early-commands Subiquity)
- Live layerfs `ubuntu-server-minimal.ubuntu-server.rackloom.squashfs` :
  **sans** la couche `…installer…` (Subiquity / snaps préseed) ;
  `snapd*` masqué ; getty → `console-entry.sh`
- Payload appliance + firstboot (étapes ultérieures)
- Branding GRUB Rackloom

## Rebuild obligatoire (RAC-63)

Si la console affiche `snap-subiquity`, `Failed to start snapd.service` ou un hang
`snapd.seeded.service`, l’ISO montée est **ancienne** (pré-#53) ou construite avec
la couche `…installer.rackloom` (#53). Reconstruire depuis `main` à jour :

```bash
git pull origin main
# Linux :
RACKLOOM_ISO_SKIP_IMAGES=1 ./iso/build.sh
# Windows (Docker Desktop) :
.\iso\build.ps1 -SkipImages
```

Vérifier le manifeste (`*.manifest.txt`) : `git` ≥ tip RAC-63 ; au boot série/VGA :
bannière `Rackloom installer live (no Subiquity/snapd)`.
