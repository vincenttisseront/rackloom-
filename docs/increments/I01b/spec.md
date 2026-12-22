# Spécification fonctionnelle — Incrément I01b : consolidation I01 sans nouvelle fonctionnalité

Phase 1, analyste-produit. Aucun code. Niveau de preuve de ce texte : non vérifié.

Cette spécification s’appuie sur `docs/produit/`, `docs/architecture/`, `docs/increments/I01/spec.md`, `docs/increments/I01/contrat.md`, `docs/increments/I01/recette.md` et `docs/increments/I01/reserves.md`. Les 26 décisions de `docs/produit/questions.md` et les questions tranchées de I01 s’appliquent. Elles ne sont pas reposées.

Vocabulaire de la constitution, partout. À l’écran : aucun code interne, aucun identifiant tronqué à la place d’un nom, aucun jargon de projet, ni « job », ni « déploiement », ni « serveur » pour le résultat livré.

I01b corrige des réserves I01 déjà constatées. Il n’ajoute aucune fonctionnalité. Une seule recette suit. I02 n’est pas lancé. Aucune fusion n’est promise par ce texte.

Les numéros de réserve ci-dessous sont ceux de `docs/increments/I01/reserves.md`.

---

## 1. Objectif et personas

### 1.1 Objectif

Sur le socle I01 déjà livré, I01b rend vrais les comportements déjà exigés par la constitution, les droits et le journal, là où la recette I01 a constaté un écart. Après I01b :

- les droits répondent comme le cahier l’exige : hors périmètre, l’objet n’existe pas, y compris à l’écriture ; une lecture sans session n’offre aucune action d’administration ; une page ne montre pas l’objet d’un autre écran ; le journal nomme la personne qui lit ;
- le journal d’audit reste unique, en ajout seul, sans secret, lisible jusqu’au nom d’objet, filtrable par une action offerte, avec le niveau de preuve sur chaque ligne, sans détail hors filtre ;
- chaque action offerte apparaît une fois ; le parcours I01 de journal (CA2 de I01) peut alors passer vingt fois de suite.

I01b ne rend pas l’appliance prête à recevoir une demande. Aucun écran ne le dit. I01b ne promet ni ISO, ni premier démarrage, ni mise à jour comme vérifiés.

### 1.2 Ce qui existe et ce qui manque

Existe : I01 fusionné. Connexion locale, premier compte, « Premiers pas », comptes, rôles globaux, journal, catalogue, mode démonstration, personne sans rôle, préparation de worktree. Recette I01 : accepté avec réserves, constats mineurs inscrits dans `docs/increments/I01/reserves.md`.

Manque, et seulement pour les réserves retenues ici : les corrections de droits 2, 4, 5, 7, 14 et 16 ; les corrections de journal 3, 6, 9, 10, 12, 13, 14, 16 et 23 ; la suppression de l’écran en double 19 et 22.

Les réserves 1, 8, 11, 15, 17, 18, 20 et 21 restent hors I01b, rattachées à leur incrément dans `reserves.md`. Ce texte ne les corrige pas et ne les réécrit pas.

### 1.3 Personas concernés

| Persona | Attente dans I01b |
|---|---|
| Administrateur de plateforme | Lire le journal en étant nommé comme personne qui doit agir. Filtrer par une action offerte. Voir chaque action une fois. Activer ou désactiver le mode démonstration seulement une fois connecté. |
| Auditeur global | Lire le journal, liste et détail, avec nom d’objet et niveau de preuve. Filtrer. Aucune écriture. |
| Personne sans rôle | Sur « Projets », ne plus voir l’objet Sans rôle. Hors périmètre, y compris à l’écriture : l’objet n’existe pas. L’explication sans rôle reste sur son écran. |
| Membre de projet (fixture de test I01, aucun projet I02) | Hors périmètre des comptes, du journal, de « Premiers pas » et de l’administration : l’objet n’existe pas, y compris à l’écriture. |
| Personne non connectée | Lire le marquage du mode démonstration s’il est actif. Aucune action d’administration. Un jeton de protection d’écriture anonyme ne reste pas réutilisable. |
| Première personne, à l’amorçage | Créer le premier compte. Le jeton de protection de cette écriture n’est ni éternel, ni réutilisable après usage. |

L’IA n’intervient dans aucun parcours de I01b. Aucune confirmation dans un chat n’attribue un rôle, n’ouvre une session, ni n’écrit au journal.

### 1.4 Écarts entre le prompt I01b, `reserves.md` et la constitution

- `docs/increments/I01/reserves.md` rattache encore les réserves 2 et 5 à I02, la réserve 3 à I05, et les réserves 13, 14, 16, 19, 22 et 23 à I11. Le prompt I01b les retient ici. Cette spécification suit le prompt I01b. Elle ne modifie pas `reserves.md`.
- La réserve 2 porte sur l’écran « Projets » déjà visible en I01. I01b n’ouvre ni création de projet, ni environnement, ni ressource autorisée.
- La réserve 3 porte sur le filtre des secrets déjà exigé dès I01. I01b n’ouvre pas le coffre d’accès machine.
- Les réserves d’honnêteté 1 et 15 portent sur des écrans qu’I02 ne touche pas. Elles restent rattachées à leur incrément. I01b ne les traite pas. ISO, premier démarrage et mise à jour restent non vérifiés, et ne sont pas annoncés comme vérifiés.
- La réserve 20 (écran Comptes, « non disponible » sans nommer la capacité) reste rattachée à I02.
- Aucun de ces écarts ne donne la main à l’IA, n’ajoute de double validation, ni n’affaiblit l’honnêteté de « Premiers pas ».

---

## 2. Parcours nominal

Chaque étape est vue par la personne. Les actions offertes sont celles calculées par le serveur. I01b ne crée aucun écran nouveau. Il corrige le comportement des écrans I01 déjà livrés.

Le jeu de départ de la recette unique : appliance de test I01, comptes de démonstration du socle, identités en `*.demo.invalid`, aucun projet Finance ni Paie, mode démonstration inactif sauf mention contraire.

### 2.1 Droits, personne sans rôle et « Projets » (réserve 2)

1. L’administrateur crée un compte et ne lui attribue aucun rôle, ou la recette utilise le compte de démonstration sans rôle.
2. Cette personne se connecte. Elle arrive sur l’écran sans rôle. Elle lit pourquoi elle ne voit rien et à qui s’adresser : un administrateur de plateforme.
3. Elle ouvre « Projets ». L’écran sans rôle n’est pas présenté comme le résultat de « Projets ». Hors périmètre, le résultat visible est : l’objet n’existe pas. Qui doit agir : la personne. Action suivante : revenir à l’écran sans rôle.
4. Elle revient à l’écran sans rôle. L’explication sans rôle est toujours lisible. Aucune donnée de projet, aucun journal, aucune liste de comptes.

### 2.2 Droits, écriture hors périmètre (réserve 5)

5. La personne sans rôle tente une écriture d’administration : créer un compte, attribuer un rôle, retirer un compte, activer le mode démonstration.
6. Le résultat visible, ou le refus lisible si l’écran n’existe pas pour elle : l’objet n’existe pas. Le refus ne dit pas qu’une action d’administration existe. L’écriture tentée entre au journal comme « action refusée », sans secret, sans révéler l’objet à l’écran.
7. Un membre de projet de la fixture I01 tente la même écriture. Même résultat : l’objet n’existe pas.
8. L’auditeur tente de modifier le journal, ou d’activer le mode démonstration. Le refus reste explicite : le journal est en ajout seul, ou cette action n’est pas permise et un administrateur de plateforme peut agir. Une écriture de compte par l’auditeur suit la lecture des comptes : l’objet n’existe pas.

### 2.3 Droits, jeton de protection avant connexion (réserve 4)

9. Une personne non connectée ouvre l’écran de connexion, ou l’écran d’amorçage si aucun compte n’existe.
10. Elle écrit : se connecter, ou créer le premier compte. L’écriture n’est acceptée que si le jeton de protection de cette visite est encore valide et n’a pas déjà servi.
11. Après usage, ou après expiration, le même jeton ne permet plus une nouvelle écriture. Qui doit agir : la personne. Action suivante : rouvrir l’écran, puis recommencer l’écriture.

### 2.4 Droits, mode démonstration sans session (réserve 7)

12. Personne n’est connectée. Le mode démonstration est inactif, puis actif.
13. La lecture de l’état du mode, sans session, dit si le mode est actif. Si le mode est actif, le marquage permanent reste visible, y compris sur la connexion.
14. Aucune action d’administration n’est offerte : ni activer, ni désactiver. L’écran de connexion n’affiche aucun bouton d’administration.
15. L’administrateur se connecte. Les actions d’administration du mode lui sont alors offertes, avec preuve d’identité récente au moment de l’action.

### 2.5 Journal lu par l’administrateur et par l’auditeur (réserves 14, 16, 13, 9)

16. L’administrateur ouvre le journal d’audit. Le périmètre affiché est « plateforme seule ».
17. Qui doit agir : le nom affiché de cet administrateur. Ce n’est pas « Auditeur ». Action suivante : filtrer, ou ouvrir le détail d’une entrée. L’action suivante reste une action, jamais un libellé de rôle.
18. Chaque ligne de la liste montre la date et heure, le nom de la personne, le libellé d’action, le nom de l’objet, et le niveau de preuve de cette entrée.
19. L’administrateur filtre. Le serveur offre l’action de filtre, libellé « Filtrer ». L’écran affiche ce libellé. Le bouton n’emprunte pas le titre « Journal d’audit ».
20. Il ouvre le détail d’une entrée. Le détail reprend les mêmes libellés que la liste, y compris le nom de l’objet. Aucun secret. Aucun code interne.
21. L’administrateur se déconnecte. L’auditeur se connecte et ouvre le journal. Qui doit agir : l’auditeur. La liste, le filtre, le détail et le niveau de preuve suivent les mêmes règles.

### 2.6 Journal, filtre Période et détail (réserve 23)

22. L’administrateur ou l’auditeur ouvre le détail d’une entrée du jour.
23. Il filtre la période sur « Hier ». La liste dit : aucune entrée ne correspond à ces filtres. Les filtres restent visibles.
24. Le détail de l’entrée du jour n’est plus affiché. La page ne montre que ce qui appartient au filtre courant.
25. Il élargit la période. Les entrées correspondantes reviennent. Un détail ne se rouvre que pour une entrée encore listée.

### 2.7 Journal, ajout seul, secrets, échec de connexion (réserves 3, 6, 10, 12)

26. Une connexion échoue. Le journal reçoit l’entrée « échec de connexion », avec date et heure, personne non identifiée ou nom déjà connu selon la règle I01, libellé d’action, nom d’objet. Aucun secret. Le test serveur de parcours affirme cette entrée ; il ne la saute plus.
27. Une tentative d’ajouter au journal un détail, un nom d’objet ou un nom de personne qui porte une valeur secrète est refusée. L’entrée n’est pas écrite. Aucun secret n’apparaît à l’écran ni au journal.
28. Une tentative de modifier, d’effacer ou de vider le journal est refusée. Les entrées déjà écrites restent lisibles.
29. Le schéma d’échange publié distingue chaque interdiction d’écriture du journal. Deux interdictions distinctes ne partagent pas le même identifiant d’opération.

### 2.8 Écran sans doublon (réserves 19 et 22)

30. L’administrateur ouvre « Premiers pas », « Projets », les comptes et le journal. Chaque action offerte, y compris « Se déconnecter », apparaît une seule fois.
31. L’auditeur ouvre le journal. « Se déconnecter » apparaît une seule fois.
32. La personne sans rôle voit « Se déconnecter » une seule fois.
33. Le parcours I01 qui exerce chaque action jusqu’au détail de journal (CA2 de I01) est rejoué vingt fois de suite, sans échec de désignation d’un bouton en double, y compris après désactivation du mode démonstration.

### 2.9 Recette unique, sans nouvelle fonctionnalité

34. La recette unique de I01b rejoue les parcours I01 déjà recettés, jusqu’au résultat final affiché, puis les critères de cette spécification.
35. Aucun écran ne dit « prête ». Aucun écran n’annonce l’ISO, le premier démarrage ou la mise à jour comme vérifiés.
36. Qui doit agir, pour clore I01b : la recette. Action suivante : une seule recette. I02 n’est pas lancé. Aucune fusion n’est faite dans cet incrément.

---

## 3. Parcours alternatifs et cas d’erreur

Pour chaque cas : message lisible, qui doit agir, action suivante. Aucun message ne contient de secret, de code interne, ni d’identifiant tronqué.

### 3.1 Réserve 2 — « Projets » d’une personne sans rôle

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Personne sans rôle ouvre « Projets » | L’objet n’existe pas. L’écran sans rôle n’est pas le résultat de « Projets ». | La personne | Revenir à l’écran sans rôle. |
| Personne sans rôle ouvre l’écran sans rôle | Vous n’avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme. | Un administrateur de plateforme | S’adresser à un administrateur de plateforme. |
| Administrateur ouvre « Projets » | Aucun projet n’existe. La création est « non disponible ». | L’administrateur | Lire « Premiers pas ». |
| Auditeur ou membre de projet ouvre « Projets » | L’objet n’existe pas. | La personne | Revenir à l’écran de son rôle. |

### 3.2 Réserve 4 — jeton de protection avant connexion

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Écriture anonyme avec un jeton encore valide et non utilisé | L’écriture suit le parcours I01 : connexion, ou création du premier compte. | La personne | Poursuivre le parcours. |
| Jeton déjà utilisé | L’écriture est refusée. Aucun secret n’est répété. | La personne | Rouvrir l’écran, puis recommencer l’écriture. |
| Jeton trop ancien | L’écriture est refusée. Aucun secret n’est répété. | La personne | Rouvrir l’écran, puis recommencer l’écriture. |
| Jeton absent ou refusé | L’écriture est refusée. Le parcours I01 de refus reste lisible. | La personne | Rouvrir l’écran. |

### 3.3 Réserve 5 — écriture hors périmètre

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Personne sans rôle tente de créer un compte, d’attribuer un rôle, de retirer un compte ou de changer le mode démonstration | L’objet n’existe pas. | Un administrateur de plateforme | S’adresser à un administrateur. |
| Membre de projet de la fixture I01 tente la même écriture | L’objet n’existe pas. | Un administrateur de plateforme, ou le référent lorsque I02 aura livré les projets | En I01b : lire le motif. Aucun projet n’est créé. |
| Auditeur tente de modifier le journal | Refus explicite. Le journal est en ajout seul. | Personne : l’action n’est pas offerte | Lire le journal. |
| Auditeur tente d’activer ou de désactiver le mode démonstration | Refus explicite. Qui peut agir : un administrateur de plateforme. | Un administrateur de plateforme | S’adresser à un administrateur. |
| Auditeur tente de créer un compte ou d’attribuer un rôle | L’objet n’existe pas, comme à la lecture des comptes. | Un administrateur de plateforme | S’adresser à un administrateur. |
| Personne non connectée tente une écriture d’administration | La connexion est exigée. | La personne | Se connecter. |

### 3.4 Réserve 7 — mode démonstration sans session

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Lecture sans session, mode inactif | Mode démonstration inactif. Aucune action d’administration. | Personne, tant que personne n’est connectée | Se connecter si une action d’administration est voulue. |
| Lecture sans session, mode actif | Marquage permanent « Mode démonstration actif ». Aucune action d’administration. | Toute personne : lire le marquage. | Lire le marquage. Se connecter comme administrateur pour désactiver. |
| Administrateur connecté | Actions d’activation ou de désactivation offertes selon l’état, avec preuve d’identité récente. | L’administrateur | Activer ou désactiver, ou lire « Premiers pas ». |
| Auditeur ou personne sans rôle connecté | Aucune action d’administration. Le marquage, s’il est actif, reste lisible. | L’administrateur, si le mode doit changer | S’adresser à un administrateur. |

### 3.5 Réserve 14 — qui doit agir sur le journal

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Administrateur lit le journal | Qui doit agir est le nom affiché de cet administrateur. Jamais « Auditeur » à sa place. | L’administrateur | Filtrer, ou ouvrir le détail d’une entrée. |
| Auditeur lit le journal | Qui doit agir est le nom affiché de cet auditeur. | L’auditeur | Filtrer, ou ouvrir le détail d’une entrée. |
| Action suivante égale à un libellé de rôle | Interdit. | Constat de défaut | Aucune action d’utilisateur. |

### 3.6 Réserve 16 — action de filtre du journal

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Journal ouvert par une personne autorisée | L’action de filtre est offerte par le serveur, libellé « Filtrer ». | L’administrateur ou l’auditeur | Filtrer. |
| Filtre sans résultat | Aucune entrée ne correspond à ces filtres. Les filtres restent visibles. L’action de filtre reste offerte. | L’administrateur ou l’auditeur | Élargir la période, ou retirer un filtre. |
| Écran qui inventerait le bouton, ou lui donnerait le titre de l’écran | Interdit. | Constat de défaut | Aucune action d’utilisateur. |

### 3.7 Réserve 3 — secret au journal

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Ajout dont le détail, l’objet ou le nom porte une valeur secrète | L’ajout est refusé. Aucun secret n’est écrit ni affiché. | Constat de défaut si un parcours I01 produisait ce cas | Aucune action d’utilisateur pour masquer le secret. |
| Parcours I01 nominal | Aucun secret dans la liste ni dans le détail. | L’auditeur ou l’administrateur | Lire le journal. |
| Libellé qui parle de preuve d’identité, sans la valeur | Autorisé. Le libellé n’est pas un secret. | L’auditeur ou l’administrateur | Lire l’entrée. |

### 3.8 Réserve 6 — journal vidé

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Tentative de modifier ou d’effacer une entrée | Refus. Le journal est en ajout seul. | Personne : l’action n’est pas offerte | Lire l’entrée. |
| Tentative de vider le journal | Refus. Les entrées restent lisibles. | Personne : l’action n’est pas offerte | Lire le journal. |
| Journal encore lisible après une tentative refusée | Les entrées d’avant la tentative sont toujours là. | L’auditeur ou l’administrateur | Lire le journal. |

### 3.9 Réserve 9 — détail sans nom d’objet

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Détail d’une entrée | Date et heure, nom de la personne, libellé d’action, nom de l’objet. | L’auditeur ou l’administrateur | Lire le détail. |
| Détail sans nom d’objet | Interdit. Le test de bout en bout échoue. | Constat de défaut | Aucune action d’utilisateur. |

### 3.10 Réserve 10 — échec de connexion au journal

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Connexion refusée | La connexion a échoué. Le message ne dit pas si l’identifiant existe. Le journal reçoit « échec de connexion ». | La personne | Vérifier la saisie, ou s’adresser à un administrateur. |
| Test serveur qui saute cette entrée | Interdit. Le test affirme l’entrée. | Constat de défaut | Aucune action d’utilisateur. |

### 3.11 Réserve 12 — interdictions du journal dans le schéma d’échange

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Schéma publié | Chaque interdiction d’écriture du journal a un identifiant d’opération distinct. | Personne à l’écran | Aucune. Le schéma n’est pas un écran. |
| Deux interdictions distinctes avec le même identifiant | Interdit. | Constat de défaut | Aucune action d’utilisateur. |

### 3.12 Réserve 13 — niveau de preuve sur la liste

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Liste du journal | Chaque ligne montre le niveau de preuve de cette entrée. | L’auditeur ou l’administrateur | Lire la liste, ou ouvrir le détail. |
| Niveau seulement dans l’en-tête de l’écran, absent des lignes | Interdit. | Constat de défaut | Aucune action d’utilisateur. |

### 3.13 Réserve 23 — détail hors filtre

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Détail ouvert, puis filtre « Hier » sans entrée | Aucune entrée ne correspond à ces filtres. Le détail de l’entrée du jour disparaît. | L’auditeur ou l’administrateur | Élargir la période, ou retirer un filtre. |
| Filtre qui retire l’entrée dont le détail est ouvert | Le détail disparaît avec l’entrée. | L’auditeur ou l’administrateur | Ouvrir une entrée encore listée, ou élargir le filtre. |
| Page qui montre un détail hors filtre | Interdit. Une page ne montre jamais un résultat qui n’appartient pas à l’objet affiché. | Constat de défaut | Aucune action d’utilisateur. |

### 3.14 Réserves 19 et 22 — actions en double

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Écran I01 d’une personne connectée | Chaque action offerte apparaît une fois. | La personne, selon son rôle | L’action suivante de son écran. |
| Deux boutons « Se déconnecter » | Interdit. | Constat de défaut | Aucune action d’utilisateur. |
| CA2 de I01 rejoué vingt fois | Chaque passage va jusqu’au détail de journal. Aucun passage n’échoue parce que deux boutons portent le même nom. | La recette | Relancer le passage suivant, jusqu’à vingt. |

---

## 4. Règles métier

Les règles I01 restent en vigueur. I01b ajoute les règles de consolidation suivantes. Aucune n’introduit de fonctionnalité nouvelle.

**R1.** I01b ne livre aucune capacité hors des réserves 2, 3, 4, 5, 6, 7, 9, 10, 12, 13, 14, 16, 19, 22 et 23. Il ne crée ni projet, ni intégration, ni demande, ni exécution.

**R2.** L’IA n’intervient dans aucun parcours de I01b. Elle n’a jamais la main.

**R3.** Hors périmètre, y compris à l’écriture, l’objet n’existe pas. Dans le périmètre sans le droit, le refus est explicite, avec un motif lisible et qui peut agir. Un refus explicite ne révèle pas un objet hors périmètre.

**R4.** Une personne sans rôle ne voit aucune donnée de projet. Sur « Projets », l’écran sans rôle n’est pas présenté comme le résultat de l’objet demandé. L’explication sans rôle reste sur l’écran sans rôle.

**R5.** Une personne sans rôle et un membre de projet, hors périmètre des comptes, des rôles globaux et du mode démonstration, reçoivent « l’objet n’existe pas » à la lecture et à l’écriture.

**R6.** L’auditeur lit le journal. S’il tente de modifier le journal ou d’administrer le mode démonstration, le refus est explicite. S’il tente une écriture de comptes ou de rôles, l’objet n’existe pas, comme à la lecture.

**R7.** Un jeton de protection d’écriture anonyme, pour l’amorçage et la connexion, a une durée courte, politique serveur, non recopiée dans l’interface. Il est consommé ou invalidé après usage. Un jeton expiré ou déjà utilisé ne permet plus d’écrire.

**R8.** Sans session, la lecture du mode démonstration peut dire l’état et le marquage. Elle n’offre aucune action d’administration. Ces actions ne sont renvoyées qu’à un administrateur authentifié.

**R9.** Le bandeau du mode démonstration reste visible avant connexion lorsque le mode est actif.

**R10.** Sur le journal, qui doit agir est le nom affiché de la personne autorisée qui lit. L’administrateur n’est pas présenté comme auditeur. L’action suivante reste une action.

**R11.** Filtrer le journal est une action offerte par le serveur, avec un libellé du catalogue. L’interface n’invente pas ce bouton et ne lui donne pas le titre de l’écran.

**R12.** Le journal est unique, en ajout seul. Modifier, effacer ou vider le journal est refusé. L’historique reste lisible. Rien n’est supprimé.

**R13.** Aucun secret n’entre au journal. Si le détail, le nom d’objet ou le nom de personne porte une valeur secrète, l’ajout est refusé.

**R14.** Chaque entrée de journal porte une date et heure, le nom de la personne, le libellé de l’action, le nom de l’objet, et un niveau de preuve. La liste montre le niveau de preuve de chaque entrée. Le détail aussi. Le détail montre le nom de l’objet.

**R15.** Un filtre qui vide la liste, ou qui retire l’entrée ouverte, retire aussi le détail. La page ne montre que le résultat du filtre courant.

**R16.** Un échec de connexion entre au journal. Le test serveur de parcours affirme cette entrée. Il ne la saute pas.

**R17.** Chaque interdiction d’écriture du journal a un identifiant d’opération distinct dans le schéma d’échange publié.

**R18.** Les actions offertes apparaissent une seule fois, telles que le serveur les calcule. L’en-tête et le corps de l’écran ne répètent pas la même action.

**R19.** Après suppression du doublon, le parcours I01 qui relit chaque action jusqu’au détail de journal passe vingt fois de suite.

**R20.** Les tests de bout en bout de I01b lisent les libellés dans le catalogue serveur ou dans la réponse serveur. Aucun test conditionnel. Aucun test ne s’arrête au clic. Chaque test affirme l’absence de code interne et l’absence de secret.

**R21.** I01b ne promet ni ISO, ni premier démarrage, ni mise à jour comme vérifiés. Aucun écran de I01b ne les annonce comme vérifiés.

**R22.** Une seule recette suit I01b. I02 n’est pas lancé. Cette spécification n’autorise aucune fusion.

**R23.** Les droits sont vérifiés par le serveur. Masquer un bouton n’est pas un contrôle.

**R24.** Chaque écran touché par I01b dit qui doit agir et quelle est l’action suivante, tels que le serveur les calcule.

**R25.** Sans projet, aucun écran ne dit que l’appliance est prête. Cette règle I01 reste vraie après I01b.

---

## 5. États visibles et libellés

Chaque libellé appartient au catalogue unique. L’interface ne le redéfinit pas. I01b n’ajoute aucun état de cycle de vie. Il corrige l’affichage d’états déjà livrés.

### 5.1 Personne sans rôle et « Projets »

| État | Libellé visible | Qui doit agir | Action suivante |
|---|---|---|---|
| Connectée, sans rôle, écran sans rôle | Vous n’avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme. | Un administrateur de plateforme | S’adresser à un administrateur de plateforme |
| Connectée, sans rôle, « Projets » | L’objet n’existe pas. | La personne | Revenir à l’écran sans rôle |
| Administrateur, « Projets », aucun projet | Aucun projet n’existe. Création « non disponible ». | L’administrateur | Lire « Premiers pas » |

### 5.2 Mode démonstration

| État | Libellé visible | Qui doit agir | Action suivante |
|---|---|---|---|
| Mode inactif, sans session | Mode démonstration inactif. Aucune action d’administration. | Personne pour administrer | Se connecter si une action d’administration est voulue |
| Mode actif | Mode démonstration actif, marquage permanent y compris avant connexion | Toute personne : lire le marquage. L’administrateur connecté : peut désactiver | Lire le marquage |
| Administrateur connecté, mode inactif | Activer le mode démonstration, action offerte | L’administrateur | Activer, après preuve d’identité récente |

### 5.3 Journal

| Élément | Libellé visible |
|---|---|
| Écran | Journal d’audit |
| Périmètre en I01b | plateforme seule |
| Ajout seul | Aucune action de modification, d’effacement ni de vidage n’est offerte |
| Filtre sans résultat | Aucune entrée ne correspond à ces filtres |
| Action de filtre | Filtrer |
| Ligne de liste | Date et heure, personne, action, objet, niveau de preuve |
| Détail | Mêmes champs, plus le détail lisible, sans secret |
| Qui doit agir, lu par l’administrateur | Le nom affiché de cet administrateur |
| Qui doit agir, lu par l’auditeur | Le nom affiché de cet auditeur |
| Action suivante | Filtrer, ou ouvrir le détail d’une entrée. Jamais un libellé de rôle. |

Libellés d’action du journal, inchangés : création du premier compte ; connexion ; échec de connexion ; déconnexion ; création de compte ; retrait de compte ; attribution de rôle ; retrait de rôle ; preuve d’identité refusée ; activation du mode démonstration ; désactivation du mode démonstration ; action refusée.

### 5.4 Actions offertes

| Élément | Libellé visible |
|---|---|
| Déconnexion | Se déconnecter, une seule fois par écran |
| Interdit | La même action offerte répétée dans l’en-tête et sur l’écran |

### 5.5 Refus de droits

| Situation | Libellé visible |
|---|---|
| Hors périmètre | L’objet n’existe pas. |
| Dans le périmètre, action non permise | Cette action n’est pas permise. Un administrateur de plateforme peut agir. |
| Session absente | Connexion |

### 5.6 Honnêteté inchangée

I01b n’affiche ni « Succès », ni « prête », ni « opérationnelle ». « Premiers pas » continue de lister les manques. Une lecture I01 reste « réel non vérifié », avec « Relevé le … (non vérifié) ». ISO, premier démarrage et mise à jour restent non vérifiés. I01b ne les présente pas comme vérifiés. La réserve 15, qui demande de les dire « non vérifié » là où on pourrait les chercher, reste hors I01b.

---

## 6. Droits par rôle

Les droits restent ceux de `docs/produit/droits.md` et de la spec I01, restreints à ce que I01 a rendu exerçable. I01b corrige les écarts constatés. Légende : **L** lecture · **A** action · **—** hors périmètre, l’objet n’existe pas · **R** dans le périmètre, refus explicite.

| Action | Sans session | Sans rôle | Membre de projet (fixture I01) | Auditeur global | Administrateur de plateforme |
|---|---|---|---|---|---|
| Créer le premier compte, se connecter | A, avec jeton de protection encore valide et non utilisé | — | — | — | — |
| Voir « Premiers pas » | — | — | — | — | L |
| « Projets », état vide I01 | — | — | — | — | L |
| Lister les comptes, créer, retirer, attribuer un rôle global | — | — | — | R à l’écriture si l’écran de journal est le périmètre de lecture ; comptes hors lecture | A, avec preuve d’identité récente lorsque la règle I01 l’exige |
| Lire le journal de plateforme | — | — | — | L | L |
| Filtrer le journal | — | — | — | A de lecture, action offerte | A de lecture, action offerte |
| Modifier, effacer ou vider le journal | — | — | — | R | R |
| Lire l’état et le marquage du mode démonstration | L du marquage et de l’état, sans action d’administration | L du marquage | L du marquage | L du marquage | L |
| Activer ou désactiver le mode démonstration | — | — | — | R | A, avec preuve d’identité récente |
| Voir une donnée de projet I02 | — | — | — | — | — |

Précisions :

- Hors périmètre, lecture et écriture : l’objet n’existe pas. Cela vaut pour la personne sans rôle et pour le membre de projet de la fixture I01, sur les comptes, les rôles, « Premiers pas », le journal et l’administration du mode démonstration.
- L’auditeur lit le journal. Il n’administre pas les comptes ni le mode démonstration. Modifier le journal ou administrer le mode : refus explicite. Écrire un compte ou un rôle : l’objet n’existe pas, comme à la lecture.
- Sans session, aucune action d’administration n’est offerte.
- Cumuler administrateur et auditeur reste permis. Les droits s’additionnent. Qui doit agir sur le journal suit la personne qui lit.
- Aucun rôle n’exécute, n’approuve, ni ne met en service en I01b.

Réponses serveur :

| Situation | Réponse |
|---|---|
| Hors périmètre, y compris à l’écriture | L’objet n’existe pas |
| Dans le périmètre, action non permise | Refus explicite, motif lisible, qui peut agir |
| Personne sans rôle, écran sans rôle | Pourquoi elle ne voit rien ; à qui s’adresser |
| Personne sans rôle, « Projets » | L’objet n’existe pas. L’écran sans rôle n’est pas le résultat de « Projets ». |
| Jeton de protection anonyme expiré ou déjà utilisé | Écriture refusée, motif lisible, sans secret |

---

## 7. Critères d’acceptation

Chaque critère a un test de bout en bout dans le navigateur, qui va jusqu’au résultat final affiché, sauf CA10 et CA11, qui portent sur le journal et le schéma déjà exigés par I01 et se vérifient jusqu’au résultat lisible du journal ou du schéma publié. Le test lit les libellés dans le catalogue serveur ou dans la réponse serveur. Aucun test conditionnel. Aucun test ne s’arrête au clic. Chaque test affirme l’absence de code interne et l’absence de secret.

Jeu de départ : appliance de test I01. Identités en `*.demo.invalid`. Secrets de test hors dépôt, jamais journalisés. Aucun projet Finance ni Paie.

Les critères de I01b sont numérotés CA1 à CA17. Pour la recette unique, chacun est aussi nommé CA-I01b-n, afin de ne pas le confondre avec CA1 à CA14 de I01. CA1 désigne CA-I01b-1, et ainsi de suite.

Les critères ci-dessous sont ceux de I01b. Ils ne remplacent pas la non-régression I01 de CA16.

### CA1 — CA-I01b-1 — Réserve 2 : « Projets » d’une personne sans rôle

Un test de bout en bout :

1. Connecte une personne sans rôle.
2. Constate l’écran sans rôle, avec le message du catalogue.
3. Ouvre « Projets ».
4. Résultat final : l’adresse reste « Projets ». L’objet n’existe pas. L’écran sans rôle n’est pas le résultat affiché. Aucune donnée de projet. Aucun « Premiers pas ». Aucun état vide d’administrateur.
5. Rouvre l’écran sans rôle. Le message sans rôle est toujours lisible.

Le test échoue si « Projets » affiche l’objet Sans rôle, ou si l’explication sans rôle disparaît de l’écran sans rôle.

### CA2 — CA-I01b-2 — Réserve 4 : jeton de protection avant connexion

Un test de bout en bout, sur l’écran de connexion d’une appliance déjà amorcée, et sur l’écran d’amorçage d’une appliance neuve distincte :

1. Ouvre l’écran. Une écriture avec le jeton de la visite peut aboutir selon le parcours I01.
2. Réutilise le même jeton après usage, ou après expiration de la durée courte.
3. Résultat final : l’écriture est refusée. Aucun secret n’apparaît. La personne peut rouvrir l’écran et recommencer.

Le test échoue si un jeton déjà utilisé ou trop ancien permet encore d’écrire.

### CA3 — CA-I01b-3 — Réserve 5 : écriture hors périmètre

Un test de bout en bout, puis la lecture du refus jusqu’au message affiché ou au motif lisible :

1. Personne sans rôle : lecture des comptes, l’objet n’existe pas. Écriture de création de compte, d’attribution de rôle et d’activation du mode démonstration : l’objet n’existe pas. Le refus ne dit pas qu’une action d’administration existe.
2. Membre de projet de la fixture I01 : mêmes écritures, même résultat, l’objet n’existe pas.
3. Auditeur : lecture du journal possible. Modification du journal ou administration du mode démonstration : refus explicite. Écriture de compte : l’objet n’existe pas.

Le test échoue si une écriture hors périmètre révèle l’existence de l’objet d’administration.

### CA4 — CA-I01b-4 — Réserve 7 : mode démonstration sans session

Un test de bout en bout :

1. Sans connexion, mode inactif : l’écran de connexion n’offre ni activation ni désactivation. SSO et annuaire restent « non disponible ».
2. L’administrateur active le mode, avec preuve d’identité récente, puis se déconnecte.
3. Sans connexion, mode actif : le marquage permanent est visible. Aucune action d’administration n’est offerte.
4. L’administrateur se reconnecte. L’action de désactivation lui est offerte.

Le test échoue si une lecture sans session offre une action d’administration, ou si le marquage disparaît avant connexion alors que le mode est actif.

### CA5 — CA-I01b-5 — Réserve 14 : qui doit agir sur le journal

Un test de bout en bout :

1. L’administrateur ouvre le journal. Résultat final : qui doit agir est le nom affiché de cet administrateur, jamais « Auditeur ». L’action suivante est une action.
2. L’auditeur ouvre le journal. Qui doit agir est le nom affiché de cet auditeur. L’action suivante est une action.

Le test échoue si le journal lu par l’administrateur nomme l’auditeur comme personne qui doit agir.

### CA6 — CA-I01b-6 — Réserve 16 : action de filtre offerte

Un test de bout en bout :

1. L’administrateur, puis l’auditeur, ouvrent le journal.
2. L’action de filtre est visible, libellé « Filtrer ». Ce libellé n’est pas « Journal d’audit ».
3. Un filtre sans résultat affiche « Aucune entrée ne correspond à ces filtres. » L’action de filtre reste offerte.

Le test échoue si le bouton de filtre est inventé par l’écran, ou s’il reprend le titre de l’écran.

### CA7 — CA-I01b-7 — Réserve 3 : aucun secret au journal

Un test de bout en bout, après un parcours I01 qui crée un compte et attribue un rôle :

1. L’auditeur lit la liste et le détail. Aucun secret de connexion, aucun jeton, aucune valeur secrète.
2. Une tentative d’ajout au journal dont le détail, l’objet ou le nom porte une valeur secrète est refusée. Aucune entrée ainsi formée n’apparaît.

Le test échoue si un secret apparaît, ou si l’ajout d’une valeur secrète est accepté.

### CA8 — CA-I01b-8 — Réserve 6 : journal impossible à vider

Un test :

1. Lit le journal et compte des entrées déjà écrites, jusqu’au résultat lisible.
2. Tente de modifier, d’effacer et de vider le journal.
3. Résultat final : chaque tentative est refusée. Les entrées d’avant sont encore lisibles, avec leurs libellés.

Le test échoue si le journal peut être vidé, ou si une entrée disparaît.

### CA9 — CA-I01b-9 — Réserve 9 : le détail exige le nom d’objet

Un test de bout en bout reprend le parcours I01 de chaque action jusqu’au détail de journal. Pour chaque entrée :

Résultat final : date et heure, nom de la personne, libellé d’action, nom de l’objet. Aucun secret. Aucun code.

Le test échoue si le détail est déclaré lu sans le nom de l’objet.

### CA10 — CA-I01b-10 — Réserve 10 : échec de connexion affirmé

Un test de parcours serveur, sans sauter d’entrée :

1. Provoque un échec de connexion.
2. Lit le journal.
3. Résultat final : l’entrée « échec de connexion » est présente, lisible, sans secret.

Le test échoue s’il saute cette entrée, ou si l’entrée manque.

### CA11 — CA-I01b-11 — Réserve 12 : identifiants d’interdiction du journal

Un contrôle du schéma d’échange publié :

Résultat final : chaque interdiction d’écriture du journal, sur la liste et sur une entrée, a un identifiant d’opération distinct.

Le contrôle échoue si deux interdictions distinctes partagent le même identifiant.

### CA12 — CA-I01b-12 — Réserve 13 : niveau de preuve sur chaque ligne

Un test de bout en bout :

1. L’auditeur ouvre le journal.
2. Résultat final : chaque ligne visible montre le niveau de preuve de cette entrée. Le détail le montre aussi.

Le test échoue si le niveau de preuve n’apparaît que dans l’en-tête de l’écran.

### CA13 — CA-I01b-13 — Réserve 23 : le filtre retire le détail hors période

Un test de bout en bout :

1. L’administrateur ou l’auditeur ouvre le détail d’une entrée du jour.
2. Filtre la période sur « Hier ».
3. Résultat final : la liste dit qu’aucune entrée ne correspond. Le détail de l’entrée du jour n’est plus affiché. Les filtres restent visibles.

Le test échoue si le détail d’une entrée hors filtre reste à l’écran.

### CA14 — CA-I01b-14 — Réserves 19 et 22 : une seule occurrence de chaque action

Un test de bout en bout parcourt, pour l’administrateur, « Premiers pas », « Projets », les comptes et le journal ; pour l’auditeur, le journal ; pour la personne sans rôle, l’écran sans rôle.

Résultat final : chaque action offerte, y compris « Se déconnecter », apparaît une seule fois.

Le test échoue si deux boutons portent le même libellé d’action offerte.

### CA15 — CA-I01b-15 — CA2 de I01, vingt fois de suite

Après CA14, le parcours I01 qui exerce chaque action jusqu’au détail de journal est rejoué vingt fois de suite, sur la même appliance de test, sans intervention manuelle entre les passages.

Résultat final de chaque passage : chaque action de la liste I01 a une entrée lisible, jusqu’au détail, avec le nom de l’objet. Aucun passage n’échoue.

Le test échoue si un seul des vingt passages échoue.

### CA16 — CA-I01b-16 — Non-régression I01, une seule recette

La recette unique de I01b rejoue les parcours I01 déjà recettés, CA1 à CA14 de la recette I01, jusqu’au résultat final affiché, avec les corrections de I01b.

Résultat final : premier compte, connexion, « Premiers pas » jamais « prête », comptes, rôles, journal lu par l’auditeur, personne sans rôle, mode démonstration, worktree, « Projets » selon le profil, source et date de « Premiers pas », filtre Période, arrivée du membre. CA1 de I01b remplace l’attente I01 qui montrait l’objet Sans rôle sur « Projets ».

Le test échoue si un parcours I01 déjà tenu régresse, hors le changement exigé par la réserve 2.

### CA17 — CA-I01b-17 — Ni ISO, ni premier démarrage, ni mise à jour annoncés comme vérifiés

Un test de bout en bout parcourt les écrans I01 atteignables après I01b.

Résultat final : aucun écran ne dit que l’ISO, le premier démarrage ou la mise à jour sont vérifiés. Aucun écran ne dit « prête ». I01b n’ajoute pas ces capacités.

Le test échoue si un écran présente l’une de ces capacités comme vérifiée.

---

## 8. Hors périmètre

Hors I01b, et laissés dans `docs/increments/I01/reserves.md`, rattachés à leur incrément :

| Réserve | Constat | Incrément de rattachement actuel dans `reserves.md` |
|---|---|---|
| 1 | Premiers pas répète niveau, dates et niveau de preuve | I11 |
| 8 | CA3 ne balaie qu’une liste courte de libellés | I01, hors de la dernière correction |
| 11 | La préparation Playwright avale les erreurs de schéma et de catalogue | I01, hors de la dernière correction |
| 15 | ISO et mise à jour d’appliance absentes comme non vérifiées | I11 |
| 17 | Les tests d’écran figés lisent encore le magasin figé | I01, hors de la dernière correction |
| 18 | Plusieurs actions suivantes restent hors catalogue | I01, hors de la dernière correction |
| 20 | L’écran Comptes affiche « non disponible » sans nommer la capacité | I02 |
| 21 | La spec I01 ne nomme pas encore CA11 à CA14 | I01, hors de la dernière correction |

Les réserves d’honnêteté 1 et 15 portent sur des écrans qu’I02 ne touche pas. Elles restent rattachées à leur incrément.

Hors I01b, déjà hors I01, affiché « non disponible » ou laissé non vérifié :

- création de projet, environnements, référent, ressources autorisées (I02) ;
- connexion vCenter, inventaire (I03) ;
- connexion GitHub, application, versions (I04) ;
- coffre, accès machine (I05) ;
- IA, assistant (I06) ;
- plan, simulation à blanc, approbation, exécution, retour arrière (I07 à I10) ;
- accueil, tableau de bord, notifications, écran unique des intégrations (I11) ;
- ISO, installation guidée, premier démarrage d’appliance de production, mise à jour signée ;
- SSO et annuaire, hors le libellé « non disponible ».

I01b ne lance pas I02. I01b ne fusionne rien. I01b ne réécrit ni `docs/increments/I01/contrat.md`, ni `docs/increments/I01/reserves.md`.

---

## 9. Réel, simulé, non vérifié à la fin de I01b

| Capacité | Niveau attendu à la fin de I01b |
|---|---|
| Corrections de droits 2, 4, 5, 7, 14, 16 | Réel, sur l’appliance de test, à vérifier par la recette unique jusqu’au résultat final. Non vérifié tant que cette recette n’a pas eu lieu. |
| Corrections de journal 3, 6, 9, 10, 12, 13, 14, 16, 23 | Réel, sur l’appliance de test, à vérifier par la recette unique. Non vérifié tant que cette recette n’a pas eu lieu. |
| Écran sans doublon, CA2 de I01 vingt fois de suite | Réel, à vérifier par vingt passages. Non vérifié tant que ces passages n’ont pas eu lieu. |
| Parcours I01 déjà recettés | Non-régression à rejouer dans la même recette unique. |
| Données `*.demo.invalid` et fixture de membre de projet | Simulé comme jeu de démonstration ou de test. Ce n’est pas un projet I02. |
| vCenter, GitHub, IA, coffre, projets I02, demandes, exécution | Non livré. Non vérifié. |
| SSO, annuaire | non disponible. Non vérifié. |
| ISO, premier démarrage, mise à jour | Non vérifié. I01b ne les promet pas comme vérifiés. La réserve 15 reste hors I01b. |
| Première mise en service vérifiée | Non vérifié. Le produit ne l’annonce pas. |

Un test de démonstration ne déclare aucune de ces preuves comme laboratoire. « Succès » n’apparaît nulle part en I01b.

Cette spécification est un cadrage. Aucun écran, aucune règle serveur, aucun test n’a été exécuté pour ce texte. Niveau de preuve : non vérifié.

---

## 10. Questions bloquantes

Aucune de ces réponses ne donne la main à l’IA, ni n’ajoute de double validation.

### Q-I01b-1. « Projets » d’une personne sans rôle

Faut-il montrer « l’objet n’existe pas » sur « Projets », ou ramener la personne à l’écran sans rôle ?

**Réponse par défaut.** Rester sur « Projets » et afficher « L’objet n’existe pas. » Ne pas substituer l’écran sans rôle. L’arrivée après connexion reste l’écran sans rôle. CA1 vérifie le résultat final : l’objet Sans rôle n’est pas le résultat de « Projets ».

### Q-I01b-2. Durée du jeton de protection avant connexion

Quelle durée pour un jeton de protection d’écriture anonyme ?

**Réponse par défaut.** Durée courte, politique serveur, distincte de la session, non recopiée dans l’interface. Le jeton est consommé dès qu’une écriture anonyme est acceptée au contrôle, que la connexion ou l’amorçage réussisse ensuite ou non. Un jeton expiré ou déjà utilisé ne permet plus d’écrire. La personne relit l’écran et recommence. Cette spécification ne fixe pas la durée chiffrée.

### Q-I01b-3. Libellé de l’action de filtre

Quel libellé pour l’action de filtre du journal ?

**Réponse par défaut.** « Filtrer », libellé du catalogue. L’interface affiche ce libellé. Elle n’en invente aucun.

### Q-I01b-4. Qui doit agir lorsque l’administrateur lit le journal

Faut-il nommer la personne, ou le rôle ?

**Réponse par défaut.** Qui doit agir est le nom affiché de la personne autorisée qui lit. Pour l’administrateur, ce n’est jamais « Auditeur ». L’action suivante reste « Filtrer, ou ouvrir le détail d’une entrée ».

### Q-I01b-5. Secret détecté à l’ajout au journal

Si un secret est détecté, faut-il masquer la valeur et écrire quand même, ou refuser l’ajout ?

**Réponse par défaut.** Refuser l’ajout. Aucun secret n’entre au journal, même masqué dans une entrée partielle. Les parcours I01 continuent de ne jamais passer la valeur saisie. I01b ne livre pas le coffre.

### Q-I01b-6. Recette unique et CA11 de I01

La recette I01 exigeait le message sans rôle sur « Projets ». La réserve 2 le refuse. Que rejoue la recette I01b ?

**Réponse par défaut.** Une seule recette. Elle rejoue les parcours I01. Pour « Projets » d’une personne sans rôle, elle applique CA1 de I01b. Les autres profils de « Projets » restent ceux de I01 : administrateur, état vide ; auditeur et membre, l’objet n’existe pas.

---

## 11. Réserves I01b, une par une

Pour chaque réserve retenue : comportement actuel faux, comportement attendu, parcours, erreurs, droits, critère d’acceptation. Le détail reprend `docs/increments/I01/recette.md` et `docs/increments/I01/reserves.md`, complété par la recette I01 du 22 décembre 2026.

### 11.1 Réserve 2 — droits — « Projets » d’une personne sans rôle

**Comportement actuel faux.** Une personne sans rôle ouvre « Projets ». L’adresse reste celle de « Projets ». L’écran affiché est l’objet Sans rôle. La personne lit pourquoi elle ne voit rien, mais la page montre un résultat qui n’appartient pas à l’objet demandé. Côté serveur, la lecture de « Projets » dit déjà que l’objet n’existe pas.

**Comportement attendu.** « Projets » d’une personne sans rôle ne présente pas l’objet Sans rôle. Hors périmètre, l’objet n’existe pas. L’adresse reste « Projets ». L’explication sans rôle reste sur l’écran sans rôle. Aucune donnée de projet.

**Parcours.** §2.1.

**Erreurs.** §3.1.

**Droits.** Personne sans rôle : « Projets » hors périmètre. Administrateur : état vide I01. Auditeur et membre : l’objet n’existe pas.

**Critère.** CA1.

### 11.2 Réserve 4 — droits — jetons de protection anonymes

**Comportement actuel faux.** Tout jeton de protection d’écriture anonyme déjà émis reste valide. La date d’émission est enregistrée puis ignorée. Un ancien jeton, après un nouvel accueil, passe encore le contrôle. Le jeton n’est ni expiré, ni consommé.

**Comportement attendu.** Le jeton a une durée courte. Il est consommé ou invalidé après usage. Un jeton expiré ou déjà utilisé ne permet plus d’écrire. Aucun secret n’apparaît.

**Parcours.** §2.3.

**Erreurs.** §3.2.

**Droits.** Sans session : amorçage ou connexion seulement, avec un jeton encore valide et non utilisé.

**Critère.** CA2.

### 11.3 Réserve 5 — droits — écriture hors périmètre

**Comportement actuel faux.** Une personne sans rôle et un membre de projet lisent les comptes comme un objet qui n’existe pas. Une écriture d’administration répond par un refus qui révèle que l’objet existe. La spec I01 place les comptes hors périmètre pour la personne sans rôle.

**Comportement attendu.** Hors périmètre, y compris à l’écriture, l’objet n’existe pas. Le refus explicite reste réservé au cas « dans le périmètre, sans le droit », notamment l’auditeur qui tente d’écrire.

**Parcours.** §2.2.

**Erreurs.** §3.3.

**Droits.** §6, lignes d’écriture hors périmètre.

**Critère.** CA3.

### 11.4 Réserve 7 — droits — lecture anonyme du mode démonstration

**Comportement actuel faux.** Sans session, la lecture du mode démonstration offre « Activer le mode démonstration », et une action suivante d’administration. L’écriture anonyme reste refusée. L’écran de connexion n’affiche pas ce bouton. Le bandeau doit rester lisible avant connexion.

**Comportement attendu.** Les actions d’administration ne sont renvoyées qu’à un administrateur authentifié. Sans session, l’état et le marquage restent lisibles. Aucune action d’administration.

**Parcours.** §2.4.

**Erreurs.** §3.4.

**Droits.** Sans session : lecture du marquage, aucune action d’administration. Administrateur connecté : activation ou désactivation, avec preuve récente.

**Critère.** CA4.

### 11.5 Réserve 14 — droits et journal — qui doit agir

**Comportement actuel faux.** Le journal attribue « qui doit agir » à l’auditeur, même lu par l’administrateur. L’en-tête de session dit « Administrateur de plateforme ». Le corps du journal dit « Auditeur ». La recette I01 note aussi que le journal attribue l’action à l’auditeur.

**Comportement attendu.** Qui doit agir est le nom affiché de la personne autorisée qui lit. L’administrateur n’est pas présenté comme auditeur. L’action suivante reste une action.

**Parcours.** §2.5, étapes 16 et 17, puis 21.

**Erreurs.** §3.5.

**Droits.** Administrateur et auditeur lisent le journal de plateforme. Chacun est nommé selon sa lecture.

**Critère.** CA5.

### 11.6 Réserve 16 — droits et journal — action de filtre

**Comportement actuel faux.** Le bouton de filtre du journal n’est pas une action offerte. Le formulaire se termine par un bouton qui reprend le libellé « Journal d’audit ». L’interface invente l’action et lui donne le nom de l’écran.

**Comportement attendu.** Le serveur offre une action de filtre, libellé « Filtrer ». L’interface l’affiche. Elle n’invente aucune action.

**Parcours.** §2.5, étape 19.

**Erreurs.** §3.6.

**Droits.** Seuls l’administrateur et l’auditeur, qui lisent le journal, reçoivent l’action de filtre.

**Critère.** CA6.

### 11.7 Réserve 3 — journal — filtre des secrets

**Comportement actuel faux.** Le filtre des secrets du journal est inopérant. L’ajout n’est pas refusé si le détail, l’objet ou le nom porte une valeur secrète. Aucune fuite n’a été observée dans les entrées actuelles, parce que les parcours I01 n’y placent pas la valeur saisie. Le contrôle lui-même ne refuse rien.

**Comportement attendu.** Si le détail, l’objet ou le nom porte une valeur secrète, l’ajout est refusé. Aucun secret n’entre au journal. Un libellé qui parle de preuve, sans la valeur, reste autorisé.

**Parcours.** §2.7, étape 27.

**Erreurs.** §3.7.

**Droits.** Personne n’a le droit d’écrire un secret au journal. L’auditeur et l’administrateur lisent un journal sans secret.

**Critère.** CA7.

### 11.8 Réserve 6 — journal — vidage

**Comportement actuel faux.** La modification et l’effacement d’une entrée sont bloqués. Vider le journal d’un coup réussit encore sur la base de test. L’ajout seul n’est donc pas tenu jusqu’au bout. L’interface n’offre pas cette action.

**Comportement attendu.** Modifier, effacer ou vider le journal est refusé. Les entrées restent lisibles. Rien n’est supprimé.

**Parcours.** §2.7, étape 28.

**Erreurs.** §3.8.

**Droits.** Aucun rôle ne modifie, n’efface ni ne vide le journal.

**Critère.** CA8.

### 11.9 Réserve 9 — journal — nom d’objet dans le détail

**Comportement actuel faux.** Le détail de journal du test de bout en bout n’exige pas le nom d’objet. Une entrée peut être déclarée lue sans ce nom, alors que I01 exige date et heure, personne, action et objet.

**Comportement attendu.** Le détail montre le nom de l’objet. Le test l’exige. Sans ce nom, le test échoue.

**Parcours.** §2.5, étape 20.

**Erreurs.** §3.9.

**Droits.** Lecture du détail : administrateur et auditeur, dans le périmètre « plateforme seule ».

**Critère.** CA9.

### 11.10 Réserve 10 — journal — échec de connexion

**Comportement actuel faux.** Un test serveur de parcours saute l’entrée « échec de connexion ». Le parcours I01 de bout en bout lit bien cette entrée. Le test serveur, lui, ne l’affirme pas.

**Comportement attendu.** Un échec de connexion entre au journal. Le test serveur affirme cette entrée. Il ne la saute pas.

**Parcours.** §2.7, étape 26.

**Erreurs.** §3.10.

**Droits.** La lecture de cette entrée suit les droits du journal : administrateur et auditeur.

**Critère.** CA10.

### 11.11 Réserve 12 — journal — identifiants d’interdiction

**Comportement actuel faux.** Les identifiants d’opération du schéma d’échange sont dupliqués pour l’interdiction d’écriture du journal. Plusieurs interdictions distinctes portent le même identifiant. Une republication pendant les tests a encore permuté des interdictions.

**Comportement attendu.** Chaque interdiction d’écriture du journal a un identifiant d’opération distinct.

**Parcours.** §2.7, étape 29.

**Erreurs.** §3.11.

**Droits.** Aucun droit d’écran. Le schéma n’est pas visible comme jargon à l’utilisateur.

**Critère.** CA11.

### 11.12 Réserve 13 — journal — niveau de preuve sur la liste

**Comportement actuel faux.** La liste du journal n’affiche pas le niveau de preuve de chaque entrée. L’en-tête de l’écran montre un niveau. Chaque ligne montre date, personne, action, objet. Le détail montre le niveau de preuve.

**Comportement attendu.** Chaque ligne de journal montre son niveau de preuve. Le détail le montre aussi.

**Parcours.** §2.5, étape 18.

**Erreurs.** §3.12.

**Droits.** Lecture de la liste : administrateur et auditeur.

**Critère.** CA12.

### 11.13 Réserve 23 — journal — détail hors filtre

**Comportement actuel faux.** Le filtre Période « Hier » vide la liste et affiche « Aucune entrée ne correspond à ces filtres. » Le détail d’une entrée du jour, ouvert avant le filtre, reste affiché sous la liste vide. La page montre un résultat qui n’appartient pas au filtre courant.

**Comportement attendu.** Un filtre qui vide la liste, ou qui retire l’entrée ouverte, retire aussi le détail. La page ne montre que le résultat du filtre.

**Parcours.** §2.6.

**Erreurs.** §3.13.

**Droits.** Lecture et filtre : administrateur et auditeur.

**Critère.** CA13.

### 11.14 Réserves 19 et 22 — doublon d’écran

**Comportement actuel faux.** Les actions offertes sont répétées dans l’en-tête et sur l’écran. Sur « Premiers pas », « Projets », les comptes et le journal, « Se déconnecter » apparaît deux fois. CA2 de I01 peut échouer au rechargement, notamment après désactivation du mode démonstration, parce que deux boutons portent ce nom. Le premier passage Playwright de la recette I01 a échoué ainsi ; le rejeu et le second passage ont réussi. Le journal lui-même n’était pas en cause.

**Comportement attendu.** L’écran en double est supprimé. Chaque action offerte apparaît une fois, telle que le serveur la calcule. CA2 de I01 peut ensuite passer vingt fois de suite.

**Parcours.** §2.8.

**Erreurs.** §3.14.

**Droits.** Chaque persona connecté voit ses actions offertes une seule fois. Aucune action nouvelle n’est ajoutée.

**Critères.** CA14 et CA15.

---

## 12. Preuve

Cadrage seul. Aucun écran, aucune règle serveur, aucun test n’a été exécuté pour cette spécification. Niveau de preuve : non vérifié.
