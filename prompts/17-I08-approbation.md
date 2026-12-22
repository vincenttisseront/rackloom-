# Incrément I08 : soumission et approbation

**Mode :** multi-agent (`/increment I08`)
**Dépend de :** I07
**Parallélisable avec :** aucun
**Worktree :** `i08-approbation`

## Parcours

1. Le demandeur soumet. La demande passe « en attente d'approbation » et les approbateurs possibles sont notifiés.
2. L'approbateur ouvre une page propre au déploiement d'application : besoin, plan, avant et après, limites, instantané prévu, fenêtre, demandeur.
3. Il approuve ou refuse. Un commentaire est obligatoire en cas de refus.
4. Un bloc « Décision » reste affiché en permanence : qui, date et heure, commentaire, empreinte du plan.

## Règles

- L'auteur ne peut pas approuver sa propre demande quand l'environnement l'exige. La page explique pourquoi.
- Sans approbateur disponible, le blocage est expliqué avant la soumission.
- Une approbation ne sert qu'une fois et devient caduque si le plan change ou expire.
- Les attentes après approbation sont explicites : fenêtre, heure demandée, file.
- En tête de page : où en est la demande, qui doit agir, action suivante.
- Aucun second niveau d'approbation.

## Critères d'acceptation

- CA1 Un test traverse soumission, refus, correction, nouvelle soumission et approbation.
- CA2 L'auteur ne peut pas s'approuver en production.
- CA3 Le bloc « Décision » est lisible sans ouvrir la chronologie.
- CA4 Une approbation sur un plan devenu caduc ne permet pas d'exécuter.

## Répartition multi-agent

| Phase | Agent | Tâche |
|---|---|---|
| 1 | analyste-produit | spec.md |
| 1 | architecte | contrat.md : états de la demande, décision, caducité, attentes |
| 3 | dev-serveur | soumission, approbation, séparation des rôles, caducité, qui doit agir |
| 3 | dev-integrations | notification des approbateurs (e-mail au minimum, niveau de vérification affiché) |
| 3 | dev-interface | page de demande propre au déploiement, bloc Décision, ligne d'état |
| 3 | testeur-e2e | CA1 à CA4 |
| 4 | gardien-securite, gardien-honnetete, recetteur | vérification en parallèle |
