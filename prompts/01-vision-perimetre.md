# Prompt 01 : vision produit et périmètre du premier lot

**Mode :** multi-agent, cadrage seul (aucun code)
**Dépend de :** rien
**Worktree :** branche principale
**Sorties :** `docs/produit/cahier.md`, `docs/produit/questions.md`

## Objectif

Rédiger le cahier fonctionnel du premier lot de Rackloom.

Le premier lot a un seul objectif : permettre à une équipe de déployer une application issue d'un dépôt GitHub sur une machine virtuelle existante, relevée dans vCenter, depuis une phrase en langage naturel, avec un assistant pas à pas qui valide chaque point.

Exemple : « Déploie la dernière version de l'application de facturation sur la VM de recette de l'équipe Finance. »

## Contenu attendu du cahier

1. Personas et attentes : administrateur de plateforme, référent de projet, demandeur, approbateur, auditeur.
2. Parcours de bout en bout, de l'appliance neuve au premier déploiement vérifié.
3. Ce qui fait partie du premier lot.
4. Ce qui n'en fait pas partie : création de VM, comptes Linux, Kubernetes, découverte SSH, plan d'assemblage multi-composants, import AWX, création de dépôts GitHub, pilotage avancé.
5. Limites à afficher tant qu'elles existent.
6. Définition mesurable de « premier déploiement réussi ».

## Questions à trancher (avec réponse par défaut)

- Formes d'application supportées. Par défaut : une application conteneurisée décrite dans le dépôt. Les autres formes sont refusées avec un motif clair.
- Définition d'une version. Par défaut : une version publiée ou une étiquette du dépôt, jamais une branche mouvante en production.
- Contrôles après déploiement par défaut. Par défaut : le service répond et la version en service correspond à la version demandée.
- Contenu de l'instantané. Par défaut : la version en service et sa configuration, suffisantes pour un retour arrière.

## Répartition multi-agent

| Phase | Agent | Tâche | En parallèle |
|---|---|---|---|
| 1 | analyste-produit | personas, parcours, périmètre, définition de la réussite | oui |
| 1 | architecte | contraintes de faisabilité, dépendances, limites à afficher, points durs | oui |
| 1 | gardien-securite | risques liés aux secrets, à l'IA, aux droits et à l'exécution dans ce périmètre | oui |
| 2 | orchestrateur | fusion dans `cahier.md`, questions ouvertes dans `questions.md` | non |
| 3 | gardien-honnetete | relecture du cahier contre les règles d'honnêteté | non |

## Fin

Arrête-toi après le cahier et présente-moi les questions ouvertes. Ne passe pas au prompt 02 sans ma validation.
