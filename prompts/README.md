# Prompts de construction de Rackloom

Chaque prompt est prévu pour le mode multi-agent : l'agent principal orchestre, les sous-agents de `.cursor/agents/` réalisent.

## Ordre et parallélisme

```
01 vision ─► 02 modèle ─► 03 architecture
                                 │
                                 ▼
                           I01 socle ─► I02 projets
                                              │
                         ┌────────────────────┼────────────────────┐
                         ▼                    ▼                    ▼
                    I03 vCenter          I04 GitHub          I05 accès
                         └────────────────────┼────────────────────┘
                                              ▼
                     I06 assistant ─► I07 plan ─► I08 approbation ─► I09 exécution
                                                                            │
                                                              ┌─────────────┴─────────────┐
                                                              ▼                           ▼
                                                     I10 retour arrière          I11 pilotage
```

- 01, 02, 03 : un seul agent sur la branche principale. Validation humaine après chacun.
- I03, I04, I05 : trois agents en parallèle, chacun dans son worktree.
- I10, I11 : deux agents en parallèle, chacun dans son worktree.
- Après chaque incrément : `/recette IXX`, puis fusion.

## Fichiers

| Fichier | Contenu |
|---|---|
| 01-vision-perimetre.md | cahier fonctionnel du premier lot |
| 02-modele-fonctionnel.md | notions, cycles de vie, droits, vocabulaire |
| 03-architecture.md | architecture, zones de propriété, préparation des worktrees |
| 10-I01-socle.md | comptes, rôles, journal, Premiers pas |
| 11-I02-projets.md | projets, environnements, ressources autorisées |
| 12-I03-vcenter.md | connexion vCenter et inventaire |
| 13-I04-github.md | connexion GitHub et applications |
| 14-I05-acces-coffre.md | accès aux machines et coffre |
| 15-I06-assistant-comprendre-verifier.md | assistant : comprendre, vérifier, compléter |
| 16-I07-plan-simulation.md | plan, simulation à blanc, instantané |
| 17-I08-approbation.md | soumission et approbation |
| 18-I09-execution.md | exécution et résultat honnête |
| 19-I10-retour-arriere-etat.md | retour arrière et état du déploiement |
| 20-I11-suivi-pilotage.md | accueil, notifications, intégrations, pilotage |
| 90-recette.md | recette multi-agent |
