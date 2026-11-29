# ADR-0011 : ISO par autoinstall sans question et assistant console Rackloom

- Statut : proposé (lot 3, 2026-11-29). Remplace les points 5 et 6 d'ADR-0004 et l'installateur TUI (RAC-61 à RAC-63).
- Décideur : Vincent

## Contexte

Les PR #52 à #54 ont remplacé l'installation Ubuntu par un installateur TUI maison : couche squashfs ajoutée au live, Subiquity et snapd masqués, partitionnement GPT et `mmdebstrap` depuis Internet. Ce chemin n'a jamais produit d'appliance installée qui démarre Rackloom : dépendance réseau pendant l'installation, empilement de couches fragile (blocage `snapd.seeded`), reconstruction xorriso à intervalles d'octets codés en dur, et aucun test de bout en bout jusqu'à la WebUI.

Vincent demande (2026-11-29) une vraie appliance déployée par ISO, comme pxebuntu, voipbuntu et scanoria. Ces trois projets ajoutent à l'ISO Ubuntu Server officielle une graine autoinstall, un dépôt de paquets hors ligne et une charge utile, posée par `late-commands`, puis configurent l'appliance au premier démarrage. scanoria fait l'installation sans aucune question et pose les questions dans un assistant au premier démarrage.

## Décision

1. **Support** : ISO Ubuntu Server 24.04.5 amd64 officielle, `SHA256SUMS` vérifié avec la clé CD Image 2012 versionnée dans le dépôt, puis SHA-256 de l'ISO. Reconstruction par `xorriso -boot_image any replay` : démarrage BIOS et UEFI (shim et GRUB signés) repris tels quels ; seuls `/nocloud`, `/rackloom`, `/rackloom-theme` et `/boot/grub/grub.cfg` sont ajoutés ou remplacés.
2. **Installation** : Subiquity en autoinstall avec `interactive-sections: []`. L'opérateur ne voit aucun écran de saisie Ubuntu : menu GRUB Rackloom (« efface le disque »), journal d'installation, extinction. Plancher matériel vérifié avant toute écriture (2 vCPU, 4 Go, 40 Go). Disque le plus grand, LVM. Aucun accès réseau requis : Docker et les outils viennent du dépôt embarqué, les images Rackloom de l'ISO.
3. **Questions à l'opérateur** : posées par l'**assistant console Rackloom** (`rackloom-setup`) au premier démarrage sur le disque, sur tty1 : FQDN, réseau (DHCP ou statique), mot de passe du compte de maintenance. Le compte reste verrouillé d'ici là ; la graine ne contient aucun mot de passe.
4. **Premier démarrage** (`rackloom-firstboot`) : secrets PostgreSQL, clés hors base, certificat TLS (fourni ou autosigné), chargement des images vérifiées, migrations, catalogue, démarrage de la pile, jeton d'amorçage affiché sur la console et jamais écrit sur disque. Ensuite `rackloom.service` relance la pile à chaque démarrage.
5. **Preuve** : `iso/test.sh` installe l'ISO de test dans QEMU (UEFI), vérifie le premier démarrage, `/api/v1/health/ready`, la WebUI et un redémarrage. Exécuté par `.github/workflows/iso.yml` sur `main`, chaque semaine et à la demande (KVM).

## Conséquences

- L'invariant 28 de `CLAUDE.md` est réécrit dans ce sens.
- La console montre le journal de Subiquity pendant l'installation (texte Ubuntu, sans saisie). C'est le prix d'un installateur maintenu par Canonical, identique à scanoria.
- Le choix du disque n'est pas demandé : le plus grand disque est effacé, le menu GRUB le dit et la machine refuse de s'installer sous le plancher.
- L'ISO de test embarque un mot de passe de test public : elle n'est jamais distribuée.

## Alternatives écartées

- Installateur TUI maison avec `mmdebstrap` (RAC-61 à RAC-63) : voir le contexte.
- `interactive-sections` (réseau, identité) comme voipbuntu : questions dans les écrans Subiquity, que le produit veut éviter.
- Image disque (OVA) seule : utile plus tard, l'ISO est exigée (ADR-0004).

## À trancher

- Choix du disque à l'installation quand la machine en a plusieurs.
- Secure Boot annoncé ou non (non testé).
