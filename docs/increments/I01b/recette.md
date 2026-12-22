# Recette I01b — consolidation des réserves I01

Date : 22 décembre 2026.  
Branche : `cursor/i01b-consolidation-08da`.  
HEAD recetté : `c1cf567`.  
Base : `main` à `d7a7ee4`.

Deuxième et dernière recette. Aucune fusion. I02 n'est pas lancé.

La première passe a relevé deux preuves fausses : l'`UPDATE` du journal visait une colonne absente, et CA-I01b-7 tentait `POST /api/journal`. Ces preuves ont été corrigées avant cette passe.

GitHub Actions n'est pas exigé sur cette branche : elle part de `main`, qui n'a pas encore le workflow de la pull request #138. Les preuves sont les tests locaux du worktree.

## Verdict

**Accepté avec réserves.**

Aucun constat bloquant. Aucun constat majeur. Les critères I01b sont tenus. Les réserves mineures encore ouvertes sont inscrites dans `docs/increments/I01b/reserves.md`.

## Commandes

| Commande | Résultat |
|---|---|
| pytest serveur | 86 réussis |
| `pnpm test` et `pnpm typecheck` dans `interface/` | 62 réussis, types corrects |
| pytest intégrations avec `.env` | 16 réussis |
| Playwright I01 CA1–CA14 et I01b CA-I01b-1–17, `--retries=0` | 31 réussis |
| CA-I01b-15, vingt passages de CA2 | réussi |
| CA2 de I01, vingt fois de suite, `--retries=0` | 20 réussis, 0 échec |

Aucun test `skip`, `fixme`, `xfail` ou `only`. Playwright n'a pas réécrit les fichiers générés.

## Critères I01b

| CA | Résultat |
|---|---|
| CA-I01b-1 | réussi. `/projets` sans rôle : « L'objet n'existe pas. » |
| CA-I01b-2 | réussi pour un jeton déjà utilisé. Expiration 15 minutes : preuve serveur à horloge figée, pas dans le navigateur. |
| CA-I01b-3 | réussi. Écriture hors périmètre : l'objet n'existe pas. |
| CA-I01b-4 | réussi. Sans session, aucune action d'administration. |
| CA-I01b-5 | réussi. Qui doit agir = nom affiché du lecteur. |
| CA-I01b-6 | réussi. Action « Filtrer » offerte. |
| CA-I01b-7 | réussi. Ajout secret refusé, aucune entrée nouvelle. |
| CA-I01b-8 | réussi. `UPDATE` sur `personne_nom`, `DELETE` et `TRUNCATE` refusés par l'ajout seul. |
| CA-I01b-9 | réussi. Le détail exige le nom d'objet. |
| CA-I01b-10 | réussi. « échec de connexion » affirmé, sans saut. |
| CA-I01b-11 | réussi. Six identifiants d'interdiction distincts. |
| CA-I01b-12 | réussi. Niveau de preuve sur chaque ligne. |
| CA-I01b-13 | réussi. Filtre « Hier » : liste vide, détail retiré. |
| CA-I01b-14 | réussi. Chaque action offerte une seule fois. |
| CA-I01b-15 | réussi. CA2 vingt fois jusqu'au détail. |
| CA-I01b-16 | réussi. Non-régression I01, avec le résultat I01b de `/projets` sans rôle. |
| CA-I01b-17 | réussi. ISO, premier démarrage et mise à jour non annoncés comme vérifiés. |

Non-régression I01 CA1–CA14 : 14 réussis.

## Réel vérifié, simulé, non vérifié

| Capacité | Classement |
|---|---|
| Droits 2, 5, 7, 14, 16 | Réel vérifié sur l'appliance de test. |
| Jeton anonyme consommé après usage | Réel vérifié, navigateur et serveur. |
| Jeton anonyme expiré après 15 minutes | Réel vérifié côté serveur, horloge figée. Expiration dans le navigateur : réel non vérifié. |
| Journal 3, 6, 9, 10, 12, 13, 23 | Réel vérifié. Le filtre des secrets refuse une valeur déjà connue du processus. |
| Actions uniques, CA2 vingt fois | Réel vérifié. |
| Parcours I01 déjà recettés | Réel vérifié, non-régression. |
| Données `*.demo.invalid`, fixture membre | Simulé, jeu de test. |
| vCenter, GitHub, IA, coffre, projets I02 | Non livré. Non vérifié. |
| SSO, annuaire | non disponible. Non vérifié. |
| ISO, premier démarrage, mise à jour | Non vérifié. Non annoncé comme vérifié. |

## Suite

La pull request I01b peut être ouverte, sans fusion. L'ordre prévu reste : pull request #138, puis I01b, puis I02. I02 n'est pas lancé.
