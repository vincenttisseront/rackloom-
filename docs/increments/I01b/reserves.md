# Réserves I01b

Date : 22 décembre 2026.  
Branche : `cursor/i01b-consolidation-08da`.  
Source : recette I01b du HEAD `c1cf567`, `docs/increments/I01b/recette.md`.

Ces constats sont mineurs. Ils ne sont pas corrigés dans la dernière passe. Aucun n'autorise une fusion à lui seul. La fusion n'est autorisée qu'après une recette sans constat bloquant ni majeur, et seulement lorsque le coordinateur le demande.

| # | Constat | Gravité | Zone | Incrément qui le traitera |
|---|---|---|---|---|
| 1 | Le niveau de preuve d'une ligne de journal n'est rendu que s'il est présent | mineur | dev-interface | I01b, hors de cette dernière passe |
| 2 | Le filtre des secrets du journal ne survit pas au redémarrage, hors fichier de démonstration du socle | mineur | dev-serveur | I05 |
| 3 | L'écran sans rôle répète l'action suivante | mineur | dev-interface | I11 |
| 4 | Spec et contrat divergent sur l'action suivante de `/projets` sans rôle | mineur | orchestrateur | I01b, hors de cette dernière passe |
| 5 | L'expiration de 15 minutes du jeton anonyme n'est pas rejouée dans le navigateur | mineur | testeur-e2e | I01b, hors de cette dernière passe |

Les réserves I01 n° 1, 8, 11, 15, 17, 18, 20 et 21 restent dans `docs/increments/I01/reserves.md`, rattachées à leur incrément.

ISO, premier démarrage et mise à jour d'appliance restent non vérifiés.
