# Point de contrôle I01b

Date : 22 décembre 2026.  
Branche : `cursor/i01b-consolidation-08da`.  
Base : `main` à `d7a7ee43580b05698bed6abc38279ab9b1ac6af7`.

Spec et contrat sont cohérents. Aucune question n’est bloquante. Les réponses par défaut sont retenues. I02 n’est pas lancé. Aucune fusion.

## Réponses retenues

| Question | Réponse retenue |
|---|---|
| `/projets` d’une personne sans rôle | Rester sur `/projets`. Afficher « L'objet n'existe pas. ». Ne pas substituer l’écran Sans rôle. |
| Jeton de protection anonyme | 15 minutes. Consommé dès qu’une écriture anonyme est acceptée au contrôle. Politique serveur, jamais recopiée dans l’interface. |
| Libellé du filtre du journal | « Filtrer », catalogue serveur. |
| Qui doit agir sur le journal | Nom affiché de la personne autorisée qui lit. |
| Secret détecté à l’ajout | Refuser l’ajout. Aucune entrée partielle. |
| Écriture de l’auditeur sur les comptes | L’objet n’existe pas, comme à la lecture. |
| Recette | Une seule recette. CA1 de I01b remplace l’attente I01 qui montrait l’objet Sans rôle sur `/projets`. CA2 de I01 est rejoué vingt fois de suite après suppression du doublon. |

## Périmètre figé

Réserves I01b : 2, 3, 4, 5, 6, 7, 9, 10, 12, 13, 14, 16, 19, 22, 23.

Hors I01b, laissées dans `docs/increments/I01/reserves.md` : 1, 8, 11, 15, 17, 18, 20, 21.

Aucune nouvelle fonctionnalité.
