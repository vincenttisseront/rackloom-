# ADR-0016 : release automatique depuis main

- Statut : accepté (2026-12-02, Vincent : « fais en sorte que les merges et les releases soient faites en auto »).
  **Modifie l'ADR-0012** sur un point : l'approbation manuelle avant chaque publication.
- Décideur : Vincent
- Liens : ADR-0012 (mise à jour de l'appliance, releases signées), modèle de menaces MU6,
  procédure [docs/release.md](../release.md).

## Contexte

Vincent veut que les fusions et les releases se fassent sans lui, depuis les sessions du projet. Jusqu'ici,
une release demandait deux gestes de sa part : pousser le tag `vX.Y.Z` (les sessions reçoivent un 403 sur
la poussée d'un tag) puis approuver l'environnement `release` dans Actions.

## Décision

1. **Déclencheur.** `release.yml` part quand `iso/versions.env` change sur `main`. Le job `version` lit
   `RACKLOOM_VERSION` ; si le tag `vX.Y.Z` existe déjà, le run s'arrête sans rien publier. Sinon il
   construit, signe et publie. Le tag est créé par le job `publish`, avec le jeton du workflow, sur le
   commit construit, au moment où la release passe de brouillon à publiée. Personne ne pousse de tag.
2. **Autres chemins conservés.** Un tag `vX.Y.Z` poussé à la main et un lancement manuel
   (`workflow_dispatch`, depuis `main` seulement) suivent le même chemin. Un tag créé par le jeton du
   workflow ne relance pas le workflow : pas de double publication.
3. **Environnement `release`.** Il garde seul la clé privée `RACKLOOM_RELEASE_SIGNING_KEY`. La règle
   d'approbation manuelle est retirée par Vincent ; l'environnement est réservé à `main` et aux tags `v*`,
   si bien qu'aucune branche de travail ne peut lire la clé.
4. **Une seule release à la fois** (groupe de concurrence `release`, sans annulation).

## Conséquences

- Fusionner une PR qui incrémente `RACKLOOM_VERSION` publie une release signée, visible des appliances
  dès sa publication. Incrémenter la version devient l'acte de release : il passe par une PR et la CI.
- MU6 (clé de release volée) : la garde n'est plus l'approbation humaine mais la restriction de
  l'environnement à `main` et aux tags `v*`, plus l'historique public des releases. Un attaquant qui peut
  écrire sur `main` peut publier une release signée ; c'était déjà le cas pour qui pouvait pousser un tag
  et obtenir l'approbation. Activer une protection de `main` (CI obligatoire) réduit ce risque.
- Retour en arrière simple : remettre « Required reviewers » sur l'environnement `release` rétablit
  l'approbation manuelle sans toucher au workflow.

## Options écartées

1. Workflow séparé qui pousse le tag : un tag poussé avec le jeton du workflow ne déclenche pas
   `release.yml`, il faudrait un jeton personnel ou une GitHub App, donc un secret de plus.
2. Garder l'approbation manuelle : contraire à la demande de Vincent.
