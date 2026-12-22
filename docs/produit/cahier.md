# Cahier fonctionnel du premier lot

Prompt 01. Cadrage seul. Aucun code. Niveau de preuve de ce texte : non vérifié. Rien n’a été exécuté.

Objectif unique : permettre à une équipe de mettre en service une application issue d’un dépôt GitHub sur une machine existante, relevée dans vCenter, à partir d’une phrase, avec un assistant pas à pas qui fait confirmer chaque point. L’IA aide à formuler le besoin. Elle n’a jamais la main.

Exemple directeur, tel que le demandeur le formule : « Déploie la dernière version de l’application de facturation sur la VM de recette de l’équipe Finance. » Rackloom reformule avec le vocabulaire du produit : projet Finance, environnement de recette, application de facturation, dernière version publiée ou étiquetée, machine de recette autorisée.

Vocabulaire, partout : Projet, Environnement, Machine, Ressource autorisée, Application, Version, Demande, Nature de la demande, Besoin, Plan de la demande, Approbation, Exécution, Étape, Instantané, Observation, Écart, Journal d’audit.

À l’écran, le résultat livré n’est ni un « déploiement », ni un « serveur », ni un « job ». On dit : l’application en service, la version en service, l’exécution. Le prompt parle de « premier déploiement réussi » ; le produit mesure la **première mise en service vérifiée**.

Les réponses par défaut des questions ouvertes s’appliquent tant que Vincent ne les a pas tranchées. Elles sont listées dans `docs/produit/questions.md`.

---

## 1. Personas et attentes

Cinq personas. Une même personne peut cumuler plusieurs rôles, sauf lorsqu’une règle de séparation l’interdit. Les droits sont vérifiés par le serveur. Masquer un bouton n’est pas un contrôle. Hors périmètre : l’objet n’existe pas. Dans le périmètre sans le droit : refus explicite.

### Administrateur de plateforme

Attend de rendre l’appliance utilisable, sans ligne de commande pour le parcours courant.

- Amorcer l’appliance neuve : premier compte, connexion locale, écran « Premiers pas » qui liste ce qui manque réellement.
- Créer des comptes locaux et attribuer les rôles globaux. Attribuer ou retirer un rôle exige une preuve d’identité récente.
- Connecter vCenter et GitHub en lecture seule, tester chaque connexion, voir le niveau réel de chaque intégration : configurée, joignable, vérifiée, opérationnelle.
- Brancher l’IA si elle est souhaitée. L’appliance fonctionne entièrement sans IA.
- Créer un projet, désigner son référent, déclarer ses environnements. Ensuite, sans rôle sur ce projet, ne voir que l’existence du projet : nom, référent, environnements, état.
- Activer le mode démonstration. Tant qu’il est actif, un marquage permanent le dit. Chaque objet garde son niveau de preuve : seul ce que la démonstration produit est « Simulé ». Une lecture ou une mise en service réelle garde ses libellés réels.
- Consulter l’écran unique des intégrations, y compris le relais de sortie et ses limites.
- Mettre à jour l’appliance par une version signée du nouveau produit. Une appliance de l’ancien produit (v0.29.0) ne se voit jamais proposer une version du nouveau produit.

N’attend pas : lire les demandes d’un projet sans rôle, approuver à la place d’un approbateur, fournir une valeur technique à la place du demandeur, ni contourner le journal.

### Référent de projet

Attend de rendre son projet prêt à recevoir des demandes, dans son périmètre seulement.

- Voir le projet dès sa création, ses environnements et son état : en préparation, actif, clos.
- Attribuer les rôles d’opérateur et d’approbateur du projet.
- Choisir, pour chaque environnement, les ressources autorisées parmi les machines de l’inventaire. Une machine issue d’un inventaire simulé est marquée « simulé ».
- Enregistrer dans le coffre l’accès que Rackloom utilisera sur une ressource autorisée, le tester, le renouveler, le retirer. Le secret n’est jamais réaffiché.
- Être le recours nommé lorsqu’une demande est bloquée faute de ressource autorisée, d’accès ou d’approbateur.
- Clore le projet : il reste lisible et n’accepte plus de demande.

N’attend pas : créer une machine, créer un compte sur la machine, créer un dépôt GitHub, ni modifier une valeur technique dans une demande.

### Demandeur

Le demandeur est un opérateur du projet. Il décrit un résultat. Rackloom construit, vérifie et explique le chemin.

- Ouvrir « Mettre en service une application » depuis l’accueil ou le projet. La phrase du demandeur peut rester telle quelle, puis être reformulée.
- Écrire une phrase, ou remplir le formulaire sans IA. Les deux chemins mènent au même dossier.
- Lire une reformulation et un dossier : projet, environnement, application, version, machine, moment souhaité. Chaque valeur montre son origine : saisie par vous, connue de Rackloom, proposée par l’assistant (à confirmer), manquante. Après confirmation, l’origine reste celle de la production, plus « confirmée par vous ».
- Confirmer, corriger ou écarter chaque suggestion. Une suggestion non confirmée n’est pas retenue.
- Lorsque plusieurs correspondances existent, choisir explicitement. Aucune sélection silencieuse.
- Voir la grille de vérification : ce qui est validé, à confirmer, à compléter, bloquant, non disponible, non vérifié ou simulé ; qui peut agir ; quelle est l’action suivante.
- Enregistrer un brouillon et le reprendre.
- Lire le plan de la demande : ce qui est en service, ce qui le sera, l’instantané prévu, les contrôles, les limites, qui peut approuver.
- Lancer une simulation à blanc. Elle ne crée, ne réserve et n’approuve rien.
- Soumettre, suivre l’exécution, lire le compte rendu honnête.
- Demander un retour arrière : c’est une nouvelle demande, avec le même parcours.

N’attend pas : saisir une adresse, un chemin, un secret, un identifiant ou un nom de machine absent d’une source vérifiée ; déclencher une exécution sans les contrôles ; obtenir « Succès » sans vérification réelle.

### Approbateur

Attend de décider une fois, sur un contenu figé, en comprenant ce qui sera modifié.

- Être prévenu lorsqu’une demande attend son approbation, au minimum par l’accueil « À moi d’agir ».
- Ouvrir une page propre à la nature de la demande : besoin, plan de la demande, avant et après, limites, instantané prévu, fenêtre, demandeur, empreinte du plan.
- Approuver ou refuser. Le refus exige un commentaire.
- Relire ensuite le bloc « Décision » : qui, date et heure, commentaire, empreinte. Sans ouvrir la chronologie.
- Comprendre pourquoi il ne peut pas approuver sa propre demande lorsque l’environnement l’exige.

N’attend pas : un second approbateur, un relecteur, un circuit configurable, ni une approbation donnée dans le chat. « Oui » ou « fais-le » dans le chat ne vaut rien.

### Auditeur

Attend un journal unique, lisible, en ajout seul, limité à son périmètre.

- Consulter le journal : filtrable par projet, demande, personne, action et période ; noms et libellés en clair ; détail d’une entrée.
- Voir le périmètre affiché : tous les projets, un projet, ou plateforme seule.
- Relire les transitions, les décisions, les suggestions de l’IA retenues ou écartées, les simulations, les exécutions, les changements de réglages.
- Distinguer un résultat réel vérifié, un résultat réel non vérifié et un résultat simulé.

N’attend pas : un secret dans le journal, un identifiant tronqué à la place d’un nom, un code interne, ni un journal incomplet qui omet les décisions sur les suggestions de l’IA.

### Personne sans rôle

Une personne connectée sans rôle voit pourquoi elle ne voit rien et à qui s’adresser. Elle ne voit aucune donnée de projet.

---

## 2. Parcours de bout en bout

De l’appliance neuve à la première mise en service vérifiée. Chaque état dit qui doit agir et quelle est l’action suivante. Les actions offertes sont celles calculées par le serveur. L’interface n’en invente aucune. L’application fonctionne sans IA. Le mode démonstration permet d’exercer le même parcours. Le bandeau dit que le mode est actif. Seul ce que la démonstration produit est « Simulé ». Les lectures et mises en service réelles gardent leurs libellés réels. « Premiers pas », l’accueil et le tableau de bord ne mélangent pas les deux.

### 2.1 Appliance neuve

1. La première personne crée le compte administrateur de plateforme, avec une preuve d’identité. Aucun secret d’amorçage ne reste dans l’interface après usage.
2. Elle se connecte localement. La connexion locale est le seul mode du premier lot. SSO et annuaire sont affichés « non disponible ».
3. Elle arrive sur « Premiers pas ». L’écran liste ce qui manque : connecter vCenter, connecter GitHub, connecter l’IA (facultatif), créer un premier projet. Pour chaque étape, il montre le niveau réel : non configuré, configurée, joignable, vérifiée, opérationnelle, simulé ou non vérifié. Une étape d’intégration obligatoire n’est faite que si elle est opérationnelle, c’est-à-dire vérifiée réellement et récemment. Sinon « Premiers pas » continue de lister le manque, avec le niveau réel. En démonstration, une étape simulée reste « Simulé » et ne clôt pas une mise en service. Tant qu’aucun projet n’existe, ou tant qu’une étape obligatoire n’est pas réellement faite, aucun écran ne dit que l’appliance est prête. Le texte de fin, s’il existe, dit « utilisable », jamais une mise en service réussie.
4. Si le mode démonstration est actif, le marquage est visible en permanence.

Qui agit : l’administrateur. Action suivante : traiter la première étape manquante de « Premiers pas ».

### 2.2 Intégrations en lecture

5. L’administrateur renseigne la connexion vCenter, la teste, et lit un résultat lisible. vCenter est lu, jamais écrit. Aucune machine n’est créée.
6. La collecte d’inventaire s’exécute. Chaque machine porte une source, une date et un niveau de preuve. Une collecte en échec conserve l’inventaire, affiche le motif, et garde la date de dernière collecte réussie. Dès que la lecture n’est plus récente, l’état est « Lecture périmée », jamais « Conforme ». Un échec de collecte réelle ne bascule jamais vers un inventaire simulé. Une machine qui n’est plus observée passe à « non observée depuis le… » ; elle n’est pas effacée.
7. L’administrateur connecte GitHub en lecture, teste l’accès. GitHub est lu, jamais écrit. La création ou la modification de dépôts n’est pas disponible et n’est jamais suggérée.
8. Facultatif : l’administrateur branche l’IA. Sans IA, un bandeau le dit et le formulaire suffit. L’IA ne reçoit ni secret, ni inventaire technique, ni contenu lu du dépôt, ni valeur technique sensible.
9. Chaque intégration affiche son niveau et ses limites sur l’écran unique des intégrations. Configurée : la connexion est enregistrée. Joignable : un test réel a joint la cible. Vérifiée : la capacité utilisée par le parcours a été exercée réellement. Opérationnelle : cette vérification réelle est récente. Sinon le niveau inférieur reste affiché partout où l’intégration intervient, y compris « Premiers pas » et l’assistant. Un test simulé est « Simulé ». Un test réel non rejoué récemment n’est pas présenté comme encore valide. Chaque test porte source, date et niveau de preuve. Une capacité non disponible ou non vérifiée est affichée comme telle partout où elle intervient.
10. Toute sortie réseau passe par le relais à liste de destinations approuvées. Une destination absente bloque avec un motif lisible.

Qui agit : l’administrateur. Action suivante : créer le premier projet, ou corriger une intégration non opérationnelle.

### 2.3 Projet, environnement, ressources, accès

11. L’administrateur ouvre « Projets », crée le projet Finance : nom, finalité, référent. Le nom du projet est toujours le libellé visible. Un code court, s’il existe, ne remplace pas le nom. Il déclare les environnements. La production n’est jamais choisie par défaut. Un environnement de production exige toujours une approbation par une personne autre que l’auteur de la demande. Un projet « en préparation » dit qui doit agir et l’action suivante.
12. Il vérifie le récapitulatif et publie. Le projet est « en préparation ». Chaque création ou modification est versionnée, montre l’état précédent, exige un motif et entre au journal.
13. Le référent attribue un opérateur (demandeur) et un approbateur distincts lorsque l’environnement l’exige.
14. Le référent choisit les ressources autorisées de l’environnement de recette parmi les machines de l’inventaire. Sans inventaire collecté, l’étape affiche « inventaire requis » et le lien vers la connexion vCenter.
15. Le référent ou l’administrateur enregistre dans le coffre l’accès déjà présent sur la machine, puis teste : joignable, accès refusé, machine injoignable. Chaque test porte source, date et niveau de preuve. Un test simulé est « Simulé ». Un test réel non rejoué récemment n’est pas présenté comme encore valide. Le premier lot ne crée aucun compte sur la machine et ne prépare pas la machine. Une machine sans accès valide affiche « accès requis ».
16. Le projet devient « actif » dès qu’un environnement a une ressource autorisée et, lorsque l’approbation est exigée, un approbateur.

Qui agit : l’administrateur, puis le référent. Action suivante : déclarer l’application, ou autoriser la machine de recette.

### 2.4 Application et versions

17. Dans le projet Finance, un opérateur déclare l’application de facturation en choisissant un dépôt accessible.
18. Rackloom lit le dépôt. Ce qui est lu est marqué « lu ». Ce qui est déduit est marqué « déduit » et doit être confirmé par un humain. La lecture du dépôt et la liste des versions portent source, date et niveau de preuve. Une lecture de démonstration est « Simulé ». Tout secret détecté dans le dépôt est masqué avant affichage, journal et IA.
19. Si la forme n’est pas supportée, le refus est motivé, avec l’action suivante et la personne qui peut résoudre. Aucune autre forme n’est tentée en silence.
20. Rackloom liste les versions disponibles. Une version est une version publiée ou une étiquette. Une branche mouvante n’est jamais proposée, y compris hors production.
21. Dépôt inaccessible, vide, sans version : message lisible, action suivante, qui peut résoudre.

Qui agit : l’opérateur, ou l’administrateur si le dépôt est inaccessible. Action suivante : ouvrir « Mettre en service une application ».

### 2.5 Besoin, depuis la phrase ou le formulaire

Exemple : le demandeur écrit « Déploie la dernière version de l’application de facturation sur la VM de recette de l’équipe Finance. »

22. Étape « comprendre ». Rackloom affiche une reformulation et un dossier : projet Finance, environnement de recette, application de facturation, version, machine de recette, moment souhaité.
23. Chaque valeur montre son origine. Une valeur proposée par l’assistant reste « à confirmer » tant qu’un humain ne l’a pas retenue. Confirmer ne change pas une valeur système en saisie humaine : l’origine affichée reste celle de la production, plus « confirmée par vous » si un humain l’a retenue. Le serveur revalide toute suggestion comme une saisie. Une suggestion refusée est journalisée, et le parcours continue.
24. « Dernière version » n’est retenue que si elle désigne une version publiée ou une étiquette identifiée. Le demandeur confirme. Si plusieurs candidates sont à égalité, choix explicite.
25. « VM de recette » n’est retenue que si une machine de l’inventaire, autorisée dans l’environnement de recette, correspond. Deux correspondances imposent un choix. Aucune machine n’est inventée. Aucune bascule vers un autre environnement.
26. Si la phrase contient un secret, elle est refusée avant tout envoi à l’IA, avec une explication. Le formulaire reste possible.
27. Sans IA, le demandeur remplit le même dossier par le formulaire. Les règles sont identiques.
28. Aucune étape ne parle de création de machine. Aucun champ technique n’est proposé au demandeur.
29. Une demande porte sur un projet, un environnement, une application, une machine. Si la phrase en demande plusieurs, le refus est motivé.

Qui agit : le demandeur. Action suivante : confirmer le dossier, ou choisir parmi les correspondances.

### 2.6 Vérifier et compléter

30. Étape « vérifier ». La grille contrôle au minimum : projet actif ; environnement choisi, production jamais implicite ; machine autorisée dans cet environnement ; observation récente de la machine ; accès valide ; dépôt accessible ; version identifiée ; forme supportée ; fenêtre et absence de gel ; approbateur disponible lorsque l’environnement l’exige ; instantané possible ; contrôles après mise en service définis.
31. Chaque contrôle a un état, une action suivante et la personne qui peut la réaliser. Un contrôle simulé est marqué « simulé ». Un contrôle non vérifié est marqué « non vérifié ».
32. Étape « compléter ». Seulement les questions encore ouvertes, une par une. Le brouillon se reprend à l’identique.
33. Sans approbateur disponible alors que l’environnement l’exige, le blocage est expliqué avant la soumission.
34. Hors démonstration, une observation périmée, absente ou simulée de la machine bloque une mise en service réelle.

Qui agit : le demandeur, ou le référent / l’administrateur selon le contrôle bloquant. Action suivante : celle du premier contrôle non validé.

### 2.7 Plan, instantané prévu, simulation à blanc

35. Le plan de la demande affiche : ce qui sera mis en service, depuis quelle version, vers quelle machine, dans quel environnement ; ce qui est en service aujourd’hui et ce qui le sera après, côte à côte, avec la source, la date et le niveau de preuve de l’observation de l’avant ; ce qui change et ce qui ne change pas ; le contenu de l’instantané qui sera pris ; les contrôles prévus ; les limites et les éléments non vérifiés ou simulés ; qui peut approuver ; la fenêtre prévue ; la possibilité de retour arrière. Si l’observation de l’avant n’est pas réelle et récente, le plan le dit et ne présente pas l’avant comme un fait vérifié.
36. Le plan est figé par une empreinte et a une durée de validité affichée. Modifier le dossier rend le plan caduc et l’indique. Un plan caduc ou expiré dit qui doit agir et l’action suivante.
37. Aucune donnée produite par le système n’est présentée comme saisie par un humain.
38. La simulation à blanc, propre à cette nature de demande, dit : le plan est-il calculable, la version est-elle disponible, l’accès est-il valide, une fenêtre ou un gel bloquerait-il, quels approbateurs sont possibles, quels contrôles sont prévus. Si une information manque, elle dit laquelle. Elle entre au journal. Elle ne crée, ne réserve et n’approuve rien. Son résultat est marqué comme simulation. Il n’est ni « Succès », ni un contrôle après mise en service.

Qui agit : le demandeur. Action suivante : soumettre, ou corriger le dossier.

### 2.8 Soumission et approbation unique

39. Le demandeur soumet. Si l’environnement exige une approbation, la demande passe « en attente d’approbation ». Les approbateurs possibles voient la demande dans « À moi d’agir ». Un canal de notification, s’il est branché, affiche s’il est vérifié ou non.
40. L’approbateur ouvre la page de la demande. En tête : où en est la demande, qui doit agir, action suivante.
41. Il approuve ou refuse. Une seule approbation. Pas de second niveau. L’auteur ne peut pas approuver sa propre demande lorsque l’environnement l’exige ; la page explique pourquoi.
42. L’approbation porte sur le plan, son empreinte, les cibles et le contenu prévu. Elle sert une seule fois. Elle devient caduque si le plan change ou expire.
43. Après la décision, le bloc « Décision » reste affiché.
44. Si l’environnement n’exige pas d’approbation, la demande peut passer à l’exécution après soumission, toujours après revérification au démarrage réel. En production, l’approbation par une autre personne est toujours exigée.
45. Après approbation, les attentes sont explicites : « approuvée, en attente de la fenêtre du… », « approuvée, démarrage prévu le… », ou attente de file. Jamais un libellé qui cache qui doit agir.

Qui agit : l’approbateur, ou Rackloom si aucune approbation n’est exigée. Action suivante : approuver, refuser, ou attendre la fenêtre affichée.

### 2.9 Exécution, vérification, compte rendu

46. Au démarrage réel, Rackloom revérifie : gel, droits, accès, version, plan identique à celui approuvé. Si une condition échoue : « bloquée avant exécution », motif en tête de page, action suivante. Un blocage levé permet de reprendre sans repartir de zéro si le plan est inchangé et encore valide. Sinon, une nouvelle approbation est demandée, avec le motif.
47. Rackloom prend l’instantané et l’affiche. Aucune étape de modification ne démarre avant. L’instantané ne montre aucun secret en clair.
48. L’exécution a sa propre référence lisible, visible depuis la demande. Jamais un identifiant tronqué à la place d’un nom ou d’un libellé. Les étapes s’affichent en direct, avec des libellés lisibles. Une étape simulée porte le badge « Simulé ».
49. Les contrôles après mise en service s’exécutent : l’application répond, et la version en service correspond à la version demandée. Chaque contrôle porte source, date et niveau de preuve.
50. Le compte rendu dit ce qui était prévu, ce qui a été fait, ce qui a été vérifié. L’état final est l’un de ceux de la section 6. « Succès » n’apparaît que si toutes les étapes ont réellement agi et que le résultat a été vérifié. Un contrôle simulé rend le résultat final simulé. Un contrôle absent donne « Terminé (vérification incomplète) ».
51. La page de la demande ne montre que le résultat de cette demande. L’état de la machine n’est jamais présenté comme le résultat de la demande.
52. Une exécution de démonstration va au bout et se termine en « Terminé (simulé) ». Rien n’a été modifié sur une infrastructure réelle. Ce résultat n’est compté comme réussite nulle part. Si le bandeau de démonstration est visible mais que l’exécution est réelle, le résultat suit les règles du réel, y compris « Succès » si les onze conditions de 6.1 sont vraies.
53. Si l’on ne sait pas si la modification a eu lieu : « Résultat incertain ». On relit l’état réel. Tant que la relecture n’a pas tranché, l’état reste « Résultat incertain » et qui doit agir est nommé. « Clore » n’est offert qu’après cette relecture. Toute nouvelle écriture est une action humaine autorisée.

Qui agit : Rackloom pendant l’exécution ; ensuite le demandeur, le référent ou l’administrateur selon l’état final. Action suivante : lire le compte rendu. Après un refus, un échec, un résultat incertain ou un blocage, l’écran nomme qui doit agir et les actions offertes par le serveur : reprendre, nouvelle demande, retour arrière, relire l’état réel, ou clore après relecture. L’interface n’invente pas « Réessayer ».

### 2.10 Après la première mise en service

54. Sur l’application, par environnement, l’utilisateur voit : version attendue, version observée, date, source et niveau de preuve de l’observation, état parmi Conforme, Écart, Lecture périmée, Non observé, Simulé, Observation indisponible. Seule une observation réelle et récente produit « Conforme » ou « Écart ». Chaque état dit qui doit agir et l’action suivante.
55. Un retour arrière vers la version de l’instantané est une nouvelle demande, même parcours, même honnêteté du résultat. « Revenir en arrière » n’est proposé que si le point de départ est réel. S’il est simulé, l’écran le dit. S’il n’y avait aucune version en service, l’instantané le disait ; le retour arrière est alors une nouvelle demande, jamais une suppression silencieuse.
56. L’accueil montre une seule liste « À moi d’agir » et une liste « En attente d’une autre personne ».
57. L’auditeur retrouve dans le journal tout le parcours, sans secret.

Qui agit : le demandeur, le référent ou l’auditeur selon l’écran. Action suivante : lire l’état de l’application, ouvrir une nouvelle demande, ou consulter le journal.

### 2.11 Parcours sans IA, et IA indisponible

Le même dossier, la même grille, le même plan, la même approbation, la même exécution. Un bandeau indique que l’IA est absente ou indisponible. Aucun repli vers un service d’IA non configuré. L’IA n’approuve pas, ne soumet pas, n’exécute pas, ne lit pas un secret, n’invente pas une destination. Un assistant de démonstration est marqué « Simulé » sur l’écran de l’IA et dans le parcours.

Qui agit : le demandeur. Action suivante : remplir le formulaire, ou attendre que l’IA redevienne disponible.

---

## 3. Ce qui fait partie du premier lot

Un seul objectif, tenu de bout en bout, avec écran, règle serveur et test de bout en bout jusqu’au résultat final. Un test qui tourne en démonstration finit en « Terminé (simulé) » et ne prouve pas les onze conditions de la section 6.1. Le lot peut être tenu avec un parcours de démonstration honnête. La première mise en service vérifiée reste « non vérifié » tant qu’elle n’a pas eu lieu sur une infrastructure réelle.

**Socle**

- Appliance installable, premier démarrage guidé, premier compte administrateur.
- Connexion locale, comptes locaux, rôles globaux et rôles par projet, preuve d’identité récente pour attribuer ou retirer un rôle.
- « Premiers pas » honnête. Entrée « Projets ». Projet courant rappelé.
- Journal d’audit unique, ajout seul, filtrable, noms et libellés lisibles, périmètre affiché.
- Catalogue unique des libellés. Actions offertes calculées par le serveur.
- Mode démonstration activable, marquage permanent. Chaque objet garde son niveau de preuve. Seul ce que la démonstration produit est « Simulé ». Il peut coexister avec des intégrations réelles ; toute écriture et toute observation de démonstration restent marquées « Simulé » et n’atteignent aucune cible réelle. Une mise en service réelle peut encore finir en « Succès » si les onze conditions de 6.1 sont vraies.
- Mises à jour par versions signées du nouveau produit, canal et clé distincts de l’ancien. Une appliance v0.29.0 ne se voit jamais proposer une version du nouveau produit. Aucune migration depuis l’ancien produit.

**Projets**

- Créer un projet et ses environnements depuis l’application. Production jamais par défaut.
- États du projet : en préparation, actif, clos. Un projet clos reste lisible et refuse toute nouvelle demande.
- Ressources autorisées choisies dans l’inventaire. Inventaire simulé marqué « simulé ».
- L’administrateur sans rôle sur le projet n’en voit que l’existence.

**Intégrations du premier lot**

- vCenter en lecture seule : connexion, test, inventaire, fraîcheur, source, niveau de preuve.
- GitHub en lecture seule : connexion, test, déclaration d’application, détection de forme, liste des versions, origine « lu / déduit / confirmé ».
- Coffre : enregistrer, tester, renouveler, retirer un accès déjà présent sur une machine autorisée. Secret jamais réaffiché, jamais transmis à l’IA, jamais journalisé.
- IA facultative, via un connecteur, limitée au besoin métier. Suggestions revalidées et confirmées. Phrase contenant un secret refusée avant envoi. L’IA ne reçoit ni inventaire vCenter, ni contenu lu du dépôt, ni journal d’exécution.
- Relais de sortie à liste de destinations approuvées. Toute sortie réseau y passe, y compris vCenter, GitHub, l’IA, la machine cible, les notifications et les mises à jour.
- Notifications : l’accueil « À moi d’agir » suffit pour que le lot soit utilisable. L’e-mail peut prévenir un approbateur ; s’il n’est pas exercé en conditions réelles, il s’affiche « non vérifié ». Aucune notification ne qualifie de réussite un résultat simulé, et aucune ne contient de secret.

**Parcours de mise en service d’une application**

- Nature de demande : mettre en service une application. Plus tard dans le même lot : nature « retour arrière ».
- Assistant pas à pas : comprendre, vérifier, compléter. Formulaire équivalent sans IA. Entrée d’écran : « Mettre en service une application ».
- Plan de la demande, empreinte, durée de validité, avant / après, instantané prévu.
- Simulation à blanc propre à cette nature.
- Soumission, approbation unique lorsque l’environnement l’exige, séparation auteur / approbateur.
- Exécution par le seul chemin d’écriture de Rackloom, revérification au démarrage réel, instantané avant toute modification, contrôles, compte rendu.
- États finaux honnêtes. Résultat incertain suivi d’une relecture de l’état réel.
- Observation de la version en service, avec source, date et niveau de preuve.
- Retour arrière à partir de l’instantané, comme nouvelle demande. Il n’est pas exigé pour prononcer le premier « Succès », mais le plan montre déjà que l’instantané le rend possible. S’il n’est pas encore livré, l’écran dit « non disponible ».
- Accueil « À moi d’agir », tableau de bord minimal : réussies, simulées et en échec séparées ; délai jusqu’à l’application vérifiée ; écarts réels ; intégrations non opérationnelles. Chaque chiffre a une définition identique à celle des pages de détail. Le délai ne compte que des « Succès » réels. Un chiffre qu’on ne peut pas rouvrir dans le périmètre de la personne n’est pas affiché. Les chiffres se recalculent depuis les pages de détail.

**Forme d’application du premier lot**

- Une application conteneurisée décrite dans le dépôt. Toute autre forme est refusée avec un motif clair.

**Règles de sécurité inscrites dans le lot**

- Un secret n’est jamais réaffiché, jamais journalisé, jamais envoyé à l’IA, jamais mis dans une URL, un message d’erreur ou une notification.
- Toute suggestion de l’IA est revalidée par le serveur et confirmée par un humain. « Oui » dans le chat ne vaut rien.
- Un seul chemin d’écriture : l’exécuteur. On n’exécute que le plan approuvé, identifié par son empreinte, revérifié au démarrage réel, après instantané.
- En production, une seule approbation, par une personne autre que l’auteur. Aucun second niveau.
- Une cible indisponible bloque avec un motif lisible. Jamais de bascule. La production n’est jamais le défaut.
- Les jetons vCenter et GitHub sont en lecture seulement.
- Une désactivation de vérification de certificat, si elle est permise, est visible, auditée, réservée à l’administrateur, avec avertissement permanent. Défaut : seulement pour vCenter.
- Chaque tâche de fond est spécifiée et testée avec les droits exacts de production.

---

## 4. Ce qui n’en fait pas partie

Ces capacités sont hors du premier lot. Elles sont affichées « non disponible » partout où un utilisateur pourrait les chercher ou les demander. Elles ne sont jamais suggérées par l’IA. Aucun écran ne laisse croire qu’elles ont eu lieu.

| Hors premier lot | Conséquence visible |
|---|---|
| Création de machine | L’inventaire montre des machines existantes. Aucune demande ne crée de machine. « Premiers pas », l’accueil et le projet le disent. |
| Comptes sur la machine | Rackloom utilise un accès déjà présent, enregistré dans le coffre. Il ne crée ni ne modifie les comptes de la machine. |
| Kubernetes | Aucune cible, aucun inventaire, aucune exécution Kubernetes. |
| Découverte des machines par accès distant | Les machines viennent de l’inventaire vCenter, ou de l’inventaire de démonstration marqué « simulé ». |
| Plan d’assemblage multi-composants | Une demande porte sur une application, une machine, un environnement. Pas d’assemblage de plusieurs composants. |
| Import depuis un outil d’automatisation existant | Aucun import de contenus d’automatisation. |
| Création ou modification de dépôts GitHub | Lecture seule. L’action n’est pas proposée et n’est jamais suggérée. |
| Pilotage avancé | Pas de capacité, de coût, de rapport périodique élaboré, de recherche globale, ni de tableaux au-delà du tableau de bord minimal. |
| Connexion SSO et annuaire | Connexion locale seulement. Affiché « non disponible ». |
| Écriture dans vCenter | Lecture seule. |
| Écriture dans GitHub | Lecture seule. |
| Migration depuis l’ancien produit | Canal et clé distincts. Affiché « non disponible ». |
| Préparation de la machine | Rackloom n’installe ni compte, ni runtime, ni réseau. Il dit ce qui manque et qui peut agir hors Rackloom. |

Restent aussi hors premier lot, et doivent être affichés s’ils sont visibles quelque part : gels et calendriers avancés au-delà de ce qui bloque déjà une exécution ; certificats personnels ; nom interne d’un service ; analyse d’images.

---

## 5. Limites à afficher tant qu’elles existent

Une limite se voit à l’endroit où l’utilisateur agit, pas seulement dans une page d’aide. Une capacité absente est « non disponible ». Une étape simulée porte « Simulé ». Le mode démonstration est marqué en permanence. Aucun faux succès.

**Limites de périmètre, à afficher dès le premier lot**

- Les machines ne sont pas créées. Seules des machines existantes, relevées dans vCenter, peuvent être autorisées.
- Les comptes sur la machine ne sont pas créés. Un accès déjà présent doit être enregistré dans le coffre.
- Kubernetes n’est pas disponible.
- La découverte des machines par accès distant n’est pas disponible.
- Le plan d’assemblage multi-composants n’est pas disponible.
- L’import de contenus d’automatisation n’est pas disponible.
- La création et la modification de dépôts GitHub ne sont pas disponibles.
- Le pilotage avancé n’est pas disponible.
- La connexion se fait par compte local. SSO et annuaire ne sont pas disponibles.
- vCenter et GitHub sont en lecture seule.
- La migration depuis l’ancien produit n’est pas disponible.

**Limites d’honnêteté, à afficher tant que la preuve manque**

- Mode démonstration : le bandeau dit que le mode est actif. Seul ce que la démonstration produit est « Simulé ». Un résultat de démonstration n’est jamais « Succès », « Conforme », « Écart », ni un chiffre de réussite. Les lectures et mises en service réelles gardent leurs libellés réels.
- Inventaire de démonstration : chaque machine et chaque ressource autorisée qui en vient est « simulé ».
- Intégration seulement configurée, ou joignable, ou non vérifiée en conditions réelles : le niveau réel est affiché, jamais « opérationnelle » par défaut.
- Observation absente, périmée, simulée ou indisponible : « Non observé », « Lecture périmée », « Simulé » ou « Observation indisponible ». Jamais « Conforme » ni « Écart ».
- IA non branchée, ou branchée mais non vérifiée avec un modèle réel : l’écran de l’IA et le parcours le disent. Le formulaire reste disponible.
- Canal de notification non vérifié en conditions réelles : affiché comme tel à côté du canal.
- Contrôle après mise en service impossible : l’état final est « Terminé (vérification incomplète) », jamais « Succès ».
- « Premiers pas » ne dit jamais que l’appliance est prête s’il manque un projet, ou si une étape obligatoire n’est pas réellement faite.
- Mise à jour de l’appliance : tant que le passage d’une version à la suivante n’a pas été vérifié de bout en bout, l’écran le dit.
- Ancien produit : l’écran de mise à jour du nouveau produit n’offre que ses propres versions signées. Une appliance v0.29.0 ne reçoit aucune proposition de version du nouveau produit.
- Première mise en service vérifiée réelle : tant qu’aucun laboratoire réel n’est autorisé, cette réussite reste « non vérifié ». Le produit ne l’annonce pas.

**Limites de droits et de séparation**

- Sans rôle, la personne voit pourquoi elle ne voit rien.
- L’administrateur sans rôle sur un projet n’en voit que l’existence.
- En production, l’auteur ne peut pas approuver sa propre demande. L’écran l’explique.
- L’IA n’a jamais la main. Une confirmation dans le chat ne vaut pas soumission, ni approbation, ni exécution.

**Libellés d’intégration et d’observation**

Une intégration distingue toujours : configurée, joignable, vérifiée, opérationnelle.

| Situation | Libellé attendu |
|---|---|
| vCenter ou GitHub non configuré | « non configuré » |
| Collecte jamais réussie | « inventaire requis » |
| Machine sans accès valide | « accès requis » |
| Observation réelle et récente, attendu = observé | « Conforme » |
| Observation réelle et récente, attendu ≠ observé | « Écart » |
| Observation réelle trop ancienne | « Lecture périmée depuis le … » |
| Jamais observé | « Non observé » |
| Source injoignable | « Observation indisponible » |
| Objet ou résultat produit par la démonstration | « Simulé » |
| Information lue dans le dépôt | « lu » |
| Information déduite | « déduit », à confirmer |
| Valeur proposée par l’assistant | « proposée par l’assistant (à confirmer) » |
| Vérification de certificat désactivée | Avertissement permanent |

---

## 6. Définition mesurable de « premier déploiement réussi »

Le prompt parle de « premier déploiement réussi ». Dans le produit, on mesure la **première mise en service vérifiée** d’une application.

### 6.1 Ce qui compte comme réussi

La première mise en service est réussie si, et seulement si, toutes les conditions suivantes sont vraies en même temps.

1. **Parcours complet.** Une demande de nature « mettre en service une application » a été créée depuis une phrase ou depuis le formulaire, confirmée par un humain, soumise, et a donné lieu à une exécution. Aucune étape critique n’a été sautée.
2. **Cible réelle et autorisée.** Le projet est actif. L’environnement est celui demandé. La machine est une ressource autorisée de cet environnement, issue d’un inventaire réel, avec une observation réelle et récente au moment du plan et au démarrage. La production n’a pas été choisie implicitement.
3. **Application et version identifiées.** L’application vient d’un dépôt GitHub lu réellement. La forme est supportée. La version est une version publiée ou une étiquette, identifiée avant le plan. Aucune branche mouvante.
4. **Accès réel.** Un accès valide, enregistré dans le coffre, a été testé réellement sur cette machine. Aucun secret n’apparaît dans le compte rendu.
5. **Approbation conforme.** Si l’environnement l’exige, toujours en production : une seule approbation, par une personne autre que l’auteur, liée au plan et à son empreinte, utilisée une seule fois. Aucune seconde validation.
6. **Instantané réel.** L’instantané a été pris avant toute modification. Il contient la version en service et sa configuration, ou dit explicitement qu’aucune version n’était en service.
7. **Exécution réelle.** Chaque étape a réellement agi. Aucune étape n’est simulée. Le plan exécuté est identique au plan approuvé, revérifié au démarrage réel.
8. **Vérification réelle.** Les contrôles après mise en service ont été exécutés réellement et ont réussi : l’application répond, et la version observée en service est la version demandée. Chaque contrôle a une source réelle, une date, un niveau de preuve, et il est récent.
9. **Affichage honnête.** L’état final de la demande est « Succès ». Le compte rendu dit ce qui était prévu, ce qui a été fait et ce qui a été vérifié. La page ne montre pas le résultat d’un autre objet.
10. **Reprise partout.** Listes, accueil, notifications et tableau de bord comptent cette demande comme réussie, et seulement elle. Les chiffres se recalculent depuis la page de la demande.
11. **Journal.** Transitions, suggestions retenues ou écartées, simulation éventuelle, décision, instantané, exécution et résultat figurent au journal, sans secret.

Si une seule de ces conditions manque, le résultat n’est pas « réussi ».

Le retour arrière n’est pas exigé pour prononcer ce premier « Succès ». L’instantané doit déjà le rendre possible.

### 6.2 Ce qui ne compte jamais comme réussi

| Situation | État final | Compté comme réussite |
|---|---|---|
| Exécution de démonstration, même si tout le parcours a été exercé | Terminé (simulé) | Non |
| Une seule étape simulée, y compris un contrôle simulé | Terminé (simulé) | Non |
| Étapes réelles faites, contrôles non exécutés ou incomplets | Terminé (vérification incomplète) | Non |
| L’application ne répond pas, ou la version observée n’est pas la version demandée | Échec | Non |
| On ne sait pas si la modification a eu lieu | Résultat incertain, puis relecture | Non, tant que la relecture n’a pas tranché |
| Condition fausse au démarrage réel | Bloquée avant exécution | Non |
| Observation simulée, périmée ou absente après l’exécution | Pas « Succès » ; l’observation porte son vrai état | Non |
| « Premiers pas » terminé, projet créé, aucune mise en service | Appliance utilisable, pas une mise en service réussie | Non |

Une simulation à blanc n’est pas une mise en service. Un brouillon n’est pas une mise en service. Une demande en attente d’approbation n’est pas une mise en service. Un inventaire lu n’est pas une mise en service.

### 6.3 Deux preuves distinctes à ne pas confondre

- **Parcours de démonstration exercé** : le premier lot permet de tout parcourir sans infrastructure réelle. Le résultat final est « Terminé (simulé) ». C’est une preuve de parcours, pas une mise en service réussie.
- **Première mise en service réussie** : les onze conditions de 6.1. Elle exige une infrastructure réelle, des lectures réelles et des contrôles réels. Tant que cette preuve n’existe pas, le produit ne l’annonce pas.

« Succès » n’est affiché que si toutes les étapes ont réellement agi et que le résultat a été vérifié. Sinon, l’état final dit ce qui s’est passé : Terminé (vérification incomplète), Terminé (simulé), Échec, Résultat incertain, Bloquée avant exécution.

---

## 7. Réponses par défaut retenues pour ce cahier

Ces réponses s’appliquent tant que les questions de `docs/produit/questions.md` ne sont pas tranchées.

- Forme : une application conteneurisée décrite dans le dépôt. Les autres formes sont refusées avec un motif clair.
- Version : une version publiée ou une étiquette, dans tous les environnements. Jamais une branche mouvante.
- Contrôles : l’application répond et la version en service correspond à la version demandée. Les deux sont exigés pour « Succès ».
- Instantané : la version en service et sa configuration, suffisantes pour un retour arrière. Pas de cliché hyperviseur.
- Machine : déjà joignable, déjà capable de recevoir la forme, accès déjà enregistré. Rackloom ne prépare pas la machine.
- IA : facultative. Le formulaire suffit.
- Démonstration : ne clôt pas la première mise en service vérifiée.
- Ancien produit : pas de migration. Canal et clé distincts.
- Approbation hors production : seulement si l’environnement l’exige. Toujours en production. Un seul niveau.
- Notifications : l’accueil « À moi d’agir » suffit. Un canal non exercé en réel est « non vérifié ».
- Retour arrière : dans le premier lot comme demande distincte. Non exigé pour le premier « Succès ».
- Accès machine : déjà existant, enregistré par l’administrateur ou le référent.

---

## 8. Écarts entre le prompt et la constitution

- Le prompt dit « déploiement » et « VM ». La constitution réserve « Machine » et interdit « déploiement » pour désigner le résultat livré. Ce cahier garde la phrase du demandeur telle quelle, puis reformule.
- Le prompt dit « premier déploiement réussi » sans distinguer le simulé. Les règles d’honnêteté imposent la définition de la section 6.
- Le prompt ne cite pas le retour arrière. L’instantané « suffisant pour un retour arrière » l’inclut comme suite du lot, pas comme condition du premier « Succès ».
- Aucune de ces réponses ne donne la main à l’IA, ni n’ajoute de double validation.

---

## 9. Preuve

Ce document est un cadrage. Rien n’a été exécuté. Aucun écran, aucune règle serveur, aucun test de bout en bout n’existe encore pour le nouveau produit. Niveau de preuve de ce texte : non vérifié.

Les erreurs historiques à ne pas reproduire, sans reprendre l’architecture de l’ancien produit : une exécution simulée terminée en réussite ; une lecture simulée du parc présentée comme conforme ; un écran qui déclare l’appliance prête sans projet ; une page de demande qui affiche le résultat d’un autre objet ; une capacité absente visible seulement dans un écran secondaire ; un assistant jamais exercé avec un modèle réel présenté comme vérifié ; une mise à jour jamais exercée présentée comme vérifiée.
