# Contrat I01b : consolidation I01, sans nouvelle fonctionnalité

Incrément I01b. Phase 1, cadrage. Aucun code. Niveau de preuve de ce texte : non vérifié.

Ce contrat est la seule interface entre zones. Il sert la consolidation de I01 déjà fusionné (pull request #137). `docs/increments/I01b/spec.md` n’existait pas au moment de cette rédaction : le contrat s’appuie sur `docs/increments/I01/spec.md`, `docs/increments/I01/contrat.md`, `docs/increments/I01/recette.md`, `docs/increments/I01/reserves.md`, `docs/produit/` et `docs/architecture/`. Si la spec I01b arrive ensuite et diverge, l’orchestrateur aligne les deux au point de contrôle.

I01b corrige uniquement les réserves listées ci-dessous. I02 n’est pas lancé. Aucune fusion n’est demandée par ce contrat. Aucune capacité hors I01 n’est livrée.

Vocabulaire de la constitution, partout. À l’écran : aucun code interne, aucun identifiant tronqué, aucun jargon de projet, aucun mot interdit.

Hors I01b, les réserves I01 n° 1, 8, 11, 15, 17, 18, 20 et 21 restent ouvertes. Elles ne sont ni corrigées ni promises ici.

---

## 0. Réserves traitées

| # | Constat I01 | Correction exigée par I01b |
|---|---|---|
| 2 | `/projets` d’une personne sans rôle affiche l’objet Sans rôle | L’écran de l’objet demandé. Hors périmètre : « L'objet n'existe pas. » L’objet Sans rôle reste sur son propre écran. |
| 4 | Jetons CSRF anonymes ni expirés ni consommés | Un jeton anonyme expire. Il est consommé après usage. Un jeton expiré ou déjà consommé est refusé. |
| 5 | Écriture hors périmètre d’une personne sans rôle ou d’un membre de projet répond 403 | Hors périmètre, y compris à l’écriture : l’objet n’existe pas. Le 403 reste réservé au cas « dans le périmètre, sans le droit ». |
| 7 | Lecture anonyme du mode démonstration offre une action d’administration | Sans session, et pour toute personne qui n’est pas administrateur : aucune action d’administration. Le bandeau reste lisible. |
| 14 | Le journal attribue « qui doit agir » à l’auditeur, même lu par l’administrateur | Qui doit agir est la personne autorisée qui lit. |
| 16 | Le bouton de filtre du journal n’est pas une action offerte | Le serveur offre l’action de filtre. Le libellé vient du catalogue. |
| 3 | Filtre des secrets du journal inopérant | Le filtre refuse l’ajout si un secret entrerait au journal. Aucun secret au journal. |
| 6 | `TRUNCATE` du journal non bloqué | Ajout seul, y compris contre `TRUNCATE`. |
| 9 | Le détail de journal du test n’exige pas le nom d’objet | Le test du détail exige le nom d’objet. |
| 10 | Un test serveur saute « échec de connexion » | Le test serveur affirme cette entrée. Aucun saut. |
| 12 | Identifiants d’opération OpenAPI dupliqués pour l’interdiction du journal | Chaque opération d’interdiction a un identifiant unique. |
| 13 | La liste du journal n’affiche pas le niveau de preuve | Chaque ligne montre son niveau de preuve, déjà renvoyé par le serveur. |
| 23 | Le filtre Période « Hier » vide la liste mais laisse le détail d’une entrée du jour | Un filtre qui vide la liste, ou qui exclut l’entrée ouverte, retire aussi ce détail. |
| 19 | Actions offertes répétées dans l’en-tête et sur l’écran | Chaque action offerte apparaît une seule fois. |
| 22 | CA2 peut échouer au rechargement : deux boutons « Se déconnecter » | Après 19, un seul bouton. CA2 n’est plus ambigu. |

Les deux constats majeurs déjà corrigés en I01 (libellé de date selon le niveau de preuve ; séparation de qui doit agir et de l’action suivante) restent tenus. I01b ne les rouvre pas.

---

## 1. Notions touchées

I01b n’introduit aucune notion. Il resserre des notions déjà posées par I01.

| Notion | Sens conservé | Ce que I01b fixe |
|---|---|---|
| Personne | Compte local. Nom affiché, identifiant, état. | Inchangé. |
| Rôle | Droit global, ou de projet dès qu’un projet existe. « Sans rôle » n’est pas une attribution. | Inchangé. En I01b, aucun projet I02 n’est créé. Le membre de projet reste une fixture de test I01, identités `*.demo.invalid`. |
| Session | Présence authentifiée. Distincte de la preuve récente. | Inchangé. Expiration après 30 minutes d’inactivité, politique serveur. |
| Jeton de protection des écritures anonymes | Jeton exigé pour l’amorçage et la connexion, avant toute session. | Durée courte. Usage unique. Jamais journalisé. Jamais affiché comme secret de connexion. |
| Objet visible | Ce que la page demandée doit montrer. | Une page ne montre jamais un autre objet à la place de celui demandé. |
| Journal d’audit | Unique, ajout seul, sans secret. | Filtre des secrets opérant. `TRUNCATE` bloqué. Liste et détail portent le niveau de preuve. |
| Catalogue des libellés | Source unique, zone serveur. | Ajout du libellé de l’action de filtre. Aucune table de libellés dans l’interface. |
| Actions offertes | Calculées par le serveur, déjà filtrées. | Filtre du journal ajouté. Lecture anonyme du mode démonstration : aucune action d’administration. Affichage unique. |
| Mode démonstration | Réglage d’appliance. Bandeau permanent s’il est actif. | Lecture du bandeau distincte de l’administration. |
| Projet | Notion du modèle. I01b ne crée aucun projet. | `/projets` reste l’état vide administrateur, ou l’absence hors périmètre. |

Cardinalités inchangées : une entrée de journal n’est jamais modifiée ni retirée ; un jeton anonyme sert au plus une écriture anonyme.

---

## 2. États, transitions, déclencheurs et libellés

Lieu unique : le serveur d’application, zone `serveur/`, propriétaire dev-serveur. L’interface, les intégrations et les tests ne définissent aucun état, aucun libellé, aucune transition.

Les états I01 restent ceux de `docs/increments/I01/contrat.md` §2 et §12. I01b ajoute ou précise uniquement ce qui suit. Les identifiants de construction n’apparaissent pas à l’écran.

### 2.1 Objet demandé et personne sans rôle

| Écran demandé | Personne sans rôle, session ouverte | Libellé visible | Qui doit agir | Action suivante |
|---|---|---|---|---|
| Arrivée après connexion, ou `/sans-role` | L’objet Sans rôle | « Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme. » | Un administrateur de plateforme | S’adresser à un administrateur de plateforme |
| `/projets` | L’objet Projets n’existe pas pour elle | « L'objet n'existe pas. » | La personne | Revenir à un écran de son périmètre. |

Règle : l’URL `/projets` demande l’objet Projets. L’interface n’y substitue pas l’objet Sans rôle. Le message Sans rôle reste vrai sur l’écran Sans rôle et à l’arrivée après connexion. CA6 reste : la personne sans rôle voit pourquoi elle ne voit rien, à l’arrivée. CA11 est rejoué avec le résultat I01b : sur `/projets`, la personne sans rôle voit l’absence de l’objet Projets, pas le message Sans rôle, pas « Aucun projet n'existe », pas Premiers pas, aucune donnée de projet.

Le membre de projet sur `/projets` voit déjà « L'objet n'existe pas. ». Ce résultat est conservé. L’administrateur voit toujours l’état vide et la création « non disponible ».

### 2.2 Jeton de protection des écritures anonymes

| État | Sens | Qui y fait entrer | Sorties |
|---|---|---|---|
| Émis | Jeton lié à une lecture d’accueil sans session, horodaté. | Serveur, à l’accueil anonyme, après amorçage réussi tant qu’aucune session n’est ouverte, et après déconnexion. | Consommé, ou expiré. |
| Consommé | Le jeton a servi à une écriture anonyme (amorçage ou connexion), que l’écriture ait ensuite réussi ou échoué pour un autre motif. | Serveur, dès que le contrôle du jeton a accepté l’écriture. | Aucune réutilisation. |
| Expiré | La durée de validité est dépassée. | Horloge serveur. | Aucune réutilisation. |

Durée : politique serveur, jamais recopiée dans l’interface. Défaut : 15 minutes après l’émission. Un jeton absent, inconnu, expiré ou déjà consommé produit le même refus lisible déjà au catalogue : « La demande n'a pas pu être acceptée. Recommencez depuis l'écran. » Aucun jeton n’entre au journal, dans une URL, ni dans un message.

Après un refus d’écriture anonyme, l’interface relit l’accueil pour obtenir un jeton nouveau. Elle ne réutilise pas le jeton précédent.

Le jeton de session authentifiée reste distinct. L’accueil pendant une session valide ne remplace pas le jeton de session.

### 2.3 Hors périmètre, y compris à l’écriture

Règle I01, désormais tenue aussi à l’écriture :

| Situation | Réponse serveur | Journal |
|---|---|---|
| Hors périmètre, lecture ou écriture | L’objet n’existe pas. Motif : « L'objet n'existe pas. » | Une écriture tentée hors périmètre entre au journal comme « action refusée », sans secret, sans révéler l’objet à l’écran de la personne. |
| Dans le périmètre, action non permise | Refus explicite, motif lisible, qui peut agir. | « action refusée », sans secret. |

Personnes visées par la réserve 5 : personne sans rôle ; membre de projet (fixture I01). Objets hors de leur périmètre en I01 : Premiers pas, Projets, Comptes, rôles, Journal d’audit, administration du mode démonstration.

Même règle pour toute écriture I01 dont la lecture correspondante répond déjà « l’objet n’existe pas ». Exemple : l’auditeur lit les comptes en absence ; une écriture de compte ou de rôle par l’auditeur répond aussi « l’objet n’existe pas ».

Restent des refus explicites, dans le périmètre :

- l’auditeur qui tente de modifier ou d’effacer le journal : le journal est dans son périmètre de lecture ; l’écriture est refusée, motif « Le journal est en ajout seul. » ;
- l’auditeur qui tente d’activer ou de désactiver le mode démonstration : le bandeau est lisible ; l’administration est refusée, motif lisible, un administrateur de plateforme peut agir.

Une lecture hors périmètre n’ajoute pas d’entrée. Q-I01-7 reste : la consultation du journal n’entre pas au journal.

### 2.4 Mode démonstration, lecture et administration

| Lecteur | Ce qui est renvoyé | Actions offertes |
|---|---|---|
| Sans session | État, libellé, bandeau s’il est actif, niveau de preuve. | Aucune. Ni « Activer le mode démonstration », ni « Désactiver le mode démonstration ». |
| Personne connectée qui n’est pas administrateur | Même lecture du bandeau. | Aucune action d’administration. |
| Administrateur, session ouverte | État, libellé, bandeau, niveau de preuve. | Activer si inactif ; désactiver si actif. Preuve d’identité récente exigée à l’enregistrement. |

Qui doit agir, lecture sans session ou hors administration : personne n’administre depuis cette lecture. Action suivante : lire le marquage s’il est actif ; sinon aucune action d’administration. L’administrateur authentifié conserve : qui doit agir = Administrateur de plateforme ; action suivante du catalogue.

Le bandeau reste visible avant connexion dès que le mode est actif. Libellé : « Mode démonstration actif ».

### 2.5 Journal : qui doit agir, filtre, niveau de preuve

Le journal n’a toujours pas d’autre cycle que « ajout seul ».

| Lecteur autorisé | Qui doit agir | Action suivante |
|---|---|---|
| Administrateur de plateforme | Le nom affiché de cet administrateur | Filtrer, ou ouvrir le détail d’une entrée |
| Auditeur global | Le nom affiché de cet auditeur | Filtrer, ou ouvrir le détail d’une entrée |

« Auditeur » n’est plus renvoyé comme qui doit agir lorsque l’administrateur lit. Un libellé de rôle n’est jamais l’action suivante.

Chaque entrée, en liste comme en détail, porte : date et heure, nom de la personne, libellé d’action, nom d’objet, périmètre, niveau de preuve. En I01b, les entrées du socle restent « réel non vérifié », sauf objet réellement produit par la démonstration, qui resterait « simulé ». Aucune entrée I01b n’est « réel vérifié » du seul fait d’un test.

Libellés de filtre déjà au catalogue : Personne, Action, Projet, Période, Aujourd'hui, Hier, 7 derniers jours, 30 derniers jours. Liste vide de filtre : « Aucune entrée ne correspond à ces filtres. »

### 2.6 Ajout seul, y compris le vidage de table

| Tentative | Résultat |
|---|---|
| Modifier ou effacer une entrée par l’échange | Refus. Motif : « Le journal est en ajout seul. » |
| `UPDATE` ou `DELETE` en base | Bloqué. Données inchangées. |
| `TRUNCATE` de la table du journal | Bloqué. Données inchangées. |

La migration qui pose ce blocage est additive. Elle n’efface aucune entrée. Une migration impossible laisse les données inchangées.

### 2.7 Libellés ajoutés au catalogue

Un seul ajout de libellé d’action, zone serveur :

| Action | Libellé |
|---|---|
| Filtrer le journal | Filtrer |

Les autres libellés I01 restent inchangés, y compris « Se déconnecter », « Voir le détail », « Journal d'audit », « L'objet n'existe pas. », les trois niveaux de preuve, « réel non vérifié ».

---

## 3. Actions offertes par état et règle de calcul

Seul le serveur calcule les actions offertes. Règle I01, inchangée, dans cet ordre : identifier la personne ; hors périmètre, aucune action et l’objet n’existe pas ; dans le périmètre sans le droit, refus explicite ; retenir les actions compatibles avec l’état ; retirer toute action dont une précondition manque ; renvoyer la liste déjà filtrée, chaque action avec son libellé.

L’interface affiche cette liste. Elle n’invente aucun bouton de filtre. Elle n’ajoute pas « Réessayer ». Un bouton masqué n’est pas un contrôle.

### 3.1 Sans session

| État | Actions offertes |
|---|---|
| Appliance non amorcée | Créer le compte administrateur. |
| Appliance amorcée | Se connecter. SSO et annuaire « non disponible », sans action. |
| Lecture du mode démonstration | Aucune action d’administration. Le bandeau peut être visible. |

### 3.2 Administrateur de plateforme, session ouverte

Inchangé pour les comptes, les rôles, Premiers pas, Projets, le mode démonstration et la déconnexion.

Journal, liste : le serveur offre « Filtrer » et « Voir le détail ». « Se déconnecter » appartient à la session, pas à une seconde liste concurrente. « Filtrer » a pour libellé le catalogue « Filtrer ». Le libellé d’écran « Journal d'audit » n’est pas le libellé du bouton de filtre.

### 3.3 Auditeur global

Consulter le journal, filtrer, voir le détail, se déconnecter. Aucune création de compte, aucun rôle, aucune administration du mode démonstration. Le filtre est offert : l’auditeur lit.

### 3.4 Personne sans rôle

Se déconnecter. Aucune action de projet, de compte, de journal, ni d’administration du mode démonstration. Sur `/projets`, aucune action de l’objet Projets : l’objet n’existe pas.

### 3.5 Membre de projet (fixture I01)

Actions de son arrivée, déjà calculées. Aucune action de comptes, de journal, de Premiers pas, ni d’administration du mode démonstration. Écriture vers ces objets : l’objet n’existe pas.

### 3.6 Affichage unique des actions (réserves 19 et 22)

Chaque clé d’action offerte apparaît une seule fois sur l’écran visible.

| Famille | Où elle apparaît | Exemples |
|---|---|---|
| Session et navigation | En-tête, une fois | Se déconnecter ; Premiers pas ; Projets ; Journal d'audit ; Activer ou Désactiver le mode démonstration |
| Objet ouvert | Sur l’objet, une fois | Créer un compte ; Attribuer un rôle ; Filtrer ; Voir le détail |

« Se déconnecter » n’apparaît que dans l’en-tête. CA2, et tout parcours qui clique « Se déconnecter », trouve un seul bouton de ce libellé. Le test n’a plus à choisir parmi deux boutons. Un rechargement après désactivation du mode démonstration laisse ce compte à un.

L’interface ne recopie pas dans le corps de page une action déjà rendue dans l’en-tête. Elle ne retire pas une action que le serveur offre : elle la rend une fois, à l’endroit de sa famille.

---

## 4. Échanges interface / serveur / intégrations

### 4.1 Source unique

Inchangée : FastAPI publie `contrat/echange/` ; le catalogue est exporté dans `contrat/libelles/` ; propriétaire dev-serveur. Les types de l’interface et des tests sont générés ou dérivés. L’interface ne redéfinit aucun état, libellé ou action.

Toute lecture d’objet visible renvoie au minimum : identité lisible, état et libellé, qui doit agir, action suivante, actions offertes, niveau de preuve.

Les écritures portent la session, ou le jeton anonyme hors session, et la protection contre la falsification de requête. Un secret de connexion n’entre jamais dans une URL, un journal, une erreur ou une réponse après saisie.

### 4.2 Enveloppe d’erreur

Le serveur renvoie un motif lisible, qui doit agir, et l’action suivante. L’interface affiche ce motif. Elle n’affiche pas le code HTTP ni un identifiant interne.

| Situation | Réponse serveur | Écran |
|---|---|---|
| Jeton anonyme absent, inconnu, expiré ou déjà consommé | Refus lisible déjà au catalogue | Recommencer depuis l’écran, après relecture de l’accueil |
| Hors périmètre, lecture ou écriture | L’objet n’existe pas | Absence. Jamais un refus qui révélerait l’objet. Jamais l’objet Sans rôle à la place de Projets. |
| Dans le périmètre, droit insuffisant | Refus explicite, qui peut agir | Motif |
| Journal, modification ou effacement | Le journal est en ajout seul | Motif. Aucune action d’effacement offerte. |
| Secret qui entrerait au journal | L’ajout est refusé. Aucune entrée partielle. | Aucun secret. Si l’écran est atteint : motif lisible, sans la valeur. |
| Filtre de période inconnu | Motif déjà au catalogue | Les filtres restent visibles. |

### 4.3 Interface → serveur

Les opérations I01 restent. I01b précise les suivantes.

**Lire l’accueil non authentifié**

- Renvoyé : inchangé, plus un jeton anonyme nouveau, horodaté côté serveur.
- Un jeton précédent n’est pas prolongé.

**Créer le premier compte / Se connecter**

- Demandé : jeton anonyme encore valide et non consommé, plus les champs I01.
- Effet serveur : le jeton est consommé dès que le contrôle l’accepte.
- Erreurs : jeton expiré ou consommé ; confirmation différente ; identifiants refusés, sans dire si l’identifiant existe.

**Lire Projets**

- Personne sans rôle, membre, auditeur : l’objet n’existe pas.
- Administrateur : état vide I01, création « non disponible ».
- L’interface, sur `/projets`, affiche cette réponse. Elle n’appelle pas l’objet Sans rôle pour remplir `/projets`.

**Écrire hors périmètre** (comptes, rôles, retrait, administration du mode démonstration, modification du journal)

- Personne sans rôle ou membre de projet : l’objet n’existe pas.
- Auditeur, journal : refus explicite d’ajout seul.
- Auditeur, administration du mode démonstration : refus explicite.
- Auditeur, comptes et rôles : l’objet n’existe pas, comme à la lecture.

**Lire le mode démonstration**

- Sans session : état, libellé, bandeau, niveau de preuve, actions offertes vides.
- Administrateur : actions d’administration selon l’état.
- Autre personne connectée : lecture du bandeau, aucune action d’administration.

**Lire le journal**

- Demandé : filtres projet, personne, action, période.
- Renvoyé : périmètre « plateforme seule » ; qui doit agir = nom affiché du lecteur autorisé ; action suivante du catalogue ; actions offertes dont « Filtrer » et « Voir le détail » ; chaque entrée avec son niveau de preuve.
- Liste vide de filtre : message lisible, filtres toujours visibles.

**Lire le détail d’une entrée**

- Renvoyé : mêmes champs, dont le nom d’objet et le niveau de preuve, plus le détail lisible, sans secret.
- Hors périmètre : l’objet n’existe pas.

**Filtrer** n’est pas une écriture. Aucune entrée de journal n’est ajoutée par un filtre.

### 4.4 Serveur → intégrations

I01b ne change aucun fait d’intégration. Les intégrations continuent de renvoyer uniquement des faits : sources de démonstration actives ou non, date, motif. Elles ne nomment aucune action offerte. La lecture anonyme du mode démonstration calcule l’absence d’action côté serveur, à partir de la session, pas à partir d’un libellé d’intégration.

Aucune sortie réseau externe. vCenter, GitHub, IA, coffre d’accès machine : hors I01b, « non disponible » là où I01 l’affiche déjà.

### 4.5 Schéma d’échange, interdiction du journal

Les opérations qui refusent `PUT`, `PATCH` et `DELETE` sur le journal, avec ou sans référence d’entrée, ont chacune un identifiant d’opération unique dans le schéma publié. Deux méthodes, ou deux chemins, ne partagent pas le même identifiant. La republication du schéma ne permute plus ces identifiants.

### 4.6 Démarrage

Ordre I01 inchangé : PostgreSQL locale, migrations additives, pas de création du premier compte à la place de la personne. La migration I01b qui bloque `TRUNCATE` s’applique comme les autres. SQLite interdit.

---

## 5. Événements du journal d’audit

Ajout seul. Aucun secret, aucun secret de connexion, aucun jeton de session, aucun jeton anonyme.

Les déclencheurs I01 restent. I01b précise :

| Déclencheur | Libellé d’action | Nom d’objet attendu | Périmètre |
|---|---|---|---|
| Premier compte créé | création du premier compte | Nom affiché du premier compte | plateforme seule |
| Connexion réussie | connexion | Nom affiché de la personne | plateforme seule |
| Connexion refusée, identifiant inconnu ou secret incorrect | échec de connexion | Connexion | plateforme seule |
| Compte retiré qui tente de se connecter | échec de connexion | Nom affiché du compte | plateforme seule |
| Déconnexion | déconnexion | Nom affiché de la personne | plateforme seule |
| Compte créé | création de compte | Nom affiché du compte créé | plateforme seule |
| Compte retiré | retrait de compte | Nom affiché du compte retiré | plateforme seule |
| Rôle attribué | attribution de rôle | Nom affiché, puis le libellé du rôle | plateforme seule |
| Rôle retiré | retrait de rôle | Nom affiché, puis le libellé du rôle | plateforme seule |
| Preuve d’identité récente refusée | preuve d’identité refusée | Nom affiché de la personne | plateforme seule |
| Mode démonstration activé ou désactivé | activation / désactivation du mode démonstration | Appliance | plateforme seule |
| Écriture tentée sans le droit, y compris hors périmètre | action refusée | Libellé lisible de l’objet visé, jamais un secret | plateforme seule |
| Tentative de modifier ou d’effacer le journal, dans le périmètre | action refusée | Journal d'audit | plateforme seule |

Filtre des secrets, désormais opérant :

- avant tout ajout, le serveur examine le détail, le nom d’objet et le nom de personne ;
- si une valeur secrète y figure (secret de connexion saisi, secret initial, jeton de session, jeton anonyme, ou toute valeur déjà refusée comme secret), l’ajout est refusé et aucune entrée n’est écrite ;
- les libellés qui parlent de preuve ou de « secret de connexion » sans porter la valeur restent autorisés ;
- une boucle qui constate un interdit sans refuser l’ajout est un défaut ;
- un test serveur tente d’ajouter une entrée contenant une valeur secrète de test et affirme l’absence d’entrée et l’absence de la valeur au journal.

Chaque entrée conserve son niveau de preuve. Le test du détail (réserve 9) exige le nom d’objet, en plus de la date, du nom de la personne et du libellé d’action.

Le test serveur du parcours (réserve 10) affirme que « échec de connexion » figure parmi les actions du journal. Il ne saute plus cette entrée.

---

## 6. Niveau de preuve et marquage simulé

Niveaux du catalogue : réel vérifié, réel non vérifié, simulé.

Règles I01 conservées, plus :

- chaque ligne de la liste du journal affiche le niveau de preuve de cette entrée, tel que le serveur le renvoie ; l’en-tête de liste ne remplace pas ce marquage de ligne ;
- le détail continue d’afficher le même niveau que la ligne ;
- une lecture I01b du socle reste « réel non vérifié » tant que la recette I01b n’a pas exercé le parcours ; le contrat lui-même est non vérifié ;
- le bandeau de démonstration ne change pas le niveau d’une entrée réelle ;
- les comptes `*.demo.invalid` restent des identités de test ;
- ISO, premier démarrage d’appliance, mise à jour, vCenter, GitHub, IA, projets I02 : non livrés, non vérifiés. I01b ne les affiche pas comme vérifiés. La réserve 15 (les dire « non vérifié » là où on pourrait les chercher) reste hors I01b.

Fraîcheur : I01b n’a toujours pas d’observation de machine. Aucune lecture n’invente une source.

---

## 7. Répartition du travail

Zones exclusives : `docs/architecture/zones.md`. Un agent ne modifie que sa zone. Un besoin hors zone devient une demande à l’orchestrateur. En phase 3, ce contrat ne change qu’avec l’accord de l’orchestrateur, puis information de tous les agents concernés.

Les agents de réalisation ne modifient ni `docs/`, ni `compose/`, ni `.cursor/worktrees.json`.

| Agent | Zone | Travail I01b | Réserves | Dépend de |
|---|---|---|---|---|
| dev-serveur | `serveur/`, `contrat/echange/`, `contrat/libelles/`, `appliance/demarrage-serveur.*`, `appliance/environnement.exemple` | Expiration et consommation des jetons anonymes ; écriture hors périmètre → l’objet n’existe pas ; lecture du mode démonstration sans action d’administration hors administrateur ; qui doit agir du journal selon le lecteur ; action « Filtrer » et libellé ; filtre des secrets opérant ; migration additive contre `TRUNCATE` ; test serveur de « échec de connexion » sans saut ; identifiants d’opération uniques ; niveau de preuve déjà présent sur chaque entrée, conservé ; tests unitaires de ces règles | 3, 4, 5, 6, 7, 10, 12, 14, 16 (calcul et catalogue) | Rien d’une autre zone pour commencer |
| dev-interface | `interface/` | `/projets` d’une personne sans rôle affiche la réponse de l’objet Projets, jamais l’objet Sans rôle ; bouton de filtre rendu depuis l’action serveur et le libellé du catalogue ; niveau de preuve sur chaque ligne ; détail retiré si le filtre l’exclut ; chaque action offerte une seule fois | 2, 13, 16 (affichage), 19, 23 | Catalogue et schéma serveur pour « Filtrer » ; le reste peut commencer sur le contrat |
| dev-integrations | `integrations/`, `appliance/demarrage-integrations.*` | Aucun changement de fait. Relire que la lecture du mode démonstration ne renvoie toujours aucun libellé ni aucune action. Ne pas modifier le serveur. | aucune réserve propre | Contrat §4.4 |
| testeur-e2e | `tests/e2e/`, `tests/jeux/` | Détail de journal : exiger le nom d’objet ; CA2 : un seul « Se déconnecter », plus d’ambiguïté ; CA11 : `/projets` sans rôle montre l’absence de l’objet Projets ; CA13 : filtre « Hier » retire aussi le détail hors filtre ; rejouer CA1 à CA14 jusqu’au résultat final | 9, 22, et non-régression | spec I01, ce contrat, appliance démarrable |

Parallélisme de la phase 3 :

- dès l’ouverture, dev-serveur, dev-interface et testeur-e2e avancent en parallèle sur ce contrat ;
- dev-interface peut traiter 2, 13, 19 et 23 avant la publication du libellé « Filtrer » ; l’affichage du filtre attend le catalogue ou la réponse serveur, sans inventer le libellé ;
- testeur-e2e écrit les assertions depuis ce contrat, sans les adapter au code ; CA2 et CA11 ne sont stables qu’après les corrections d’interface 19 et 2, et après la règle serveur 5 pour les écritures ;
- le rejeu complet CA1 à CA14 attend que serveur et interface aient livré leurs réserves ;
- dev-integrations n’a pas de livrable de correction ; son absence de changement se constate en parallèle.

Hors zone et hors I01b : vCenter, GitHub, IA, création de projet, exécuteur, ISO, et les réserves 1, 8, 11, 15, 17, 18, 20, 21.

---

## 8. Jeux de données partagés

Jeux I01 conservés. Aucun secret réel. Identités en `*.demo.invalid`. Secrets de test hors Git, jamais journalisés. Chaque worktree garde sa base PostgreSQL isolée.

### 8.1 Appliance neuve

Aucun compte. Mode démonstration inactif. Aucun projet. CA1 à CA4, CA6 à CA10, et les parcours I01b de droits, CSRF, journal et démonstration, partent de cette appliance, ou d’une remise à neuf de test.

### 8.2 Personnes

| Nom affiché | Identifiant | Rôle I01b |
|---|---|---|
| Admin Démo / administrateur du parcours | `admin@rackloom.demo.invalid` ou l’administrateur créé pendant CA1 | Administrateur de plateforme |
| Auditeur | compte créé pendant le parcours, rôle Auditeur | Auditeur, portée globale |
| Personne sans rôle | compte créé sans attribution | Sans rôle |
| Membre de projet | fixture I01, `*.demo.invalid` seulement | Rôle de projet de test. Ni Finance, ni Paie. |

Les projets Finance et Paie ne sont pas chargés.

### 8.3 Sondes I01b, sans secret réel

- un jeton anonyme d’accueil, réutilisé après une écriture anonyme : doit être refusé ;
- un jeton anonyme dont l’horloge de test dépasse 15 minutes : doit être refusé ;
- une écriture de compte par la personne sans rôle et par le membre : « L'objet n'existe pas. » ;
- une lecture du mode démonstration sans session : aucune action d’administration ;
- une tentative d’ajout au journal d’une valeur secrète de test : aucune entrée, valeur absente ;
- `TRUNCATE` du journal sur la base de test, avec les droits de production : échec, entrées toujours présentes ;
- journal lu par l’administrateur : qui doit agir = nom affiché de l’administrateur ;
- filtre « Hier » après ouverture d’un détail du jour : liste vide, détail retiré.

### 8.4 Face réelle

La connexion locale de l’appliance de test reste la face réelle. Elle n’exige ni vCenter, ni GitHub, ni IA. Un test de démonstration ne déclare aucune preuve de laboratoire.

---

## 9. Risques de régression I01 (CA1 à CA14)

I01 est livré. I01b ne doit casser aucun critère déjà tenu, sauf le résultat de CA11 pour la personne sans rôle sur `/projets`, que ce contrat change volontairement.

| CA | Ce qui doit rester vrai | Risque I01b | Garde |
|---|---|---|---|
| CA1 | Premier compte, connexion, compte, rôle, journal lu par l’auditeur, jusqu’au journal | Jeton anonyme consommé trop tôt ; filtre des secrets trop large qui refuse une entrée légitime ; « Se déconnecter » introuvable après l’affichage unique | Consommer seulement après acceptation du jeton ; n’interdire que les valeurs secrètes ; garder « Se déconnecter » dans l’en-tête |
| CA2 | Chaque action produit une entrée lisible jusqu’au détail, y compris échec de connexion, déconnexion, démonstration, action refusée | Deux boutons « Se déconnecter » (réserve 22) ; détail sans nom d’objet (réserve 9) ; action refusée du membre devenue 404 mal journalisée | Un seul bouton ; le test exige le nom d’objet ; l’écriture hors périmètre entre encore comme « action refusée » |
| CA3 | Aucun code interne sur les écrans I01 | Nouveau libellé « Filtrer » absent du catalogue ; identifiant d’opération visible | Catalogue serveur ; l’écran n’affiche pas l’identifiant d’opération |
| CA4 | Sans projet, aucun écran ne dit « prête » | `/projets` sans rôle ou membre | Toujours aucun « prête » ; création de projet toujours « non disponible » pour l’administrateur |
| CA5 | Worktree préparé sans intervention, jusqu’à Premiers pas | Migration `TRUNCATE` oubliée dans la préparation | Migrations additives au démarrage du worktree |
| CA6 | Personne sans rôle : pourquoi elle ne voit rien, à qui s’adresser | Confondre CA6 (arrivée, écran Sans rôle) et `/projets` (objet Projets absent) | CA6 reste sur l’arrivée ; `/projets` suit §2.1 |
| CA7 | Bandeau permanent, y compris connexion ; Premiers pas ne dit pas « prête » | Retirer le bandeau en retirant les actions anonymes | Lecture anonyme conserve le bandeau ; seules les actions d’administration disparaissent |
| CA8 | Rôle inchangé sans preuve récente | Inchangé | Rejouer CA8 |
| CA9 | SSO et annuaire « non disponible » | Inchangé | Rejouer CA9 |
| CA10 | Second amorçage plus proposé | Jeton anonyme consommé après le premier amorçage ; le second essai doit encore être refusé | Amorçage déjà clos : refus « Le premier compte existe déjà. » même avec un jeton nouveau |
| CA11 | `/projets` trois profils | Personne sans rôle : le test I01 attendait le message Sans rôle | Résultat I01b : « L'objet n'existe pas. » Administrateur : état vide. Membre : absence. Aucun Finance ni Paie. |
| CA12 | Premiers pas : source, date, « Relevé le … (non vérifié) », jamais « Vérifié le », jamais une étape faite | Inchangé | Rejouer CA12 |
| CA13 | Filtre Période, « Hier » vide la liste | Détail d’une entrée du jour encore visible (réserve 23) ; bouton de filtre encore libellé « Journal d'audit » | Détail retiré ; bouton « Filtrer » du catalogue |
| CA14 | Membre de projet, trois arrivées, jamais vides, jamais un rôle comme action | Écriture du membre désormais 404 ; fixture toujours hors API produit | Rejouer CA14 ; fixture `*.demo.invalid` seulement |

Autres risques :

| Risque | Effet | Garde |
|---|---|---|
| Filtre des secrets qui refuse le mot « secret » dans un libellé | CA1, CA2, journal incomplet | N’interdire que les valeurs secrètes |
| Jeton anonyme consommé sans réémission | Connexion impossible après un échec | Relire l’accueil ; nouveau jeton |
| 404 d’écriture qui n’entre plus au journal | CA2, « action refusée » | L’écriture tentée hors périmètre reste journalisée, sans révéler l’objet à l’écran |
| Auditeur empêché de lire le journal | CA1 | L’auditeur reste lecteur ; le filtre lui est offert |
| Actions de navigation retirées avec les doublons | Parcours bloqué | Chaque action offerte reste visible une fois |
| Tests qui sautent encore « échec de connexion » | Fausse preuve CA2 côté serveur | Le test serveur affirme l’entrée |
| Réserves hors I01b traitées par erreur | Élargissement | Seules les réserves du §0 |

Les tests I01b ne déclarent réussi aucun critère I02.

---

## 10. Questions pour le point de contrôle

Aucune n’est bloquante si les réponses par défaut ci-dessous sont retenues. Aucune ne donne la main à l’IA, ni n’ajoute de double validation.

### Q-I01b-1. Durée du jeton anonyme

**Défaut.** 15 minutes après l’émission. Politique serveur, jamais recopiée dans l’interface. Un jeton expiré est refusé comme un jeton invalide.

### Q-I01b-2. `/projets` d’une personne sans rôle

**Défaut.** Rester sur `/projets` et afficher « L'objet n'existe pas. ». Ne pas rediriger vers l’écran Sans rôle. L’arrivée après connexion reste l’écran Sans rôle, pour CA6.

### Q-I01b-3. Libellé du bouton de filtre

**Défaut.** « Filtrer », catalogue serveur. L’action suivante du journal reste « Filtrer, ou ouvrir le détail d’une entrée ».

### Q-I01b-4. Qui doit agir sur le journal

**Défaut.** Le nom affiché de la personne autorisée qui lit, administrateur ou auditeur. Pas le libellé « Auditeur » lorsque l’administrateur lit.

### Q-I01b-5. Écriture de l’auditeur sur les comptes

**Défaut.** L’objet n’existe pas, comme à la lecture. Le refus explicite reste pour le journal (ajout seul) et pour l’administration du mode démonstration.

---

## 11. Hors périmètre

- toute nouvelle fonctionnalité, y compris I02 ;
- réserves I01 n° 1, 8, 11, 15, 17, 18, 20, 21 ;
- fusion, ISO, mise à jour, vCenter, GitHub, IA, coffre d’accès machine, demandes, exécution ;
- modification de `docs/architecture/zones.md` et des documents I01.

---

## 12. Preuve

Cadrage seul. Aucun écran, aucune règle serveur, aucun test I01b n’a été exercé pour ce contrat. Niveau de preuve : non vérifié.

À la fin de I01b, après réalisation et recette : les corrections du §0 seront réel vérifié seulement si un test de bout en bout ou une sonde serveur les a exercés jusqu’au résultat. Tant que ce n’est pas fait : réel non vérifié. Les données `*.demo.invalid` restent un jeu de test. Aucune capacité hors I01 n’est annoncée comme vérifiée.
