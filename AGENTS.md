# Rackloom : instructions pour les agents

Ce dépôt construit Rackloom de zéro. Les règles détaillées sont dans `.cursor/rules/`, les rôles des agents dans `.cursor/agents/`, et les prompts de construction dans `prompts/`.

## En bref

- Rackloom permet à une équipe de déployer et de faire évoluer de l'infrastructure avec l'aide de l'IA, sans jamais lui donner la main.
- Premier objectif : déployer une application issue d'un dépôt GitHub sur une machine virtuelle existante relevée dans vCenter, depuis une phrase, avec un assistant pas à pas.
- La constitution (`.cursor/rules/00-constitution.mdc`) s'applique à toute tâche.
- Le travail se fait en mode multi-agent selon le protocole décrit dans `.cursor/rules/10-multi-agent.mdc`.

## Rôles disponibles

| Agent | Rôle | Écrit du code |
|---|---|---|
| orchestrateur (agent principal) | découpe, délègue, arbitre, fusionne, rend compte | non, sauf la synthèse |
| analyste-produit | spécification fonctionnelle de l'incrément | non (docs uniquement) |
| architecte | contrat entre zones, états, actions, libellés | non (docs uniquement) |
| dev-serveur | règles métier, états, actions offertes, audit | oui, zone serveur |
| dev-interface | écrans et parcours | oui, zone interface |
| dev-integrations | vCenter, GitHub, IA, coffre, exécuteur, notifications, mode démonstration | oui, zone intégrations |
| testeur-e2e | tests de bout en bout et jeux de données | oui, zone tests |
| gardien-honnetete | contrôle des règles d'honnêteté de l'affichage | non (lecture seule) |
| gardien-securite | contrôle des secrets, de l'IA, des sorties réseau, des droits | non (lecture seule) |
| recetteur | recette fonctionnelle et non-régression | non (lecture et exécution des tests) |

## Où sont les échanges entre agents

Les sous-agents démarrent sans l'historique de la conversation. Tout ce qu'ils doivent savoir passe par des fichiers :

- `docs/produit/` : cahier fonctionnel, modèle, vocabulaire (prompts 01 et 02) ;
- `docs/architecture/` : architecture et zones de propriété (prompt 03) ;
- `docs/increments/IXX/` : `spec.md`, `contrat.md`, `rapport-*.md`, `synthese.md` pour chaque incrément.
- `docs/reference/` : référence historique (audit de la v0.24.0) : erreurs à ne pas reproduire. Ne pas reprendre l'architecture ni les références internes.
