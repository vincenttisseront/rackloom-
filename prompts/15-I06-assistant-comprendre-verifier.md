# Incrément I06 : assistant « Déployer une application », comprendre, vérifier, compléter

**Mode :** multi-agent (`/increment I06`)
**Dépend de :** I03, I04, I05
**Parallélisable avec :** aucun
**Worktree :** `i06-assistant`

## Point d'entrée

Un bouton principal « Déployer une application », sur l'accueil et dans chaque projet.

## Parcours

Étape 1, comprendre :
- l'utilisateur écrit sa demande en langage naturel, ou choisit le formulaire sans IA ;
- Rackloom affiche une reformulation et un dossier : projet, environnement, application, version, machine, moment souhaité ;
- chaque valeur affiche son origine : saisie par vous, connue de Rackloom, proposée par l'assistant (à confirmer), manquante ;
- plusieurs correspondances donnent lieu à un choix, jamais à une sélection silencieuse.

Étape 2, vérifier : une grille de contrôles : projet actif, environnement, machine autorisée dans cet environnement, observation récente de la machine, accès valide, dépôt accessible, version identifiée, forme supportée, fenêtre et absence de gel, approbateur disponible, instantané possible, contrôles après déploiement définis. Chaque contrôle a un état (validé, à confirmer, à compléter, bloquant, non disponible, non vérifié, simulé), une action suivante et la personne qui peut la réaliser.

Étape 3, compléter : seulement les questions encore ouvertes, une par une. Le dossier peut être enregistré en brouillon et repris.

## Règles

- L'assistant ne propose aucune valeur technique absente d'une source vérifiée. Le serveur rejette toute suggestion non conforme, sans bloquer le parcours.
- Une phrase contenant un secret est refusée avant envoi à l'IA, avec une explication.
- IA indisponible : un bandeau l'indique et le formulaire suffit.
- Chaque suggestion appliquée ou écartée entre au journal.
- Aucune étape ne parle de création de machine.

## Critères d'acceptation

- CA1 Une phrase simple mène à un dossier complet sans formulaire technique.
- CA2 Le même dossier est atteignable sans IA.
- CA3 Deux machines correspondantes imposent un choix explicite.
- CA4 Une suggestion contenant une valeur technique inventée est rejetée et journalisée.
- CA5 Une phrase contenant un secret n'atteint jamais l'IA.
- CA6 Un brouillon interrompu se reprend à l'identique.

## Répartition multi-agent

| Phase | Agent | Tâche |
|---|---|---|
| 1 | analyste-produit | spec.md : trois étapes, questions, états des contrôles |
| 1 | architecte | contrat.md : dossier, origine des valeurs, grille de contrôles, revalidation |
| 3 | dev-serveur | dossier, calcul de la grille, revalidation des suggestions, brouillon, journal |
| 3 | dev-integrations | connecteur IA (besoin métier seul), filtre des secrets, bandeau d'indisponibilité |
| 3 | dev-interface | assistant pas à pas, reformulation, origine des valeurs, questions une par une |
| 3 | testeur-e2e | CA1 à CA6, avec IA réelle simulée et IA absente |
| 4 | gardien-securite, gardien-honnetete, recetteur | vérification en parallèle |
