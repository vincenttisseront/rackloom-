# Cadrage prompt 03 — apport de l’architecte

Identifiant de travail : prompt 03, phase 1. Aucun incrément IXX.

Ce texte est un brouillon de cadrage. Il n’est pas `docs/architecture/architecture.md`, ni `docs/architecture/zones.md`, ni `docs/architecture/tests.md`. L’orchestrateur fusionnera les apports de la phase 1. Aucun code n’est écrit ici.

Les 26 décisions de `docs/produit/questions.md` sont validées. Elles ne sont pas rouvertes. Leur sens n’est pas modifié.

Vocabulaire de la constitution, partout : Projet, Environnement, Machine, Ressource autorisée, Application, Version, Demande, Nature de la demande, Besoin, Plan de la demande, Approbation, Exécution, Étape, Instantané, Observation, Écart, Journal d’audit.

À l’écran : Projet, Environnement, Machine, Application en service, Version en service, Exécution. Entrée d’écran : « Mettre en service une application ». Aucun jargon de l’ancien produit, aucune référence interne.

Niveau de preuve de ce texte : non vérifié. Rien n’a été exécuté. Le dépôt n’a encore aucun code applicatif.

---

## 0. Objectif reformulé, existant, manquant

**Objectif.** Proposer une architecture qui sert le modèle fonctionnel du premier lot et qui permet à dev-serveur, dev-interface, dev-integrations et testeur-e2e de travailler en parallèle sans conflit de fichiers.

**Ce qui existe.** Le cahier, les 26 décisions, le modèle, les cycles de vie, les droits, le vocabulaire. Les prompts I01 à I11. Le kit multi-agent. `.cursor/worktrees.json` contient seulement un message d’attente.

**Ce qui manque.** Toute architecture validée, toute zone de propriété, toute commande réelle de préparation d’un worktree, tout code.

**Hors de cet apport.** Stratégie de test détaillée (`tests.md`, apport du testeur-e2e). Frontière coffre, relais, exécuteur et IA au niveau des contrôles (apport du gardien-securite). Rédaction finale des trois fichiers d’architecture et de `worktrees.json` (orchestrateur, après validation de Vincent).

---

## 1. Composants et responsabilités

Chaque composant est justifié par un besoin fonctionnel du premier lot. Les noms ci-dessous sont des noms de construction. Ils n’apparaissent pas à l’écran.

L’architecture de l’ancien produit n’est pas reprise : ni ses modules, ni ses noms internes, ni ses références d’audit.

### 1.1 Vue d’ensemble

```
Navigateur
    │
    ▼
Interface web  ──consomme──►  Serveur d’application
                                  │
          ┌───────────────────────┼────────────────────────┐
          ▼                       ▼                        ▼
   Catalogue des libellés   Journal d’audit          Coffre des secrets
   et calcul des états      (ajout seul)             (références seulement
          │                                            hors du coffre)
          │                       ┌────────────────────────┤
          │                       ▼                        ▼
          │                 Tâches de fond           Exécuteur
          │                 (collecte, lecture,      (seul chemin
          │                  observation)             d’écriture)
          │                       │                        │
          └───────────────────────┴────────────┬───────────┘
                                               ▼
                                         Relais de sortie
                                               │
                    vCenter (lecture) · GitHub (lecture) · IA facultative
                    Machine cible · notifications · canal de mise à jour
```

Le mode démonstration n’est pas un second produit. C’est un jeu de sources simulées, branché derrière les mêmes contrats de lecture et d’écriture, avec marquage « Simulé » et bandeau permanent.

### 1.2 Composants

| Composant | Responsabilité | Besoin fonctionnel qui l’exige |
|---|---|---|
| Interface web | Écrans, navigation, affichage des libellés, des origines, des niveaux de preuve et des actions renvoyés par le serveur. Aucun calcul d’état, d’action ou de libellé. | L’administrateur, le référent, le demandeur, l’approbateur et l’auditeur agissent sans ligne de commande. L’interface n’invente aucune action. |
| Serveur d’application | Identité, session, droits, projets, demandes, plans, approbations, observations, intégrations vues comme niveaux, accueil, chiffres. Seul lieu de calcul des états, des actions offertes, de « qui doit agir » et de l’action suivante. | Toute écriture et toute lecture de projet passent par le serveur. Hors périmètre : l’objet n’existe pas. Dans le périmètre sans le droit : refus explicite. |
| Catalogue unique des libellés | Un libellé lisible par état, nature, étape, motif, origine de valeur, niveau d’intégration, niveau de preuve. | Constitution : chaque état a un libellé défini à un seul endroit. Évite qu’un état ajouté d’un seul côté s’affiche par un code. |
| Persistance applicative | Personnes, rôles, projets, versions immuables, demandes, plans, empreintes, approbations, exécutions, observations, journal, références de secrets. | Rien n’est supprimé. Ce qui est versionné est immuable. L’historique reste lisible. |
| Journal d’audit | Ajout seul. Transitions, décisions, suggestions retenues ou écartées, simulations, exécutions, changements de réglages. Aucun secret. Noms et libellés en clair. Périmètre affiché. | L’auditeur reconstitue le parcours. Un journal incomplet ou porteur de secret est interdit. |
| Coffre des secrets | Enregistrer, tester, renouveler, retirer un accès déjà présent, et les secrets de connexion des intégrations. Le secret n’est jamais réaffiché, jamais journalisé, jamais envoyé à l’IA, jamais mis dans une URL, une erreur ou une notification. | Sans accès valide : « accès requis ». Le premier lot ne crée aucun compte sur la machine. |
| Relais de sortie | Unique sortie réseau. Liste de destinations approuvées. Toute sortie y passe : vCenter, GitHub, IA, machine cible, notifications, mises à jour. | Une destination absente bloque avec un motif lisible. Aucune sortie parallèle. |
| Connecteur vCenter | Lecture seule. Connexion, test, collecte d’inventaire, source, date, niveau de preuve. Aucune création, aucun clone, aucune suppression de machine. | Les ressources autorisées se choisissent parmi les machines relevées. Sans collecte : « inventaire requis ». |
| Connecteur GitHub | Lecture seule. Connexion, test, lecture du dépôt, détection de forme, liste des versions publiées ou étiquetées. Aucune création ni modification de dépôt. | Déclarer une application, figer une version, refuser une forme non supportée et une branche mouvante. |
| Connecteur IA | Facultatif. Reçoit uniquement le besoin métier et les noms déjà confirmés du périmètre de la personne. Produit un brouillon. Ne décide, n’approuve, n’exécute rien. | Le parcours depuis une phrase accélère la formulation. L’application fonctionne entièrement sans IA. |
| Filtre des secrets avant l’IA | Refuse une phrase contenant un secret avant tout envoi. Le formulaire reste possible. | Q26. Un secret n’atteint jamais l’IA. |
| Exécuteur | Seul chemin d’écriture vers l’infrastructure. N’applique que le plan identifié par son empreinte, après revérification au démarrage réel. Prend l’instantané avant toute modification. Signale « Résultat incertain » s’il ne sait pas si l’écriture a eu lieu. | Constitution : un seul chemin d’écriture. L’IA, l’utilisateur, GitHub, vCenter et l’interface n’écrivent pas sur la machine. |
| Tâches de fond | Collecte d’inventaire, lectures GitHub, observation de la version en service, expiration des plans, démarrage d’exécution à l’heure prévue. Tournent avec les droits exacts de production, jamais avec ceux d’un administrateur. | Une tâche de fond plus étroite en production qu’en test a déjà fait échouer une collecte alors que les tests passaient. |
| Sources de démonstration | Inventaire, dépôts, accès, exécution, observations et assistant simulés. Toute écriture de démonstration n’atteint aucune cible réelle. | Exercer tout le parcours sans infrastructure réelle. Résultat final : « Terminé (simulé) ». |
| Marquage de coexistence | Bandeau permanent si le mode démonstration est actif. Chaque objet garde son propre niveau de preuve. Une lecture ou une mise en service réelle garde ses libellés réels. | Q18. « Premiers pas », l’accueil et le tableau de bord ne mélangent pas les deux. |
| Notifications | L’accueil « À moi d’agir » suffit. Un canal d’e-mail peut exister ; s’il n’est pas exercé en réel, il s’affiche « non vérifié ». Aucun secret. Aucune réussite pour un résultat simulé. | Q21. L’approbateur doit pouvoir être prévenu sans que le lot dépende d’un canal non vérifié. |
| Mise à jour de l’appliance | Versions signées du nouveau produit seulement. Clé et canal distincts de l’ancien produit. Migration : « non disponible ». | Q23. Une appliance v0.29.0 ne doit jamais se voir proposer une version du nouveau produit. |
| Installation et premier démarrage | Appliance installable sur une machine, installation guidée, premier compte administrateur, connexion locale. SSO et annuaire : « non disponible ». | Partir d’une appliance neuve jusqu’à « Premiers pas ». |
| Contrat d’échange | Schéma unique des lectures et écritures entre interface, serveur et intégrations. Les états, actions et libellés y figurent comme données serveur, jamais comme énumération recopiée dans l’interface. | Les quatre agents de réalisation s’appuient sur une seule interface. |

### 1.3 Ce que chaque composant ne fait pas

- L’interface ne calcule ni état, ni action, ni libellé, ni chiffre de pilotage.
- Le connecteur vCenter n’écrit pas dans vCenter. Le connecteur GitHub n’écrit pas dans GitHub.
- Le connecteur IA ne reçoit ni secret, ni inventaire technique, ni contenu lu du dépôt, ni journal d’exécution, ni valeur technique.
- Le coffre ne renvoie jamais un secret à l’interface après saisie, ni au journal, ni à l’IA.
- Les tâches de fond n’empruntent pas les droits d’un administrateur.
- Les sources de démonstration ne produisent ni « Succès », ni « Conforme », ni « Écart », ni un chiffre de réussite.
- L’exécuteur n’est appelé ni par l’IA, ni par une notification, ni par une confirmation dans le chat. « Oui » ou « fais-le » ne vaut rien.
- Aucun composant ne bascule vers un autre environnement, une autre machine ou un inventaire simulé lorsqu’une cible réelle est indisponible.

### 1.4 Lectures et écritures, par domaine

| Domaine | Lecture | Écriture |
|---|---|---|
| vCenter | Connecteur vCenter, via le relais | Aucune au premier lot |
| GitHub | Connecteur GitHub, via le relais | Aucune au premier lot |
| Machine (accès, instantané, mise en service, contrôles, relecture) | Exécuteur et tâches de fond, via le relais, avec un accès du coffre | Exécuteur seulement |
| Besoin, plan, approbation, droits, journal | Serveur | Serveur, après contrôle des droits |
| Secrets | Personne après saisie | Coffre, à la saisie, au renouvellement ou au retrait |
| IA | Connecteur IA, via le relais, contenu filtré | Aucune écriture d’infrastructure |

### 1.5 Forme d’application et version, conséquences d’architecture

Q1 : seule une application conteneurisée décrite dans le dépôt est acceptée. L’exécuteur n’a qu’une forme à appliquer, observer et contrôler. Toute autre forme est refusée avant le plan, avec motif, action suivante et personne qui peut résoudre.

Q2 et Q5 : une version est une version publiée ou une étiquette, dans tous les environnements. Une branche mouvante est refusée partout, y compris hors production. Le connecteur GitHub ne liste que des versions publiées ou des étiquettes. Le serveur refuse toute autre référence.

Le serveur distingue quatre états de version, sans les confondre :

| État | Qui le produit | Peut entrer dans le plan |
|---|---|---|
| Version sélectionnée explicitement | Le demandeur, dans le formulaire ou parmi plusieurs candidates | Oui, après identification |
| Version proposée comme la plus récente | Le serveur, à partir de la date fournie par la source, lorsque le demandeur a dit « dernière version » | Non |
| Version confirmée par l’utilisateur | Un humain, après affichage de la version proposée | Oui |
| Version utilisée dans le plan approuvé | Le plan figé par l’empreinte | Déjà dans le plan ; seule version que l’exécution revérifie |

« Dernière version » ne devient jamais, à elle seule, la version du plan. Une version plus récente apparue ensuite dans le dépôt ne remplace aucune de ces quatre valeurs. Le contrôle après mise en service compare la version observée à la version utilisée dans le plan approuvé.

### 1.6 Instantané, simulation, contrôles

Q4 : l’instantané contient la version en service et sa configuration, suffisantes pour un retour arrière. Pas de cliché hyperviseur. vCenter reste en lecture seule, donc l’instantané se lit sur la machine, par l’exécuteur, après admission, avant toute modification. S’il n’y a rien en service, l’instantané le dit. Si l’état est illisible, la demande est bloquée. L’instantané n’affiche aucun secret.

La simulation à blanc s’appuie sur le même exécuteur, en mode sans écriture. Elle n’ouvre ni exécution, ni réservation, ni approbation. Son résultat est marqué comme simulation.

Q3 : deux contrôles sont exigés pour « Succès » : l’application répond, et la version en service correspond à la version demandée. Un contrôle simulé rend le résultat final simulé. Un contrôle absent donne « Terminé (vérification incomplète) ».

### 1.7 Mode démonstration et intégrations réelles

Q17, Q18, Q19 : le mode démonstration peut coexister avec des intégrations réelles. Chaque objet porte sa source et son niveau de preuve. Seul ce que la démonstration produit est « Simulé ». Une exécution réelle, même bandeau visible, suit les règles du réel, y compris « Succès » si les onze conditions du cahier sont vraies. Une exécution de démonstration finit en « Terminé (simulé) » et n’est comptée comme réussite nulle part. Tant qu’aucun laboratoire réel n’est autorisé, la première mise en service vérifiée reste « non vérifié ».

Un échec de collecte réelle ne bascule jamais vers un inventaire simulé. Une lecture périmée ne devient jamais « Simulé » pour rester « Conforme ».

### 1.8 Mise à jour, clé, canal, absence de migration

Le nouveau produit a :

- une identité de produit distincte ;
- une clé de signature distincte de celle de l’ancien produit ;
- un canal de mise à jour distinct.

Conséquences :

1. L’écran de mise à jour du nouveau produit n’offre que des versions signées de ce canal.
2. Une appliance v0.29.0 interroge l’ancien canal et l’ancienne clé. Elle ne reçoit aucune proposition de version du nouveau produit.
3. Le nouveau produit ne publie rien sur l’ancien canal et ne signe rien avec l’ancienne clé.
4. Aucune migration depuis l’ancien produit. Si un écran l’évoque : « non disponible ».
5. Tant que le passage d’une version à la suivante n’a pas été exercé de bout en bout, l’écran dit « non vérifié ».

Les noms exacts de canal et l’emplacement de la clé sont un choix à valider (section 6). Ils ne sont pas ceux de l’ancien produit.

### 1.9 Pile proposée, à valider

Le dépôt n’a encore aucun code. La pile ci-dessous est une proposition, justifiée par le parallélisme des agents et par l’appliance unique. Elle n’est pas un héritage de l’ancien produit.

| Choix | Proposition par défaut | Besoin |
|---|---|---|
| Interface | Application web typée, français par défaut | Écrans du parcours, consommation stricte du contrat |
| Serveur | Service HTTP typé, règles métier, catalogue des libellés | Source unique des états et des droits |
| Persistance | Base relationnelle locale à l’appliance | Versions immuables, journal en ajout seul, périmètre |
| Processus | Interface, serveur, tâches de fond, exécuteur, relais, distincts | Un seul chemin d’écriture ; sorties contrôlées ; tâches de fond avec droits de production |
| Isolation de l’exécuteur | Processus distinct, sans accès d’administration à la base ; secrets fournis seulement pour l’exécution en cours | L’exécuteur écrit sur la machine ; il ne devient pas un second serveur |
| Contrat | Schéma d’échange versionné, produit avec le serveur, consommé par l’interface et les tests | Les quatre agents travaillent sans se lire mutuellement le code |

Vincent valide ou corrige cette pile en section 6.

---

## 2. Lieu unique de calcul des états, des actions offertes et des libellés

**Lieu unique : le serveur d’application.** Zone propriétaire : dev-serveur.

### 2.1 Ce que le serveur calcule, et lui seul

Pour chaque objet visible (projet, demande, exécution, étape, observation, intégration, « Premiers pas », accueil) :

- l’état courant ;
- le libellé lisible de cet état ;
- qui doit agir ;
- l’action suivante ;
- la liste des actions offertes, déjà filtrée par droits, état, niveau de preuve et mode démonstration ;
- le niveau de preuve et, pour une observation, la source, la date et la fraîcheur ;
- les quatre états de version, lorsqu’une version est en jeu.

L’interface affiche ces champs. Elle ne déduit pas une action à partir d’un état. Elle ne traduit pas un code d’état. Elle n’ajoute pas « Réessayer ». Elle ne présente pas « Approuvée » seul.

Les intégrations renvoient des faits : joignable ou non, machine relevée, version listée, accès testé, étape simulée ou réelle, écriture incertaine. Elles ne nomment pas l’état de la demande et n’offrent aucune action d’écran.

Les tâches de fond demandent au serveur d’appliquer une transition. Elles n’écrivent pas un état parallèle.

### 2.2 Catalogue des libellés

Un seul catalogue, côté serveur, contient au minimum les libellés de `docs/produit/vocabulaire.md` et de `docs/produit/cycles-de-vie.md` :

- projet : En préparation, Actif, Clos ;
- demande : Brouillon, Plan expiré, En attente d’approbation, Refusée, les attentes nommées, Bloquée avant exécution, Exécution en cours, Résultat incertain, Succès, Terminé (vérification incomplète), Terminé (simulé), Échec, Annulée ;
- préfixe « Approuvée » seulement après une approbation réelle ;
- exécution et étapes, avec « Simulé » sur une étape simulée ;
- observations : Conforme, Écart, Lecture périmée, Non observé, Simulé, Observation indisponible, Non observée depuis le… ;
- intégrations : configurée, joignable, vérifiée, opérationnelle, non disponible, non vérifié, non configuré, inventaire requis, accès requis ;
- origines : saisie par vous, connue de Rackloom, proposée par l’assistant (à confirmer), confirmée par vous, lu, déduit, manquante ;
- versions : sélectionnée explicitement, proposée comme la plus récente, confirmée par l’utilisateur, utilisée dans le plan approuvé.

Un libellé manquant s’affiche par un texte générique lisible, jamais par un code interne. L’ajout d’un état sans libellé est un défaut serveur, pas un défaut d’interface.

### 2.3 Actions offertes

Le serveur calcule les actions à partir de : état, droits de la personne, séparation auteur / approbateur, niveau de preuve, fraîcheur, mode démonstration, projet clos, plan caduc ou expiré.

Exemples imposés par le modèle :

- « Revenir en arrière » seulement si le point de départ est réel ; s’il est simulé, l’écran le dit et l’action de correction réelle n’est pas offerte ;
- « Clore » après « Résultat incertain » seulement après relecture de l’état réel ;
- aucune action d’exécution pour un rôle humain : l’exécution n’est l’action d’aucun rôle ;
- hors démonstration, pas de mise en service réelle sur une observation de machine périmée, absente, indisponible ou simulée.

L’accueil « À moi d’agir », les listes, les notifications et les chiffres reprennent le même calcul. Un chiffre se recalcule depuis les pages de détail. Un chiffre qu’on ne peut pas rouvrir dans le périmètre n’est pas affiché.

### 2.4 Contrat d’affichage minimal

Toute lecture d’un objet de parcours renvoie au minimum :

- identité lisible (nom, référence lisible, jamais un identifiant tronqué à la place d’un nom) ;
- état et libellé ;
- qui doit agir ;
- action suivante ;
- actions offertes ;
- niveau de preuve ;
- pour une observation : source, date, fraîcheur.

La page d’une demande ne reçoit que le résultat de cette demande. L’état de la machine ou de l’application en service n’est pas le résultat de la demande.

### 2.5 Garantie de non-duplication

- Interdit : une table de libellés dans l’interface, même « pour le hors-ligne ».
- Interdit : un test de bout en bout qui attend un libellé inventé par l’écran.
- Les tests d’interface et de bout en bout lisent les libellés du catalogue serveur, via le contrat.
- Le gardien-honnetete, en phase 3 du prompt 03, vérifiera que ce calcul unique est bien le seul.

I01 pose déjà ce catalogue et ce calcul. Les incréments suivants ajoutent des états au même endroit.

---

## 3. Zones de propriété exclusives

Les quatre agents de réalisation d’un même incrément partagent un worktree. Les zones ci-dessous empêchent qu’ils modifient les mêmes fichiers. GUIDE-CURSOR.md : si deux agents doivent modifier le même fichier partagé, les zones sont mal découpées.

Les incréments I03, I04 et I05, puis I10 et I11, tournent en plus dans des worktrees distincts. Les zones restent nécessaires à l’intérieur de chaque worktree.

### 3.1 Dossiers possédés

Proposition de découpage. Les noms de dossiers sont des noms de construction. I01 les créera. Ils n’existent pas encore.

| Agent | Dossiers possédés | Contenu |
|---|---|---|
| dev-serveur | `serveur/` | API, droits, cycles de vie, catalogue des libellés, actions offertes, journal, persistance, calcul du niveau de preuve et de la fraîcheur, revalidation des suggestions, tests unitaires de ces règles |
| dev-interface | `interface/` | Écrans, navigation, assistant pas à pas, affichage des origines, des preuves et des actions reçues, tests unitaires d’écran |
| dev-integrations | `integrations/` | Connecteurs vCenter et GitHub, connecteur IA, filtre des secrets avant l’IA, coffre, exécuteur, relais, notifications, sources de démonstration, mise à jour de l’appliance, tests unitaires des connecteurs |
| testeur-e2e | `tests/e2e/`, `tests/jeux/` | Tests de bout en bout dans le navigateur, jeux de données de recette, parcours réel de test et parcours de démonstration |

Chaque agent écrit les tests unitaires de sa zone dans sa zone. Les tests de bout en bout n’appartiennent qu’au testeur-e2e.

### 3.2 Fichiers et dossiers partagés, avec propriétaire

| Chemin | Propriétaire | Qui lit | Règle |
|---|---|---|---|
| `docs/increments/IXX/contrat.md` | orchestrateur, rédigé avec l’architecte en phase 1 | tous | Seule interface entre zones. Voir 3.3. |
| `docs/increments/IXX/spec.md` | orchestrateur, rédigé avec l’analyste-produit | tous | Lecture seule en phase 3. |
| `docs/architecture/architecture.md`, `zones.md`, `tests.md` | orchestrateur | tous | Hors phase 3 d’un incrément, sauf correction demandée. |
| `contrat/echange/` | dev-serveur | interface, integrations, tests | Schéma d’échange. L’interface et les tests le consomment, ils ne le réécrivent pas. |
| `contrat/libelles/` | dev-serveur | interface, tests | Export lisible du catalogue, produit par le serveur. Aucune copie éditable ailleurs. |
| `appliance/demarrage-serveur.*`, `appliance/environnement.exemple` | dev-serveur | tous, en exécution | Fichier d’exemple sans secret. Aucun secret réel. |
| `appliance/demarrage-integrations.*` | dev-integrations | tous, en exécution | Relais, exécuteur, sources de démonstration. Fichier distinct de celui du serveur. |
| `docs/produit/` | orchestrateur | tous | Lecture seule pendant la réalisation. |
| `.cursor/`, `prompts/`, `AGENTS.md` | orchestrateur | tous | Les agents de réalisation ne les modifient pas. |

Aucun agent de réalisation ne modifie la zone d’un autre. Un besoin hors zone devient une demande à l’orchestrateur.

### 3.3 Règle de modification du contrat

1. En phase 1, l’architecte propose `contrat.md`. L’orchestrateur le fige au point de contrôle.
2. En phase 3, un agent qui a besoin d’un écart le demande à l’orchestrateur. Il ne modifie pas `contrat.md` lui-même.
3. L’orchestrateur accepte ou refuse. S’il accepte, il fait modifier le contrat, puis informe dev-serveur, dev-interface, dev-integrations et testeur-e2e.
4. Un contrat déjà utilisé en phase 3 n’est modifié qu’à la demande de l’orchestrateur. La liste des agents à prévenir est jointe.
5. Le schéma d’échange (`contrat/echange/`) suit la même règle : modification par dev-serveur seulement après accord de l’orchestrateur, puis information des autres agents.
6. Les états, actions offertes et libellés appartiennent à dev-serveur. Un besoin d’affichage qui exigerait un nouvel état ou une nouvelle action est une demande de contrat, pas une invention d’interface.

### 3.4 Répartition type, alignée sur I01 à I11

| Incrément | dev-serveur | dev-interface | dev-integrations | testeur-e2e |
|---|---|---|---|---|
| I01 | comptes, rôles, preuve d’identité, journal, catalogue, actions offertes | premier compte, connexion, Premiers pas, comptes, journal | interrupteur de démonstration, marquage « Simulé » | CA1 à CA4 |
| I02 | cycle du projet, versions, droits, production jamais par défaut | projets, création, rôles, ressources, projet courant | inventaire de démonstration exposé au choix des ressources | CA1 à CA4 |
| I03 | fraîcheur, machine non observée, journal | connexion vCenter, inventaire | connecteur vCenter lecture, collecte, niveaux | CA1 à CA4 |
| I04 | application, règles de version, journal | connexion GitHub, déclaration, origines | connecteur GitHub lecture, forme, versions | CA1 à CA4 |
| I05 | droits, expiration, « accès requis », journal | enregistrement, test, renouvellement, retrait | coffre, test d’accès via le relais | CA1 à CA3 |
| I06 | dossier, grille, revalidation, brouillon | assistant, origines, questions une par une | connecteur IA, filtre des secrets, bandeau | CA1 à CA6 |
| I07 | plan, empreinte, validité, caducité | écran du plan, avant / après, simulation | simulation sans écriture, lecture de l’état en service | CA1 à CA4 |
| I08 | soumission, approbation, caducité, qui doit agir | page de demande, bloc Décision | notification des approbateurs | CA1 à CA4 |
| I09 | cycle de l’exécution, niveau de preuve, reprise | suivi, compte rendu, états finaux | exécuteur : admission, instantané, mise en service, contrôles, relecture | CA1 à CA5 |
| I10 | nature retour arrière, état, compteurs | état par environnement, demande de retour arrière | lecture de la version en service, retour arrière par l’exécuteur | CA1 à CA3 |
| I11 | listes, indicateurs, règles de notification | accueil, tableau de bord, intégrations | canaux, niveaux des intégrations | CA1 à CA4 |

I03, I04 et I05 restent parallélisables entre worktrees parce que leurs écritures serveur portent sur des notions distinctes (inventaire, application, accès) derrière le même contrat de lecture d’intégration. I10 et I11 de même, après I09.

### 3.5 Points de friction à surveiller

- I01 : le marquage « Simulé » commun est integrations ; le catalogue des libellés est serveur. Le contrat I01 doit dire que l’interface reçoit le badge déjà calculé.
- I02 : le choix des ressources lit un inventaire. Tant que I03 n’est pas fusionné, seul l’inventaire de démonstration existe, marqué « Simulé ». Le serveur refuse de le présenter comme réel.
- I04 : le prompt I04 dit encore qu’une branche mouvante n’est jamais proposée « pour la production ». La décision Q5, validée, refuse la branche mouvante dans tous les environnements. Le contrat I04 suivra Q5, sans rouvrir la question.
- I06 : le prompt I06 dit encore « Déployer une application ». L’entrée d’écran validée est « Mettre en service une application ».
- Schéma d’échange : un seul propriétaire, dev-serveur, pour éviter que l’interface et les intégrations inventent deux contrats.

---

## 4. Préparation automatique d’un worktree

`.cursor/worktrees.json` n’est pas modifié ici. Contenu proposé pour l’orchestrateur, après validation.

### 4.1 État réel du dépôt aujourd’hui

Le dépôt contient le kit, les prompts et les documents de cadrage. Il n’a :

- ni manifeste de dépendances ;
- ni serveur, ni interface, ni intégrations ;
- ni base, ni données de démonstration ;
- ni commande de démarrage ou de test.

La commande actuelle de `worktrees.json` est un message d’attente. Elle est honnête : elle ne prétend rien installer.

Tant que I01 n’a pas livré le socle, un worktree nouveau ne peut ni démarrer l’appliance, ni lancer un test de bout en bout. Affirmer le contraire serait un faux succès d’environnement.

### 4.2 Commandes à conserver jusqu’à I01

```json
{
  "setup-worktree": [
    "echo 'Socle absent : I01 n’a pas encore ajouté les dépendances, l’environnement de développement ni les données de démonstration. Aucune installation n’est lancée.'"
  ]
}
```

### 4.3 Commandes à activer lorsque I01 aura livré le socle

Ces commandes n’existent pas encore. I01 devra les rendre vraies, avec les noms exacts alors choisis. Intention, pas code livré :

1. Installer les dépendances de `serveur/`, `interface/`, `integrations/` et `tests/e2e/`, à partir des manifestes alors présents, sans réseau hors de ce qui aura été autorisé pour le poste de développement.
2. Copier le fichier d’environnement de développement d’exemple vers le fichier local ignoré par Git. Ce fichier ne contient aucun secret réel. Les secrets de test sont générés localement.
3. Initialiser la persistance locale du worktree, distincte de celle d’un autre worktree.
4. Charger les données de démonstration : comptes de démonstration, et dès que I02 existe, de quoi exercer un projet. Tout objet ainsi créé est marqué selon les règles de preuve. Un inventaire de démonstration est « Simulé ».
5. Vérifier que le serveur répond et que l’interface est servie. Si une étape manque, la préparation échoue avec un motif lisible. Elle n’affiche pas un environnement prêt.

Proposition de forme, à remplacer par les commandes réelles de I01 :

```json
{
  "setup-worktree": [
    "<installer les dépendances du socle I01>",
    "<copier l’environnement de développement d’exemple, sans secret réel>",
    "<initialiser la persistance locale du worktree>",
    "<charger les données de démonstration du socle>",
    "<vérifier que le serveur et l’interface répondent, sinon échouer>"
  ]
}
```

Les chevrons marquent l’absence actuelle. Ils ne doivent pas entrer tels quels dans `worktrees.json` après I01.

### 4.4 Données de démonstration

- I01 : comptes de démonstration, journal vide ou premières entrées d’amorçage, mode démonstration activable. Aucun projet fictif présenté comme un projet réel.
- I02 : inventaire de démonstration pour choisir des ressources, chaque machine marquée « Simulé ».
- I03 à I05 : sources simulées distinctes des connexions réelles. Activer la démonstration n’efface pas une connexion réelle déjà présente.
- I06 à I11 : le même parcours, résultat « Terminé (simulé) ».

Les secrets de démonstration restent dans le coffre local du worktree. Ils n’entrent ni au journal, ni à l’écran après saisie, ni dans Git.

### 4.5 Worktrees parallèles

Chaque worktree a sa persistance, ses ports et son coffre local. Deux incréments parallèles (I03 / I04 / I05, puis I10 / I11) ne partagent pas une base. La préparation échoue si un port du worktree est déjà pris, plutôt que de réutiliser en silence l’appliance d’un autre agent.

---

## 5. Risques et choix difficiles à changer plus tard

| Choix | Pourquoi il durcit | Risque si on se trompe |
|---|---|---|
| Calcul unique serveur des états, actions et libellés | Toute l’interface, les tests, l’accueil et les chiffres en dépendent dès I01 | Recopier les libellés dans l’interface recrée l’écart historique des états nommés à deux endroits |
| Exécuteur seul chemin d’écriture | Approbation, instantané, audit et résultat honnête en dépendent | Un second chemin (connecteur, IA, action d’écran) rend l’approbation contournable |
| vCenter et GitHub en lecture seule, jetons de lecture | Le premier lot ne crée ni machine ni dépôt | Un jeton d’écriture ouvrirait un second chemin et une capacité hors lot |
| Quatre états de version distincts, branche mouvante refusée partout | Plan, empreinte, approbation et contrôle comparent la même version | Figer « dernière version » sans confirmation, ou suivre une branche, rend le plan incomparable |
| Coffre : secret jamais relu par l’interface | Tous les écrans d’accès en dépendent | Réafficher un secret, même masqué trop tard, viole la règle dès I05 |
| Relais unique | Toute intégration y passe | Une sortie directe d’un connecteur contourne la liste de destinations |
| IA facultative, contenu minimal | Le formulaire est un chemin complet | Envoyer l’inventaire ou le dépôt à l’IA viole Q24 dès I06 |
| Coexistence démonstration / réel, preuve par objet | Accueil, chiffres, « Premiers pas » | Un interrupteur global qui requalifie tout en simulé, ou l’inverse, mélange les preuves |
| Clé et canal de mise à jour distincts, pas de migration | Identité du produit installé | Une clé ou un canal communs exposeraient une appliance v0.29.0 à une version du nouveau produit |
| Zones exclusives et contrat unique | Parallélisme des quatre agents, puis des worktrees I03–I05 | Un fichier partagé sans propriétaire recrée les conflits que `zones.md` doit empêcher |
| Persistance locale par worktree | I03, I04, I05 en parallèle | Une base commune ferait échouer les collectes et les tests de façon croisée |
| Instantané applicatif, pas de cliché hyperviseur | Retour arrière sans écriture vCenter | Promettre un cliché hyperviseur exigerait une écriture hors lot |
| Droits des tâches de fond identiques à la production | Collecte, lecture, exécution | Tester avec des droits d’administrateur masque un échec réel |
| Rien n’est supprimé | Journal, projets clos, machines non observées | Une suppression physique rend l’audit et l’historique incomplets |

Erreurs historiques à ne pas reproduire, sans reprendre l’architecture de l’ancien produit :

- une exécution simulée terminée en réussite ;
- une lecture simulée présentée comme conforme, y compris après péremption ;
- « Premiers pas » qui dit l’appliance prête sans projet ;
- une page de demande qui affiche le résultat d’un autre objet ;
- une capacité absente visible seulement dans un écran secondaire ;
- un assistant jamais exercé avec un modèle réel présenté comme vérifié ;
- une mise à jour jamais exercée présentée comme vérifiée ;
- des tests conditionnels qui réussissent sans exercer l’étape critique.

---

## 6. Choix que Vincent doit valider explicitement

Les 26 décisions produit restent validées. Les choix ci-dessous sont d’architecture. Chacun a une réponse par défaut, applicable si rien n’est dit.

**A1. Pile de construction.**  
Quelle pile pour l’interface, le serveur et la persistance ?  
**Défaut :** interface web typée, serveur HTTP typé, base relationnelle locale. Les noms d’outils exacts seront ceux de I01, sans reprendre les modules de l’ancien produit.

**A2. Découpage des processus.**  
L’exécuteur, le relais et les tâches de fond sont-ils des processus distincts du serveur d’application ?  
**Défaut :** oui. L’exécuteur n’a pas l’administration de la base. Le relais est la seule sortie réseau.

**A3. Isolation de l’exécuteur.**  
L’exécuteur tourne-t-il dans un processus isolé, sans privilège, avec seulement l’accès nécessaire à l’exécution en cours ?  
**Défaut :** oui. Pas d’accès au coffre au-delà de l’exécution admise. Pas d’accès à la base hors des faits d’exécution que le serveur lui remet.

**A4. Forme du contrat d’échange.**  
Le contrat entre zones est-il un schéma unique, produit avec le serveur ?  
**Défaut :** oui. `contrat/echange/` appartient à dev-serveur. L’interface et les tests le consomment.

**A5. Arborescence des zones.**  
Les dossiers `serveur/`, `interface/`, `integrations/`, `tests/e2e/`, `tests/jeux/`, `contrat/` conviennent-ils ?  
**Défaut :** oui. I01 les crée. Aucun autre agent n’y écrit.

**A6. Propriétaire du schéma d’échange.**  
**Défaut :** dev-serveur, modification seulement après accord de l’orchestrateur en phase 3.

**A7. Durée de validité du plan.**  
Le modèle exige une durée affichée, sans chiffre.  
**Défaut :** 24 heures, affichées avec le plan. Expiration sans prolongation silencieuse. Une observation devenue périmée bloque même un plan encore dans sa durée.

**A8. Seuil de fraîcheur d’une observation de machine.**  
**Défaut :** une observation de machine cesse d’être récente après 60 minutes. Au-delà : « Lecture périmée depuis le… ». Hors démonstration, une mise en service réelle est alors bloquée. Le chiffre est affiché ; il pourra être resserré, pas contourné.

**A9. Identité de mise à jour.**  
**Défaut :** identité de produit, clé de signature et canal distincts de l’ancien produit. Aucune publication sur l’ancien canal. Aucune migration. Une appliance v0.29.0 ne voit aucune version du nouveau produit. Tant que le passage de version n’est pas exercé : « non vérifié ».

**A10. Emplacement de la clé de signature du nouveau produit.**  
**Défaut :** hors dépôt, hors interface, hors journal. Le dépôt public ne contient aucune clé privée. La procédure exacte d’installation de la clé est hors de ce cadrage ; elle ne réutilise pas l’ancienne clé.

**A11. Préparation des worktrees avant I01.**  
**Défaut :** conserver un message honnête d’absence de socle. N’activer installation, environnement et données de démonstration qu’après I01, avec échec explicite si une étape manque.

**A12. Ports et persistance par worktree.**  
**Défaut :** chaque worktree a sa base, son coffre local et ses ports. Collision : échec de préparation, pas de partage silencieux.

**A13. Désactivation de vérification de certificat.**  
Déjà tranché par Q25. Rappel d’architecture seulement : uniquement vCenter, administrateur, preuve d’identité récente, audit, avertissement permanent.  
**Défaut :** Q25, inchangé.

**A14. Premier livrable d’installation.**  
L’installation guidée de l’appliance fait-elle partie de I01, ou I01 pose-t-il le socle applicatif d’abord ?  
**Défaut :** I01 pose connexion locale, premier compte, « Premiers pas », journal, catalogue, démonstration. L’installation guidée et la mise à jour restent dans l’architecture dès maintenant ; leur écran dit « non vérifié » tant qu’ils n’ont pas été exercés. Aucune ISO n’est promise par ce cadrage.

Aucune de ces réponses ne donne la main à l’IA, n’ajoute de second chemin d’écriture, ni ne mélange les niveaux de preuve.

---

## 7. Intégration des douze contraintes obligatoires

| # | Contrainte | Où elle est tenue dans cet apport |
|---|---|---|
| 1 | Clé de signature et canal distincts de l’ancien produit | §1.8, A9, A10 |
| 2 | Une appliance v0.29.0 ne se voit jamais proposer une version du nouveau produit | §1.8 |
| 3 | L’ancien produit n’est pas migré | §1.8, migration « non disponible » |
| 4 | vCenter et GitHub en lecture seule au premier lot | §1.2, §1.4 |
| 5 | L’exécuteur est le seul chemin d’écriture vers l’infrastructure | §1.2, §1.4, A2, A3 |
| 6 | IA facultative ; besoin métier et noms déjà confirmés seulement | §1.2, Q8, Q24 |
| 7 | Secrets jamais transmis à l’IA, affichés après saisie ou écrits au journal | §1.2 coffre, filtre, journal |
| 8 | Démonstration coexistable avec le réel, sans mélange des preuves | §1.7 |
| 9 | Zones pour les quatre agents de réalisation | §3 |
| 10 | États, actions et libellés : source unique côté serveur | §2 |
| 11 | Worktrees préparables avec dépendances et données de démonstration | §4, honnête sur l’absence actuelle de code |
| 12 | Aucun code | Ce fichier seulement |

Les quatre états de version sont distingués au §1.5. Une branche mouvante reste refusée dans tous les environnements.

---

## 8. Écarts de prompts d’incrément, sans rouvrir les décisions

Ces écarts n’appellent pas une nouvelle décision produit. Les contrats d’incrément suivront le cahier et le modèle validés.

- I04 CA3 et la règle « en production » du prompt I04 sont plus étroits que Q5 : la branche mouvante est refusée partout.
- I06 et I07 à I10 parlent encore de « déployer » ou de « déploiement ». L’écran dit « Mettre en service une application ». Le résultat livré est l’application en service.
- I09 écrit « Succès : service vérifié ». Le libellé d’état final validé est « Succès ».
- I02 dit que le projet devient actif dès qu’un environnement a une ressource autorisée et un approbateur. Le modèle : un approbateur est exigé lorsque l’environnement exige une approbation ; la production l’exige toujours.

---

## 9. Questions bloquantes

Les 26 décisions produit ne sont pas reposées.

Les choix A1 à A12 et A14 de la section 6 attendent la validation de Vincent. Réponses par défaut : celles de la section 6.

Aucune autre question n’empêche l’orchestrateur de fusionner ce brouillon avec les apports du testeur-e2e et du gardien-securite.

---

## 10. Preuve

Cadrage seul. Aucun écran, aucune règle serveur, aucun test, aucune installation de worktree n’a été exercé. Le dépôt n’a pas de code applicatif. Niveau de preuve : non vérifié.

Fichier écrit : `docs/architecture/_cadrage-03/architecte.md`.  
Fichiers volontairement non modifiés : `docs/architecture/architecture.md`, `docs/architecture/zones.md`, `docs/architecture/tests.md`, `.cursor/worktrees.json`.
