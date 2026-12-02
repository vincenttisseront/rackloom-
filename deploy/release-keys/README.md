# Clés publiques de release (ADR-0012)

Chaque fichier `*.pem` est une clé publique Ed25519 de l'éditeur. L'ISO et chaque
payload de mise à jour les posent dans `/usr/share/rackloom/release-keys/` ; une
appliance n'applique qu'une release dont le manifeste est signé par l'une d'elles.

- Créer une clé : `./scripts/release/new-release-key.sh <nom>` sur le poste de
  l'éditeur (Windows : `powershell -ExecutionPolicy Bypass -File scripts\release\new-release-key.ps1 -Nom <nom>`). La clé privée va dans le secret `RACKLOOM_RELEASE_SIGNING_KEY` de
  l'environnement GitHub `release` (réservé à `main` et aux tags `v*`, ADR-0016), puis hors ligne.
- Publier une release : voir `docs/release.md`.
- Rotation : ajouter la nouvelle clé publique, publier une release signée par
  l'ancienne (elle installe la nouvelle), puis retirer l'ancienne dans une
  release signée par la nouvelle.
- Aucune clé privée dans ce dossier ni ailleurs dans le dépôt.
