# Incrément I02 : projets, environnements et ressources autorisées

**Mode :** multi-agent (`/increment I02`)
**Dépend de :** I01
**Parallélisable avec :** aucun
**Worktree :** `i02-projets`

## Parcours

1. L'administrateur ouvre « Projets », crée un projet (nom, code court, finalité, référent) puis ses environnements (nom, production ou non, approbation requise ou non).
2. Il vérifie un récapitulatif puis publie. Le projet est « en préparation ».
3. Le référent attribue les rôles d'opérateur et d'approbateur, puis choisit les ressources autorisées de chaque environnement parmi les machines de l'inventaire.
4. Le projet devient « actif » dès qu'un environnement a une ressource autorisée et un approbateur.
5. Un projet peut être clos : il reste lisible mais n'accepte plus de demande.

## Règles

- La production n'est jamais choisie par défaut et exige toujours un approbateur autre que le demandeur.
- Sans inventaire collecté, le projet se crée, mais l'étape des ressources affiche « inventaire requis » avec un lien vers la connexion vCenter.
- Code court déjà pris, référent sans compte actif : refus expliqué sur le champ concerné.
- Chaque création ou modification est versionnée, montre l'état précédent, exige un motif et entre au journal.
- Entrée « Projets » au menu, projet courant rappelé sur chaque écran de projet.

## Critères d'acceptation

- CA1 Sur une appliance neuve (inventaire de démonstration), un projet actif s'obtient sans ligne de commande.
- CA2 L'administrateur sans rôle sur le projet n'en voit que le nom, le référent, les environnements et l'état.
- CA3 Un projet clos refuse toute nouvelle demande et reste lisible.
- CA4 Une ressource issue d'un inventaire simulé est marquée « simulé » dans le choix des ressources.

## Répartition multi-agent

| Phase | Agent | Tâche |
|---|---|---|
| 1 | analyste-produit | spec.md |
| 1 | architecte | contrat.md : projet, environnement, ressource autorisée, versions, états du projet |
| 3 | dev-serveur | cycle de vie du projet, versions, droits, règles de production |
| 3 | dev-interface | liste des projets, création guidée, récapitulatif, rôles, ressources, projet courant |
| 3 | dev-integrations | lecture de l'inventaire (démonstration) exposée au choix des ressources |
| 3 | testeur-e2e | CA1 à CA4 |
| 4 | gardien-honnetete, gardien-securite, recetteur | vérification en parallèle |
