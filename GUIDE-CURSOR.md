# Configurer Cursor pour Rackloom en multi-agent

## 1. Installer le kit dans le dépôt

Copier à la racine du dépôt :

```
AGENTS.md
.cursor/rules/00-constitution.mdc
.cursor/rules/10-multi-agent.mdc
.cursor/agents/*.md        (9 sous-agents)
.cursor/commands/increment.md
.cursor/commands/recette.md
.cursor/worktrees.json
prompts/
docs/increments/
```

Puis valider ces fichiers dans le dépôt (commit) : les worktrees sont créés à partir du dépôt, donc un fichier non commité n'existe pas pour les agents parallèles.

## 2. Vérifier que Cursor les voit

- Ouvrir l'écran de personnalisation (Settings, rubriques Rules, Subagents, Commands).
- Les deux règles doivent être en « Always ».
- Les 9 sous-agents doivent apparaître. Le champ `description` décide quand l'agent principal délègue : ne pas le raccourcir.
- Taper `/` dans le chat : `increment` et `recette` doivent apparaître.

## 3. Choisir les modèles

- Agent principal (orchestrateur) : le modèle le plus fort disponible (par exemple Fable 5.2), en mode Agent.
- Sous-agents : `model: inherit` par défaut, pour hériter du modèle principal. Pour réduire le coût, on peut mettre un modèle plus rapide sur `gardien-honnetete`, `gardien-securite` et `recetteur`.
- Les sous-agents en arrière-plan consomment chacun leurs jetons : quatre agents en phase 3, c'est environ quatre fois le coût d'un agent seul.

## 4. Deux niveaux de parallélisme

### Niveau 1 : dans un incrément (sous-agents)

Un seul agent principal, sur un seul worktree, lance `/increment IXX`. Il délègue à plusieurs sous-agents en même temps (phase 3 : dev-serveur, dev-interface, dev-integrations, testeur-e2e). Ils travaillent dans le même répertoire : les zones de propriété de `docs/architecture/zones.md` empêchent les conflits.

### Niveau 2 : entre incréments (agents dans des worktrees)

Dans la fenêtre des agents, ouvrir plusieurs agents, chacun en mode worktree, un par incrément indépendant :

- après I02 : trois agents, `/increment I03`, `/increment I04`, `/increment I05` ;
- après I09 : deux agents, `/increment I10`, `/increment I11`.

Chaque worktree est isolé. `.cursor/worktrees.json` prépare chacun (dépendances, environnement, données de démonstration) : le compléter après le prompt 03.

## 5. Déroulé type

1. Agent unique, branche principale : prompt 01, relire, valider. Prompt 02, valider. Prompt 03, valider, puis compléter `worktrees.json` et commiter.
2. Nouvel agent en worktree : `/increment I01`, puis `/recette I01`, puis fusion.
3. Idem pour I02.
4. Trois agents en parallèle pour I03, I04, I05. Recette de chacun, puis fusion dans l'ordre I03, I04, I05, en relançant les tests après chaque fusion.
5. I06 à I09 en séquence.
6. Deux agents en parallèle pour I10 et I11.

## 6. Bonnes pratiques

- Une phase à la fois : ne pas laisser l'orchestrateur sauter le point de contrôle de la phase 2.
- Relire `spec.md` et `contrat.md` avant la phase 3 : c'est le moment le moins cher pour corriger.
- Ne jamais fusionner un incrément « refusé » en recette.
- Si deux agents parallèles doivent modifier le même fichier partagé, c'est que les zones sont mal découpées : corriger `zones.md` plutôt que gérer le conflit à la main.
- Démarrer chaque incrément dans un nouvel agent : un contexte propre suit mieux les règles.
