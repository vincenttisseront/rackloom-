# Prompt 90 : recette multi-agent d'un incrément

**Mode :** multi-agent (`/recette IXX`), aucune modification
**Quand :** après chaque incrément, avant la fusion

## Répartition multi-agent (tout en parallèle)

| Agent | Vérifie |
|---|---|
| recetteur | chaque CA couvert et réussi ; chaque parcours a écran, règle serveur et test de bout en bout ; non-régression complète ; parcours sans IA ; entrées de journal ; classement réel vérifié, réel non vérifié, simulé |
| gardien-honnetete | fausses réussites, simulé compté comme réel, observations sans source ni date, résultats affichés sur le mauvais objet, valeurs système présentées comme saisies, états sans action suivante, codes internes visibles, chiffres incohérents |
| gardien-securite | secrets, frontière de l'IA, chemin d'écriture unique, admission et instantané, séparation auteur et approbateur, droits côté serveur, relais de sortie, journal en ajout seul |

## Consolidation par l'orchestrateur

Écris `docs/increments/IXX/recette.md` :

1. verdict : accepté, accepté avec réserves, refusé ;
2. constats numérotés, sans doublon, classés bloquant, majeur, mineur ;
3. pour chacun : où, ce qui est faux, zone propriétaire, correction fonctionnelle attendue ;
4. tableau réel vérifié, réel non vérifié, simulé.

Un incrément refusé ne se fusionne pas. Les corrections sont relancées avec `/increment IXX` en phase 5.
