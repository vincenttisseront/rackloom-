# Recette I01 — socle, connexion, rôles et journal d’audit

Date : 22 décembre 2026.  
Branche : `cursor/i01-socle-085d`.  
HEAD recetté : `62fbd0c`.  
Base : `main` à `a3194ab`.

Cette recette n’a corrigé aucun constat. Aucune fusion. I02 n’est pas lancé.

Elle remplace la recette du HEAD `9018e0d`. Les corrections des trois réserves majeures ont été faites avant cette passe, pas pendant.

GitHub Actions est désactivé sur le dépôt. L’absence de contrôles CI est attendue. Les preuves de cette recette sont les tests locaux du worktree. Une proposition de CI, non activée, est dans `docs/architecture/ci-proposee.md`.

## Verdict

**Accepté avec réserves.**

Les treize parcours Playwright CA1 à CA13 ont réussi, jusqu’au résultat final affiché. Les trois réserves majeures de `9018e0d` tiennent corrigées pour ce qui était demandé : source et date sur Premiers pas, filtre Période réellement appliqué, `/projets` selon le profil. Aucun constat bloquant. Deux constats majeurs nouveaux restent : Premiers pas dit « vérifié le » pour une lecture « réel non vérifié », et le membre de projet arrive sur un écran vide.

La pull request #137 reste ouverte, sans fusion.

## Trois réserves demandées

| # | Réserve | Résultat |
|---|---|---|
| 1 | Premiers pas : source et date de dernière vérification ; jamais « fait » ; état calculé côté serveur | Tenu pour la présence. Chaque étape porte source, date et « réel non vérifié ». `faite` reste faux. Reste le constat majeur 1 sur le mot « vérifié le ». |
| 2 | Filtre Période appliqué côté serveur, liste réellement changée, y compris période sans entrée | Tenu. « Hier » vide la liste et affiche « Aucune entrée ne correspond à ces filtres. » CA13 et relecture live. |
| 3 | `/projets` : sans rôle, administrateur, membre de projet | Tenu. Sans rôle : message catalogue. Administrateur : « Aucun projet n'existe ». Membre : « L'objet n'existe pas. » CA11 et relecture live. |

## Commandes de recette

| Commande | Résultat |
|---|---|
| pytest serveur | 63 réussis |
| pytest intégrations avec `.env` du worktree | 16 réussis |
| `pnpm test` et `pnpm typecheck` dans `interface/` | 34 réussis, types corrects |
| Playwright CA1–CA13 | 13 réussis |
| CA5 rejoué | code 0, worktree temporaire retiré |

Aucun test `skip`, `fixme` ou `xfail`.

## Constats corrigés

### 1. Premiers pas porte une source et une date

Ancien constat majeur. Chaque étape affiche une source lisible et la date de lecture. L’état est calculé côté serveur. Aucune étape n’est dite faite.

### 2. Le filtre Période change la liste

Ancien constat majeur. `GET /api/journal?periode=` applique Aujourd’hui, Hier, 7 derniers jours ou 30 derniers jours. Une période sans entrée affiche le message catalogue.

### 3. `/projets` selon le profil

Ancien constat majeur, d’abord lu dans le code. CA11 ouvre l’écran pour une personne sans rôle, un administrateur et un membre de projet. La personne sans rôle voit pourquoi elle ne voit rien et à qui s’adresser. L’administrateur voit l’état vide.

## Constats encore ouverts

Aucun constat bloquant.

### Majeurs

#### 1. Premiers pas dit « vérifié le » pour une lecture non vérifiée

- Où : `serveur/src/rackloom/premiers_pas.py`, `PremiersPas.vue`, `GET /api/premiers-pas`.
- Faux : chaque étape affiche par exemple « non configuré, vérifié le 22/12 à 15:03 », puis « réel non vérifié ». La lecture a une source et une date. Elle n’est pas une vérification réelle et récente.
- Zone : dev-serveur, puis dev-interface.
- Correction attendue : une lecture non vérifiée s’affiche comme une lecture, par exemple « lu le ». « vérifié le » reste réservé à une vérification réelle. Le niveau de preuve reste visible.

#### 2. Le membre de projet arrive sur un écran vide

- Où : connexion d’un membre de projet, `GET /api/session` (`destination` et `action_suivante` = « Référent »), `App.vue`.
- Faux : l’écran d’arrivée ne montre ni objet, ni qui doit agir, ni action suivante lisible. « Référent » est un libellé de rôle.
- Zone : dev-serveur, puis dev-interface.
- Correction attendue : après connexion, le membre voit un état lisible, qui doit agir, et une action suivante qui n’est pas le nom du rôle. En I01, aucun projet n’est visible.

### Mineurs

#### 3. Premiers pas répète niveau, dates et niveau de preuve

- Zone : dev-interface, et dev-serveur si la source d’écran doit suivre l’objet lu.

#### 4. `/projets` d’une personne sans rôle affiche l’objet Sans rôle

- Où : URL `/projets`, titre « Sans rôle ». Le message prévu est visible. `GET /api/projets` répond 404.
- Zone : dev-interface.
- Correction attendue : garder l’explication sans rôle, et distinguer l’objet demandé ou ramener à l’écran sans rôle.

#### 5. Filtre des secrets du journal inopérant

- Où : `serveur/src/rackloom/journal.py`.
- Zone : dev-serveur.

#### 6. Jetons CSRF anonymes ni expirés ni consommés

- Zone : dev-serveur.

#### 7. Écriture hors périmètre d’une personne sans rôle ou d’un membre de projet répond 403

- Zone : dev-serveur.

#### 8. `TRUNCATE` du journal non bloqué

- Zone : dev-serveur.

#### 9. Lecture anonyme du mode démonstration offre une action d’administration

- Zone : dev-serveur.

#### 10. CA3 ne balaie qu’une liste courte de libellés

- Zone : testeur-e2e.

#### 11. Le détail de journal du test n’exige pas le nom d’objet

- Zone : testeur-e2e.

#### 12. Un test serveur saute « échec de connexion »

- Zone : dev-serveur.

#### 13. La préparation Playwright avale les erreurs de schéma et de catalogue

- Zone : testeur-e2e.

#### 14. Identifiants d’opération OpenAPI dupliqués pour l’interdiction du journal

- Zone : dev-serveur.

#### 15. La liste du journal n’affiche pas le niveau de preuve

- Zone : dev-interface.

#### 16. Le journal attribue l’action à l’auditeur, même lu par l’administrateur

- Zone : dev-serveur.

#### 17. ISO et mise à jour d’appliance absentes comme non vérifiées

- Elles ne sont pas dites vérifiées. Elles ne sont pas non plus dites « non vérifié » là où on pourrait les chercher.
- Zone : dev-serveur, puis dev-interface.

#### 18. Le bouton de filtre du journal n’est pas une action offerte

- Zone : dev-serveur, puis dev-interface.

#### 19. Les tests d’écran figés lisent encore `MagasinFige`

- Zone : dev-interface.

#### 20. Plusieurs actions suivantes restent hors catalogue

- Zone : dev-serveur.

#### 21. Actions offertes répétées dans l’en-tête et sur l’écran

- Zone : dev-interface.

#### 22. L’écran Comptes affiche « non disponible » sans nommer la capacité

- Zone : dev-interface.

#### 23. `spec.md` ne nomme pas encore CA11, CA12 et CA13

- Les trois parcours existent et ont réussi. La spec figée s’arrête à CA10.
- Zone : orchestrateur.

## Critères d’acceptation

| CA | Test | Résultat recette |
|---|---|---|
| CA1 | premier compte, connexion, compte, rôle, journal | réussi |
| CA2 | chaque action produit une entrée lisible | réussi |
| CA3 | aucun code interne | réussi ; balayage encore court (constat 10) |
| CA4 | jamais « prête » | réussi |
| CA5 | worktree neuf préparé sans intervention | réussi, rejoué |
| CA6 | personne sans rôle informée | réussi |
| CA7 | mode démonstration marqué | réussi |
| CA8 | rôle inchangé sans preuve récente | réussi |
| CA9 | SSO et annuaire « non disponible » | réussi |
| CA10 | second amorçage séquentiel refusé | réussi |
| CA11 | `/projets` pour trois profils | réussi |
| CA12 | Premiers pas : source et date | réussi ; constat 1 sur « vérifié le » |
| CA13 | filtre Période du journal | réussi |

## Réel vérifié, simulé, non vérifié

| Capacité | Classement |
|---|---|
| Premier compte, connexion locale, déconnexion | Réel vérifié sur l’appliance de test. Pas une preuve ISO. |
| Premiers pas, source, date, jamais « prête », jamais « fait » | Réel vérifié. Libellé « vérifié le » : constat 1. |
| Comptes, rôles globaux, preuve récente | Réel vérifié. |
| Personne sans rôle | Réel vérifié. Message catalogue, y compris sur `/projets`. |
| `/projets` administrateur | Réel vérifié : état vide, création « non disponible ». |
| `/projets` membre de projet | Réel vérifié pour le refus serveur. Le rôle vient d’une fixture de test. Arrivée après connexion : constat 2. |
| Journal d’audit, filtre Période, ajout seul par l’API | Réel vérifié. `TRUNCATE` non bloqué. |
| Mode démonstration, bandeau | Réel vérifié. |
| Préparation de worktree | Réel vérifié par CA5 rejoué. |
| Secrets live hors Git | Réel vérifié. |
| Données `*.demo.invalid` | Simulé comme jeu de démonstration. |
| vCenter, GitHub, IA, projets I02, exécution | Non livré. Non vérifié. |
| SSO, annuaire | non disponible. Non vérifié. |
| ISO, premier démarrage, mise à jour d’appliance | Non vérifié. Non annoncé comme vérifié. |

## Suite

Les constats encore ouverts appartiennent à une phase de correction ultérieure, par zone propriétaire. Cette recette ne les applique pas. La pull request reste ouverte, sans fusion. I02 ne commence pas.
