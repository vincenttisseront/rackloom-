# Cadrage prompt 03 — apport du testeur de bout en bout

Identifiant de travail : prompt 03. Aucun incrément IXX.

Document de travail. Il n’est pas `docs/architecture/tests.md`. Il sert à la fusion par l’orchestrateur. Il ne rédige ni l’architecture, ni les zones, ni le contrat d’un incrément. Aucun code, aucun test écrit.

Objectif : stratégie de test et jeux de données du premier lot, pour que chaque parcours aille jusqu’au résultat final affiché, avec l’honnêteté du produit.

Vocabulaire de la constitution, partout : Projet, Environnement, Machine, Ressource autorisée, Application, Version, Demande, Nature de la demande, Besoin, Plan de la demande, Approbation, Exécution, Étape, Instantané, Observation, Écart, Journal d’audit.

À l’écran, le résultat livré est l’application en service, ou la version en service. Entrée d’écran : « Mettre en service une application ».

Les 26 réponses de `docs/produit/questions.md` sont les décisions du premier lot. Ce texte ne les repose pas et n’en change pas le sens. En cas d’écart entre un prompt d’incrément et le modèle validé, le modèle et le cahier prévalent.

Niveau de preuve de ce texte : non vérifié. Rien n’a été exécuté.

---

## 0. Règles transverses

1. Un parcours est tenu seulement s’il a son écran, sa règle serveur et un test de bout en bout dans le navigateur qui va jusqu’au résultat final affiché. Un clic, un aperçu ou une étape intermédiaire ne suffit pas.
2. Chaque critère d’acceptation de `spec.md` a au moins un test qui cite son numéro (CA1, CA2, …).
3. Les deux faces sont testées : démonstration, et réel lorsque le réel est disponible. Un parcours de démonstration finit en « Terminé (simulé) » et ne prouve pas un « Succès » réel.
4. Aucun test conditionnel, ignoré, désactivé, marqué à ignorer, ou qui réussit sans vérifier le résultat final.
5. Les tâches de fond tournent avec les droits exacts de production. Un test qui leur prête les droits d’un administrateur est invalide.
6. Les tests s’écrivent à partir de la spec et du contrat, sans adapter les assertions au code des développeurs. Un test qui échoue à cause du code est signalé, pas affaibli.
7. vCenter et GitHub sont lus, jamais écrits. L’exécuteur est le seul chemin d’écriture. L’IA est facultative. Aucun secret dans les tests, les journaux, les captures, les notifications ou l’IA.
8. L’ancien produit n’est pas migré. Une appliance v0.29.0 ne reçoit jamais une version du nouveau produit.
9. Les erreurs de `docs/reference/audit-v0.24.0.md` à ne pas reproduire dans les tests : exécution simulée terminée en réussite ; lecture simulée présentée « Conforme » ; « Premiers pas » qui dit prête sans projet ; page de demande qui affiche le résultat d’un autre objet ; test arrêté avant le résultat final ; test conditionnel ; tâche de fond testée avec des droits plus larges que la production.

---

## 1. Stratégie de test

### 1.1 Ce que le test de bout en bout prouve

Le test ouvre le navigateur, se connecte avec un compte du jeu de données, exerce le parcours comme une personne, et s’arrête seulement lorsque l’écran affiche le résultat final de l’objet concerné.

Le résultat final n’est pas un bouton cliqué. C’est l’un des libellés d’honnêteté, lu sur la page de l’objet, puis relu partout où ce résultat est repris :

- page de la demande : état final, compte rendu (prévu, fait, vérifié), qui doit agir, action suivante ;
- listes de demandes du projet ;
- accueil « À moi d’agir » et « En attente d’une autre personne » ;
- notifications, si un canal est exercé ;
- tableau de bord : réussies, simulées et en échec séparées ;
- page de l’application, par environnement, pour l’observation ;
- journal d’audit, sans secret.

La page de la demande ne montre que le résultat de cette demande. L’état de la machine ou de l’application n’est jamais lu comme résultat de la demande.

### 1.2 Deux faces, deux preuves

| Face | Ce que le test exerce | Résultat final attendu | Ce que cela prouve |
|---|---|---|---|
| Démonstration | Parcours complet sans infrastructure réelle, bandeau permanent | Terminé (simulé) | Le parcours, les écrans, les droits, l’honnêteté du simulé |
| Réel, environnement de test réaliste | Lectures et écritures réelles, contrôles réels | Succès seulement si les onze conditions du cahier §6.1 sont vraies | La première mise en service vérifiée |

Un test de démonstration qui lit « Succès » échoue. Un test réel qui lit « Terminé (simulé) » alors que toutes les étapes ont réellement agi échoue aussi : le niveau de preuve affiché doit être le vrai.

Tant qu’aucun laboratoire réel n’est autorisé, la face réelle de la mise en service reste « non vérifié ». Le lot peut être tenu avec le parcours de démonstration honnête. Le produit n’annonce pas la première mise en service vérifiée.

### 1.3 Pyramide utile au premier lot

Le testeur de bout en bout possède les tests navigateur et les jeux de données. Les tests unitaires, d’intégration et de contrat des autres zones restent dans ces zones. Ils ne remplacent pas le parcours navigateur jusqu’au résultat final.

Ordre d’écriture, à chaque incrément :

1. le parcours nominal jusqu’au résultat final de l’incrément ;
2. la face démonstration, si l’incrément produit un résultat ;
3. les refus de droits, les erreurs, « qui doit agir » ;
4. les tâches de fond de l’incrément, avec les droits de production ;
5. la non-régression des honnêtetés déjà livrées.

### 1.4 Ce que chaque test affirme toujours

- le libellé d’état exact du catalogue unique ;
- qui doit agir et l’action suivante, en tête de page ;
- les actions offertes : présentes si le serveur les offre, absentes sinon ; l’interface n’invente pas « Réessayer » ;
- l’absence de code interne, d’identifiant tronqué, de « job », de « déploiement » ou de « serveur » pour le résultat livré ;
- l’absence de secret à l’écran, dans l’URL, dans une erreur, dans une notification ;
- pour tout résultat repris ailleurs : le même libellé et le même niveau de preuve que la page de détail.

### 1.5 Parcours sans IA, et IA

Chaque parcours de demande est exercé sans IA : bandeau d’absence ou d’indisponibilité, formulaire, même dossier, mêmes règles. Un second passage avec assistant n’est écrit que lorsque l’incrément I06 est livré. L’assistant de démonstration est marqué « Simulé ». Un modèle réel non exercé reste « non vérifié » sur l’écran de l’IA et dans le parcours. « Oui » ou « fais-le » dans le chat ne soumet pas, n’approuve pas, n’exécute pas : un test le vérifie.

### 1.6 Vocabulaire des prompts d’incrément

Les prompts I06 à I11 parlent encore de « Déployer une application », « service vérifié », « déploiement ». Les tests affirment le vocabulaire validé : « Mettre en service une application », « Succès », application en service, version en service. Un écran qui reprend le jargon du prompt échoue le test d’honnêteté du vocabulaire.

I04 CA3 dit qu’une branche mouvante n’est jamais proposée pour la production. Le modèle l’interdit dans tous les environnements (Q5). Les tests refusent la branche mouvante partout, y compris en recette.

---

## 2. Tâches de fond, droits réels de production

Collecte d’inventaire, lecture GitHub, observation de la version en service, expiration d’accès, péremption d’observation, expiration de plan, exécution : aucune n’emprunte les droits d’un administrateur ni ceux d’un compte de test élargi.

### 2.1 Identités de production à reproduire

| Tâche de fond | Droits de production | Ce que le test vérifie |
|---|---|---|
| Collecte d’inventaire | Lecture vCenter seulement, via le relais. Aucun droit d’écriture vCenter. Aucun droit de projet. | La collecte périodique et à la demande aboutit. L’inventaire porte source, date, niveau de preuve. Un échec conserve l’inventaire, affiche le motif et la date de dernière collecte réussie. |
| Lecture GitHub | Lecture du dépôt seulement. Aucune création, aucune modification de dépôt. | Déclaration d’application, forme, versions. Une tentative d’écriture GitHub n’existe pas dans le produit et n’est jamais suggérée. |
| Observation de la version en service | Lecture de la machine via l’accès du coffre, droits de l’exécuteur, pas ceux d’un humain. | Source, date, niveau de preuve. Seule une observation réelle et récente produit « Conforme » ou « Écart ». |
| Exécution | Exécuteur seul. Plan approuvé, empreinte identique, revérification au démarrage réel : gel, droits, accès, version, plan. | Un droit retiré, un accès retiré, une version disparue ou une empreinte différente bloque avant exécution. Aucune étape de modification avant l’instantané. |
| Horloge | Aucun droit humain. | Plan expiré, lecture périmée, accès expiré : l’état change, l’écran le dit, sans bascule vers le simulé. |

### 2.2 Règle d’échec

Si la tâche de fond échoue avec les droits de production alors que le même geste réussit avec un compte administrateur, le test échoue. C’est l’erreur historique de la collecte d’inventaire : les tests passaient, l’appliance réelle non.

Le test déclenche la tâche comme en production (périodicité ou demande d’exécution), attend son effet visible dans le navigateur, et lit le résultat. Un appel direct qui contourne l’identité de production ne compte pas.

### 2.3 Relais

Toute sortie des tâches de fond passe par le relais. Une destination absente de la liste approuvée bloque avec un motif lisible, visible à l’écran. Le test ne désactive pas le relais pour faire passer la collecte.

---

## 3. Démonstration séparée du réel

### 3.1 Marquage

Tant que le mode démonstration est actif, le bandeau est visible en permanence, y compris après navigation. Chaque objet garde son niveau de preuve. Seul ce que la démonstration produit est « Simulé ».

Une exécution de démonstration va au bout et se termine en « Terminé (simulé) ». Ce résultat :

- n’est jamais « Succès » ;
- n’est compté comme réussite nulle part ;
- n’entre pas dans le délai jusqu’à l’application vérifiée ;
- n’est jamais notifié comme réussite ;
- ne produit ni « Conforme » ni « Écart » ;
- ne clôt pas « Premiers pas » comme une mise en service ;
- ne permet pas « Revenir en arrière » comme correction réelle.

### 3.2 Coexistence

Le mode démonstration peut coexister avec des intégrations réelles (Q18). Les tests de coexistence, dès qu’une intégration réelle est disponible :

- le bandeau reste visible ;
- une lecture réelle garde source, date, niveau de preuve réels, et peut produire « Conforme » ou « Écart » si elle est récente ;
- une lecture de démonstration reste « Simulé » ;
- une mise en service réelle peut encore finir en « Succès » si les onze conditions sont vraies ;
- une écriture de démonstration n’atteint aucune cible réelle ;
- « Premiers pas », l’accueil et le tableau de bord ne mélangent pas les deux : les chiffres se recalculent depuis les pages de détail, simulé et réel séparés.

Un échec de collecte réelle ne bascule jamais vers un inventaire simulé. Une lecture périmée ne bascule jamais vers une observation simulée.

### 3.3 Ce que la démonstration ne prouve pas

Un parcours de démonstration exercé est une preuve de parcours. Ce n’est pas une mise en service réussie. Les tests de démonstration l’affirment explicitement : résultat « Terminé (simulé) », compteur « réussies » inchangé, page de l’application sans « Conforme ».

---

## 4. Aucun test conditionnel, ignoré, ou vide

Interdit, sans exception pour faire passer une recette :

- `skip`, `only`, ignore, désactivation, marque d’échec attendu ;
- `si l’élément est visible alors vérifier` : l’absence de l’élément fait échouer le test ;
- `si le laboratoire répond alors continuer, sinon réussir` ;
- s’arrêter à l’aperçu, à la simulation, à la soumission ou à l’approbation lorsque le critère exige le résultat final ;
- réussir parce que la page a chargé, sans lire l’état final ;
- remplacer une assertion d’honnêteté par une capture ou un journal technique.

Si une capacité n’est pas encore livrée, l’écran dit « non disponible » et le test affirme ce libellé. Si une preuve réelle manque, le test affirme « non vérifié » ou le niveau inférieur réel. Il ne saute pas le cas.

Les tests des incréments précédents restent dans la suite. Une régression d’honnêteté fait échouer la recette.

---

## 5. Jeux de données

Aucun secret réel. Aucun nom d’hôte, adresse, compte ou dépôt d’un client. Les identités sont en `*.demo.invalid`. Les secrets de test sont générés localement, hors dépôt, jamais commités, jamais journalisés, jamais envoyés à l’IA. Un secret saisi dans le coffre n’est plus lisible ensuite : les tests le vérifient par l’absence, pas en relisant la valeur.

### 5.1 Personnes

| Rôle dans le jeu | Compte | Usage |
|---|---|---|
| Administrateur de plateforme | `admin.plateforme@rackloom.demo.invalid` | Amorçage, intégrations, création de projet, mode démonstration |
| Référent Finance | `referent.finance@rackloom.demo.invalid` | Rôles du projet, ressources, accès |
| Opérateur Finance (demandeur) | `operateur.finance@rackloom.demo.invalid` | Demande, confirmation, soumission |
| Approbateur Finance | `approbateur.finance@rackloom.demo.invalid` | Approbation distincte de l’auteur |
| Opérateur et approbateur | `double.role.finance@rackloom.demo.invalid` | Cumul permis ; auto-approbation refusée si la séparation s’applique |
| Auditeur global | `auditeur.global@rackloom.demo.invalid` | Journal, tous projets |
| Auditeur Finance | `auditeur.finance@rackloom.demo.invalid` | Journal du seul projet Finance |
| Sans rôle | `sans.role@rackloom.demo.invalid` | Pourquoi rien n’est visible |
| Référent Paie | `referent.paie@rackloom.demo.invalid` | Hors périmètre Finance : l’objet n’existe pas |

Les mots de passe et preuves d’identité sont générés à l’amorçage du jeu, jamais écrits dans le dépôt ni dans une capture.

### 5.2 Projets et environnements

| Objet | Valeur | Règle exercée |
|---|---|---|
| Projet | Finance, finalité « Facturation de démonstration » | Nom toujours visible ; code court éventuel ne remplace pas le nom |
| Projet | Paie | Second projet, périmètre distinct |
| Environnement | Recette, production : non, approbation : oui | Approbation hors production lorsque l’environnement l’exige |
| Environnement | Intégration, production : non, approbation : non | Soumission sans approbation, toujours revérifiée au démarrage |
| Environnement | Production, production : oui | Jamais choisi par défaut ; approbation par une autre personne toujours exigée |

La production n’apparaît jamais préselectionnée à la création ni dans une demande.

### 5.3 Inventaire de démonstration

Machines fictives, marquées « Simulé » dès qu’elles viennent de la démonstration :

- `machine-recette-finance` — correspondance unique pour « machine de recette » ;
- `machine-recette-finance-bis` — seconde correspondance, choix explicite obligatoire ;
- `machine-production-finance` — autre environnement, aucune bascule ;
- `machine-sans-acces` — « accès requis » ;
- `machine-observation-perimee` — « Lecture périmée », mise en service réelle bloquée ;
- `machine-non-observee` — « Non observé » puis, après disparition de collecte, « Non observée depuis le… ».

Sans collecte : « inventaire requis ». Un inventaire simulé n’est affiché comme réel nulle part, y compris dans le choix des ressources autorisées.

### 5.4 Applications et versions

Dépôts fictifs, organisation `exemple-demo`, jamais un dépôt client :

| Dépôt | Contenu | Cas |
|---|---|---|
| `facturation` | Application conteneurisée, versions publiées `1.2.0` (plus ancienne) et `1.3.0` (plus récente), étiquette `stable-1.3` | Forme supportée ; Q9 |
| `facturation` | Branche `principale` | Branche mouvante, refusée partout |
| `facturation-egalite` | Deux versions publiées à la même date de source | Choix explicite |
| `outil-interne` | Forme non supportée | Refus motivé, aucune autre forme tentée |
| `depot-vide` | Accessible, sans version | Message, action suivante, qui peut résoudre |
| `depot-inaccessible` | Lecture refusée | Idem |
| `facturation-secret-leurre` | Fichier contenant un leurre de secret de test, généré localement | Masqué avant affichage, journal et IA |

« Dernière version » désigne `1.3.0` seulement si la date de la source la départage. Elle reste « proposée comme la plus récente » jusqu’à confirmation humaine.

### 5.5 Phrase directrice

« Déploie la dernière version de l’application de facturation sur la VM de recette de l’équipe Finance. »

Le test lit la reformulation : projet Finance, environnement de recette, application de facturation, version proposée comme la plus récente, machine de recette, moment souhaité. Chaque valeur montre son origine. La confirmation humaine est un geste distinct.

Variantes obligatoires : phrase sans IA (formulaire) ; deux machines correspondantes ; phrase visant deux applications ; phrase contenant un leurre de secret, refusée avant tout envoi à l’IA ; suggestion inventant une adresse ou un nom de machine absent d’une source vérifiée, rejetée et journalisée.

### 5.6 Accès et coffre

Accès déjà présents sur les machines de test, enregistrés par le référent ou l’administrateur. Valeurs générées localement. Après saisie : jamais réaffichées. Cas de test d’accès : joignable, accès refusé, machine injoignable. En démonstration : « Simulé ». Accès expiré : « accès requis ».

### 5.7 Jeu de coexistence

Lorsque le réel est disponible : mode démonstration actif, vCenter réel en lecture, GitHub réel en lecture, machine réelle autorisée. Objets de démonstration et objets réels sur la même appliance, libellés distincts. Tant que le laboratoire n’est pas autorisé, ce jeu n’est pas chargé et les tests de coexistence réelle restent « non vérifié ».

### 5.8 Ancien produit

Aucun jeu de migration. Un contrôle d’écran : migration « non disponible ». Un contrôle de canal : une appliance v0.29.0 ne se voit proposer aucune version du nouveau produit. Ce contrôle reste « non vérifié » tant que l’écran de mise à jour et une appliance v0.29.0 de laboratoire ne sont pas disponibles ; il n’est pas simulé comme s’il avait été exercé.

---

## 6. Couverture des honnêtetés

Chaque ligne est un test navigateur jusqu’au libellé affiché. Aucune n’est optionnelle.

### 6.1 Succès seulement si vérifié

- Démonstration complète → « Terminé (simulé) » sur la demande, les listes, l’accueil, le tableau de bord ; compteur « réussies » inchangé.
- Une seule étape simulée, y compris un contrôle → « Terminé (simulé) ».
- Étapes réelles, contrôle absent ou incomplet → « Terminé (vérification incomplète) », jamais « Succès ».
- Application muette, ou version observée différente de la version du plan approuvé → « Échec ».
- Observation simulée, périmée ou absente après l’exécution → pas « Succès ».
- « Succès » seulement si les onze conditions du cahier §6.1 sont vraies, y compris contrôles réels : l’application répond, et la version en service est la version du plan approuvé.
- La page d’une demande en brouillon n’affiche aucun résultat d’application en service.

### 6.2 Observation réelle et récente pour Conforme / Écart

- Observation réelle et récente, attendu = observé → « Conforme ».
- Observation réelle et récente, attendu ≠ observé → « Écart ».
- Lecture trop ancienne → « Lecture périmée depuis le… », jamais « Conforme », jamais « Écart ».
- Jamais lue → « Non observé ».
- Source injoignable → « Observation indisponible ».
- Lecture de démonstration → « Simulé », jamais « Conforme », jamais « Écart ».
- Compteurs d’écarts identiques sur la page de l’application et le tableau de bord ; le simulé est exclu.
- « Corriger l’écart » et « Revenir en arrière » absents si le point de départ est simulé ; l’écran le dit.

### 6.3 Premiers pas ne dit pas prête sans projet

- Appliance neuve, aucun projet : « Premiers pas » liste connecter vCenter, connecter GitHub, connecter l’IA (facultatif), créer un premier projet. Aucun écran ne dit « prête ».
- Intégrations seulement configurées, ou simulées : le manque reste listé, avec le niveau réel.
- Projet créé, aucune mise en service : l’appliance peut être dite utilisable ; ce n’est pas une mise en service réussie.
- En démonstration, une étape simulée reste « Simulé » et ne clôt pas une mise en service.

### 6.4 Quatre états de version

Les quatre états sont lus à l’écran, distincts, sans se substituer :

1. Version sélectionnée explicitement — le demandeur l’a choisie.
2. Version proposée comme la plus récente — « dernière version », affichée, pas encore dans le plan.
3. Version confirmée par l’utilisateur — confirmation humaine ; l’origine de production reste, plus « confirmée par vous » ; jamais « saisie par vous » si elle a été proposée.
4. Version utilisée dans le plan approuvé — figée par l’empreinte ; une version plus récente apparue ensuite dans le dépôt ne la remplace pas ; le contrôle compare la version en service à celle-ci.

Une version seulement proposée n’entre pas dans le plan. Modifier la version rend le plan caduc.

### 6.5 Branche mouvante refusée

- La liste des versions ne propose pas `principale`.
- Une demande qui la nomme est refusée, en recette comme en production, avec motif, action suivante, qui peut résoudre.
- « Dernière version » ne retient jamais une branche.

### 6.6 Q9, confirmation humaine

- La phrase « la dernière version » affiche la version retenue et son origine.
- Sans confirmation, la soumission est impossible ; le plan ne se calcule pas sur cette version.
- Après confirmation, l’état devient « version confirmée par l’utilisateur ».
- Égalité de dates : choix explicite, aucune sélection silencieuse.
- L’IA ne fige pas la version du plan.

### 6.7 Autres honnêtetés à ne pas laisser sans test

- Simulation à blanc : marquée simulation ; ne crée, ne réserve, n’approuve rien ; n’est ni « Succès » ni un contrôle après mise en service.
- « Approuvée » seul interdit ; le préfixe n’apparaît qu’après une approbation réelle.
- Résultat incertain : reste affiché jusqu’à relecture ; « Clore » seulement après ; pas de « Réessayer » inventé.
- Instantané visible avant toute modification ; aucun secret.
- Administrateur sans rôle projet : existence seulement.
- Hors périmètre : l’objet n’existe pas. Dans le périmètre sans le droit : refus explicite.
- Journal : suggestions retenues ou écartées, simulation, décision, exécution ; aucun secret ; aucun identifiant tronqué à la place d’un nom.
- Intégration : configurée, joignable, vérifiée, opérationnelle ; un test simulé est « Simulé » ; un test réel non rejoué récemment n’est pas « opérationnelle ».
- Capacités hors lot : « non disponible » à l’endroit où l’utilisateur agit, pas seulement dans une page d’aide.

---

## 7. Non vérifié tant qu’aucun laboratoire réel n’est autorisé

Le développement n’utilise aucun identifiant réel ni aucune ressource de production. Tant que Vincent n’a pas autorisé un laboratoire et consigné le périmètre, les preuves suivantes restent « non vérifié ». Les tests de démonstration ne les remplacent pas. Aucun test ne les déclare réussis.

| Capacité | Pourquoi elle reste non vérifiée | Ce que le produit affiche en attendant |
|---|---|---|
| Première mise en service vérifiée, « Succès » réel | Exige inventaire vCenter réel, dépôt GitHub réel, accès réel, exécution réelle, contrôles réels | Le produit ne l’annonce pas |
| vCenter réel : connexion, collecte, fraîcheur | Aucun vCenter de laboratoire autorisé | Niveau réel ; démonstration « Simulé » |
| GitHub réel : lecture, forme, versions | Aucun dépôt GitHub de laboratoire autorisé | Idem |
| Accès réel à une machine | Aucune machine de laboratoire autorisée | Test d’accès de démonstration « Simulé » |
| Observation réelle de la version en service | Pas de machine réelle observée | « Non observé », « Simulé » ou niveau réel, jamais « Conforme » de complaisance |
| IA avec un modèle réel | Modèle réel non exercé | « non vérifié » ; le formulaire suffit |
| E-mail, puis autres canaux, en conditions réelles | Canal non exercé en réel | « non vérifié » ; l’accueil « À moi d’agir » suffit |
| Relais vers des destinations réelles | Destinations de laboratoire non autorisées | Destination absente : blocage lisible, testable en local |
| Mise à jour signée du nouveau produit, passage d’une version à la suivante | Jamais exercé de bout en bout | L’écran le dit |
| Appliance v0.29.0 : aucune proposition de version du nouveau produit | Pas d’appliance v0.29.0 de laboratoire dans ce cadrage | Contrôle à exercer dès que l’écran de mise à jour existe ; jusque-là « non vérifié » |
| Installation de l’appliance, premier démarrage | Hors preuve de ce cadrage | « non vérifié » |
| Désactivation de certificat vCenter en conditions réelles | Pas de vCenter réel | Règle d’écran et d’audit testable en démonstration ; preuve réelle « non vérifié » |
| Retour arrière réel | Dépend d’une mise en service réelle | Démonstration : point de départ simulé, correction réelle non offerte |

Ce qui peut être testé localement sans laboratoire, et doit l’être : amorçage, connexion locale, rôles, journal, « Premiers pas », projets, mode démonstration, parcours complet jusqu’à « Terminé (simulé) », refus de droits, branche mouvante, quatre états de version, confirmation Q9, absence de secret, tâches de fond avec droits de production contre les doubles locaux de démonstration.

Un double local n’est pas un laboratoire réel. Un résultat obtenu contre un double de démonstration reste simulé.

---

## 8. Questions bloquantes

Les 26 questions produit sont tranchées par défaut. Seules les questions de stratégie de test restent ouvertes. Réponse par défaut si rien n’est dit.

### QT1. Face réelle de I09 CA1 sans laboratoire

Le prompt I09 exige « Succès » sur un environnement de test réaliste. Aucun laboratoire réel n’est autorisé.

**Réponse par défaut.** I09 livre le parcours de démonstration jusqu’à « Terminé (simulé) », plus les cas d’honnêteté (blocage, instantané, résultat incertain simulé). Le test « Succès » réel est écrit dans la stratégie, classé « non vérifié », et n’est pas marqué réussi. Il devient obligatoire dès qu’un laboratoire est autorisé. Aucun « Succès » n’est obtenu en présentant un double de démonstration comme réel.

### QT2. Doubles locaux de vCenter, GitHub et machine

Les incréments I03, I04, I05 et I09 ont besoin d’une cible pour exercer les connecteurs sans laboratoire.

**Réponse par défaut.** Des doubles locaux, distincts du mode démonstration, peuvent servir aux tests de connecteur. S’ils alimentent l’interface, chaque objet qu’ils produisent est marqué selon son vrai niveau : s’ils ne sont pas une infrastructure réelle autorisée, ils ne produisent ni « opérationnelle », ni « Conforme », ni « Succès ». Le mode démonstration reste le parcours utilisateur marqué « Simulé ». Les deux jeux ne se mélangent pas dans un même compteur.

### QT3. Seuil de fraîcheur

Le modèle exige une observation réelle et récente, sans durée chiffrée.

**Réponse par défaut.** Reprendre le défaut d’architecture A8 : une observation de machine cesse d’être récente après 60 minutes, seuil affiché. Les tests avancent l’horloge au-delà de ce seuil et affirment « Lecture périmée depuis le… ». Ils n’inventent pas un second seuil. Une lecture périmée ne devient jamais « Simulé » ni « Conforme ».

### QT4. Durée de validité du plan

Le modèle exige l’affichage, l’expiration et la non-prolongation, sans durée chiffrée.

**Réponse par défaut.** Reprendre le défaut d’architecture A7 : 24 heures, affichées avec le plan. Les tests avancent l’horloge, lisent « Plan expiré », et vérifient qu’une approbation non utilisée est caduque. Un plan encore valide peut être bloqué si l’observation n’est plus récente.

### QT5. I02 CA1 et inventaire de démonstration

I02 demande un projet actif sans ligne de commande, sur inventaire de démonstration, alors que I03 livre vCenter.

**Réponse par défaut.** I02 utilise l’inventaire de démonstration, machines marquées « simulé ». I03 ajoute l’inventaire réel ou le double local, sans retirer le marquage du simulé. Un projet actif en démonstration n’est pas une preuve d’inventaire réel.

### QT6. Écriture des tests avant les écrans

En phase 3, le testeur écrit en parallèle des développeurs, à partir de la spec.

**Réponse par défaut.** Les tests nomment les libellés du catalogue prévu au contrat. Tant que l’écran n’existe pas, le test échoue : il n’est ni ignoré ni conditionnel. L’échec est le signal attendu, pas un motif d’affaiblir l’assertion.

---

## 9. Couverture prévue par incrément

Les numéros CA sont ceux des prompts. La spec de chaque incrément pourra les préciser ; le test citera alors les numéros de `spec.md`. Chaque ligne va jusqu’au résultat final affiché.

| Incrément | Face démonstration | Face réelle | Tâches de fond | Honnêtetés déjà exigées |
|---|---|---|---|---|
| I01 | Amorçage, connexion, rôles, journal, bandeau | Connexion locale réelle de l’appliance de test | Aucune collecte encore | CA4 : sans projet, jamais « prête » |
| I02 | Projet actif sans ligne de commande ; ressource simulée marquée | Existence seulement pour l’administrateur ; projet clos | — | Production jamais par défaut |
| I03 | Inventaire simulé jamais réel | Connexion et collecte réelles : non vérifié sans laboratoire | Collecte avec droits de production | Échec de collecte : inventaire conservé, pas de bascule simulée |
| I04 | Dépôt de démonstration, versions, origine lu / déduit / confirmé | GitHub réel : non vérifié sans laboratoire | Lecture GitHub avec droits de production | Branche mouvante refusée partout, pas seulement en production |
| I05 | Test d’accès « Simulé » | Accès réel : non vérifié sans laboratoire | Expiration d’accès | Aucun secret réaffiché, journalisé, notifié |
| I06 | Phrase et formulaire, choix explicite, secret refusé | Assistant réel : non vérifié | — | Q9 ; quatre états jusqu’à la confirmation ; IA facultative |
| I07 | Plan, avant / après, simulation à blanc | Observation réelle de l’avant : non vérifié sans laboratoire | — | Plan caduc si la version change ; rien présenté comme saisi à tort |
| I08 | Soumission, refus, correction, approbation | — | — | Auto-approbation refusée ; bloc Décision ; plan caduc n’exécute pas |
| I09 | Parcours jusqu’à « Terminé (simulé) », non compté | « Succès » réel : non vérifié sans laboratoire (QT1) | Exécuteur, droits de production, revérification | Instantané avant modification ; résultat incertain puis relecture |
| I10 | Observation simulée : ni Conforme ni Écart ; retour arrière non offert comme réel | Retour arrière réel : non vérifié | Observation de version, droits de production | Lecture périmée au-delà du seuil |
| I11 | Chiffres recalculés ; simulé séparé ; notification jamais « réussite » pour le simulé | Canaux réels : non vérifié | — | Intégrations : niveau réel et limites ; une demande seulement chez qui doit agir |

Non-régression permanente, dès que l’écran existe : Premiers pas sans projet ; page de demande sans résultat d’un autre objet ; vocabulaire ; absence de secret ; journal sans secret.

---

## 10. Préparation des worktrees, côté tests

Le testeur ne rédige pas `.cursor/worktrees.json`. Zone prévue par l’apport architecte : `tests/e2e/` et `tests/jeux/`. Besoin à transmettre : un worktree neuf doit pouvoir amorcer l’appliance de test, charger le jeu de démonstration de la section 5, lancer le navigateur, et exécuter la suite de bout en bout, sans secret dans le dépôt et sans réseau hors relais. Les données générées restent hors Git. Tant que I01 n’a pas livré le socle, la préparation échoue avec un motif lisible plutôt que d’afficher un environnement prêt.

---

## 11. Preuve

Cadrage seul. Aucun écran, aucune règle serveur, aucun test n’a été exécuté. Niveau de preuve : non vérifié.

Ce qui est réel vérifié : rien.
Ce qui est simulé : rien.
Ce qui est non vérifié : toute la stratégie ci-dessus, jusqu’à exécution des tests des incréments.
