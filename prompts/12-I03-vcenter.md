# Incrément I03 : connexion vCenter et inventaire

**Mode :** multi-agent (`/increment I03`)
**Dépend de :** I02
**Parallélisable avec :** I04 et I05, chacun dans son worktree
**Worktree :** `i03-vcenter`

## Parcours

1. L'administrateur renseigne la connexion vCenter, la teste et voit un résultat lisible.
2. La collecte s'exécute périodiquement et à la demande.
3. L'inventaire affiche chaque machine avec sa date de dernière observation, sa source et sa fraîcheur.

## Règles

- L'intégration affiche son niveau (configurée, joignable, vérifiée, opérationnelle), la dernière collecte réussie et la prochaine.
- Une machine qui n'est plus observée passe à « non observée depuis le… ». Elle n'est pas supprimée.
- Une collecte en échec ne vide pas l'inventaire et le signale avec son motif.
- La désactivation de la vérification des certificats est visible et auditée.
- Un inventaire simulé ne peut jamais être confondu avec un inventaire réel.

## Critères d'acceptation

- CA1 Le test de connexion affiche un motif lisible pour chaque cause d'échec prévue.
- CA2 La collecte périodique est testée avec les droits exacts de la tâche de fond.
- CA3 Une collecte en échec conserve l'inventaire et l'indique.
- CA4 Un inventaire simulé n'est affiché comme réel nulle part, y compris dans le choix des ressources autorisées.

## Répartition multi-agent

| Phase | Agent | Tâche |
|---|---|---|
| 1 | analyste-produit | spec.md |
| 1 | architecte | contrat.md : connexion, collecte, observation de machine, fraîcheur |
| 3 | dev-integrations | connecteur vCenter en lecture, collecte, niveaux de l'intégration |
| 3 | dev-serveur | règles de fraîcheur, machine non observée, journal |
| 3 | dev-interface | écran de connexion, inventaire, fraîcheur et source |
| 3 | testeur-e2e | CA1 à CA4 |
| 4 | gardien-honnetete, gardien-securite, recetteur | vérification en parallèle |
