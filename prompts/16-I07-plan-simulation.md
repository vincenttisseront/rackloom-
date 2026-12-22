# Incrément I07 : plan de la demande, simulation à blanc et instantané

**Mode :** multi-agent (`/increment I07`)
**Dépend de :** I06
**Parallélisable avec :** aucun
**Worktree :** `i07-plan`

## Parcours

Le plan de la demande affiche :
- ce qui sera déployé, depuis quelle version, vers quelle machine, dans quel environnement ;
- ce qui est en service aujourd'hui et ce qui le sera après, côte à côte ;
- ce qui change et ce qui ne change pas ;
- le contenu de l'instantané qui sera pris ;
- les contrôles après déploiement ;
- les limites et éléments non vérifiés ou simulés ;
- qui peut approuver ;
- la fenêtre prévue et la possibilité de retour arrière.

Simulation à blanc propre au déploiement : plan calculable, version disponible, accès valide, fenêtre ou gel bloquant, approbateurs possibles, contrôles prévus. Si une information manque, elle dit laquelle.

## Règles

- La simulation ne crée, ne réserve et n'approuve rien, et elle entre au journal.
- Le plan est figé par une empreinte et a une durée de validité affichée.
- Modifier le dossier rend le plan caduc et l'indique.
- Aucune donnée n'est présentée comme saisie par un humain si elle ne l'a pas été.

## Critères d'acceptation

- CA1 La simulation ne laisse aucune demande ni étape d'exécution.
- CA2 Le plan d'un déploiement ne mentionne jamais de création de machine.
- CA3 Modifier la version après calcul rend le plan caduc.
- CA4 L'avant et l'après sont affichés avec la source et la fraîcheur de l'observation de l'avant.

## Répartition multi-agent

| Phase | Agent | Tâche |
|---|---|---|
| 1 | analyste-produit | spec.md |
| 1 | architecte | contrat.md : plan, empreinte, validité, simulation, instantané prévu |
| 3 | dev-serveur | calcul du plan, empreinte, validité, caducité, journal |
| 3 | dev-integrations | simulation côté exécuteur sans écriture, lecture de l'état en service |
| 3 | dev-interface | écran du plan, avant et après, simulation |
| 3 | testeur-e2e | CA1 à CA4 |
| 4 | gardien-honnetete, gardien-securite, recetteur | vérification en parallèle |
