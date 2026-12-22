# Réserves I01

Date : 22 décembre 2026.  
Branche : `cursor/i01-socle-085d`.  
Source : recette I01 du HEAD `151dd54`, `docs/increments/I01/recette.md`.

Ces constats sont mineurs, ou ils appartiennent à un incrément suivant. Ils ne sont pas corrigés dans la dernière correction I01. Aucun n’autorise une fusion à lui seul. La fusion de la pull request #137 n’est autorisée qu’après une recette sans constat bloquant ni majeur, et seulement lorsque le coordinateur le demande.

Les deux constats majeurs de `62fbd0c` ne figurent pas ici : libellé de date selon le niveau de preuve, et séparation de « qui doit agir » et de l’action suivante.

| # | Constat | Gravité | Zone | Incrément qui le traitera |
|---|---|---|---|---|
| 1 | Premiers pas répète niveau, dates et niveau de preuve | mineur | dev-interface, et dev-serveur si la source d’écran doit suivre l’objet lu | I11 |
| 2 | `/projets` d’une personne sans rôle affiche l’objet Sans rôle | mineur | dev-interface | I02 |
| 3 | Filtre des secrets du journal inopérant | mineur | dev-serveur | I05 |
| 4 | Jetons CSRF anonymes ni expirés ni consommés | mineur | dev-serveur | I01, hors de cette dernière correction |
| 5 | Écriture hors périmètre d’une personne sans rôle ou d’un membre de projet répond 403 | mineur | dev-serveur | I02 |
| 6 | `TRUNCATE` du journal non bloqué | mineur | dev-serveur | I01, hors de cette dernière correction |
| 7 | Lecture anonyme du mode démonstration offre une action d’administration | mineur | dev-serveur | I01, hors de cette dernière correction |
| 8 | CA3 ne balaie qu’une liste courte de libellés | mineur | testeur-e2e | I01, hors de cette dernière correction |
| 9 | Le détail de journal du test n’exige pas le nom d’objet | mineur | testeur-e2e | I01, hors de cette dernière correction |
| 10 | Un test serveur saute « échec de connexion » | mineur | dev-serveur | I01, hors de cette dernière correction |
| 11 | La préparation Playwright avale les erreurs de schéma et de catalogue | mineur | testeur-e2e | I01, hors de cette dernière correction |
| 12 | Identifiants d’opération OpenAPI dupliqués pour l’interdiction du journal | mineur | dev-serveur | I01, hors de cette dernière correction |
| 13 | La liste du journal n’affiche pas le niveau de preuve | mineur | dev-interface | I11 |
| 14 | Le journal attribue l’action à l’auditeur, même lu par l’administrateur | mineur | dev-serveur | I11 |
| 15 | ISO et mise à jour d’appliance absentes comme non vérifiées | mineur | dev-serveur, puis dev-interface | I11 |
| 16 | Le bouton de filtre du journal n’est pas une action offerte | mineur | dev-serveur, puis dev-interface | I11 |
| 17 | Les tests d’écran figés lisent encore `MagasinFige` | mineur | dev-interface | I01, hors de cette dernière correction |
| 18 | Plusieurs actions suivantes restent hors catalogue | mineur | dev-serveur | I01, hors de cette dernière correction |
| 19 | Actions offertes répétées dans l’en-tête et sur l’écran | mineur | dev-interface | I11 |
| 20 | L’écran Comptes affiche « non disponible » sans nommer la capacité | mineur | dev-interface | I02 |
| 21 | `spec.md` ne nomme pas encore CA11, CA12, CA13 et CA14 | mineur | orchestrateur | I01, hors de cette dernière correction |
| 22 | CA2 peut échouer au rechargement : deux boutons « Se déconnecter » | mineur | testeur-e2e, avec le doublon déjà suivi en 19 | I11 |
| 23 | Le filtre Période « Hier » vide la liste mais laisse le détail d’une entrée du jour | mineur | dev-interface | I11 |

ISO, premier démarrage et mise à jour d’appliance restent non vérifiés. Aucune de ces capacités n’est annoncée comme vérifiée.
