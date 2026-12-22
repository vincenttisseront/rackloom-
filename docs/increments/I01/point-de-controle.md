# Point de contrôle I01

Phase 2. Orchestrateur. Spec et contrat figés pour la phase 3.

## Décisions

- Q-I01-1 : pas de secret d’amorçage distinct. La première personne choisit le secret de connexion, le confirme et valide.
- Q-I01-2 : preuve récente = resaisie du secret au moment de l’action.
- Q-I01-3 : I01 livre les rôles globaux. Rôles par projet au catalogue seulement. CA1 attribue l’auditeur global.
- Q-I01-4 : retrait de compte avec preuve récente, sans effacement, dernier administrateur protégé.
- Q-I01-5 : CA1 à CA4 sur appliance neuve. CA5 sur worktree avec comptes de démonstration, sans projets.
- Q-I01-6 : session expirée après 30 minutes d’inactivité, politique serveur.
- Q-I01-7 : la lecture du journal n’entre pas au journal.
- Bandeau : visible sur tous les écrans, y compris la connexion, dès que le mode démonstration est actif.

## Zones ajoutées pour I01

- `compose/` : orchestrateur, après la phase 3, pour Docker Compose de développement et de worktree.
- `.cursor/worktrees.json` : orchestrateur, lorsque CA5 peut devenir vrai.

Les agents de réalisation ne modifient ni `docs/`, ni `compose/`, ni `.cursor/worktrees.json`.

## Hors périmètre rappelé

vCenter, GitHub, IA, déploiement, I02. Aucune ISO ni mise à jour annoncée comme vérifiée.
