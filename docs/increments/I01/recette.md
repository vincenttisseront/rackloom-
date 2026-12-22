# Recette I01 — socle, connexion, rôles et journal d’audit

Date : 22 décembre 2026.  
Branche : `cursor/i01-socle-085d`.  
HEAD recetté : `151dd54`.  
Base : `main` à `a3194ab`.

Cette recette n’a corrigé aucun constat. Aucune fusion. I02 n’est pas lancé.

Elle remplace la recette du HEAD `62fbd0c`. Les deux constats majeurs ont été corrigés avant cette passe, pas pendant.

GitHub Actions est désactivé sur le dépôt. L’absence de contrôles CI est attendue. Les preuves sont les tests locaux du worktree. Une proposition de CI, non activée, est dans `docs/architecture/ci-proposee.md`.

## Verdict

**Accepté avec réserves.**

Aucun constat bloquant. Aucun constat majeur restant. Les deux majeurs de `62fbd0c` tiennent corrigés. Les réserves encore ouvertes sont mineures ; elles sont inscrites dans `docs/increments/I01/reserves.md`.

La pull request #137 reste ouverte, sans fusion. La fusion n’est autorisée qu’après cette recette sans bloquant ni majeur, et seulement lorsque le coordinateur la demandera.

## Deux majeurs demandés

| # | Majeur | Résultat |
|---|---|---|
| 1 | Libellé de date selon le niveau de preuve | Tenu. En I01, Premiers pas affiche « Relevé le … (non vérifié) », jamais « Vérifié le ». Aucune étape n’est dite faite. Le libellé vient du catalogue serveur. Les trois niveaux ont un test serveur et un test d’écran. |
| 2 | Qui doit agir et action suivante | Tenu. Les deux champs sont distincts. Un libellé de rôle n’est plus l’action. Le membre voit un écran, jamais vide. |

## Commandes de recette

| Commande | Résultat |
|---|---|
| pytest serveur | 74 réussis |
| pytest intégrations avec `.env` du worktree | 16 réussis |
| `pnpm test` et `pnpm typecheck` dans `interface/` | 43 réussis, types corrects |
| Playwright CA1–CA14 | 14 réussis au second passage |
| CA5 | code 0, worktree temporaire retiré |

Aucun test `skip`, `fixme` ou `xfail`. Le premier passage Playwright a échoué sur CA2, puis le rejeu et le second passage ont réussi. Constat mineur 22.

## Constats corrigés

### 1. Le libellé de date suit le niveau de preuve

Ancien constat majeur. Une lecture réel non vérifié s’affiche « Relevé le … (non vérifié) ». « Vérifié le » et « Simulé le » existent au catalogue. Aucune lecture I01 n’est réel vérifié ni simulée.

### 2. Le membre de projet n’arrive plus sur un écran vide

Ancien constat majeur. `qui_doit_agir` et `action_suivante` sont séparés. L’action n’est pas « Référent ». Le cas I01 sans situation de fixture dit « Aucune action attendue de votre part ». CA14 ouvre aussi les deux autres cas, posés par fixture de test.

## Constats encore ouverts

Aucun constat bloquant. Aucun constat majeur.

Les mineurs 1 à 21 étaient déjà inscrits avant cette passe. Les mineurs 22 et 23 sont nouveaux. Aucun n’a été corrigé pendant la recette.

### Mineurs

| # | Constat | Zone | Incrément |
|---|---|---|---|
| 1 | Premiers pas répète niveau, dates et niveau de preuve | dev-interface, et dev-serveur si la source d’écran doit suivre l’objet lu | I11 |
| 2 | `/projets` d’une personne sans rôle affiche l’objet Sans rôle | dev-interface | I02 |
| 3 | Filtre des secrets du journal inopérant | dev-serveur | I05 |
| 4 | Jetons CSRF anonymes ni expirés ni consommés | dev-serveur | I01, hors de cette dernière correction |
| 5 | Écriture hors périmètre d’une personne sans rôle ou d’un membre de projet répond 403 | dev-serveur | I02 |
| 6 | `TRUNCATE` du journal non bloqué | dev-serveur | I01, hors de cette dernière correction |
| 7 | Lecture anonyme du mode démonstration offre une action d’administration | dev-serveur | I01, hors de cette dernière correction |
| 8 | CA3 ne balaie qu’une liste courte de libellés | testeur-e2e | I01, hors de cette dernière correction |
| 9 | Le détail de journal du test n’exige pas le nom d’objet | testeur-e2e | I01, hors de cette dernière correction |
| 10 | Un test serveur saute « échec de connexion » | dev-serveur | I01, hors de cette dernière correction |
| 11 | La préparation Playwright avale les erreurs de schéma et de catalogue | testeur-e2e | I01, hors de cette dernière correction |
| 12 | Identifiants d’opération OpenAPI dupliqués pour l’interdiction du journal | dev-serveur | I01, hors de cette dernière correction |
| 13 | La liste du journal n’affiche pas le niveau de preuve | dev-interface | I11 |
| 14 | Le journal attribue l’action à l’auditeur, même lu par l’administrateur | dev-serveur | I11 |
| 15 | ISO et mise à jour d’appliance absentes comme non vérifiées | dev-serveur, puis dev-interface | I11 |
| 16 | Le bouton de filtre du journal n’est pas une action offerte | dev-serveur, puis dev-interface | I11 |
| 17 | Les tests d’écran figés lisent encore `MagasinFige` | dev-interface | I01, hors de cette dernière correction |
| 18 | Plusieurs actions suivantes restent hors catalogue | dev-serveur | I01, hors de cette dernière correction |
| 19 | Actions offertes répétées dans l’en-tête et sur l’écran | dev-interface | I11 |
| 20 | L’écran Comptes affiche « non disponible » sans nommer la capacité | dev-interface | I02 |
| 21 | `spec.md` ne nomme pas encore CA11 à CA14 | orchestrateur | I01, hors de cette dernière correction |
| 22 | CA2 peut échouer au rechargement : deux boutons « Se déconnecter » | testeur-e2e, avec le doublon déjà suivi en 19 | I11 |
| 23 | Le filtre Période « Hier » vide la liste mais laisse le détail d’une entrée du jour | dev-interface | I11 |

Le détail de chaque constat est dans `docs/increments/I01/reserves.md`.

## Critères d’acceptation

| CA | Résultat |
|---|---|
| CA1 | réussi |
| CA2 | réussi au second passage et au rejeu ; flake au premier passage (constat 22) |
| CA3 | réussi ; balayage encore court (constat 8) |
| CA4 | réussi |
| CA5 | réussi |
| CA6 | réussi |
| CA7 | réussi |
| CA8 | réussi |
| CA9 | réussi |
| CA10 | réussi |
| CA11 | réussi |
| CA12 | réussi ; « Relevé le … (non vérifié) » |
| CA13 | réussi ; constat 23 sur le détail restant |
| CA14 | réussi ; trois arrivées du membre |

## Réel vérifié, simulé, non vérifié

| Capacité | Classement |
|---|---|
| Premier compte, connexion locale, déconnexion | Réel vérifié sur l’appliance de test. Pas une preuve ISO. |
| Premiers pas, source, « Relevé le … (non vérifié) », jamais « prête », jamais « fait », jamais « Vérifié le » | Réel vérifié. |
| Libellés « Vérifié le » et « Simulé le » | Présents au catalogue. Non affichés en live I01. Exercés par tests serveur et d’écran figés. |
| Comptes, rôles globaux, preuve récente | Réel vérifié. |
| Personne sans rôle | Réel vérifié par CA6 et CA11. Écran non rouvert après la dernière remise à neuf. |
| `/projets` administrateur | Réel vérifié : état vide, création « non disponible ». |
| `/projets` membre de projet | Réel vérifié pour le refus serveur. Le rôle vient d’une fixture de test. |
| Arrivée du membre, « Aucune action attendue de votre part » | Réel vérifié à l’écran. Rôle de fixture. |
| Arrivée du membre, « Compléter le brouillon » et attente d’une autre personne | Exercé par CA14 et par fixture de test. À vérifier en réel avec I02. |
| Journal d’audit, filtre Période, ajout seul par l’API | Réel vérifié. `TRUNCATE` non bloqué. Le détail hors filtre reste affiché (constat 23). |
| Mode démonstration, bandeau | Réel vérifié. |
| Préparation de worktree | Réel vérifié par CA5. |
| Secrets live hors Git | Réel vérifié. |
| Données `*.demo.invalid` | Simulé comme jeu de démonstration. |
| vCenter, GitHub, IA, projets I02, exécution | Non livré. Non vérifié. |
| SSO, annuaire | non disponible. Non vérifié. |
| ISO, premier démarrage, mise à jour d’appliance | Non vérifié. Non annoncé comme vérifié. |

## Suite

Les constats encore ouverts sont mineurs. Cette recette ne les applique pas. La pull request reste ouverte, sans fusion. I02 ne commence pas.
