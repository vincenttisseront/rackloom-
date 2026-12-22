# Rapport de sécurité — I01b

Date : 22 décembre 2026.  
Branche : `cursor/i01b-consolidation-08da`.  
HEAD relu : `c1cf567`.  
Deuxième passe. Lecture seule. Aucune fusion. I02 n'est pas lancé.

## Verdict

**Réserves.** Aucun constat bloquant. Aucun constat majeur.

Les six contrôles I01b tiennent dans le code : hors périmètre, jeton anonyme, mode démonstration sans session, journal en ajout seul, secrets sur le chemin nominal, droits serveur.

## Correctifs relus

- La sonde d'`UPDATE` du journal vise `personne_nom` et refuse un échec de colonne comme preuve d'ajout seul.
- CA-I01b-7 appelle `journal.ajouter` par une sonde de test. L'ajout d'un secret connu est refusé.

## Constat mineur encore ouvert

| # | Constat | Zone |
|---|---|---|
| 1 | Le filtre des secrets du journal reste limité au processus courant, hors fichier de secrets de démonstration du socle. Un secret saisi puis oublié après redémarrage n'est plus reconnu. La sonde de test réenregistre les secrets dans son propre processus : elle prouve `journal.ajouter`, pas que le serveur live conserve cette connaissance après redémarrage. | dev-serveur |

## Contrôles tenus

| Contrôle | État |
|---|---|
| Hors périmètre, y compris à l'écriture | L'objet n'existe pas. L'écriture refusée entre au journal comme « action refusée », sans secret. |
| Jeton anonyme | Consommé dès l'acceptation. Expiré après 15 minutes, preuve serveur à horloge figée. Jamais journalisé. |
| Mode démonstration sans session | État et bandeau lisibles. Aucune action d'administration. |
| Journal ajout seul | `PUT`, `PATCH`, `DELETE`, `UPDATE` et `TRUNCATE` refusés. |
| Droits | Vérifiés côté serveur. L'interface consomme les actions offertes. |
| IA, exécuteur, sortie réseau nouvelle | Hors I01b. |
