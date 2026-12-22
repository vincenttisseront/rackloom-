# Recette I01 — socle, connexion, rôles et journal d’audit

Date : 22 décembre 2026.  
Branche : `cursor/i01-socle-085d`.  
HEAD recetté : `9018e0d`.  
Base : `main` à `a3194ab`.

Cette recette n’a corrigé aucun constat. Aucune fusion. I02 n’est pas lancé.

Elle remplace le verdict refusé du HEAD `02627fe`. Les corrections ont été faites avant cette passe, pas pendant.

## Verdict

**Accepté avec réserves.**

Les dix critères CA1 à CA10 ont un test Playwright, et les dix ont réussi sur l’appliance de test. Les huit corrections demandées tiennent. Aucun constat bloquant ne reste. Les réserves portent surtout sur le filtre « Période » du journal, offert et sans effet, et sur « Premiers pas », qui n’affiche ni source ni date.

La pull request #137 reste ouverte, sans fusion. Une fusion n’est pas faite ici.

## Preuves exigées

### Amorçage concurrent

- Tests serveur : deux tentatives et huit tentatives simultanées. Un seul succès, les autres en 409. Une personne, un administrateur, aucun compte partiel.
- Live, appliance neuve : huit `POST /api/amorcage` simultanés, chacun avec un jeton CSRF d’en-tête valide. Statuts : un 200 et sept 409. Un seul compte peut se connecter.

### CSRF

- Amorçage et connexion : cookie seul, jeton absent, jeton invalide → 403.
- Jeton d’en-tête valide → accepté.
- Écriture authentifiée : jeton absent → 403 ; jeton invalide → 403 ; jeton valide → accepté.
- La protection n’est pas désactivée. Le contrôle est côté serveur.

### Worktree propre

- CA5 rejoué pendant cette recette, pas seulement relu.
- `tests/e2e/test-results/ca5-preuve.json` : commande `bash compose/preparer-worktree.sh`, code 0, worktree temporaire sous `/tmp/rackloom-ca5-*`.
- Dépendances, coffre isolé, migrations, données de démonstration, secrets hors Git. Connexion de l’administrateur de démonstration jusqu’à « Premiers pas ».
- Worktree temporaire retiré. CA5 est classé réel vérifié.

## Constats corrigés

### 1. Amorçage concurrent sérialisé

Ancien constat bloquant. Un seul premier compte peut être créé sous requêtes simultanées. Les autres essais sont refusés sans créer d’administrateur.

### 2. `/sans-role` ne nie plus le rôle de l’administrateur

Ancien constat bloquant. `GET /api/sans-role` répond 404 « L'objet n'existe pas. » pour l’administrateur et l’auditeur. L’écran affiche ce refus. Le message sans rôle n’apparaît que pour une personne réellement sans rôle. Le serveur distingue les rôles globaux et les rôles de projet.

### 3. CSRF anonyme : le cookie seul ne suffit plus

Ancien constat majeur. Toute écriture anonyme exige l’en-tête CSRF lié au contexte attendu.

### 4. Secrets de démonstration figés retirés du dépôt

Ancien constat majeur. Les mots de passe figés ne sont plus versionnés. Les secrets live restent hors Git. Aucun secret réel n’a été trouvé dans les fichiers suivis.

### 5. `/projets` n’est plus « Premiers pas »

Ancien constat majeur, pour l’administrateur. L’écran dit « Aucun projet n'existe » et que la création est « non disponible ».

### 6. CA2 affirme le refus serveur

L’auditeur qui lit les comptes reçoit 404. Une écriture sans droit répond 403, avec motif lisible et entrée « action refusée ». Après désactivation du mode démonstration, le bandeau disparaît, y compris après rechargement.

### 7. Tests d’intégrations isolés du `.env` du worktree

Ancien constat mineur 18. Avec le `.env` du worktree, 16 tests réussissent.

### 8. Action suivante du 404 hors périmètre

Le refus « L'objet n'existe pas. » renvoie désormais l’action suivante du catalogue : « Revenir à un écran de son périmètre. »

## Constats encore ouverts

Aucun constat bloquant.

### Majeurs

#### 1. « Premiers pas » affiche des niveaux sans source ni date

- Où : `serveur/src/rackloom/premiers_pas.py`, `PremiersPas.vue`, `GET /api/premiers-pas`.
- Faux : chaque étape montre « non configuré » ou « Aucun projet n'existe », sans source ni date visibles. L’API renvoie `source` et `date` nuls.
- Zone : dev-serveur, puis dev-interface.
- Correction attendue : chaque niveau porte une source lisible, une date et le niveau de preuve.

#### 2. Le filtre « Période » du journal ne change pas la liste

- Où : `champs_filtres_journal` offre `periode` ; `GET /api/journal` n’applique pas ce paramètre.
- Faux : une période saisie laisse la même liste.
- Zone : dev-serveur, puis dev-interface.
- Correction attendue : une période saisie restreint la liste, ou le champ n’est pas offert.

#### 3. `/projets` d’une personne sans rôle peut encore montrer le message sans rôle

- Où : `interface/src/App.vue`, `montrerSansRole`.
- Faux : pour une destination « sans rôle », l’écran Sans rôle peut encore se monter sous `/projets`, à côté du refus de l’objet Projets.
- Zone : dev-interface.
- Correction attendue : `/projets` n’affiche que l’objet Projets ou le refus de cet objet. Le message sans rôle reste sur l’écran sans rôle.
- Preuve : code lu. Le gardien d’honnêteté n’a pas rouvert cet écran après le remplacement des comptes. CA6 a réussi : le message sans rôle reste visible pour cette personne.

### Mineurs

#### 4. Filtre des secrets du journal inopérant

- Où : `serveur/src/rackloom/journal.py`.
- Zone : dev-serveur.
- Correction attendue : refuser l’ajout si le détail, l’objet ou le nom porte une valeur secrète. Aucune fuite n’a été observée dans les entrées actuelles.

#### 5. Jetons CSRF anonymes ni expirés ni consommés

- Où : `sessions.py` (`csrf_anonyme_valide`).
- Zone : dev-serveur.
- Correction attendue : durée courte, consommation ou invalidation après usage.

#### 6. Écriture hors périmètre d’une personne sans rôle répond 403

- Où : `POST /api/comptes` et écritures de rôles.
- Zone : dev-serveur.
- Correction attendue : hors périmètre, y compris à l’écriture, l’objet n’existe pas. Le 403 reste au cas « dans le périmètre, sans le droit ». L’auditeur en écriture reste un refus explicite.

#### 7. `TRUNCATE` du journal non bloqué

- Où : migration `0001_socle.py`.
- Zone : dev-serveur.
- Correction attendue : interdire aussi `TRUNCATE`.

#### 8. Lecture anonyme du mode démonstration offre une action d’administration

- Où : `GET /api/demonstration`.
- Zone : dev-serveur.
- Correction attendue : ces actions ne sont renvoyées qu’à un administrateur authentifié. Le bandeau reste lisible avant connexion.

#### 9. CA3 ne balaie qu’une liste courte de libellés

- Où : `tests/e2e/outils/honnetete.ts`.
- Zone : testeur-e2e.

#### 10. Le détail de journal du test n’exige pas le nom d’objet

- Où : `affirmerEntreeJournal`.
- Zone : testeur-e2e.

#### 11. Un test serveur saute « échec de connexion »

- Où : `serveur/tests/test_parcours.py`. CA2 lit bien cette entrée.
- Zone : dev-serveur.

#### 12. La préparation Playwright avale les erreurs de schéma et de catalogue

- Où : `tests/e2e/outils/preparation-globale.ts`.
- Zone : testeur-e2e.

#### 13. Identifiants d’opération OpenAPI dupliqués pour l’interdiction du journal

- Où : `serveur/src/rackloom/api.py`.
- Zone : dev-serveur.

#### 14. La liste du journal n’affiche pas le niveau de preuve

- Où : `Journal.vue`, liste. Le détail l’affiche.
- Zone : dev-interface.

#### 15. Le journal attribue l’action à l’auditeur, même lu par l’administrateur

- Zone : dev-serveur.
- Correction attendue : qui doit agir est la personne autorisée qui lit.

#### 16. ISO et mise à jour d’appliance absentes comme non vérifiées

- Faux : ces capacités ne sont pas dites vérifiées. Elles ne sont pas non plus dites « non vérifié » ou « non disponible » là où le contrat I01 demande de les montrer.
- Zone : dev-serveur, puis dev-interface.

#### 17. Le bouton de filtre du journal n’est pas une action offerte

- Où : `Journal.vue`. Le bouton reprend le libellé « Journal d’audit ».
- Zone : dev-serveur, puis dev-interface.

#### 18. Les tests d’écran figés lisent encore `MagasinFige`

- Où : `interface/src/tests/ecrans.spec.ts`. Les secrets figés ont disparu. D’autres tests montent les composants.
- Zone : dev-interface.

#### 19. Plusieurs actions suivantes restent hors catalogue

- Où : `api.py`, `comptes.py`, `demonstration.py`. Le 404 hors périmètre est désormais dans le catalogue.
- Zone : dev-serveur.

#### 20. Actions offertes répétées dans l’en-tête et sur l’écran

- Zone : dev-interface.

## Critères d’acceptation

| CA | Test | Résultat recette |
|---|---|---|
| CA1 | premier compte, connexion, compte, rôle, journal | réussi |
| CA2 | chaque action produit une entrée lisible | réussi ; bandeau disparu après désactivation |
| CA3 | aucun code interne | réussi ; balayage de catalogue encore court (constat 9) |
| CA4 | jamais « prête » | réussi |
| CA5 | worktree neuf préparé sans intervention | réussi, rejoué, preuve conservée hors Git |
| CA6 | personne sans rôle informée | réussi |
| CA7 | mode démonstration marqué, jamais « prête » | réussi |
| CA8 | rôle inchangé sans preuve récente | réussi |
| CA9 | SSO et annuaire « non disponible » | réussi |
| CA10 | second amorçage séquentiel refusé | réussi ; la course concurrente est prouvée à part |

Aucun test `skip`, `fixme` ou `xfail`.

## Réel vérifié, simulé, non vérifié

| Capacité | Classement |
|---|---|
| Premier compte, connexion locale, déconnexion | Réel vérifié sur l’appliance de test. Pas une preuve ISO. |
| Amorçage concurrent unique | Réel vérifié : pytest 2 et 8 tentatives, et 8 essais live. |
| CSRF cookie, jeton absent, jeton invalide, jeton valide | Réel vérifié. |
| Premiers pas, jamais « prête » | Réel vérifié pour les manques. Source et date non affichées (constat 1). |
| Comptes, rôles globaux, preuve récente | Réel vérifié. |
| Personne sans rôle | Réel vérifié par CA6. `/sans-role` administrateur : refus serveur. |
| `/projets` administrateur | Réel vérifié : état vide, création « non disponible ». |
| Journal d’audit, ajout seul par l’API, `UPDATE`/`DELETE` | Réel vérifié. `TRUNCATE` non bloqué. Filtre période inopérant. |
| Mode démonstration, bandeau | Réel vérifié, y compris la disparition après désactivation. |
| Préparation de worktree | Réel vérifié par CA5 rejoué. |
| Secrets live hors Git | Réel vérifié. |
| Données `*.demo.invalid` | Simulé comme jeu de démonstration. |
| vCenter, GitHub, IA, projets, exécution | Non livré. Non vérifié. Affiché « non disponible » ou manque. |
| SSO, annuaire | non disponible. Non vérifié. |
| ISO, premier démarrage, mise à jour d’appliance | Non vérifié. Non annoncé comme vérifié. |

## Commandes de recette

| Commande | Résultat |
|---|---|
| pytest serveur | 58 réussis |
| pytest intégrations avec `.env` du worktree | 16 réussis |
| `pnpm test` et `pnpm typecheck` dans `interface/` | 23 réussis, types corrects |
| Playwright CA1–CA10 | 10 réussis |
| Amorçage live, 8 essais simultanés | 1 succès, 7 refus |
| CSRF live | cookie, absent, invalide refusés ; jeton valide accepté |
| CA5 rejoué | code 0, worktree temporaire retiré |

## Suite

Les constats encore ouverts appartiennent à une phase de correction ultérieure, par zone propriétaire. Cette recette ne les applique pas. La pull request reste ouverte, sans fusion. I02 ne commence pas.
