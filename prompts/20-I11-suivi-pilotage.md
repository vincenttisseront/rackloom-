# Incrément I11 : accueil, notifications, intégrations et pilotage minimal

**Mode :** multi-agent (`/increment I11`)
**Dépend de :** I09
**Parallélisable avec :** I10, chacun dans son worktree
**Worktree :** `i11-pilotage`

## Contenu

1. Accueil : une seule liste « À moi d'agir » (à compléter, à approuver, bloquées, en échec) et une liste « En attente d'une autre personne ».
2. Notifications par e-mail, puis Teams et Slack : objet, événement, action attendue, personne concernée, lien direct. Un canal non vérifié en conditions réelles est affiché comme tel.
3. Tableau de bord minimal : demandes réussies, simulées et en échec séparées ; délai entre demande et service vérifié ; écarts réels ; intégrations non opérationnelles.
4. Écran unique des intégrations : vCenter, GitHub, IA, notifications, relais de sortie, avec niveau et limites.

## Critères d'acceptation

- CA1 Les chiffres du tableau de bord se recalculent à l'identique depuis les pages de détail.
- CA2 Aucune notification ne qualifie de réussite un résultat simulé.
- CA3 Chaque intégration affiche son niveau réel et ses limites.
- CA4 Une demande n'apparaît que dans la liste de la personne qui doit agir.

## Répartition multi-agent

| Phase | Agent | Tâche |
|---|---|---|
| 1 | analyste-produit | spec.md |
| 1 | architecte | contrat.md : listes, indicateurs, notifications, écran des intégrations |
| 3 | dev-serveur | listes « à moi d'agir », indicateurs, règles de notification |
| 3 | dev-integrations | canaux de notification, niveaux des intégrations |
| 3 | dev-interface | accueil, tableau de bord, écran des intégrations |
| 3 | testeur-e2e | CA1 à CA4 |
| 4 | gardien-honnetete (prioritaire), gardien-securite, recetteur | vérification en parallèle |
