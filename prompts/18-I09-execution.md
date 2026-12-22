# Incrément I09 : exécution, vérification et résultat honnête

**Mode :** multi-agent (`/increment I09`)
**Dépend de :** I08
**Parallélisable avec :** aucun
**Worktree :** `i09-execution`

## Parcours

1. Au démarrage réel, Rackloom revérifie : gel, droits, accès, version, plan identique à celui approuvé. Si une condition échoue : « bloquée avant exécution », motif en tête de page et action suivante.
2. Rackloom prend l'instantané et l'affiche.
3. Les étapes s'exécutent et s'affichent en direct avec des libellés lisibles.
4. Les contrôles après déploiement s'exécutent.
5. Un compte rendu final indique ce qui était prévu, ce qui a été fait et ce qui a été vérifié.

## États finaux

- Succès : service vérifié.
- Terminé : vérification incomplète.
- Terminé (simulé) : aucune modification réelle.
- Échec : cause, état laissé, suite possible (retour arrière, nouvelle demande).
- Résultat incertain : Rackloom relit l'état réel pour trancher.

## Règles

- Une seule étape simulée rend le résultat final simulé.
- L'exécution a sa propre référence, visible depuis la demande.
- Un blocage levé permet de reprendre sans repartir de zéro si le plan est inchangé et valide. Sinon, une nouvelle approbation est demandée, avec le motif.

## Critères d'acceptation

- CA1 Parcours complet jusqu'à « Succès : service vérifié » sur un environnement de test réaliste.
- CA2 Un déploiement en démonstration finit en « Terminé (simulé) » et n'est compté comme réussite nulle part.
- CA3 Un plan modifié entre approbation et démarrage est bloqué avant exécution.
- CA4 Aucune étape ne démarre avant que l'instantané soit pris.
- CA5 Un résultat incertain déclenche une relecture et aboutit à un état final.

## Répartition multi-agent

| Phase | Agent | Tâche |
|---|---|---|
| 1 | analyste-produit | spec.md |
| 1 | architecte | contrat.md : exécution, étapes, admission, instantané, états finaux, niveau de preuve |
| 3 | dev-integrations | exécuteur : admission, instantané, déploiement, contrôles, relecture |
| 3 | dev-serveur | cycle de l'exécution, niveau de preuve, reprise, journal |
| 3 | dev-interface | suivi en direct, compte rendu, états finaux |
| 3 | testeur-e2e | CA1 à CA5, réel et démonstration |
| 4 | gardien-honnetete (prioritaire), gardien-securite, recetteur | vérification en parallèle |
