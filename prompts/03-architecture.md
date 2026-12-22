# Prompt 03 : architecture et zones de propriété

**Mode :** multi-agent, cadrage seul (aucun code)
**Dépend de :** prompt 02 validé
**Worktree :** branche principale
**Sorties :** `docs/architecture/architecture.md`, `docs/architecture/zones.md`, `docs/architecture/tests.md`, contenu proposé pour `.cursor/worktrees.json`

## Objectif

Proposer une architecture qui sert le modèle fonctionnel et permet à plusieurs agents de travailler en parallèle sans conflit.

## Contraintes fonctionnelles

- Appliance installable sur une VM, installation guidée, mises à jour par versions signées.
- Interface web, connexion locale au premier lot, SSO et LDAPS plus tard.
- Un exécuteur interne est le seul chemin d'écriture. Il n'exécute que des plans approuvés, revérifiés au démarrage réel.
- vCenter et GitHub en lecture seule au premier lot.
- IA externe facultative, via un connecteur, sans secret ni valeur technique sensible.
- Coffre des secrets : jamais réaffichés, jamais transmis à l'IA, jamais journalisés.
- Sorties réseau via un relais à liste de destinations approuvées.
- Mode démonstration complet, dont tous les résultats sont marqués « simulé ».
- Le nouveau Rackloom utilise une clé de signature et un canal de mise à jour distincts de l'ancien : une appliance v0.29.0 ne doit jamais se voir proposer une version du nouveau produit.

## Contenu attendu

1. Composants et responsabilités.
2. Lieu unique de calcul des états, des actions offertes et des libellés.
3. Zones de propriété (`zones.md`) : pour chaque agent de développement, la liste des dossiers qu'il possède, les fichiers partagés et leur propriétaire, la règle de modification du contrat. Les zones doivent permettre à dev-serveur, dev-interface, dev-integrations et testeur-e2e de travailler simultanément.
4. Stratégie de test (`tests.md`) : bout en bout dans le navigateur, tâches de fond avec droits réels, démonstration séparée du réel, aucun test conditionnel.
5. Préparation d'un worktree : commandes à mettre dans `.cursor/worktrees.json` pour qu'un nouvel agent dispose d'un environnement qui démarre et teste.
6. Risques et choix difficiles à changer plus tard.
7. Choix que je dois valider explicitement.

## Répartition multi-agent

| Phase | Agent | Tâche | En parallèle |
|---|---|---|---|
| 1 | architecte | composants, zones, préparation des worktrees | oui |
| 1 | testeur-e2e | stratégie de test et jeux de données (sans code) | oui |
| 1 | gardien-securite | coffre, relais, exécuteur, frontière avec l'IA | oui |
| 2 | orchestrateur | arbitrage et rédaction des fichiers | non |
| 3 | gardien-honnetete | le calcul unique des états et libellés est garanti | non |

## Fin

Justifie chaque choix technique par un besoin fonctionnel. Attends ma validation avant toute ligne de code.
