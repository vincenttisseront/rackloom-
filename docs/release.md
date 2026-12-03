# Publier une release de l'appliance

Procédure en vigueur depuis l'[ADR-0016](adr/0016-release-automatique.md). Le format des releases, la
signature et la mise à jour côté appliance sont décrits dans l'[ADR-0012](adr/0012-mise-a-jour-appliance.md).

## Procédure normale (sessions Claude et humains)

1. Choisir la version : correctif `X.Y.Z+1`, nouvelle fonction `X.Y+1.0`.
2. Ouvrir une PR qui ne change que `RACKLOOM_VERSION=` dans `iso/versions.env` (fin de ligne LF), avec
   la liste des changements livrés dans la description.
3. Attendre la CI verte, puis fusionner.
4. La fusion déclenche le workflow **Release** sur `main` : construction des images, du payload, du
   manifeste et de l'ISO (environ une heure), signature, création du tag `vX.Y.Z` sur le commit fusionné et
   publication de la release. Aucun tag à pousser, aucune approbation.
5. Vérifier que la release `vX.Y.Z` est publiée :
   `gh api repos/vincenttisseront/rackloom-/releases/latest --jq .tag_name`.

Si la version n'a pas changé, ou si le tag existe déjà, le run s'arrête au job « version à publier » sans
rien publier.

## Cas particuliers

- **Run en échec** : corriger la cause par une PR. Une fois fusionnée, relancer avec *Run workflow* sur
  `main` (Actions › Release), ou *Re-run failed jobs* si la cause était externe (miroir Ubuntu, réseau).
  Tant que la release n'est pas publiée, le tag n'existe pas : une relance reprend tout proprement.
- **Republier une version déjà publiée** : impossible par conception. Incrémenter la version.
- **Tag manuel** : pousser `vX.Y.Z` (égal à `RACKLOOM_VERSION`) déclenche toujours le même workflow.

## Réglages GitHub requis (Vincent, une fois)

Settings › Environments › `release` :

- **Required reviewers** : décoché (sinon chaque release attend une approbation dans Actions).
- **Deployment branches and tags** : *Selected branches and tags*, avec la branche `main` et le motif
  de tag `v*`.
- Secret `RACKLOOM_RELEASE_SIGNING_KEY` : inchangé.

Settings › Actions › General › Workflow permissions : rien à changer, le workflow demande lui-même
`contents: write` pour le seul job de publication. Aucune règle de tag ne doit interdire la création de
`v*` par GitHub Actions.

Pour revenir à l'approbation manuelle, recocher *Required reviewers* : le workflow attendra l'approbation
avant de signer.
