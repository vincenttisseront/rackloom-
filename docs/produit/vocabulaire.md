# Vocabulaire du premier lot

Prompt 02. Un mot par notion, partout : écrans, notifications, journal, chiffres.

Les 26 décisions de `docs/produit/questions.md` s’appliquent.

---

## 1. Mots retenus

| Notion | Mot unique | On ne dit pas |
|---|---|---|
| Périmètre d’équipe | Projet | dossier projet, fiche, tenant |
| Cible de mise en service | Environnement | landscape, stage, production implicite |
| Machine virtuelle existante | Machine | VM à l’écran, serveur, hôte, nœud |
| Machine utilisable par un environnement | Ressource autorisée | cible libre, inventaire projet |
| Logiciel déclaré depuis un dépôt | Application | service, composant |
| Version publiée ou étiquette | Version | branche, dernière version non confirmée |
| Version choisie par le demandeur | Version sélectionnée explicitement | version déjà confirmée, version du plan |
| Version retenue pour « dernière version » | Version proposée comme la plus récente | version confirmée, dernière version silencieuse |
| Version retenue après confirmation humaine | Version confirmée par l’utilisateur | saisie par vous, si elle a été proposée |
| Version figée dans le plan autorisé | Version utilisée dans le plan approuvé | dernière version du dépôt |
| Intention suivie | Demande | changement, ticket |
| Type de demande | Nature de la demande | type technique |
| Ce que le demandeur veut | Besoin | spécification, paramètres |
| Contenu figé à autoriser | Plan de la demande | changement, plan d’assemblage |
| Identité du plan figé | Empreinte | empreinte technique affichée à la place du nom |
| Plan devenu inutilisable après modification du besoin | Plan caduc | plan encore approuvable |
| Décision humaine unique | Approbation | validation, visa, relecture, second avis |
| Réalisation du plan | Exécution | job, run, pipeline, déploiement |
| Acte d’une exécution | Étape | job, tâche interne |
| État pris avant modification | Instantané | cliché hyperviseur |
| Relevé daté | Observation | découverte, santé brute |
| Différence réelle et récente | Écart | dérive |
| Trace unique | Journal d’audit | journaux techniques |
| Résultat livré | Application en service, version en service | déploiement, serveur, service prêt hors contrôle |
| Exercice sans écriture | Simulation à blanc | aperçu d’exécution |
| Mode sans infrastructure réelle | Mode démonstration | laboratoire, simulacre présenté comme réel |
| Personne qui demande | Demandeur (opérateur) | — |
| Personne qui décide | Approbateur | relecteur, valideur |
| Personne qui prépare le projet | Référent | administrateur de projet |

Entrée d’écran : « Mettre en service une application ». Nature de retour : « Retour arrière ».

La phrase du demandeur peut rester telle quelle, y compris « Déploie… » ou « VM ». Rackloom la reformule ensuite avec ce vocabulaire.

---

## 2. Origine d’une valeur du besoin

- « saisie par vous » ;
- « connue de Rackloom » ;
- « proposée par l’assistant (à confirmer) » ;
- « confirmée par vous », ajouté après confirmation, sans effacer l’origine de production ;
- « lu » pour une information lue dans le dépôt ;
- « déduit » pour une information déduite, à confirmer ;
- « manquante ».

Pour la version, l’écran dit aussi l’état : sélectionnée explicitement, proposée comme la plus récente, confirmée par l’utilisateur, ou utilisée dans le plan approuvé. « Dernière version » désigne la version publiée ou étiquetée la plus récente selon la date fournie par la source. Rackloom affiche la version retenue et demande une confirmation humaine avant de l’utiliser.

Une donnée produite par le système n’est jamais présentée comme « saisie par vous ».

---

## 3. Libellés d’honnêteté, sans synonyme

États finaux de la demande :

- Succès
- Terminé (vérification incomplète)
- Terminé (simulé)
- Échec
- Résultat incertain
- Bloquée avant exécution

Attentes :

- En attente d’approbation
- Approuvée, en attente de la fenêtre du… (seulement après une approbation réelle)
- Approuvée, démarrage prévu le… (seulement après une approbation réelle)
- Approuvée, en file (seulement après une approbation réelle)
- En attente de la fenêtre du…
- Démarrage prévu le…
- En file
- Plan expiré

Observations :

- Conforme
- Écart
- Lecture périmée
- Non observé
- Simulé
- Observation indisponible
- Non observée depuis le…

Intégrations :

- configurée
- joignable
- vérifiée
- opérationnelle : vérification réelle et récente
- non disponible
- non vérifié
- non configuré
- inventaire requis
- accès requis

Niveaux de preuve du résultat :

- réel vérifié
- réel non vérifié
- simulé

---

## 4. Interdits à l’écran

- « changement » comme objet ;
- « job » ;
- « déploiement » ou « serveur » pour désigner le résultat livré ;
- références internes : architecture, lot, numéros de tâche, codes d’état, identifiants tronqués à la place d’un nom ;
- « Succès » pour un résultat simulé ou non vérifié ;
- « Conforme » ou « Écart » pour une observation qui n’est pas réelle et récente ;
- « prête » pour l’appliance tant qu’il manque un projet ou une étape obligatoire réellement faite ;
- « saisie par vous » pour une donnée produite par le système ;
- « Approuvée » seul, sans nommer l’attente ;
- « Approuvée » lorsqu’aucune approbation n’a eu lieu ;
- « suggestion non conforme » : on dit « suggestion refusée » ;
- jargon de l’ancien produit, y compris ses noms d’objets et ses références d’audit.

Chaque état dit qui doit agir et quelle est l’action suivante. Le détail est dans `docs/produit/cycles-de-vie.md`.
