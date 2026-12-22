# Rapport d'honnêteté — I01b

Date : 22 décembre 2026.  
Branche : `cursor/i01b-consolidation-08da`.  
HEAD relu : `c1cf567`.  
Deuxième passe. Lecture seule. Aucune fusion. I02 n'est pas lancé.

## Verdict

**Réserves.** Aucun constat bloquant. Aucun constat majeur.

Le correctif du détail de journal tient dans le code : une lecture qui se termine après un filtre n'affiche plus une entrée hors liste. Les tests d'écran couvrent la liste vidée et l'entrée exclue. L'écran live n'a pas été rouvert dans cette passe.

## Constats mineurs encore ouverts

| # | Constat | Zone |
|---|---|---|
| 1 | Le niveau de preuve d'une ligne ou d'un détail de journal n'est rendu que s'il est présent. Le serveur le pose aujourd'hui à l'ajout. | dev-interface |
| 2 | Le filtre des secrets du journal ne reconnaît que les valeurs déjà vues dans le processus, plus le fichier de démonstration du socle. | dev-serveur |
| 3 | L'écran sans rôle répète l'action suivante, déjà affichée dans l'en-tête d'objet. | dev-interface |
| 4 | Pour `/projets` d'une personne sans rôle, la spec dit « Revenir à l'écran sans rôle. ». Le contrat, le catalogue et l'écran disent « Revenir à un écran de son périmètre. ». Le résultat « L'objet n'existe pas. » est tenu. | orchestrateur, puis dev-serveur si le libellé change |

## Hors I01b

Les réserves I01 n° 1, 8, 11, 15, 17, 18, 20 et 21 restent hors de cet incrément. Aucun écran relu n'annonce « Succès », « prête », ni l'ISO, le premier démarrage ou la mise à jour comme vérifiés.

## Points I01b tenus dans le code

- `/projets` et `/comptes` d'une personne sans rôle montrent l'objet demandé, pas l'écran Sans rôle.
- Le journal nomme la personne qui lit. L'action suivante reste « Filtrer, ou ouvrir le détail d'une entrée ».
- « Filtrer » vient de l'action serveur. Le corps du journal n'affiche ni action de comptes, ni « Se déconnecter ».
- Sans session, la lecture du mode démonstration n'offre aucune action d'administration.
