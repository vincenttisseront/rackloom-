# Recette I01 — socle, connexion, rôles et journal d’audit

Date : 22 décembre 2026.  
Branche : `cursor/i01-socle-085d`.  
HEAD recetté : `02627fe`.  
Base : `main` à `a3194ab`.

Cette recette n’a corrigé aucun constat. Aucune fusion. I02 n’est pas lancé.

## Verdict

**Refusé.**

Les dix critères CA1 à CA10 ont un test Playwright, et les dix ont réussi sur l’appliance de test. Deux constats bloquants tiennent encore : l’amorçage concurrent peut créer plusieurs administrateurs, et `/sans-role` dit à l’administrateur qu’il n’a aucun rôle. Un incrément refusé ne se fusionne pas.

## Constats bloquants

### 1. Amorçage concurrent non sérialisé

- Où : `serveur/src/rackloom/comptes.py` (`creer_premier_compte`), `POST /api/amorcage`.
- Faux : le contrôle « déjà amorcée » n’est pas atomique. Huit `POST /api/amorcage` concurrents, sur la base de test, ont créé huit administrateurs. Le second amorçage séquentiel est refusé (409). CA10 ne couvre que ce cas séquentiel.
- Zone : dev-serveur.
- Correction attendue : un seul premier compte peut être créé, y compris sous requêtes simultanées. Tout autre essai est refusé sans créer d’administrateur.

### 2. `/sans-role` nie le rôle de l’administrateur

- Où : `GET /api/sans-role`, écran `/sans-role`, session Admin Test Socle.
- Faux : l’en-tête dit « Administrateur de plateforme ». Le corps dit « Vous n’avez encore aucun rôle ». `GET /api/sans-role` renvoie le message sans rôle pour toute session, sans vérifier l’absence de rôle.
- Zone : dev-serveur, puis dev-interface.
- Correction attendue : l’écran sans rôle n’existe que pour une personne réellement sans rôle. Pour l’administrateur, l’objet n’existe pas, ou l’écran de son rôle s’affiche.

## Constats majeurs

### 3. CSRF anonyme accepté depuis le cookie seul

- Où : `serveur/src/rackloom/api.py` (`_exiger_csrf_anonyme`).
- Faux : l’amorçage et la connexion acceptent le jeton CSRF depuis l’en-tête ou depuis le cookie. Un amorçage avec le cookie seul, sans en-tête, a réussi. Les écritures de session exigent déjà l’en-tête.
- Zone : dev-serveur.
- Correction attendue : toute écriture exige l’en-tête CSRF. Le cookie seul ne suffit plus.

### 4. Secrets de démonstration figés dans le dépôt

- Où : `interface/src/echange/fige/magasin.ts`, importé par `client.ts`, servi par Vite.
- Faux : des mots de passe de démonstration du magasin figé sont versionnés et lisibles depuis l’origine de l’interface. Ce ne sont pas les secrets live générés hors Git.
- Zone : dev-interface.
- Correction attendue : retirer ces secrets du dépôt et du module servi.

### 5. `/projets` recycle « Premiers pas » et retire « non disponible »

- Où : `interface/src/ecrans/Projets.vue`, `lireProjets` qui appelle `lirePremiersPas`, chemin `/projets`.
- Faux : l’URL parle de projets. L’écran titre « Premiers pas ». « non disponible » disparaît pour vCenter, GitHub, IA et création de projet. La page montre le résultat d’un autre objet.
- Zone : dev-interface.
- Correction attendue : s’il n’y a pas d’entrée Projets, le chemin n’ouvre pas un autre écran. Si un écran Projets existe, il dit qu’aucun projet n’existe et que la création est « non disponible ».

### 6. « Premiers pas » affiche des niveaux sans source ni date

- Où : `serveur/src/rackloom/premiers_pas.py` (`source: None`), `PremiersPas.vue`.
- Faux : chaque étape montre « non configuré » ou « Aucun projet n’existe », sans source ni date de lecture visibles. Le serveur renvoie une date, l’écran ne l’affiche pas, et la source est vide.
- Zone : dev-serveur, puis dev-interface.
- Correction attendue : chaque niveau porte une source lisible, une date et le niveau de preuve.

### 7. Le filtre « Période » du journal ne change pas la liste

- Où : `champs_filtres_journal` offre `periode` ; `GET /api/journal` n’accepte pas ce paramètre.
- Faux : le champ est offert. Une période « hier » a laissé 59 lignes avant et après.
- Zone : dev-serveur, puis dev-interface.
- Correction attendue : une période saisie restreint la liste, ou le champ n’est pas offert.

### 8. Les tests d’écran n’exercent pas l’interface branchée au serveur

- Où : `interface/src/tests/ecrans.spec.ts`.
- Faux : cinq cas sur six lisent `MagasinFige`.
- Zone : dev-interface.
- Correction attendue : tests d’écran sur les composants, libellés lus dans le catalogue ou la réponse serveur.

### 9. CA2 accepte un refus d’écriture sans le motif serveur

- Où : `tests/e2e/ca02-journal-chaque-action.spec.ts`.
- Faux : l’écran passe si « action refusée », « administrateur de plateforme » ou « n’existe pas » apparaît. L’entrée de journal est ensuite vérifiée.
- Zone : testeur-e2e.
- Correction attendue : affirmer le motif lisible renvoyé par le serveur, puis l’entrée de journal.

## Constats mineurs

### 10. Filtre des secrets du journal inopérant

- Où : `serveur/src/rackloom/journal.py`, boucle `SECRETS_INTERDITS` réduite à `pass`.
- Faux : le contrôle n’empêche pas l’écriture d’un secret. Aucune fuite n’a été observée dans les entrées actuelles.
- Zone : dev-serveur.
- Correction attendue : refuser l’ajout si le détail, l’objet ou le nom porte une valeur secrète.

### 11. Jetons CSRF anonymes ni expirés ni consommés

- Où : `sessions.py` (`csrf_anonyme_valide`).
- Faux : tout jeton déjà émis reste valide. Chaque accueil sans session en ajoute un.
- Zone : dev-serveur.
- Correction attendue : durée courte, consommation ou invalidation après usage.

### 12. Écriture hors périmètre d’une personne sans rôle répond 403

- Où : `POST /api/comptes` et écritures de rôles.
- Faux : la lecture hors périmètre répond 404. L’écriture répond 403, ce qui révèle l’objet d’administration.
- Zone : dev-serveur.
- Correction attendue : hors périmètre, y compris à l’écriture, l’objet n’existe pas. Le 403 reste au cas « dans le périmètre, sans le droit ».

### 13. `TRUNCATE` du journal non bloqué

- Où : migration `0001_socle.py`.
- Faux : le trigger bloque `UPDATE` et `DELETE`. `TRUNCATE journal_entree` réussit sur la base de test.
- Zone : dev-serveur.
- Correction attendue : interdire aussi `TRUNCATE`.

### 14. Lecture anonyme du mode démonstration offre une action d’administration

- Où : `GET /api/demonstration`.
- Faux : sans session, la lecture renvoie l’action d’activation ou de désactivation. L’écriture reste refusée.
- Zone : dev-serveur.
- Correction attendue : ces actions ne sont renvoyées qu’à un administrateur authentifié. Le bandeau reste lisible avant connexion.

### 15. CA3 ne balaie qu’une liste courte de libellés

- Où : `tests/e2e/outils/honnetete.ts`.
- Zone : testeur-e2e.
- Correction attendue : tout libellé d’état, de rôle ou d’action visible appartient au catalogue.

### 16. Le détail de journal du test n’exige pas le nom d’objet

- Où : `affirmerEntreeJournal` dans `tests/e2e/outils/parcours.ts`.
- Zone : testeur-e2e.
- Correction attendue : affirmer date, personne, action et objet.

### 17. Un test serveur saute « échec de connexion »

- Où : `serveur/tests/test_parcours.py`, `test_journal_enregistre_retrait_role_compte_et_demonstration`.
- Zone : dev-serveur.
- Correction attendue : retirer le `continue`, ou s’appuyer sur un test qui lit vraiment cette entrée.

### 18. Tests d’intégrations dépendants de l’environnement du worktree

- Où : `integrations/tests/test_demarrage.py`.
- Faux : avec `.env` du worktree, 15 réussis et 1 échec. Sans ces variables, 16 réussis.
- Zone : dev-integrations.
- Correction attendue : le test isole coffre, clés et état de démonstration même si `RACKLOOM_COFFRE` est déjà défini.

### 19. La préparation Playwright avale les erreurs de schéma et de catalogue

- Où : `tests/e2e/outils/preparation-globale.ts`.
- Zone : testeur-e2e.
- Correction attendue : un schéma ou un catalogue absent fait échouer la préparation.

### 20. Identifiants d’opération OpenAPI dupliqués pour l’interdiction du journal

- Où : `serveur/src/rackloom/api.py`. Avertissement au démarrage. `contrat/echange/openapi.json` a été réécrit dans le worktree, non commité.
- Zone : dev-serveur.
- Correction attendue : un identifiant d’opération distinct par méthode interdite.

### 21. La liste du journal n’affiche pas le niveau de preuve

- Où : `Journal.vue`, liste. Le détail l’affiche.
- Zone : dev-interface.
- Correction attendue : chaque ligne montre son niveau de preuve.

### 22. Le journal attribue l’action à l’auditeur, même lu par l’administrateur

- Où : réponse journal, « qui doit agir ».
- Zone : dev-serveur.
- Correction attendue : qui doit agir est la personne autorisée qui lit.

### 23. ISO et mise à jour d’appliance absentes comme non vérifiées

- Où : écrans I01, y compris « Premiers pas ».
- Faux : ces capacités ne sont pas dites vérifiées. Elles ne sont pas non plus dites « non disponible » ou « non vérifié » là où le contrat I01 demande de les montrer.
- Zone : dev-serveur, puis dev-interface.
- Correction attendue : là où elles pourraient être cherchées, l’écran dit « non vérifié » ou « non disponible ».

### 24. Le bouton de filtre du journal n’est pas une action offerte

- Où : `Journal.vue`. Le bouton reprend le libellé « Journal d’audit ».
- Zone : dev-serveur, puis dev-interface.
- Correction attendue : le serveur offre l’action de filtre. L’écran n’ajoute pas de bouton.

## Critères d’acceptation

| CA | Test | Résultat recette |
|---|---|---|
| CA1 | premier compte, connexion, compte, rôle, journal | réussi |
| CA2 | chaque action produit une entrée lisible | réussi, assertion d’écran trop large (constat 9) |
| CA3 | aucun code interne | réussi |
| CA4 | jamais « prête » | réussi |
| CA5 | worktree neuf préparé sans intervention | réussi |
| CA6 | personne sans rôle informée | réussi |
| CA7 | mode démonstration marqué, jamais « prête » | réussi |
| CA8 | rôle inchangé sans preuve récente | réussi |
| CA9 | SSO et annuaire « non disponible » | réussi |
| CA10 | second amorçage séquentiel refusé | réussi ; la course concurrente n’est pas couverte (constat 1) |

Aucun test `skip`, `fixme` ou `xfail`.

## Réel vérifié, réel non vérifié, simulé

| Capacité | Classement |
|---|---|
| Premier compte, connexion locale, déconnexion | Réel vérifié sur l’appliance de test. Pas une preuve ISO. |
| Premiers pas, jamais « prête » | Réel vérifié sur le parcours nominal. Source et date des niveaux non affichées (constat 6). |
| Comptes, rôles globaux, preuve récente | Réel vérifié. |
| Personne sans rôle | Réel vérifié pour cette personne. `/sans-role` ment à l’administrateur (constat 2). |
| Journal d’audit, ajout seul par l’API, `UPDATE`/`DELETE` | Réel vérifié. `TRUNCATE` non bloqué (constat 13). Filtre période inopérant (constat 7). |
| Catalogue et actions offertes | Réel vérifié sur le parcours nominal. `/projets` non conforme (constat 5). |
| Mode démonstration, bandeau | Réel vérifié. |
| Préparation de worktree | Réel vérifié par CA5. |
| Données `*.demo.invalid` | Simulé comme jeu de démonstration. |
| Secrets live hors Git | Réel vérifié. Secrets figés du dépôt : constat 4. |
| vCenter, GitHub, IA, projets, exécution | Non livré. Non vérifié. Affiché « non disponible » ou manque sur Premiers pas. |
| SSO, annuaire | non disponible. Non vérifié. |
| ISO, premier démarrage, mise à jour d’appliance | Non vérifié. Non annoncé comme vérifié. |

## Commandes de recette

| Commande | Résultat |
|---|---|
| pytest serveur | 36 réussis |
| pytest intégrations avec `.env` du worktree | 15 réussis, 1 échec |
| pytest intégrations sans variables du worktree | 16 réussis |
| `pnpm test` et `pnpm typecheck` dans `interface/` | 11 réussis, types corrects |
| Playwright CA1–CA10 sans URL héritée | 10 réussis |

## Suite

Les corrections appartiennent à la phase 5 de `/increment I01`, par zone propriétaire. Cette recette ne les applique pas. La pull request reste ouverte, sans fusion. I02 ne commence pas.
