# Incrément I01 : socle, connexion, rôles et journal d'audit

**Mode :** multi-agent (`/increment I01`)
**Dépend de :** prompt 03 validé, A1b validée. Pile : Python 3.12, FastAPI, Vue 3 + TypeScript, PostgreSQL locale, Alembic, Playwright, services système en production, Docker Compose seulement en développement et worktrees.
**Parallélisable avec :** aucun (fondation)
**Worktree :** `i01-socle`

## Parcours

1. Sur une appliance neuve, la première personne crée le compte administrateur de plateforme avec une preuve d'identité.
2. L'administrateur se connecte et arrive sur « Premiers pas », qui liste ce qui manque réellement : connecter vCenter, connecter GitHub, connecter l'IA (facultatif), créer un premier projet.
3. L'administrateur crée des comptes locaux et attribue des rôles globaux ou par projet. Attribuer ou retirer un rôle exige une preuve d'identité récente.
4. Un auditeur consulte le journal d'audit.

## Règles

- « Premiers pas » ne dit jamais que l'appliance est prête tant qu'aucun projet n'existe.
- Une personne sans rôle voit pourquoi elle ne voit rien et à qui s'adresser.
- Le journal existe dès cet incrément : ajout seul, filtrable par projet, personne, action et période, noms et libellés lisibles, périmètre visible affiché.
- Le catalogue unique des libellés et le calcul des actions offertes sont posés dès maintenant.
- Le mode démonstration est activable et visible en permanence lorsqu'il est actif.

## Critères d'acceptation

- CA1 Un test traverse : premier compte, connexion, création d'un compte, attribution d'un rôle, lecture du journal par un auditeur.
- CA2 Chaque action de l'incrément produit une entrée de journal lisible.
- CA3 Aucun code interne n'est visible à l'écran.
- CA4 Sans projet, aucun écran ne dit « prête ».
- CA5 Un nouveau worktree se prépare sans intervention manuelle, avec dépendances et données de démonstration.

## Répartition multi-agent

| Phase | Agent | Tâche |
|---|---|---|
| 1 | analyste-produit | spec.md |
| 1 | architecte | contrat.md : comptes, rôles, journal, catalogue des libellés, actions offertes |
| 3 | dev-serveur | comptes, rôles, preuve d'identité, journal, catalogue des libellés, actions offertes |
| 3 | dev-interface | premier compte, connexion, Premiers pas, comptes et rôles, journal |
| 3 | dev-integrations | interrupteur du mode démonstration et marquage « simulé » commun |
| 3 | testeur-e2e | CA1 à CA5 |
| 4 | gardien-honnetete, gardien-securite, recetteur | vérification en parallèle |
