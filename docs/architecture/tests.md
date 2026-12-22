# Stratégie de test du premier lot

Prompt 03. Cadrage seul. Aucun code, aucun test écrit. Niveau de preuve : non vérifié.

Les 26 décisions de `docs/produit/questions.md` s’appliquent. En cas d’écart entre un prompt d’incrément et le modèle validé, le modèle et le cahier prévalent.

Vocabulaire de la constitution. Entrée d’écran : « Mettre en service une application ».

---

## 1. Règles transverses

1. Un parcours est tenu seulement s’il a son écran, sa règle serveur et un test de bout en bout dans le navigateur qui va jusqu’au résultat final affiché.
2. Chaque critère d’acceptation de `spec.md` a au moins un test qui cite son numéro.
3. Les deux faces sont testées : démonstration, et réel lorsque le réel est disponible. Un parcours de démonstration finit en « Terminé (simulé) » et ne prouve pas un « Succès » réel.
4. Aucun test conditionnel, ignoré, désactivé, ou qui réussit sans vérifier le résultat final.
5. Les tâches de fond tournent avec les droits exacts de production.
6. Les tests s’écrivent à partir de la spec et du contrat, sans adapter les assertions au code.
7. vCenter et GitHub sont lus, jamais écrits. L’exécuteur est le seul chemin d’écriture. L’IA est facultative. Aucun secret dans les tests, journaux, captures, notifications ou IA.
8. L’ancien produit n’est pas migré. Une appliance v0.29.0 ne reçoit jamais une version du nouveau produit.
9. Les tests affirment le vocabulaire validé, pas le jargon encore présent dans certains prompts d’incrément.
10. Une branche mouvante est refusée dans tous les environnements.

---

## 2. Bout en bout dans le navigateur

Les tests de bout en bout utilisent Playwright. Ils lisent les types générés ou dérivés du schéma serveur. Ils ne s’arrêtent pas au clic ni à la soumission. Ils vérifient le résultat final affiché, notamment « Succès », « Terminé (simulé) », « Lecture périmée », « En attente d’approbation », « Bloquée avant exécution » et « Résultat incertain ».

Le test ouvre le navigateur, se connecte avec un compte du jeu de données, exerce le parcours comme une personne, et s’arrête seulement lorsque l’écran affiche le résultat final de l’objet concerné.

Le résultat final est relu partout où il est repris : page de la demande, listes, accueil, notifications, tableau de bord, page de l’application, journal sans secret.

La page de la demande ne montre que le résultat de cette demande.

Chaque test affirme toujours :

- le libellé d’état exact, lu dans `contrat/libelles/` ou dans la réponse serveur, jamais un libellé inventé par l’écran ; un libellé absent du catalogue fait échouer le test ;
- qui doit agir et l’action suivante ;
- les actions offertes par le serveur, sans « Réessayer » inventé ;
- l’absence de code interne, de « job », de « déploiement » et de « serveur » pour le résultat livré, et l’entrée « Mettre en service une application » ;
- l’absence de secret ;
- le même libellé et le même niveau de preuve que la page de détail.

Les tests unitaires d’écran lisent aussi le catalogue serveur ou la réponse serveur.

Chaque parcours de demande est exercé sans IA. Un passage avec assistant n’est écrit qu’à partir de I06. « Oui » dans le chat ne soumet pas, n’approuve pas, n’exécute pas.

---

## 3. Deux faces, deux preuves

| Face | Ce que le test exerce | Résultat final attendu | Ce que cela prouve |
|---|---|---|---|
| Démonstration | Parcours complet sans infrastructure réelle, bandeau permanent | Terminé (simulé) | Le parcours, les écrans, les droits, l’honnêteté du simulé |
| Réel, environnement de test réaliste | Lectures et écritures réelles, contrôles réels | Succès seulement si les onze conditions du cahier §6.1 sont vraies | La première mise en service vérifiée |

Un test de démonstration qui lit « Succès » échoue. Tant qu’aucun laboratoire réel n’est autorisé, la face réelle de la mise en service reste « non vérifié ». Le produit n’annonce pas la première mise en service vérifiée.

Le mode démonstration peut coexister avec des intégrations réelles. Les tests de coexistence, dès qu’une intégration réelle est disponible, vérifient que chaque objet garde son niveau de preuve, que « Premiers pas », l’accueil et le tableau de bord ne mélangent pas les deux, et qu’une écriture de démonstration n’atteint aucune cible réelle.

Un échec de collecte réelle ne bascule jamais vers un inventaire simulé. Une lecture périmée ne bascule jamais vers une observation simulée.

---

## 4. Tâches de fond, droits réels

Collecte d’inventaire, lecture GitHub, observation de la version en service, expiration d’accès, péremption d’observation, expiration de plan, exécution : aucune n’emprunte les droits d’un administrateur ni ceux d’un compte de test élargi.

| Tâche de fond | Droits de production | Ce que le test vérifie |
|---|---|---|
| Collecte d’inventaire | Lecture vCenter seulement, via le relais | Inventaire avec source et date renvoyées par la collecte ; niveau de preuve calculé par le serveur. Un échec conserve l’inventaire. |
| Lecture GitHub | Lecture du dépôt seulement | Forme, versions. Aucune écriture GitHub. |
| Observation de la version en service | Lecture de la machine via l’accès du coffre | Seule une observation réelle et récente produit « Conforme » ou « Écart ». |
| Exécution | Exécuteur seul, plan identifié par empreinte, revérification au démarrage réel | Un droit retiré, un accès retiré, une version disparue ou une empreinte différente bloque. Instantané avant modification. |
| Horloge | Aucun droit humain | Plan expiré, lecture périmée, accès expiré, sans bascule vers le simulé. |

Si la tâche réussit avec un compte administrateur et échoue avec les droits de production, le test échoue. Le test déclenche la tâche comme en production et lit l’effet dans le navigateur. Toute sortie passe par le relais. Le test ne désactive pas le relais.

---

## 5. Aucun test conditionnel

Interdit, sans exception :

- ignorer, désactiver, marquer un échec attendu ;
- « si l’élément est visible alors vérifier » ;
- « si le laboratoire répond alors continuer, sinon réussir » ;
- s’arrêter avant le résultat final lorsque le critère l’exige ;
- réussir parce que la page a chargé ;
- remplacer une assertion d’honnêteté par une capture.

Si une capacité n’est pas livrée, l’écran dit « non disponible » et le test affirme ce libellé. Un test écrit avant l’écran échoue. Il n’est ni ignoré ni affaibli.

---

## 6. Jeux de données

Aucun secret réel. Aucun nom d’hôte, adresse, compte ou dépôt d’un client. Identités en `*.demo.invalid`. Secrets de test générés localement, hors dépôt, jamais journalisés, jamais envoyés à l’IA.

Personnes : administrateur de plateforme, référent Finance, opérateur Finance, approbateur Finance, cumul opérateur et approbateur, auditeur global, auditeur Finance, personne sans rôle, référent Paie.

Projets : Finance et Paie. Environnements : Recette (approbation exigée, hors production), Intégration (sans approbation), Production (jamais par défaut).

Inventaire de démonstration, machines marquées « Simulé » : correspondance unique, seconde correspondance, autre environnement, sans accès, observation périmée, non observée.

Dépôts fictifs, organisation `exemple-demo` : forme supportée avec versions `1.2.0` et `1.3.0` ; branche mouvante refusée ; deux versions à la même date ; forme non supportée ; dépôt vide ; dépôt inaccessible ; leurre de secret masqué.

« Dernière version » désigne `1.3.0` seulement si la date de la source la départage. Elle reste « proposée comme la plus récente » jusqu’à confirmation humaine.

Phrase directrice : « Déploie la dernière version de l’application de facturation sur la VM de recette de l’équipe Finance. » Le test lit la reformulation et exige la confirmation humaine comme geste distinct.

Jeu de coexistence réel : seulement lorsqu’un laboratoire est autorisé. Tant qu’il ne l’est pas, ce jeu n’est pas chargé.

Aucun jeu de migration. Contrôle d’écran : migration « non disponible ». Contrôle de canal v0.29.0 : « non vérifié » tant qu’il n’a pas été exercé.

Un double local de connecteur n’est pas un laboratoire réel. S’il alimente l’interface, chaque objet qu’il produit est marqué selon son vrai niveau. Il ne produit ni « opérationnelle », ni « Conforme », ni « Succès ».

---

## 7. Honnêtetés à ne laisser sans test

- « Succès » seulement si les onze conditions sont vraies. Démonstration → « Terminé (simulé) », jamais compté comme réussite.
- « Conforme » et « Écart » seulement sur observation réelle et récente.
- « Premiers pas » ne dit pas prête sans projet.
- Quatre états de version distincts. Une version proposée n’entre pas dans le plan. Le contrôle compare la version en service à la version du plan approuvé.
- Branche mouvante refusée partout.
- Q9 : version affichée, confirmation humaine avant usage, égalité → choix explicite.
- Simulation à blanc marquée simulation.
- « Approuvée » seulement après une approbation réelle.
- Résultat incertain jusqu’à relecture ; pas de « Réessayer » inventé.
- Instantané visible avant modification ; aucun secret.
- Administrateur sans rôle projet : existence seulement.
- Hors périmètre : l’objet n’existe pas.
- Journal sans secret.
- Intégration : niveau réel, jamais « opérationnelle » par défaut.
- Capacités hors lot : « non disponible » à l’endroit où l’utilisateur agit.

---

## 8. Non vérifié tant qu’aucun laboratoire réel n’est autorisé

Restent « non vérifié » : première mise en service vérifiée ; vCenter réel ; GitHub réel ; accès machine réel ; observation réelle ; IA avec un modèle réel ; canaux de notification réels ; relais vers des destinations réelles ; mise à jour signée ; refus de proposer une version du nouveau produit à une appliance v0.29.0 ; installation de l’appliance ; certificat vCenter réel ; retour arrière réel.

Les tests de démonstration ne remplacent pas ces preuves. Aucun test ne les déclare réussis.

Ce qui doit être testé localement : amorçage, connexion locale, rôles, journal, « Premiers pas », projets, mode démonstration, parcours jusqu’à « Terminé (simulé) », refus de droits, branche mouvante, quatre états de version, confirmation Q9, absence de secret, tâches de fond avec droits de production contre les doubles locaux de démonstration.

I09 livre le parcours de démonstration jusqu’à « Terminé (simulé) ». Le test « Succès » réel est écrit, classé « non vérifié », et n’est pas marqué réussi.

---

## 9. Couverture prévue par incrément

| Incrément | Face démonstration | Face réelle | Tâches de fond | Honnêtetés déjà exigées |
|---|---|---|---|---|
| I01 | Amorçage, connexion, rôles, journal, bandeau | Connexion locale de l’appliance de test | Aucune collecte encore | Sans projet, jamais « prête » |
| I02 | Projet actif ; ressource simulée marquée | Existence seulement pour l’administrateur | — | Production jamais par défaut |
| I03 | Inventaire simulé jamais réel | Connexion réelle : non vérifié sans laboratoire | Collecte, droits de production | Pas de bascule simulée |
| I04 | Dépôt de démonstration, versions, origines | GitHub réel : non vérifié | Lecture GitHub, droits de production | Branche mouvante refusée partout |
| I05 | Test d’accès « Simulé » | Accès réel : non vérifié | Expiration d’accès | Aucun secret réaffiché |
| I06 | Phrase et formulaire, secret refusé | Assistant réel : non vérifié | — | Q9 ; quatre états jusqu’à confirmation |
| I07 | Plan, simulation à blanc | Observation réelle de l’avant : non vérifié | — | Plan caduc si la version change |
| I08 | Soumission, refus, approbation | — | — | Auto-approbation refusée |
| I09 | Jusqu’à « Terminé (simulé) » | « Succès » réel : non vérifié | Exécuteur, droits de production | Instantané ; résultat incertain |
| I10 | Observation simulée ; retour arrière non offert comme réel | Retour arrière réel : non vérifié | Observation, droits de production | Lecture périmée au-delà du seuil |
| I11 | Chiffres recalculés ; simulé séparé | Canaux réels : non vérifié | — | Niveau réel des intégrations |

Politiques serveur du premier lot : plan valide 24 heures ; observation vCenter récente pendant 2 heures, la collecte étant horaire. Au-delà de 2 heures : « Lecture périmée depuis le… ». Une observation simulée ou périmée bloque une mise en service réelle. Les tests avancent l’horloge. Ils n’inventent pas un second seuil, et ils ne rendent pas le seuil configurable.

---

## 10. Worktrees, côté tests

Un worktree neuf doit pouvoir, dès que I01 existe : amorcer l’appliance de test sur PostgreSQL isolée, charger le jeu de démonstration, lancer le navigateur, exécuter la suite Playwright jusqu’au résultat final, sans secret dans le dépôt. Aucun worktree ne partage silencieusement une base. SQLite n’est pas utilisé. Tant que I01 n’a pas livré le socle, la préparation réussit et indique qu’il n’y a rien à installer. I01 porte CA5 : un nouveau worktree se prépare sans intervention manuelle, avec dépendances et données de démonstration.

---

## 11. Preuve

Cadrage seul. Aucun test n’a été exécuté. Niveau de preuve : non vérifié.
