# Contrat I01 : socle, connexion, rôles et journal d’audit

Incrément I01. Phase 1, cadrage. Aucun code. Niveau de preuve de ce texte : non vérifié.

Ce contrat est la seule interface entre zones. Il sert `prompts/10-I01-socle.md`, `docs/produit/` et `docs/architecture/`. Les 26 décisions de `docs/produit/questions.md` et la pile A1b restent validées. Elles ne sont pas reposées.

Ce contrat s’aligne sur `docs/increments/I01/spec.md`. Le point de contrôle a tranché les questions. En cas d’écart avec le cahier, le modèle, les droits ou l’architecture, ces documents prévalent.

Vocabulaire de la constitution, partout. À l’écran : aucun code interne, aucun identifiant tronqué, aucun jargon de projet, aucun mot interdit (`job`, `déploiement` ou `serveur` pour le résultat livré, `changement` comme objet).

Hors périmètre de I01, affiché « non disponible » à l’endroit où une personne pourrait le chercher : connexion vCenter, connexion GitHub, branchement de l’IA, création de projet, environnements, ressources autorisées, coffre d’accès machine, exécution, mise en service, installation par ISO vérifiée, SSO, annuaire, mise à jour signée. I02 et les incréments suivants ne sont pas commencés ici.

---

## 1. Notions touchées

I01 pose le socle. Il n’introduit aucune notion hors du modèle, sauf celles déjà nécessaires au cahier : Personne, Rôle, Mode démonstration, Journal d’audit.

| Notion | Sens dans I01 | Relations |
|---|---|---|
| Personne | Compte local qui se connecte. Identifiant de connexion, nom affiché, état du compte. Le secret de connexion n’est jamais relu. | Une personne porte zéro ou plusieurs rôles. |
| Rôle | Droit donné à une personne, global ou, plus tard, par projet. Catalogue : administrateur de plateforme, auditeur, référent, opérateur, approbateur. « Sans rôle » n’est pas un rôle attribué. | Attribué ou retiré par une personne autorisée, après preuve d’identité récente. |
| Session | Présence authentifiée d’une personne. Distincte de la preuve d’identité récente. | Une session appartient à une seule personne. |
| Preuve d’identité | À l’amorçage : la première personne choisit le secret de connexion, le confirme et valide. Aucun secret d’amorçage distinct. Preuve récente : nouvelle saisie du secret de connexion au moment de l’action, exigée pour attribuer ou retirer un rôle, retirer un compte, activer ou désactiver le mode démonstration. Une preuve fournie plus tôt dans la session ne suffit pas. | Liée à une personne, ou à l’amorçage tant qu’aucun compte n’existe. |
| Premiers pas | Écran de l’administrateur après connexion. Liste ce qui manque réellement. | Lit les faits d’intégration et l’absence de projet. N’invente aucun niveau. |
| Journal d’audit | Journal unique, ajout seul, sans secret. | Toute action d’écriture de I01 y entre. |
| Catalogue des libellés | Un libellé lisible par état, rôle, action, motif, niveau de preuve, étape de Premiers pas. | Source unique, zone serveur. |
| Actions offertes | Liste calculée par le serveur pour la personne, l’objet et l’état. | L’interface les affiche. Elle n’en invente aucune. |
| Mode démonstration | Réglage d’appliance. Bandeau permanent s’il est actif. | Les intégrations renvoient des faits. Le serveur calcule le badge « Simulé ». |
| Projet | Notion du modèle. I01 ne crée aucun projet. | Premiers pas constate l’absence. Le filtre journal « projet » existe, vide tant que I02 n’a pas livré. |

Cardinalités I01 :

- zéro personne : appliance non amorcée ; une seule création du premier compte, ensuite close ;
- une personne a zéro ou plusieurs rôles ; un rôle global est unique par personne ; un rôle de projet, dès I02, est unique par personne et par projet ;
- une entrée de journal n’est jamais modifiée ni retirée ;
- le mode démonstration a un seul état courant d’appliance.

Ce qui n’est pas une notion I01 : Projet créé, Environnement, Machine, Demande, Exécution, Observation d’inventaire, Intégration vCenter ou GitHub, Suggestion de l’IA.

---

## 2. États, transitions, déclencheurs et libellés

Lieu unique : le serveur d’application, zone `serveur/`, propriétaire dev-serveur. L’interface, les intégrations et les tests ne définissent aucun état, aucun libellé, aucune transition.

Chaque état visible porte : libellé, sens, qui doit agir, action suivante. Un libellé manquant s’affiche par le texte générique du catalogue serveur. L’interface l’affiche tel quel. L’absence de libellé est un défaut serveur.

Les identifiants de construction ci-dessous n’apparaissent pas à l’écran.

### 2.1 Appliance

| État | Libellé | Sens | Qui y fait entrer | Sorties | Qui doit agir | Action suivante |
|---|---|---|---|---|---|---|
| Non amorcée | Créer le premier compte | Aucun compte n’existe. | Premier démarrage, base vide de personnes. | Amorcée, après création du premier compte. | La première personne. | Créer le compte administrateur de plateforme. |
| Amorcée | Connexion | Au moins un compte existe. L’amorçage est clos. | Serveur, après création réussie du premier compte. | Aucune. On ne réamorce pas. | Selon la personne connectée. | Se connecter. |

Le démarrage ne crée pas le premier compte à la place de la personne. Tant qu’aucun compte n’existe, l’écran offert est « Créer le premier compte ».

### 2.2 Personne

| État | Libellé | Sens | Qui y fait entrer | Sorties | Qui doit agir | Action suivante |
|---|---|---|---|---|---|---|
| Actif | Actif | Le compte peut se connecter. | Création du premier compte, ou création par un administrateur. | Retiré. | La personne, pour se connecter. L’administrateur, pour les rôles. | Se connecter, ou attribuer un rôle. |
| Retiré | Retiré | Le compte ne se connecte plus. L’historique reste lisible. Rien n’est effacé. | Un administrateur, après preuve d’identité récente. | Aucune réouverture silencieuse. Une réactivation, si elle est offerte plus tard, est une nouvelle action auditée. I01 n’offre pas la réactivation. | Un administrateur, si un accès doit être rendu autrement. | Lire l’historique. |

On ne retire pas le dernier administrateur de plateforme actif. Le refus est explicite.

### 2.3 Session

| État | Libellé | Sens | Qui y fait entrer | Sorties | Qui doit agir | Action suivante |
|---|---|---|---|---|---|---|
| Absente | Connexion | Aucune session. | Visite, déconnexion, expiration, compte retiré. | Session ouverte, après connexion réussie. | La personne. | Se connecter, ou créer le premier compte si l’appliance n’est pas amorcée. |
| Ouverte | Connecté | Session valide. | Connexion locale réussie. | Absente. | La personne. | L’action suivante de son rôle. |
| Preuve au moment de l’action | Confirmation de l’identité | Le secret de connexion a été resaisi pour cette action. | Preuve réussie, liée à l’action en cours. | L’action est enregistrée, ou la personne abandonne. Une preuve antérieure ne rouvre pas une autre action. | La personne qui attribue un rôle, retire un compte ou change le mode démonstration. | Confirmer l’action, ou abandonner. |

La preuve récente se fournit au moment de l’action. L’écran la demande lorsque le serveur l’exige. Il ne conserve pas une preuve pour une action suivante.

Expiration de session : après une période d’inactivité, politique serveur, jamais recopiée dans l’interface. Libellé : « La session a expiré ». Action suivante : se reconnecter.

SSO et annuaire : libellé « non disponible » sur l’écran de connexion. Aucun autre mode n’est proposé.

### 2.4 Rôle et personne sans rôle

Les libellés de rôle, à l’écran et au journal :

| Rôle | Libellé | Portée I01 |
|---|---|---|
| Administrateur de plateforme | Administrateur de plateforme | Globale. Attribué à l’amorçage, puis par un administrateur. |
| Auditeur | Auditeur | Globale en I01. La portée « un projet » est au catalogue ; elle n’est attribuable qu’avec un projet, donc à partir de I02. |
| Référent | Référent | Par projet. Catalogue posé. Attribution à partir de I02. |
| Opérateur | Opérateur | Par projet. Catalogue posé. Attribution par le référent, à partir de I02. |
| Approbateur | Approbateur | Par projet. Catalogue posé. Attribution par le référent, à partir de I02. |
| Sans rôle | Sans rôle | Aucune. Ce n’est pas une attribution. |

Personne connectée sans rôle, libellé : « Vous n’avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme. » Aucune donnée de projet. Les projets n’existent pas pour elle.

I01 n’offre pas l’attribution d’un rôle de projet : aucun projet n’existe. L’écran des rôles le dit, avec « non disponible » pour la création de projet, sans laisser croire qu’un projet peut déjà être créé.

Un administrateur peut s’attribuer un rôle d’auditeur. L’acte est audité. I01 n’a pas encore de projet : cette attribution reste globale.

### 2.5 Premiers pas

Objet visible seulement pour un administrateur de plateforme. Autres rôles : l’objet n’existe pas.

| État de l’écran | Libellé | Sens | Qui doit agir | Action suivante |
|---|---|---|---|---|
| Incomplet | Premiers pas | Au moins un manque réel. En I01, toujours : aucun projet, vCenter non configuré, GitHub non configuré. | Administrateur de plateforme. | Traiter le premier manque listé. |
| Interdit d’annoncer prêt | Aucun écran ne dit « prête » | Tant qu’aucun projet n’existe. | Administrateur. | Créer un premier projet, lorsque I02 l’aura rendu disponible. En I01 : lire que la création de projet est « non disponible ». |

Étapes listées, dans cet ordre, avec le niveau réel renvoyé par le serveur :

| Étape | Obligatoire | Niveau I01 | Libellé d’étape |
|---|---|---|---|
| Connecter vCenter | Oui | non configuré ; l’écran de connexion est « non disponible » | Connecter vCenter |
| Connecter GitHub | Oui | non configuré ; l’écran de connexion est « non disponible » | Connecter GitHub |
| Connecter l’IA | Non, facultatif | non configuré ; « non disponible » ; l’appliance fonctionne sans IA | Connecter l’IA (facultatif) |
| Créer un premier projet | Oui | aucun projet ; création « non disponible » en I01 | Créer un premier projet |

Une étape obligatoire n’est faite que si elle est opérationnelle, c’est-à-dire vérifiée réellement et récemment. En I01, aucune intégration n’est opérationnelle. Une étape simulée resterait « Simulé » et ne clorait pas une mise en service. I01 n’a pas de mise en service.

Texte de fin, s’il existe un jour : « utilisable », jamais « prête », jamais une mise en service réussie. En I01, ce texte de fin n’est pas atteint.

### 2.6 Mode démonstration

| État | Libellé | Sens | Qui y fait entrer | Sorties | Qui doit agir | Action suivante |
|---|---|---|---|---|---|---|
| Inactif | Mode démonstration inactif | Aucune source de démonstration n’est active. | Amorçage, ou désactivation par un administrateur. | Actif. | Administrateur, s’il veut exercer sans infrastructure réelle. | Activer le mode démonstration, après preuve d’identité récente. |
| Actif | Mode démonstration actif | Bandeau permanent. Les faits de démonstration peuvent être produits. | Administrateur, après preuve récente. Les intégrations confirment le fait « sources de démonstration actives ». | Inactif. | Administrateur. | Lire le bandeau. Désactiver si le mode n’est plus voulu. |

Le bandeau est visible en permanence tant que le mode est actif, sur tous les écrans, y compris la connexion. Libellé du bandeau : « Mode démonstration actif ». Un objet réel n’est pas marqué « Simulé » du seul fait du bandeau.

Si l’administrateur demande l’activation et que les intégrations ne confirment pas le fait, l’état reste inactif. Motif lisible. Aucun bandeau mensonger.

### 2.7 Journal d’audit

Le journal n’a pas d’état de cycle de vie autre que « ajout seul ». Une entrée est immuable.

Périmètre affiché, libellés :

| Périmètre | Libellé | Qui le voit |
|---|---|---|
| Plateforme seule | plateforme seule | Administrateur de plateforme ; auditeur global. |
| Un projet | Un projet, suivi du nom du projet | Auditeur de ce projet ; auditeur global. I01 : aucun projet, ce périmètre n’a aucune entrée. |
| Tous les projets | Tous les projets | Auditeur global, en plus de la plateforme. I01 : liste vide de projets. |

L’administrateur sans rôle d’audit de projet ne voit pas le journal d’un projet. En I01, le journal visible de l’administrateur est « plateforme seule ». L’écran le dit.

### 2.8 Démarrage et migrations

| État | Libellé | Sens | Suite |
|---|---|---|---|
| Base indisponible | Base indisponible | PostgreSQL locale ne répond pas. | Le service ne sert pas l’application. Motif lisible. Aucune bascule vers SQLite. |
| Migration impossible | Migration impossible | Une migration Alembic ne peut pas s’appliquer sans risque. | Erreur lisible. Données inchangées. Aucune suppression, aucune réécriture silencieuse. |
| Prêt à servir | — | PostgreSQL disponible, migrations non destructives appliquées. | Amorçage ou connexion, selon la présence d’un compte. |

Ces libellés de démarrage s’adressent à l’exploitant et aux tests. L’écran, s’il est atteint, reprend le motif lisible. Aucun code interne.

---

## 3. Actions offertes par état et règle de calcul

Seul le serveur calcule les actions offertes. Règle, dans cet ordre :

1. identifier la personne, ou l’absence de session ;
2. vérifier le périmètre : hors périmètre, l’objet n’existe pas, aucune action ;
3. vérifier le droit : dans le périmètre sans le droit, refus explicite, aucune action d’écriture ;
4. retenir les actions compatibles avec l’état de l’objet ;
5. retirer toute action dont une précondition manque (preuve récente, dernier administrateur, projet absent, capacité « non disponible ») ;
6. renvoyer la liste, chaque action avec son libellé, déjà filtrée.

L’interface affiche cette liste. Elle n’ajoute pas « Réessayer ». Elle ne déduit pas une action d’un état. Un bouton masqué n’est pas un contrôle : le serveur refuse quand même.

Libellés d’action I01, catalogue unique :

| Action | Libellé |
|---|---|
| Créer le premier compte | Créer le compte administrateur |
| Se connecter | Se connecter |
| Se déconnecter | Se déconnecter |
| Confirmer l’identité | Confirmer votre identité |
| Créer un compte | Créer un compte |
| Retirer un compte | Retirer le compte |
| Attribuer un rôle | Attribuer un rôle |
| Retirer un rôle | Retirer un rôle |
| Consulter le journal | Journal d’audit |
| Ouvrir le détail d’une entrée | Voir le détail |
| Activer le mode démonstration | Activer le mode démonstration |
| Désactiver le mode démonstration | Désactiver le mode démonstration |
| Ouvrir Premiers pas | Premiers pas |

### 3.1 Sans session

| État | Actions offertes |
|---|---|
| Appliance non amorcée | Créer le compte administrateur. Connexion absente. |
| Appliance amorcée | Se connecter. SSO et annuaire visibles « non disponible », sans action. |

### 3.2 Administrateur de plateforme, session ouverte

| Contexte | Actions offertes |
|---|---|
| Action sensible demandée | L’action est offerte. Le serveur exige la confirmation de l’identité au moment de l’enregistrer. Sans cette preuve, l’état ne change pas. |
| Session ouverte | Créer un compte ; retirer un compte sauf le dernier administrateur actif, avec preuve au moment de l’action ; attribuer un rôle global ; retirer un rôle global ; activer ou désactiver le mode démonstration selon l’état ; ouvrir le journal d’audit, périmètre « plateforme seule » ; ouvrir Premiers pas ; se déconnecter. |
| Aucun projet | Aucune attribution de rôle de projet. Motif : aucun projet n’existe ; la création de projet est « non disponible » en I01. |

### 3.3 Auditeur global

Consulter le journal d’audit, voir le détail, se déconnecter. Aucune création de compte, aucun rôle, aucun mode démonstration.

### 3.4 Personne sans rôle

Se déconnecter. L’écran d’accueil dit pourquoi elle ne voit rien et à qui s’adresser. Aucune action de projet, de compte ou de journal.

### 3.5 Auditeur de projet, référent, opérateur, approbateur

Catalogue et refus posés. En I01, aucun projet : ces rôles ne sont pas attribués. S’ils le devenaient par un jeu interdit, le serveur appliquerait déjà `docs/produit/droits.md` : hors périmètre, l’objet n’existe pas ; dans le périmètre sans le droit, refus explicite.

### 3.6 Compte retiré

Aucune connexion. Message lisible. L’administrateur voit le compte « Retiré » dans la liste. Aucune action de reconnexion pour ce compte.

---

## 4. Échanges interface / serveur / intégrations

### 4.1 Source unique du schéma

FastAPI et le serveur publient le schéma d’échange unique dans `contrat/echange/`. Propriétaire : dev-serveur.

Les types de l’interface et des tests sont générés ou dérivés de ce schéma. Aucune seconde définition manuelle. L’interface ne redéfinit aucun état, libellé ou action.

Le serveur exporte aussi le catalogue lisible dans `contrat/libelles/`. L’interface et les tests lisent ce catalogue ou la réponse serveur. Interdit : une table de libellés dans `interface/`.

Toute lecture d’un objet visible renvoie au minimum, déjà calculés par le serveur : identité lisible, état et libellé, qui doit agir, action suivante, actions offertes, niveau de preuve. Pour un objet issu d’une source : source, date, fraîcheur. I01 n’a pas encore d’observation de machine.

Les écritures d’interface portent la session et la protection contre la falsification de requête. Un secret de connexion n’entre jamais dans une URL, un journal, une erreur ou une réponse après saisie. Le catalogue contient dès I01 les libellés d’honnêteté de `docs/produit/vocabulaire.md` et de la spec §5.9, même si I01 n’en affiche aucun comme résultat de mise en service : Succès ; Terminé (vérification incomplète) ; Terminé (simulé) ; Échec ; Résultat incertain ; Bloquée avant exécution ; Conforme ; Écart ; Lecture périmée ; Non observé ; Simulé ; Observation indisponible ; inventaire requis ; accès requis. Aucun écran de I01 n’affiche « Succès ».

PostgreSQL locale est la seule base. SQLite n’est utilisé nulle part : ni production, ni secours, ni test, ni worktree. PostgreSQL n’est exposée ni aux utilisateurs ni aux intégrations.

### 4.2 Enveloppe d’erreur

Le serveur renvoie un motif lisible, qui doit agir, et l’action suivante. L’interface affiche ce motif. Elle n’affiche pas le code HTTP ni un identifiant interne.

| Situation | Réponse serveur | Écran |
|---|---|---|
| Non authentifié, hors amorçage | Session absente | Écran de connexion |
| Secret et confirmation différents | Refus lisible, sans répéter le secret | Motif, saisir à nouveau |
| Identifiant ou secret de connexion incorrect | Refus lisible, sans dire si l’identifiant existe | Motif |
| Session expirée | La session a expiré | Se reconnecter |
| Compte retiré | Refus lisible | Motif |
| Preuve d’identité récente exigée, refusée ou absente | Refus, état inchangé | Confirmer votre identité, puis recommencer l’action |
| Hors périmètre | L’objet n’existe pas | Absence, pas un refus qui révélerait l’objet |
| Dans le périmètre, droit insuffisant | Refus explicite, qui peut agir | Motif |
| Dernier administrateur | Refus explicite | Motif |
| Rôle de projet sans projet | Refus explicite | Motif, création de projet « non disponible » |
| Capacité hors I01 | « non disponible » | À l’endroit de l’action |
| Base indisponible ou migration impossible | Motif lisible | Écran d’erreur, données inchangées |
| Mode démonstration non confirmé par les intégrations | Motif lisible, état inchangé | Motif |

### 4.3 Interface → serveur : demandé et renvoyé

Les noms ci-dessous sont des opérations d’échange. Les chemins exacts appartiennent au schéma publié. L’interface n’en invente pas d’autres.

**Lire l’état d’accueil non authentifié**

- Demandé : rien de secret.
- Renvoyé : état d’appliance et libellé, actions offertes, SSO « non disponible », annuaire « non disponible », bandeau de démonstration déjà calculé. Le bandeau est renvoyé dès qu’il est actif, y compris avant connexion, pour rester permanent.

**Créer le premier compte**

- Demandé : nom affiché, identifiant, secret de connexion, confirmation du secret. Aucun secret d’amorçage distinct. Aucun rôle choisi : le serveur attribue administrateur de plateforme.
- Renvoyé : compte créé, amorçage clos, action suivante : se connecter. Aucun secret n’est renvoyé, réaffiché ou journalisé.
- Erreurs : appliance déjà amorcée ; confirmation différente ; saisie incomplète ; secret trop faible, motif lisible.

**Se connecter**

- Demandé : identifiant, secret de connexion.
- Renvoyé : session, personne (nom affiché, rôles en libellés), actions offertes, destination suivante déjà choisie par le serveur (Premiers pas pour l’administrateur ; écran « sans rôle » ; journal pour l’auditeur).
- Erreurs : identifiants refusés ; compte retiré.

**Se déconnecter**

- Demandé : session.
- Renvoyé : session close, actions de personne non connectée.

**Confirmer l’identité**

- Demandé : secret de connexion de la personne connectée, au moment de l’action sensible.
- Renvoyé : preuve acceptée pour cette action seulement.
- Erreurs : secret refusé. Le secret n’est jamais renvoyé. Une preuve antérieure ne suffit pas.

**Lire Premiers pas**

- Demandé : session d’administrateur.
- Renvoyé : état et libellé, liste des étapes avec niveau réel et libellé, qui doit agir, action suivante, actions offertes, mention « non disponible » pour les écrans hors I01, indicateur calculé « aucun écran ne dit prête ».
- Erreurs : non administrateur → l’objet n’existe pas.

**Lister et lire les comptes**

- Demandé : session d’administrateur.
- Renvoyé : nom affiché, identifiant de connexion, état et libellé, rôles en libellés, actions offertes par compte.
- Hors administrateur : l’objet n’existe pas.

**Créer un compte**

- Demandé : identifiant, nom affiché, secret initial saisi par l’administrateur, confirmation. Le secret n’est plus renvoyé.
- Renvoyé : compte « Actif », sans rôle, actions offertes.
- Journal : compte créé, sans secret.

**Retirer un compte**

- Demandé : compte, secret de connexion resaisi au moment de l’action.
- Renvoyé : compte « Retiré ».
- Erreurs : dernier administrateur ; preuve absente.

**Attribuer ou retirer un rôle**

- Demandé : personne, rôle du catalogue, portée globale en I01, secret de connexion resaisi au moment de l’action.
- Renvoyé : rôles à jour, libellés, actions offertes.
- Erreurs : preuve absente ; rôle de projet ; rôle déjà présent ou déjà absent ; portée projet.

**Lire le journal**

- Demandé : filtres projet, personne, action, période. Filtres absents : période récente par défaut, politique serveur.
- Renvoyé : périmètre affiché, entrées avec date et heure, nom de la personne, libellé d’action, libellé d’objet, niveau de preuve, détail sans secret. Aucun code d’action, aucun identifiant tronqué à la place d’un nom.
- Liste vide : message lisible, pas un panneau disparu.

**Lire le détail d’une entrée**

- Demandé : entrée, dans le périmètre.
- Renvoyé : mêmes champs, plus le détail lisible. Hors périmètre : l’objet n’existe pas.

**Activer ou désactiver le mode démonstration**

- Demandé : session d’administrateur, secret de connexion resaisi au moment de l’action.
- Le serveur demande aux intégrations le changement, puis relit le fait.
- Renvoyé : état et libellé, bandeau calculé, actions offertes.
- Erreurs : preuve absente ; fait non confirmé.

**Lire la session courante**

- Renvoyé : personne, rôles, actions offertes, bandeaux déjà calculés (démonstration ; SSO et annuaire « non disponible »).

### 4.4 Serveur → intégrations : faits seulement

Les intégrations ne nomment aucun état, libellé, niveau de preuve, badge, ni action d’écran. Elles renvoient uniquement des faits.

I01, zone `integrations/` :

| Demande du serveur | Fait renvoyé | Ce que le serveur en calcule |
|---|---|---|
| Lire le mode démonstration | sources de démonstration actives ou non ; date ; motif si lecture impossible | Libellé d’état, bandeau, actions |
| Activer les sources de démonstration | succès ou échec ; date ; motif | Nouvel état seulement si le fait confirme l’activation |
| Désactiver les sources de démonstration | succès ou échec ; date ; motif | Nouvel état seulement si le fait confirme |
| Lire le coffre de test du worktree | coffre présent ou absent ; aucun secret | Préparation du worktree ; aucun écran de secret |
| Lire les faits d’intégration I01 | vCenter non branché ; GitHub non branché ; IA non branchée | Niveaux « non configuré » et « non disponible » de Premiers pas |

Interdit aux intégrations : renvoyer « Simulé », « opérationnelle », « prête », « Succès », un libellé de rôle, une action offerte.

Le coffre I01 sert l’isolation du worktree et l’interdiction des secrets réels. L’enregistrement d’un accès machine est I05.

Aucune sortie réseau externe en I01. Le relais n’est pas un livrable d’écran de I01. S’il est visible : « non disponible ».

### 4.5 Démarrage

Ordre obligatoire, services système en production, Docker Compose seulement en développement et worktrees :

1. vérifier que PostgreSQL locale répond ;
2. appliquer les migrations Alembic non destructives ;
3. si une migration est impossible : erreur lisible, données inchangées, arrêt ;
4. ne pas créer le compte initial à la place de la personne ; rendre l’amorçage possible si aucun compte n’existe ;
5. servir l’application seulement ensuite.

SQLite : interdit, y compris comme fichier de secours.

---

## 5. Événements du journal d’audit

Ajout seul. Aucun secret, aucun secret de connexion, aucun jeton de session. Chaque entrée porte : date et heure, nom affiché de la personne, libellé d’action, objet lisible, périmètre, niveau de preuve. CA2 : chaque action d’écriture de I01 produit une entrée lisible.

| Déclencheur | Libellé d’action | Périmètre |
|---|---|---|
| Premier compte créé | création du premier compte | plateforme seule |
| Connexion réussie | connexion | plateforme seule |
| Connexion refusée | échec de connexion | plateforme seule |
| Déconnexion | déconnexion | plateforme seule |
| Compte créé | création de compte | plateforme seule |
| Compte retiré | retrait de compte | plateforme seule |
| Rôle attribué | attribution de rôle | plateforme seule en I01 |
| Rôle retiré | retrait de rôle | plateforme seule en I01 |
| Preuve d’identité récente refusée | preuve d’identité refusée | plateforme seule |
| Mode démonstration activé | activation du mode démonstration | plateforme seule |
| Mode démonstration désactivé | désactivation du mode démonstration | plateforme seule |
| Écriture tentée sans le droit, dernier administrateur, rôle de projet sans projet, activation non confirmée | action refusée | plateforme seule |
| Migration impossible au démarrage | action refusée | plateforme seule |
| Base indisponible au démarrage | action refusée | plateforme seule |

La consultation du journal n’ajoute pas d’entrée : une lecture n’est pas une transition. Un filtre n’est pas une action d’écriture.

Les tentatives refusées d’attribution de rôle, de retrait du dernier administrateur, ou d’accès hors droit, entrent au journal avec un libellé de refus lisible, sans secret.

---

## 6. Niveau de preuve et marquage simulé

Niveaux du catalogue : réel vérifié, réel non vérifié, simulé.

Règles I01 :

- Le mode démonstration, s’il est actif, est un fait d’appliance. Le bandeau « Mode démonstration actif » est calculé par le serveur.
- Seul ce que la démonstration produit est « Simulé ». Un compte local réel, une connexion réelle, une entrée de journal réelle gardent leur niveau réel, même bandeau visible.
- Les intégrations renvoient des faits. Le serveur calcule le badge « Simulé ». L’interface reçoit le badge déjà calculé. Elle ne le déduit pas du bandeau.
- En I01, aucun inventaire, aucune exécution, aucune mise en service. Aucun écran n’affiche « Succès », « Conforme », « Écart », « opérationnelle ».
- Premiers pas n’affiche pas une étape d’intégration comme faite. « non configuré », « non disponible », « non vérifié » restent visibles.
- Connexion locale de l’appliance de test : réel non vérifié tant que le test de bout en bout n’a pas été exécuté. Après CA1 à CA5 exercés localement : testé localement. Jamais « validé en laboratoire réel ».
- Installation par ISO, vCenter réel, GitHub réel, IA réelle : non vérifié. Hors livrable I01.
- Un worktree préparé avec des données de démonstration n’est pas une appliance de production. Les comptes `*.demo.invalid` sont des identités de test.

Fraîcheur : I01 n’a pas d’observation. La politique de fraîcheur vCenter (récente pendant 2 heures) est déjà validée pour les incréments suivants. I01 ne l’applique pas à un inventaire absent. Premiers pas n’invente pas une lecture.

---

## 7. Répartition du travail

Zones exclusives : `docs/architecture/zones.md`. Un agent ne modifie que sa zone. Un besoin hors zone devient une demande à l’orchestrateur. En phase 3, `contrat.md` ne change qu’avec l’accord de l’orchestrateur, puis information de tous les agents concernés.

I01 crée les dossiers `serveur/`, `interface/`, `integrations/`, `tests/e2e/`, `tests/jeux/`, `contrat/`.

| Agent | Zone | Livrable I01 | Dépend de |
|---|---|---|---|
| dev-serveur | `serveur/`, `contrat/echange/`, `contrat/libelles/`, `appliance/demarrage-serveur.*`, `appliance/environnement.exemple` | Comptes, sessions, preuve d’identité, rôles globaux, catalogue, actions offertes, Premiers pas, journal, publication du schéma, calcul du badge et du bandeau, PostgreSQL, Alembic, démarrage, migrations non destructives, tests unitaires de ces règles | Schéma publié avant que l’interface et les tests figent leurs types |
| dev-interface | `interface/` | Premier compte, connexion, Premiers pas, comptes et rôles, journal, bandeau, écrans « sans rôle », « non disponible ». Affiche uniquement la réponse serveur. Types générés ou dérivés. | Schéma et catalogue serveur |
| dev-integrations | `integrations/`, `appliance/demarrage-integrations.*` | Interrupteur du mode démonstration, faits de démonstration, coffre de test isolé, faits « non branché » pour Premiers pas. Aucun libellé. | Contrat de faits §4.4 |
| testeur-e2e | `tests/e2e/`, `tests/jeux/` | CA1 à CA5, et CA6 à CA10 de la spec, jeux partagés, Playwright jusqu’au résultat final affiché, types dérivés du schéma | spec, contrat, appliance démarrable |

Parallélisme de la phase 3 :

- dès que le schéma minimal d’amorçage, de session et d’enveloppe d’objet est publié, les quatre agents avancent en parallèle ;
- l’interface peut afficher des réponses figées dérivées du schéma tant que le serveur n’est pas prêt ; elle n’invente pas de libellé ;
- les tests s’écrivent depuis la spec et ce contrat, sans adapter les assertions au code ;
- la préparation complète du worktree (CA5) attend que les quatre zones aient leurs dépendances et leurs données.

Fichiers que les agents de réalisation ne modifient pas : `docs/`, `.cursor/`, `prompts/`, `AGENTS.md`. `.cursor/worktrees.json` appartient à l’orchestrateur. I01 rend les commandes vraies ; l’orchestrateur met alors à jour ce fichier. Tant que le socle est absent, la préparation actuelle reste : elle réussit et indique qu’il n’y a rien à installer.

Hors zone et hors I01 : vCenter, GitHub, IA, projets, exécuteur d’écriture, ISO.

---

## 8. Jeux de données partagés

Aucun secret réel. Aucun nom d’hôte, adresse, compte ou dépôt d’un client. Identités en `*.demo.invalid`. Secrets de test générés localement dans le worktree, hors Git, jamais journalisés.

Chaque worktree a sa base PostgreSQL isolée, son coffre de test et ses ports. Aucun partage silencieux. Collision de port : la préparation échoue. Docker Compose : développement et worktrees seulement.

### 8.1 Appliance neuve (CA1 à CA4)

Aucun compte. Aucun secret d’amorçage distinct. Mode démonstration inactif. Aucun projet. Les secrets de connexion de test sont générés localement, hors dépôt.

Parcours CA1 : premier compte, connexion, création d’un compte, attribution d’un rôle global, lecture du journal par un auditeur.

### 8.2 Personnes de démonstration

Chargées seulement après amorçage de test, ou par la préparation du worktree sur une base déjà amorcée de test. Secrets de connexion de test hors Git. CA5 se connecte avec `admin@rackloom.demo.invalid`. CA1 à CA4 restent sur l’appliance neuve, distincte de ce jeu.

| Nom affiché | Identifiant | Rôle I01 |
|---|---|---|
| Admin Démo | `admin@rackloom.demo.invalid` | Administrateur de plateforme |
| Auditeur Global | `auditeur@rackloom.demo.invalid` | Auditeur, portée globale |
| Sans Rôle | `sans-role@rackloom.demo.invalid` | Sans rôle |
| Référent Finance | `referent.finance@rackloom.demo.invalid` | Compte créé, sans rôle de projet en I01 |
| Opérateur Finance | `operateur.finance@rackloom.demo.invalid` | Compte créé, sans rôle de projet en I01 |
| Approbateur Finance | `approbateur.finance@rackloom.demo.invalid` | Compte créé, sans rôle de projet en I01 |
| Opérateur et approbateur | `cumul.finance@rackloom.demo.invalid` | Compte créé, sans rôle de projet en I01 |
| Auditeur Finance | `auditeur.finance@rackloom.demo.invalid` | Compte créé ; portée projet à partir de I02 |
| Référent Paie | `referent.paie@rackloom.demo.invalid` | Compte créé, sans rôle de projet en I01 |

Les projets Finance et Paie, les environnements, l’inventaire et les dépôts de `docs/architecture/tests.md` ne sont pas chargés en I01. Ils appartiennent à I02 et suivants.

### 8.3 Préparation d’un worktree (CA5)

Lorsque le socle I01 est présent, dans cet ordre, sans intervention manuelle :

1. installer les dépendances de `serveur/`, `interface/`, `integrations/` et `tests/e2e/` ;
2. copier `appliance/environnement.exemple`, sans secret réel ;
3. initialiser la base PostgreSQL isolée du worktree ;
4. initialiser le coffre de test isolé ;
5. appliquer les migrations ;
6. charger les données de démonstration du socle ;
7. vérifier que le serveur et l’interface répondent, sinon échouer.

La préparation n’affiche pas un environnement « prêt » au sens de Premiers pas. Elle peut dire que le worktree de test a démarré.

### 8.4 Face réelle

La connexion locale sur l’appliance de test est la face réelle de I01. Elle n’exige ni vCenter, ni GitHub, ni IA. Elle reste distincte du marquage « Simulé ».

---

## 9. Risques de régression

Aucun incrément précédent livré. Les risques portent sur le cadrage déjà validé et sur I02.

| Risque | Effet | Garde de ce contrat |
|---|---|---|
| Recopier les libellés dans l’interface | CA3, source unique | Catalogue serveur, types dérivés, tests qui lisent `contrat/libelles/` ou la réponse |
| « Premiers pas » dit « prête » sans projet | CA4, erreur historique | Prédicat serveur, création de projet hors I01, texte « prête » interdit |
| Journal en codes ou identifiant tronqué | CA2, CA3 | Libellés et noms affichés seulement |
| Rôle attribué sans preuve récente | Droits | Le serveur refuse l’enregistrement tant que le secret n’est pas resaisi au moment de l’action |
| Administrateur voit un projet hors rôle | I02 | I01 ne crée pas de projet ; le filtre de périmètre est déjà posé |
| Bandeau absent ou badge calculé par l’écran | Honnêteté | Faits d’intégration, badge serveur |
| Démonstration présentée comme réelle | Honnêteté | Seul le produit de la démonstration est « Simulé » |
| SQLite ou base partagée entre worktrees | A1b, A12 | PostgreSQL isolée, échec en cas de collision |
| Migration destructive | Données | Erreur lisible, données inchangées |
| Secret réel dans un worktree ou au journal | Sécurité | Génération locale, hors Git, hors journal |
| Compte ou journal effacé | « Rien n’est supprimé » | Retrait, historique lisible |
| Types d’interface maintenus à la main | A4 | Génération ou dérivation depuis le schéma FastAPI |
| Worktree encore sur l’ancien `worktrees.json` après I01 | CA5 | Préparation complète exigée ; l’orchestrateur met à jour le fichier |
| I02 commence sans catalogue ni actions offertes | Fondation | I01 pose catalogue, actions, journal, rôles |

Les tests I01 ne déclarent réussi aucun critère I02. Un écran hors périmètre affirme « non disponible ».

---

## 10. Questions tranchées au point de contrôle

Ces réponses sont figées pour la phase 3.

Alignées sur `docs/increments/I01/spec.md` Q-I01-1 à Q-I01-7.

1. **Q-I01-1 Preuve à l’amorçage.** **Défaut :** la première personne choisit le secret de connexion, le confirme et valide. Aucun secret d’amorçage distinct. Aucun secret ne reste affiché.
2. **Q-I01-2 Preuve récente.** **Défaut :** resaisie du secret de connexion au moment de l’action. Une preuve fournie plus tôt dans la session ne suffit pas.
3. **Q-I01-3 Rôles par projet.** **Défaut :** I01 livre les rôles globaux. Les rôles par projet sont au catalogue. Sans projet, l’attribution n’est pas offerte. CA1 attribue l’auditeur global.
4. **Q-I01-4 Retrait de compte.** **Défaut :** preuve récente exigée. Pas de suppression. Dernier administrateur capable de se connecter protégé. Pas de réactivation en I01.
5. **Q-I01-5 Jeux CA1 et CA5.** **Défaut :** CA1 à CA4 sur appliance neuve sans compte. Worktree préparé : administrateur, auditeur global, personne sans rôle, identités `*.demo.invalid`. Aucun projet Finance ni Paie.
6. **Q-I01-6 Session.** **Défaut :** expiration après inactivité, politique serveur, non recopiée dans l’interface. Durée par défaut : 30 minutes d’inactivité.
7. **Q-I01-7 Journal des lectures.** **Défaut :** la consultation du journal n’ajoute pas d’entrée. Les écritures et les refus d’écriture y entrent.
8. **Bandeau avant connexion.** **Retenu :** bandeau sur tous les écrans, y compris la connexion, dès que le mode est actif.

---

## 11. Preuve

Cadrage seul. Aucun écran, aucune règle serveur, aucun test, aucune préparation de worktree I01 n’a été exercé. Niveau de preuve : non vérifié.

---

## 12. Correction des deux constats majeurs de la recette `62fbd0c`

Cette section est l’interface entre zones pour la dernière correction I01. Elle ne livre ni projet, ni brouillon, ni attribution de ressources. I02 n’est pas commencé. Aucune nouvelle fonctionnalité hors de ces deux corrections.

### 12.1 Libellé de date selon le niveau de preuve

Le libellé vient du catalogue serveur. L’interface l’affiche tel quel. Elle ne compose ni « vérifié le », ni « Relevé le », ni « Simulé le ».

| Niveau de preuve | Libellé de date |
|---|---|
| réel vérifié | Vérifié le … |
| réel non vérifié | Relevé le … (non vérifié) |
| simulé | Simulé le … |

« Vérifié le » est réservé à une vérification réelle. Une lecture I01 de Premiers pas reste « réel non vérifié » : elle s’affiche « Relevé le … (non vérifié) ». Une étape non vérifiée n’est jamais dite faite.

Un test serveur et un test d’écran existent pour chacun des trois niveaux. Ils couvrent Premiers pas et tout autre endroit I01 où une date de vérification s’affiche. Playwright affirme le libellé réellement visible sur Premiers pas. En I01, ce libellé visible est celui du réel non vérifié. Les deux autres niveaux sont exercés par les tests serveur et d’écran, sans présenter une lecture I01 comme vérifiée.

### 12.2 Qui doit agir et action suivante

Le contrat sépare deux champs, déjà nommés :

- `qui_doit_agir` : la personne ou le rôle qui doit agir ;
- `action_suivante` : l’action, un verbe ou une phrase d’action.

Un libellé de rôle n’est jamais renvoyé ni affiché comme `action_suivante`. « Référent », « Opérateur », « Approbateur », « Auditeur », « Administrateur de plateforme » restent des rôles ou des acteurs, jamais une action.

`destination` reste une clé de navigation. Pour un membre de projet, cette clé est `role_projet`. Elle n’est pas un libellé d’écran et n’est pas l’action suivante.

Trois cas, calculés par le serveur :

| Cas | `qui_doit_agir` | `action_suivante` | Affichage |
|---|---|---|---|
| Le membre a quelque chose à faire | Le membre | L’action à faire, par exemple « Compléter le brouillon » | L’action à faire |
| Quelqu’un d’autre doit agir | Le nom et le rôle de cette personne, par exemple « Marie Durand (référente) » | Ce qu’elle doit faire, par exemple « attribuer les ressources » | « En attente de Marie Durand (référente) : attribuer les ressources » |
| Rien à faire | Le membre, ou personne d’autre | Aucune action attendue de votre part | « Aucune action attendue de votre part ». Jamais un écran vide. |

Le texte d’attente, s’il est renvoyé, est un champ d’affichage déjà calculé par le serveur. L’interface ne le compose pas à partir d’un rôle.

En I01, aucun projet n’existe. Le membre de projet de l’appliance de test n’a alors rien à faire : l’écran d’arrivée dit « Aucune action attendue de votre part ». Les deux autres cas sont exercés par une fixture de test, acceptable pour I01. Ils seront vérifiés en réel avec I02 et les incréments suivants. La fixture n’utilise ni Finance, ni Paie, ni secret réel. Identités en `*.demo.invalid`.

Un parcours Playwright ouvre l’écran du membre de projet dans les trois cas et vérifie le texte affiché jusqu’au résultat final.

### 12.3 Hors de cette correction

Les constats mineurs de la recette `62fbd0c` ne sont pas corrigés ici. Ils sont inscrits dans `docs/increments/I01/reserves.md`.
