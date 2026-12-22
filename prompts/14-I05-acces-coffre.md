# Incrément I05 : accès aux machines et coffre

**Mode :** multi-agent (`/increment I05`)
**Dépend de :** I02
**Parallélisable avec :** I03 et I04, chacun dans son worktree
**Worktree :** `i05-acces`

## Parcours

1. L'administrateur ou le référent enregistre dans le coffre l'accès que Rackloom utilisera sur une ressource autorisée.
2. Rackloom teste l'accès : joignable, accès refusé, machine injoignable.
3. L'accès peut être renouvelé puis retiré.

## Règles

- Un secret n'est jamais réaffiché après saisie, jamais transmis à l'IA, jamais journalisé. Le journal dit seulement qui a fait quoi et quand.
- Les accès de courte durée sont privilégiés. Sinon, la durée de validité et la date de renouvellement sont affichées.
- Une machine sans accès valide affiche « accès requis » dans le parcours de déploiement.

## Critères d'acceptation

- CA1 Le test d'accès est traversé de bout en bout. En démonstration, il est marqué « simulé ».
- CA2 Aucun secret n'apparaît à l'écran, au journal, dans une erreur ou une notification.
- CA3 Un accès expiré passe la machine en « accès requis ».

## Répartition multi-agent

| Phase | Agent | Tâche |
|---|---|---|
| 1 | analyste-produit | spec.md |
| 1 | architecte | contrat.md : accès, coffre, test d'accès, expiration |
| 3 | dev-integrations | coffre, test d'accès via le relais |
| 3 | dev-serveur | droits, expiration, état « accès requis », journal |
| 3 | dev-interface | enregistrement, test, renouvellement, retrait |
| 3 | testeur-e2e | CA1 à CA3 |
| 4 | gardien-securite (prioritaire), gardien-honnetete, recetteur | vérification en parallèle |
