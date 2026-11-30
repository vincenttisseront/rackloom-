<p align="center">
  <img src="branding/rackloom-logo-light.svg#gh-light-mode-only" alt="Rackloom" width="360">
  <img src="branding/rackloom-logo-dark.svg#gh-dark-mode-only" alt="Rackloom" width="360">
</p>

Rackloom est une appliance on-premise (Ubuntu Server 24.04 LTS) qui donne aux opérateurs une WebUI unique pour demander, approuver, déployer et suivre une infrastructure vSphere, configurer les machines avec Ansible et diagnostiquer avec un assistant local. L'utilisateur choisit le besoin, Rackloom choisit la technique.

## Installer l'appliance

ISO d'installation sans question, entièrement hors ligne : voir [iso/README.md](iso/README.md).

```bash
make iso        # dist/rackloom-<version>-amd64.iso   (Windows : iso\build.cmd)
make iso-test   # ISO de banc de test, puis : make test-iso (QEMU)
```

## Développer

```bash
make doctor     # prérequis locaux
make demo       # démonstration sur https://localhost:8443
make test       # lint, tests backend, typecheck web, dérive OpenAPI, contrôles de l'ISO
```

Règles du projet : [CLAUDE.md](CLAUDE.md). Architecture : [docs/architecture.md](docs/architecture.md). Décisions : [docs/adr/](docs/adr/). Identité visuelle : [branding/](branding/).
