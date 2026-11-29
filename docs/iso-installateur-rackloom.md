# Plan — installateur Rackloom personnalisé (RAC-62 / RAC-63)

Contrainte Vincent (2026-11-28, **corrigée**) : l’ISO appliance boote sur un **installateur TUI Rackloom**.  
**Interdit comme UX** : Subiquity, écrans Ubuntu Server, Curtin UI, `autoinstall.yaml` comme parcours d’installation.

Ubuntu 24.04 LTS est installé **par** l’installateur Rackloom via **mmdebstrap/debootstrap**.

Préférence projet alignée (magasin) : installateur personnalisé TUI/WebUI ; pas Subiquity ni autoinstall comme UX.

## Écart vs #52 / #53

| Version | Problème | Cible |
|---|---|---|
| #52 early-commands | Subiquity/Curtin font l’install | Aucun Subiquity |
| #53 `…installer.rackloom` | Layerfs **au-dessus** du squashfs installer → snaps `subiquity`/`core22` encore montés ; `snapd.seeded` peut hung (console vSphere) | Layerfs **hors** installer |
| RAC-63 (cette livraison) | — | `…ubuntu-server.rackloom` + mask `snapd*` |

## Architecture (boot unique)

```
ISO Ubuntu live-server 24.04 remasterée
  → GRUB « Install Rackloom appliance »
  → layerfs: minimal → ubuntu-server → rackloom
     (PAS ubuntu-server.installer — pas de Subiquity/snaps préseed)
  → systemd.mask=snapd.* (+ Subiquity au cas où)
  → getty/serial → console-entry.sh → TUI /rackloom/installer/run.sh
  → partition GPT + mmdebstrap noble + GRUB
  → « Installation Rackloom terminée » → reboot sans ISO
```

Marqueur live : bannière `Rackloom installer live (no Subiquity/snapd)` + fichier `/etc/rackloom-live-layer`.

## Symptôme Vincent (vmtools-rackloom01)

Capture : `media/iso-boot-subiquity-snapd-fail.png`  
Console : `Failed to start snapd.service`, montages `snap-core22` / `snap-subiquity`, hang `snapd.seeded.service`.

Causes possibles (non exclusives) :
1. **ISO ancienne** (pré-#53 / autoinstall) — rebuild obligatoire depuis tip main.
2. **ISO #53** empilée sur la couche `installer` → les snaps Subiquity restent présents même avec le TUI.

## Rebuild opérateur (Windows ou Linux)

```bash
git pull origin main   # tip ≥ RAC-63
# Linux :
RACKLOOM_ISO_SKIP_IMAGES=1 ./iso/build.sh
# Windows (Docker Desktop, appelle build.sh) :
.\iso\build.ps1 -SkipImages
```

Vérifications post-build :
- manifeste `*.manifest.txt` : `git` = tip RAC-63+
- ISO contient `casper/ubuntu-server-minimal.ubuntu-server.rackloom.squashfs`
- **pas** de `…installer.rackloom.squashfs` comme couche active
- boot : bannière Rackloom, **aucun** `Mounted snap-subiquity` / `Failed to start snapd`

`-TestSeed` / `--test-seed` = mode auto TUI (`RACKLOOM_INSTALLER_AUTO=1`), **pas** une graine autoinstall.

## Étapes produit

| Étape | Contenu | Preuve |
|---|---|---|
| **1** | Disques, choix, confirmation | TUI / `--auto` QEMU |
| **2** | GPT ESP+root, mmdebstrap, GRUB, reboot, message | QEMU install + reboot |
| **3+** | Réseau, hostname, mot de passe, payload, firstboot | suite |

## Critères d’acceptation

- [x] Boot → TUI Rackloom (aucun écran Subiquity)
- [x] Pas de montages snap-subiquity / échec snapd sur le chemin live
- [x] Étape 1–2 QEMU (preuve RAC-63)
- [x] `build.ps1` appelle `build.sh` (compatible)
- [ ] PR RAC-63, CI verte, **pas de merge** (Vincent merge)
