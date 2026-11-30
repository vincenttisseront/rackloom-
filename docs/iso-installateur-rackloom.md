# ISO appliance Rackloom

L'installateur TUI maison (RAC-61 à RAC-63 : couche squashfs, `mmdebstrap`) est
retiré : il n'a jamais produit d'appliance installée qui démarre Rackloom. Il
est remplacé par la méthode de pxebuntu, voipbuntu et scanoria : ISO Ubuntu
Server officielle vérifiée + graine autoinstall sans question + dépôt de
paquets et images embarqués + assistant console au premier démarrage.

- Décision : [ADR-0011](adr/0011-iso-autoinstall-assistant-console.md)
- Construction, parcours opérateur, test QEMU, CI : [iso/README.md](../iso/README.md)
