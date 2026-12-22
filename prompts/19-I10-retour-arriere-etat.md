# Incrément I10 : retour arrière et état du déploiement

**Mode :** multi-agent (`/increment I10`)
**Dépend de :** I09
**Parallélisable avec :** I11, chacun dans son worktree
**Worktree :** `i10-retour-arriere`

## Parcours

1. Sur une application, l'utilisateur voit par environnement : version attendue, version observée, date et source de l'observation, état parmi Conforme, Écart, Lecture périmée, Non observé, Simulé, Observation indisponible.
2. Depuis un déploiement terminé ou un écart réel, il demande un retour arrière vers la version de l'instantané.
3. Le retour arrière est une demande de nature « retour arrière » qui suit le même parcours : plan, approbation, exécution, résultat honnête.

## Règles

- Seule une observation réelle et récente produit « Conforme » ou « Écart ».
- « Corriger l'écart » et « Revenir en arrière » ne sont proposés que si leur point de départ est réel. S'il est simulé, l'écran le dit.
- Les compteurs d'écarts sont identiques partout et excluent le simulé.

## Critères d'acceptation

- CA1 Un retour arrière est traversé de bout en bout.
- CA2 Une observation au-delà du seuil apparaît « Lecture périmée ».
- CA3 Une observation simulée n'affiche ni « Conforme » ni « Écart ».

## Répartition multi-agent

| Phase | Agent | Tâche |
|---|---|---|
| 1 | analyste-produit | spec.md |
| 1 | architecte | contrat.md : nature « retour arrière », état attendu et observé, compteurs |
| 3 | dev-serveur | nature retour arrière, calcul de l'état, compteurs |
| 3 | dev-integrations | lecture de la version en service, retour arrière par l'exécuteur |
| 3 | dev-interface | état par environnement, demande de retour arrière |
| 3 | testeur-e2e | CA1 à CA3 |
| 4 | gardien-honnetete, gardien-securite, recetteur | vérification en parallèle |
