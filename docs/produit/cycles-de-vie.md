# Cycles de vie du premier lot

Prompt 02. Cadrage seul. Aucun code. Niveau de preuve : non vérifié.

Les 26 décisions de `docs/produit/questions.md` s’appliquent. Chaque état a un libellé lisible, défini à un seul endroit. Chaque état dit qui doit agir et quelle est l’action suivante. Les actions offertes sont calculées par le serveur. Aucun état de passage invisible.

Entrée d’écran : « Mettre en service une application ».

---

## 1. Projet

Trois états seulement : en préparation, actif, clos.

### En préparation

| Champ | Contenu |
|---|---|
| Libellé | En préparation |
| Sens | Le projet existe. Il n’accepte pas encore de demande. Il manque au moins une condition : une ressource autorisée sur un environnement, ou un approbateur lorsque l’environnement l’exige. |
| Qui y fait entrer | L’administrateur de plateforme, à la création. Rackloom, si un projet actif perd une condition d’activité. |
| Sorties | Actif, lorsque les conditions d’activité sont réunies. Clos, si le projet est clos. |
| Qui doit agir | Le référent, pour attribuer les rôles, autoriser une machine et, si besoin, enregistrer l’accès. L’administrateur, s’il enregistre l’accès, ou si l’inventaire n’a jamais été collecté. |
| Action suivante | Celle du premier manque affiché. Sans inventaire : « inventaire requis ». Sans accès valide : « accès requis ». |

Un projet en préparation ne dit pas qu’il est prêt.

### Actif

| Champ | Contenu |
|---|---|
| Libellé | Actif |
| Sens | Au moins un environnement a une ressource autorisée et, lorsque l’approbation est exigée, un approbateur. Le projet peut recevoir des demandes. Actif ne veut pas dire qu’une application est déjà en service, ni qu’une machine a une observation récente, ni qu’un accès est valide. |
| Qui y fait entrer | Rackloom, dès que les conditions d’activité sont réunies. |
| Sorties | En préparation, si une condition d’activité cesse. Clos. |
| Qui doit agir | Le référent, s’il n’y a encore aucun opérateur. Un opérateur, pour déclarer l’application si elle manque, puis ouvrir « Mettre en service une application ». Le référent, si une ressource, un accès ou un approbateur manque encore sur un autre environnement. |
| Action suivante | Attribuer un opérateur, déclarer l’application, ou ouvrir « Mettre en service une application ». Sans accès valide : « accès requis ». |

### Clos

| Champ | Contenu |
|---|---|
| Libellé | Clos |
| Sens | Le projet reste lisible. Il n’accepte plus de nouvelle demande. L’historique reste lisible dans le périmètre de chacun. |
| Qui y fait entrer | Le référent du projet. L’administrateur peut clore au titre de l’enveloppe d’existence. |
| Sorties | Aucune. Un projet clos ne se rouvre pas au premier lot. |
| Qui doit agir | Personne pour faire avancer le projet. |
| Action suivante | Lire l’historique, ou ouvrir un autre projet. |

Une demande déjà soumise avant la clôture reste lisible. Une exécution déjà commencée n’est pas arrêtée en silence.

L’administrateur sans rôle projet voit l’état. Il ne voit ni les demandes, ni les applications, ni le journal du projet.

---

## 2. Demande

Seulement les états utiles à la mise en service. Pas d’état « Validée », « Plan en cours », « Plan prêt ». Les étapes de l’assistant (comprendre, vérifier, compléter) sont le parcours du brouillon. Elles ne sont pas des états distincts de la demande.

Les natures « mettre en service une application » et « retour arrière » suivent les mêmes états.

En tête de chaque page : où en est la demande, qui doit agir, action suivante.

### Brouillon

| Champ | Contenu |
|---|---|
| Libellé | Brouillon |
| Sens | Le besoin est en cours. Rien n’est soumis, rien n’est approuvé, rien n’est exécuté. Une simulation à blanc ne change pas cet état. |
| Qui y fait entrer | Un opérateur, depuis « Mettre en service une application », par la phrase ou par le formulaire. Rackloom, lorsqu’un plan devient caduc avant soumission : le plan caduc est dit. |
| Sorties | En attente d’approbation, si l’environnement exige une approbation. Sinon l’attente visible qui s’applique. Plan expiré. Annulée. |
| Qui doit agir | Le demandeur. Le référent, si un contrôle bloquant dépend de lui. L’administrateur, pour un blocage de plateforme. |
| Action suivante | Recalculer le plan s’il est caduc. Sinon confirmer la version proposée comme la plus récente si elle n’est pas encore confirmée. Sinon celle du premier contrôle non validé, ou soumettre lorsque la grille le permet. |

Sans IA, le brouillon se remplit par le formulaire. Une phrase contenant un secret est refusée avant tout envoi à l’IA. Une branche mouvante est refusée. Une demande qui viserait plusieurs applications ou plusieurs machines est refusée.

La version suit quatre états distincts, sans se confondre :

1. Version sélectionnée explicitement : le demandeur l’a choisie. Ce n’est pas une proposition de « dernière version ».
2. Version proposée comme la plus récente : « dernière version » désigne la version publiée ou étiquetée la plus récente selon la date fournie par la source. Rackloom affiche la version retenue.
3. Version confirmée par l’utilisateur : confirmation humaine demandée avant d’utiliser une version proposée comme la plus récente.
4. Version utilisée dans le plan approuvé : celle figée par l’empreinte, seule version que l’exécution revérifie.

Une version proposée n’est pas encore une version confirmée. Une version sélectionnée explicitement n’est pas une version confirmée. Une version confirmée, comme une version sélectionnée explicitement, n’est pas encore la version du plan approuvé. Une version plus récente apparue ensuite dans le dépôt ne remplace pas la version du plan.

### Plan expiré

| Champ | Contenu |
|---|---|
| Libellé | Plan expiré |
| Sens | Le plan a dépassé sa durée de validité. Il ne peut plus être soumis, ni approuvé, ni exécuté. |
| Qui y fait entrer | L’horloge. |
| Sorties | Brouillon, si le demandeur fait recalculer le plan. Annulée. |
| Qui doit agir | Le demandeur. |
| Action suivante | Recalculer le plan, ou abandonner. |

### En attente d’approbation

| Champ | Contenu |
|---|---|
| Libellé | En attente d’approbation |
| Sens | La demande est soumise. L’environnement exige une approbation. Une seule décision est attendue. Le plan, son empreinte, les cibles et le contenu prévu sont figés, y compris la version du plan. Après l’approbation, cette version figée devient la version utilisée dans le plan approuvé. |
| Qui y fait entrer | Le demandeur, en soumettant. |
| Sorties | Une attente visible après approbation. Refusée. Plan expiré. Brouillon, si le dossier est modifié : le plan et l’approbation attendue deviennent caducs. |
| Qui doit agir | Un approbateur du projet, autre que l’auteur lorsque l’environnement l’exige. L’auteur lit pourquoi il ne peut pas approuver sa propre demande. |
| Action suivante | Approuver ou refuser. Le refus exige un commentaire. |

### Refusée

| Champ | Contenu |
|---|---|
| Libellé | Refusée |
| Sens | L’approbateur a refusé, avec un commentaire. Rien n’a été exécuté. Le bloc « Décision » reste affiché. |
| Qui y fait entrer | L’approbateur. |
| Sorties | Brouillon, si le demandeur reprend le dossier. Annulée. |
| Qui doit agir | Le demandeur. |
| Action suivante | Lire le commentaire, corriger le dossier, ou abandonner. |

Le préfixe « Approuvée » n’est utilisé que si une approbation a réellement eu lieu. Si l’environnement n’exige pas d’approbation, les mêmes attentes s’affichent sans ce préfixe : « En attente de la fenêtre du… », « Démarrage prévu le… », « En file ».

### En attente de la fenêtre du…

| Champ | Contenu |
|---|---|
| Libellé | Approuvée, en attente de la fenêtre du… après une approbation réelle. Sinon : En attente de la fenêtre du… |
| Sens | L’exécution ne peut pas commencer avant la fenêtre. Ce n’est pas une exécution. |
| Qui y fait entrer | L’approbateur, après approbation. Rackloom, après soumission si l’environnement n’exige pas d’approbation. |
| Sorties | L’attente suivante qui retient encore le démarrage. Exécution en cours. Bloquée avant exécution. Plan expiré. Brouillon, si le besoin est modifié : le plan et l’approbation deviennent caducs. |
| Qui doit agir | Personne, tant que la fenêtre n’est pas ouverte. |
| Action suivante | Attendre la fenêtre affichée. |

### Démarrage prévu le…

| Champ | Contenu |
|---|---|
| Libellé | Approuvée, démarrage prévu le… après une approbation réelle. Sinon : Démarrage prévu le… |
| Sens | Le moment souhaité est encore à venir. Ce n’est pas une exécution. |
| Qui y fait entrer | L’approbateur, après approbation. Rackloom, après soumission si l’environnement n’exige pas d’approbation. |
| Sorties | En attente de la fenêtre du… En file. Exécution en cours. Bloquée avant exécution. Plan expiré. Brouillon, si le besoin est modifié : le plan et l’approbation deviennent caducs. |
| Qui doit agir | Personne, tant que l’heure n’est pas atteinte. |
| Action suivante | Attendre l’heure affichée. |

Si une fenêtre et une heure demandée s’appliquent toutes les deux, le libellé affiché est celui de la contrainte qui retient encore le démarrage.

### En file

| Champ | Contenu |
|---|---|
| Libellé | Approuvée, en file après une approbation réelle. Sinon : En file. |
| Sens | Plus aucune fenêtre ni heure demandée ne retient le démarrage. L’exécution n’a pas encore commencé. |
| Qui y fait entrer | Rackloom, seulement si l’attente de file est réelle. |
| Sorties | Exécution en cours. Bloquée avant exécution. Plan expiré. Brouillon, si le besoin est modifié : le plan et l’approbation deviennent caducs. |
| Qui doit agir | Rackloom. |
| Action suivante | Attendre le démarrage. |

Un démarrage immédiat passe à « Exécution en cours » sans faire lire un état vide. « Approuvée » seul est interdit.

### Bloquée avant exécution

| Champ | Contenu |
|---|---|
| Libellé | Bloquée avant exécution |
| Sens | Au démarrage réel, une condition a échoué. Aucune modification n’a commencé. Le motif est en tête de page. |
| Qui y fait entrer | Rackloom, au démarrage réel. |
| Sorties | Reprise si le blocage est levé, le plan inchangé et encore valide, sans nouvelle approbation. Nouvelle approbation si le plan a changé ou n’est plus valide. Brouillon. Annulée. |
| Qui doit agir | Selon le motif : le demandeur, le référent, l’approbateur, ou l’administrateur pour un blocage de plateforme. |
| Action suivante | Celle du motif. |

### Exécution en cours

| Champ | Contenu |
|---|---|
| Libellé | Exécution en cours |
| Sens | L’exécution a commencé. L’instantané est pris avant toute modification. Les contrôles après mise en service font partie de cette exécution. |
| Qui y fait entrer | Rackloom, lorsque les conditions du démarrage sont réunies. |
| Sorties | Succès. Terminé (vérification incomplète). Terminé (simulé). Échec. Résultat incertain. |
| Qui doit agir | Rackloom. Le demandeur suit les étapes. Si une annulation est demandée, la demande reste sur l’état réel ; Rackloom traite ; le demandeur suit. |
| Action suivante | Suivre les étapes, puis lire le compte rendu. |

### Résultat incertain

| Champ | Contenu |
|---|---|
| Libellé | Résultat incertain |
| Sens | On ne sait pas si la modification a eu lieu. L’état reste « Résultat incertain » tant que la relecture n’a pas tranché. |
| Qui y fait entrer | Rackloom. |
| Sorties | Succès, Terminé (vérification incomplète), Terminé (simulé), ou Échec, après relecture. |
| Qui doit agir | Le demandeur ou le référent, selon les droits. La page nomme la personne. |
| Action suivante | Relire l’état réel. « Clore » n’est offert qu’après cette relecture. Après clôture, l’état final tranché reste lisible. L’interface n’invente pas « Réessayer ». |

### Succès

| Champ | Contenu |
|---|---|
| Libellé | Succès |
| Sens | Les onze conditions du cahier §6.1 sont vraies, y compris une observation réelle et récente. Niveau de preuve : réel vérifié. Une observation simulée, périmée ou absente après l’exécution interdit « Succès ». |
| Qui y fait entrer | Rackloom, seulement si les conditions de succès réel sont toutes vraies. |
| Sorties | Aucune reprise automatique. Un retour arrière est une nouvelle demande. |
| Qui doit agir | Le demandeur, pour lire le compte rendu. |
| Action suivante | Lire le compte rendu, puis l’état de l’application dans l’environnement. |

« Succès » n’apparaît jamais pour une démonstration.

### Terminé (vérification incomplète)

| Champ | Contenu |
|---|---|
| Libellé | Terminé (vérification incomplète) |
| Sens | Les étapes réelles ont été faites. Au moins un contrôle n’a pas pu être mené jusqu’au bout. Niveau de preuve : réel non vérifié. |
| Qui y fait entrer | Rackloom. |
| Sorties | Aucune reprise silencieuse. |
| Qui doit agir | Le demandeur, le référent, ou l’administrateur pour un blocage de plateforme. La page nomme la personne. |
| Action suivante | Lire ce qui n’a pas été vérifié, puis relire l’état réel ou ouvrir une nouvelle demande. |

### Terminé (simulé)

| Champ | Contenu |
|---|---|
| Libellé | Terminé (simulé) |
| Sens | Au moins une étape est simulée, ou toute l’exécution est une démonstration. Une démonstration produit uniquement ce résultat, jamais « Succès ». |
| Qui y fait entrer | Rackloom. |
| Sorties | Aucune. Un retour arrière dont le point de départ est simulé n’est pas proposé comme une correction réelle. |
| Qui doit agir | Le demandeur. |
| Action suivante | Lire le compte rendu. Ce résultat n’est compté comme réussite nulle part. |

### Échec

| Champ | Contenu |
|---|---|
| Libellé | Échec |
| Sens | L’exécution a réellement échoué, ou un contrôle réel a montré que l’application ne répond pas, ou que la version observée n’est pas la version demandée. |
| Qui y fait entrer | Rackloom. |
| Sorties | Aucune reprise automatique. Suites offertes par le serveur : nouvelle demande, retour arrière si le point de départ est réel, relecture de l’état réel. |
| Qui doit agir | Le demandeur, le référent, ou l’administrateur pour un blocage de plateforme. La page nomme la personne. |
| Action suivante | Lire le motif, puis l’action offerte. L’interface n’invente pas « Réessayer ». |

### Annulée

| Champ | Contenu |
|---|---|
| Libellé | Annulée |
| Sens | La demande a été abandonnée avant qu’une exécution ait modifié quoi que ce soit, ou une annulation demandée a abouti avant modification. |
| Qui y fait entrer | Le demandeur, avant l’exécution. |
| Sorties | Aucune. |
| Qui doit agir | Personne. |
| Action suivante | Ouvrir une nouvelle demande si le besoin demeure. |

L’annulation d’une exécution déjà commencée est une demande, pas une garantie. Tant que l’état réel n’est pas connu, la demande n’est pas affichée « Annulée ».

### Enchaînement nominal

1. Brouillon, jusqu’à soumission.
2. En attente d’approbation, si l’environnement l’exige.
3. L’attente visible qui s’applique : avec le préfixe « Approuvée » seulement après une approbation réelle.
4. Au démarrage réel : Exécution en cours, ou Bloquée avant exécution.
5. État final honnête : Succès, Terminé (vérification incomplète), Terminé (simulé), Échec, ou Résultat incertain puis relecture.

---

## 3. Exécution

Une exécution est ouverte par une seule approbation, ou par une soumission lorsque l’environnement n’exige pas d’approbation. Elle a une référence lisible. Elle est visible depuis la demande. Une demande n’a qu’une exécution à la fois.

L’état de l’exécution n’est pas un second résultat concurrent de la demande.

| Libellé | Sens | Qui y fait entrer | Sorties | Qui doit agir | Action suivante |
|---|---|---|---|---|---|
| En attente de démarrage | Aucune étape n’a commencé. La demande affiche l’attente visible. | Rackloom | En cours. Bloquée avant exécution. | Rackloom, ou personne tant que la fenêtre ou l’heure n’est pas atteinte. | Attendre le démarrage affiché. |
| En cours | Au moins une étape a commencé. L’instantané précède toute modification. | Rackloom | Terminée. Terminée (vérification incomplète). Terminée (simulé). En échec. Résultat incertain. | Rackloom | Suivre les étapes. |
| Terminée | Les étapes et les contrôles réels ont été parcourus. « Succès » de la demande seulement si la vérification réelle a réussi. | Rackloom | Aucune. | Le demandeur | Lire le compte rendu. |
| Terminée (vérification incomplète) | Les étapes réelles ont été faites. La vérification manque. La demande affiche « Terminé (vérification incomplète) ». | Rackloom | Aucune. | Le demandeur | Lire ce qui n’a pas été vérifié. |
| Terminée (simulé) | Au moins une étape simulée. La demande affiche « Terminé (simulé) ». | Rackloom | Aucune. | Le demandeur | Lire le compte rendu simulé. |
| En échec | Une étape réelle ou un contrôle réel a échoué. La demande affiche « Échec ». | Rackloom | Aucune reprise automatique. | Demandeur, référent, ou administrateur pour un blocage de plateforme | Lire le motif et l’action offerte. |
| Résultat incertain | On ne sait pas si une étape d’écriture a eu lieu. | Rackloom | Terminée, Terminée (vérification incomplète), Terminée (simulé), ou En échec, après relecture. | Demandeur ou référent | Relire l’état réel. |

---

## 4. Étape

Ordre utile du premier lot :

1. Revérification au démarrage réel.
2. Instantané.
3. Mise en service de la version demandée.
4. Contrôle : l’application répond.
5. Contrôle : la version en service correspond à la version demandée.

Aucune étape de modification ne commence avant l’instantané. Une étape simulée porte « Simulé », y compris lorsqu’elle est « Terminée ». « Terminée » d’une étape n’est pas « Succès » de la demande.

| Libellé | Sens | Qui y fait entrer | Sorties | Qui doit agir | Action suivante |
|---|---|---|---|---|---|
| En attente | L’étape n’a pas commencé. | Rackloom, à l’ouverture de l’exécution. | En cours. Non démarrée. | Rackloom, après l’étape précédente. | Attendre. |
| En cours | L’étape agit, réellement ou en simulation. | Rackloom | Terminée. En échec. Bloquée. Résultat incertain. Annulation demandée. | Rackloom | Suivre l’étape. |
| Terminée | L’étape s’est achevée. Le badge « Simulé » reste visible si elle était simulée. | Rackloom | Aucune. | Personne pour cette étape. | Passer à l’étape suivante, ou lire le compte rendu. |
| En échec | L’étape n’a pas abouti. Le motif est lisible. | Rackloom | Aucune reprise automatique. | Demandeur ou référent, selon le motif. | Lire le motif sur la demande. |
| Bloquée | L’étape ne peut pas commencer ou continuer. Au démarrage réel, la demande passe « Bloquée avant exécution ». | Rackloom | En cours, si le blocage est levé. | Selon le motif. | Celle du motif. |
| Résultat incertain | On ne sait pas si l’étape a écrit. | Rackloom | Terminée ou En échec, après relecture. | Demandeur ou référent. | Relire l’état réel. |
| Annulation demandée | Une personne a demandé l’arrêt. L’arrêt n’est pas garanti. | Le demandeur, si le serveur offre cette action. | Terminée, En échec, Résultat incertain. | Rackloom traite ; le demandeur suit l’état réel. | Lire l’état réel de l’étape. |
| Non démarrée | L’étape n’a pas eu lieu, parce qu’une étape précédente a bloqué, échoué, ou laissé un résultat incertain. | Rackloom | Aucune. | Personne sur cette étape. | Lire le motif de l’étape qui a arrêté la suite. |

---

## 5. Observation

Une observation porte toujours une source, une date et un niveau de preuve, visibles à l’écran. Les situations sont : récente, périmée, absente, plus relevée, simulée, indisponible. « Conforme » et « Écart » ne s’appliquent qu’à la version en service d’une application, lorsque l’observation est réelle et récente. Une machine relevée montre source, date et niveau de preuve, sans « Conforme ». Une observation récente n’est pas un état affiché à elle seule.

| Situation | Libellé affiché | Sens | Qui y fait entrer | Sorties | Qui doit agir | Action suivante |
|---|---|---|---|---|---|---|
| Récente | Pour une application : Conforme, ou Écart. Pour une machine : source, date, niveau de preuve, sans « Conforme ». | Observation réelle, assez récente pour être crue. | Rackloom, après une lecture réelle réussie. | Lecture périmée. Observation indisponible. Non observée depuis le… | Pour une application : personne si Conforme ; référent ou opérateur si Écart. Pour une machine : personne n’a à corriger un écart. | Pour une application : lire l’attendu et l’observé ; en cas d’écart, nouvelle demande si une correction est voulue. Pour une machine : lire source, date et niveau de preuve. |
| Périmée | Lecture périmée depuis le… | Une lecture réelle a existé. Elle n’est plus récente. Jamais « Conforme », jamais « Écart ». | L’horloge. | Observation récente. Observation indisponible. | Administrateur, si la lecture ne se renouvelle plus. | Relancer ou rétablir la lecture. Une mise en service réelle reste bloquée. |
| Absente | Non observé | Aucune lecture n’a encore eu lieu. | Rackloom, avant toute lecture. | Observation récente. Simulé. Observation indisponible. | Administrateur si l’inventaire n’a jamais été collecté. | Collecter l’inventaire, ou attendre la première lecture. |
| Plus relevée | Non observée depuis le… | La machine n’est plus dans la collecte. Elle n’est pas effacée. | Rackloom | Observation récente, si elle est à nouveau relevée. | Administrateur | Rétablir la lecture. Une mise en service réelle est bloquée. |
| Simulée | Simulé | La lecture vient de la démonstration. Jamais « Conforme », jamais « Écart ». Aucune correction réelle n’est offerte. | Rackloom, en démonstration. | Reste « Simulé » tant que la source est simulée. | Personne pour une correction réelle. | En démonstration, le parcours peut continuer, marqué « Simulé », résultat « Terminé (simulé) ». Hors démonstration, une observation simulée de la machine bloque une mise en service réelle. |
| Indisponible | Observation indisponible | La source ne peut pas être lue. Le motif est lisible. | Rackloom | Observation récente. Lecture périmée. | Administrateur | Lire le motif, puis rétablir la source. |

Une lecture périmée ne bascule jamais vers une observation simulée. Un échec de collecte réelle ne bascule jamais vers un inventaire simulé. Hors démonstration, seule une observation récente de la machine autorise une mise en service réelle.

La page de la demande ne montre que le résultat de cette demande. L’état courant de l’application se lit sur la page de l’application, par environnement.

---

## 6. Table « question de l’utilisateur, où l’application y répond »

| Question de l’utilisateur | Où l’application y répond |
|---|---|
| Où suis-je ? | Entrée « Projets », projet courant rappelé. Page du projet : nom, environnements, état. Page de la demande : projet, environnement, nature, référence lisible. |
| Que puis-je faire maintenant ? | Actions offertes par le serveur. Accueil : « À moi d’agir » et « En attente d’une autre personne ». |
| Qui doit agir ? | En tête de chaque projet, demande, exécution et observation. |
| Quelle est l’action suivante ? | Même tête de page. |
| L’appliance est-elle utilisable ? | « Premiers pas » : ce qui manque réellement. Aucun écran ne dit que l’appliance est prête tant qu’aucun projet n’existe, ou tant qu’une étape obligatoire n’est pas réellement faite. |
| Pourquoi je ne vois rien ? | Personne sans rôle : pourquoi, et à qui s’adresser. Administrateur sans rôle projet : existence seulement. Hors périmètre : l’objet n’existe pas. |
| Le projet peut-il recevoir une demande ? | Page du projet : En préparation, Actif ou Clos, avec ce qui manque. |
| Quelle machine puis-je viser ? | Ressources autorisées de l’environnement. Sans inventaire : « inventaire requis ». Sans accès : « accès requis ». |
| La machine est-elle utilisable ? | Grille : joignable, accès valide, observation récente. Rackloom ne prépare pas la machine. Le manque nomme qui peut agir hors Rackloom. |
| Quelle application, quelle version ? | Déclaration d’application, versions publiées ou étiquetées. Branche mouvante refusée. L’écran distingue version sélectionnée, version proposée comme la plus récente, version confirmée, et version du plan approuvé. « Dernière version » : plus récente selon la date de la source, affichée, puis confirmation humaine. |
| Qu’est-ce que je demande ? | « Mettre en service une application » : phrase ou formulaire, même besoin. |
| Puis-je le faire sans IA ? | Oui. Bandeau si l’IA est absente. Le formulaire suffit. |
| Une suggestion est-elle retenue ? | « Proposée par l’assistant (à confirmer) » tant qu’un humain ne l’a pas retenue. Après confirmation : origine de production, plus « confirmée par vous ». |
| Qu’est-ce qui doit encore être validé ? | Grille de vérification. Accueil « À moi d’agir ». |
| Qu’est-ce qui sera modifié ? | Plan de la demande : avant / après, instantané prévu, contrôles, limites. |
| Puis-je essayer sans rien modifier ? | Simulation à blanc. Résultat marqué simulation. |
| Qui doit approuver ? | Plan et page de la demande. Sans approbateur : blocage avant soumission. |
| Où en est ma demande ? | Libellé d’état de la section 2. Jamais « Approuvée » seul. « Approuvée » seulement si une approbation a réellement eu lieu. |
| Pourquoi est-ce bloqué ? | Motif en tête de page, y compris « Bloquée avant exécution ». |
| Que s’est-il réellement passé ? | Compte rendu : prévu, fait, vérifié. Bloc « Décision ». Journal d’audit, sans secret. |
| L’application est-elle en service ? | Page de l’application, par environnement. |
| Le résultat est-il réel ? | État final, badge « Simulé », niveau de preuve. Listes, notifications et chiffres reprennent le même état. |
| Puis-je revenir en arrière ? | Nouvelle demande de nature retour arrière, si le point de départ est réel. |
| Puis-je faire confiance à cette lecture ? | Source, date, niveau de preuve. |
| L’intégration fonctionne-t-elle ? | Écran des intégrations : configurée, joignable, vérifiée, opérationnelle. |
| Un canal m’a-t-il prévenu ? | Accueil « À moi d’agir ». Canal d’e-mail, s’il est branché : vérifié ou non vérifié. |
| Que dit le journal ? | Journal d’audit, périmètre affiché, aucun secret. |
| Puis-je mettre à jour l’appliance ? | Versions signées du nouveau produit seulement. Migration depuis l’ancien produit : « non disponible ». |

---

## 7. Reprise du niveau de preuve

| État final | Dans les listes | Compté comme réussite |
|---|---|---|
| Succès | Succès | Oui |
| Terminé (vérification incomplète) | Terminé (vérification incomplète) | Non |
| Terminé (simulé) | Terminé (simulé) | Non |
| Échec | Échec | Non |
| Résultat incertain | Résultat incertain | Non |
| Bloquée avant exécution | Bloquée avant exécution | Non |

Une liste ne remplace jamais « Terminé (simulé) » par « Succès ». Une notification reprend le même libellé. Le tableau de bord sépare réussies, simulées et en échec. « Réussies » ne compte que des « Succès » réels vérifiés. « Terminé (vérification incomplète) », « Résultat incertain » et « Bloquée avant exécution » ne sont pas des réussites. Les écarts comptés sont seulement ceux d’observations réelles et récentes. Chaque chiffre se rouvre sur les pages de détail. « Premiers pas », l’accueil et le tableau de bord ne mélangent pas démonstration et réel.

---

## 8. Preuve

Cadrage seul. Aucun écran, aucune règle serveur, aucun test n’a été exercé. Niveau de preuve : non vérifié.
