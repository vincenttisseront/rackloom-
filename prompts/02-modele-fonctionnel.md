# Prompt 02 : modèle fonctionnel et cycles de vie

**Mode :** multi-agent, cadrage seul (aucun code)
**Dépend de :** prompt 01 validé
**Worktree :** branche principale
**Sorties :** `docs/produit/modele.md`, `docs/produit/cycles-de-vie.md`, `docs/produit/droits.md`, `docs/produit/vocabulaire.md`

## Objectif

Définir le modèle fonctionnel du premier lot à partir de `docs/produit/cahier.md`.

## Contenu attendu

1. Notions et relations, avec le vocabulaire de la constitution.
2. Règles de relation, notamment :
   - une demande appartient à un projet et vise un seul environnement ;
   - une demande de déploiement porte sur une application et une machine ;
   - une approbation porte sur un plan précis et son empreinte, et ne sert qu'une fois ;
   - modifier le besoin rend le plan et l'approbation caducs ;
   - chaque approbation ouvre une seule exécution, référencée et visible.
3. Cycles de vie. Pour chaque état : libellé, sens, qui y fait entrer, sorties, qui doit agir, action suivante.
   - projet : en préparation, actif, clos ;
   - demande : seulement les états utiles au déploiement, sans état de passage invisible. Distinguer « en attente d'approbation », « approuvée, en attente de la fenêtre du… », « approuvée, démarrage prévu le… », « bloquée avant exécution » ;
   - exécution et étapes ;
   - observation : récente, périmée, absente, simulée, indisponible.
4. Niveau de preuve du résultat final (réel vérifié, réel non vérifié, simulé) et sa reprise dans les listes, notifications et chiffres.
5. Rôles et droits :
   - l'administrateur de plateforme crée les projets et désigne le référent, et ne voit que l'existence d'un projet sur lequel il n'a pas de rôle ;
   - rôles par projet : opérateur, approbateur, référent ;
   - rôles globaux : administrateur de plateforme, auditeur ; auditeur limitable à un projet.
6. Table « question de l'utilisateur, où l'application y répond ».

## Répartition multi-agent

| Phase | Agent | Tâche | En parallèle |
|---|---|---|---|
| 1 | analyste-produit | cycles de vie, « qui doit agir », table des questions utilisateur | oui |
| 1 | architecte | notions, relations, empreinte et validité du plan, niveau de preuve | oui |
| 1 | gardien-securite | droits, séparation auteur et approbateur, visibilité de l'administrateur | oui |
| 2 | orchestrateur | cohérence des trois apports, rédaction des quatre fichiers | non |
| 3 | gardien-honnetete | chaque état a un libellé honnête et une action suivante | non |

## Fin

Ne crée aucun concept inutile au premier lot. Arrête-toi et présente-moi les points à valider.
