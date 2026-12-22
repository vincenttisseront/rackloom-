# Architecture du premier lot

Prompt 03. Cadrage seul. Aucun code. Niveau de preuve : non vérifié.

Cette architecture sert `docs/produit/cahier.md` et `docs/produit/modele.md`. Les 26 décisions de `docs/produit/questions.md` sont validées. Elles ne sont pas reposées. Leur sens n’est pas modifié.

Vocabulaire de la constitution, partout : Projet, Environnement, Machine, Ressource autorisée, Application, Version, Demande, Nature de la demande, Besoin, Plan de la demande, Approbation, Exécution, Étape, Instantané, Observation, Écart, Journal d’audit.

À l’écran : Projet, Environnement, Machine, Application en service, Version en service, Exécution. Entrée d’écran : « Mettre en service une application ». Aucun jargon de l’ancien produit, aucune référence interne.

L’architecture de l’ancien produit n’est pas reprise.

---

## 1. Objectif

Proposer une architecture qui sert le modèle fonctionnel et qui permet à dev-serveur, dev-interface, dev-integrations et testeur-e2e de travailler en parallèle sans conflit de fichiers.

Le dépôt n’a encore aucun code applicatif. Les dossiers nommés ici seront créés à I01, après validation de ce cadrage.

---

## 2. Composants et responsabilités

Chaque composant est justifié par un besoin fonctionnel. Les noms ci-dessous sont des noms de construction. Ils n’apparaissent pas à l’écran.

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

Le mode démonstration n’est pas un second produit. C’est un jeu de sources simulées, branché derrière les mêmes contrats de lecture et d’écriture. Le serveur calcule le marquage « Simulé ». Le bandeau permanent dit que le mode est actif.

| Composant | Responsabilité | Besoin fonctionnel |
|---|---|---|
| Interface web | Écrans, navigation, affichage des libellés, origines, niveaux de preuve et actions renvoyés par le serveur. Aucun calcul d’état, d’action ou de libellé. | Les personnes agissent sans ligne de commande. L’interface n’invente aucune action. |
| Serveur d’application | Identité, session, droits, projets, demandes, plans, approbations, observations, niveaux d’intégration, accueil, chiffres. Seul lieu de calcul des états, des actions offertes, de « qui doit agir » et de l’action suivante. | Toute écriture et toute lecture de projet passent par le serveur. Hors périmètre : l’objet n’existe pas. |
| Catalogue unique des libellés | Un libellé lisible par état, nature, étape, motif, origine, niveau d’intégration, niveau de preuve, état de version. | Chaque état a un libellé défini à un seul endroit. |
| Persistance applicative | Personnes, rôles, projets, versions immuables, demandes, plans, empreintes, approbations, exécutions, observations, journal, références de secrets. | Rien n’est supprimé. Ce qui est versionné est immuable. |
| Journal d’audit | Ajout seul. Transitions, décisions, suggestions retenues ou écartées, simulations, exécutions, réglages. Aucun secret. | L’auditeur reconstitue le parcours. |
| Coffre des secrets | Enregistrer, tester, renouveler, retirer un accès déjà présent, et les secrets de connexion. Jamais réaffiché, jamais journalisé, jamais envoyé à l’IA. | Sans accès valide : « accès requis ». |
| Relais de sortie | Unique sortie réseau. Liste de destinations approuvées. Toute sortie y passe. | Une destination absente bloque avec un motif lisible. |
| Connecteur vCenter | Lecture seule. Connexion, test, inventaire, source, date. Le serveur calcule le niveau de preuve. | Les ressources autorisées se choisissent parmi les machines relevées. |
| Connecteur GitHub | Lecture seule. Dépôt, forme, versions publiées ou étiquetées. | Déclarer une application, figer une version, refuser une branche mouvante. |
| Connecteur IA | Facultatif. Reçoit uniquement le besoin métier et les noms déjà confirmés. Produit un brouillon. | Le parcours depuis une phrase accélère la formulation. L’application fonctionne sans IA. |
| Filtre des secrets avant l’IA | Refuse une phrase contenant un secret avant tout envoi. | Q26. |
| Exécuteur | Seul chemin d’écriture vers l’infrastructure. Plan identifié par empreinte, revérification au démarrage réel, instantané avant modification, « Résultat incertain » si l’écriture est inconnue. | Un seul chemin d’écriture. |
| Tâches de fond | Collecte, lectures, observation, expiration, démarrage à l’heure prévue. Droits exacts de production. | Une tâche plus étroite en production qu’en test a déjà fait échouer une collecte. |
| Sources de démonstration | Inventaire, dépôts, accès, exécution, observations et assistant simulés. Aucune cible réelle. | Exercer le parcours. Résultat : « Terminé (simulé) ». |
| Marquage de coexistence | Bandeau permanent si la démonstration est active. Chaque objet garde son niveau de preuve. | Q18. |
| Notifications | L’accueil « À moi d’agir » suffit. Un canal non exercé en réel est « non vérifié ». | Q21. |
| Mise à jour | Versions signées du nouveau produit seulement. Clé et canal distincts. Migration : « non disponible ». | Q23. |
| Installation et premier démarrage | Appliance installable, installation guidée, premier compte, connexion locale. SSO et annuaire : « non disponible ». | Partir d’une appliance neuve jusqu’à « Premiers pas ». |
| Contrat d’échange | Schéma unique entre interface, serveur et intégrations. États, actions et libellés y figurent comme données serveur. | Les quatre agents s’appuient sur une seule interface. |

### 2.1 Ce que chaque composant ne fait pas

- L’interface ne calcule ni état, ni action, ni libellé, ni chiffre.
- Les intégrations, l’exécuteur, les tâches de fond et les sources de démonstration ne nomment aucun état, libellé, niveau de preuve, badge, ni action d’écran. Ils renvoient uniquement des faits.
- vCenter et GitHub sont lus, jamais écrits.
- L’IA ne reçoit ni secret, ni inventaire technique, ni contenu lu du dépôt, ni journal d’exécution, ni valeur technique.
- Le coffre ne renvoie jamais un secret après saisie.
- Les tâches de fond n’empruntent pas les droits d’un administrateur.
- Les sources de démonstration ne produisent ni « Succès », ni « Conforme », ni « Écart ».
- L’exécuteur n’est appelé ni par l’IA, ni par une notification, ni par « Oui » dans le chat.
- Aucun composant ne bascule vers un autre environnement, une autre machine ou un inventaire simulé.

### 2.2 Lectures et écritures

| Domaine | Lecture | Écriture |
|---|---|---|
| vCenter | Connecteur vCenter, via le relais | Aucune au premier lot |
| GitHub | Connecteur GitHub, via le relais | Aucune au premier lot |
| Machine | Exécuteur et tâches de fond, via le relais, avec un accès du coffre | Exécuteur seulement |
| Besoin, plan, approbation, droits, journal | Serveur | Serveur, après contrôle des droits |
| Secrets | Personne après saisie | Coffre, à la saisie, au renouvellement ou au retrait |
| IA | Connecteur IA, via le relais, contenu filtré | Aucune écriture d’infrastructure |

### 2.3 Version

Une version est une version publiée ou une étiquette, dans tous les environnements. Une branche mouvante est refusée partout.

Le serveur distingue quatre états, sans les confondre :

| État | Qui le produit | Peut entrer dans le plan |
|---|---|---|
| Version sélectionnée explicitement | Le demandeur | Oui, après identification |
| Version proposée comme la plus récente | Le serveur, selon la date fournie par la source, si le demandeur a dit « dernière version » | Non |
| Version confirmée par l’utilisateur | Un humain, après affichage de la version proposée | Oui |
| Version utilisée dans le plan approuvé | Le plan figé par l’empreinte | Déjà dans le plan ; seule version que l’exécution revérifie |

Q9 : « Dernière version » désigne la version publiée ou étiquetée la plus récente selon la date fournie par la source. Rackloom affiche la version retenue et demande une confirmation humaine avant de l’utiliser. Si la date ne permet pas de trancher, choix explicite. « Dernière version » ne devient jamais, à elle seule, la version du plan. Une version plus récente apparue ensuite dans le dépôt ne remplace aucune de ces quatre valeurs.

### 2.4 Instantané, simulation, contrôles

L’instantané contient la version en service et sa configuration. Pas de cliché hyperviseur. Il se lit sur la machine, par l’exécuteur, avant toute modification. Il n’affiche aucun secret.

La simulation à blanc s’appuie sur le même exécuteur, sans écriture. Elle n’ouvre ni exécution, ni réservation, ni approbation.

Le serveur n’émet « Succès » que si les onze conditions du cahier §6.1 sont vraies, y compris une observation réelle et récente. Les deux contrôles restent nécessaires, jamais suffisants : l’application répond, et la version en service correspond à la version utilisée dans le plan approuvé. Une étape simulée, un contrôle absent, une observation simulée, périmée ou absente interdisent « Succès ».

### 2.5 Démonstration et réel

Le mode démonstration peut coexister avec des intégrations réelles. Chaque objet porte sa source et son niveau de preuve. Seul ce que la démonstration produit est « Simulé ». Une exécution réelle, même bandeau visible, suit les règles du réel. Une exécution de démonstration finit en « Terminé (simulé) ». Un échec de collecte réelle ne bascule jamais vers un inventaire simulé.

### 2.6 Mise à jour et ancien produit

Le nouveau produit a une identité, une clé de signature et un canal de mise à jour distincts de l’ancien produit.

1. L’écran de mise à jour du nouveau produit n’offre que des versions signées de ce canal.
2. Une appliance v0.29.0 interroge l’ancien canal et l’ancienne clé. Elle ne reçoit aucune proposition de version du nouveau produit.
3. Le nouveau produit ne publie rien sur l’ancien canal et ne signe rien avec l’ancienne clé.
4. L’ancien produit n’est pas migré. Si un écran l’évoque : « non disponible ».
5. Tant que le passage d’une version à la suivante n’a pas été exercé : « non vérifié ».

### 2.7 Sécurité tenue par construction

- Tout secret suit les mêmes interdits : jamais réaffiché, jamais transmis à l’IA, jamais journalisé, jamais dans une URL, une erreur ou une notification. Les clés de protection ne vivent pas dans le même magasin que les secrets.
- Toute sortie réseau passe par le relais. L’administrateur configure la liste. Une destination absente bloque.
- L’exécuteur n’écrit que sur la machine, l’application, la version et l’environnement du plan. Revérification au démarrage réel, pas seulement à la mise en file.
- Après « Résultat incertain », la relecture est en lecture seule. Toute nouvelle écriture est une action humaine autorisée.
- La vérification de certificat n’est désactivable que pour vCenter. La clé d’hôte de la machine n’est jamais ignorée.
- Les jetons vCenter et GitHub sont en lecture seulement.
- Le journal est unique, en ajout seul, filtré par périmètre.
- Les tâches de fond n’empruntent pas les droits d’un administrateur.

---

## 3. Lieu unique de calcul des états, des actions offertes et des libellés

**Lieu unique : le serveur d’application.** Zone propriétaire : dev-serveur.

Pour chaque objet visible, le serveur calcule, et lui seul :

- l’état courant et son libellé ;
- qui doit agir et l’action suivante ;
- les actions offertes, déjà filtrées par droits, état, niveau de preuve et mode démonstration ;
- le niveau de preuve et, pour une observation, la source, la date et la fraîcheur ;
- les quatre états de version, lorsqu’une version est en jeu.

L’interface affiche ces champs. Elle ne déduit pas une action à partir d’un état. Elle ne traduit pas un code. Elle n’ajoute pas « Réessayer ». Elle ne présente pas « Approuvée » seul.

Les intégrations, l’exécuteur, les tâches de fond et les sources de démonstration renvoient uniquement des faits : joignable ou non, machine relevée, version listée, accès testé, étape simulée ou réelle, écriture incertaine, date de lecture. Ils ne nomment aucun état, libellé, niveau de preuve, badge, ni action d’écran, y compris « Simulé », « opérationnelle », « Conforme », « Écart », « Succès ». Le serveur calcule le badge, le niveau d’intégration, le texte de notification, les listes, l’accueil et les chiffres, à partir du même catalogue.

Les tâches de fond demandent au serveur d’appliquer une transition. Elles n’écrivent pas un état parallèle.

Un seul catalogue, côté serveur, contient les libellés de `docs/produit/vocabulaire.md` et de `docs/produit/cycles-de-vie.md`, y compris les quatre états de version. Un libellé manquant s’affiche par le texte générique du catalogue serveur. L’interface l’affiche tel quel. L’absence de libellé est un défaut serveur, jamais un code interne ni un texte inventé par l’écran.

Interdit : une table de libellés dans l’interface. Les tests d’interface et de bout en bout lisent les libellés dans `contrat/libelles/` ou dans la réponse serveur. Interdit d’attendre un libellé inventé par l’écran.

I01 pose ce catalogue et ce calcul. Les incréments suivants ajoutent des états au même endroit.

Toute lecture d’un objet de parcours, d’une observation, d’une intégration ou d’un résultat renvoie au minimum : identité lisible, état et libellé, qui doit agir, action suivante, actions offertes, niveau de preuve, source, date et fraîcheur, déjà calculés par le serveur. La page d’une demande ne reçoit que le résultat de cette demande.

Toute reprise d’un résultat (liste, accueil, notification, chiffre, journal) utilise le même calcul serveur que la page de détail. Un chiffre se recalcule depuis ces pages. Un chiffre qu’on ne peut pas rouvrir dans le périmètre n’est pas affiché. Aucune notification ne qualifie de réussite un résultat simulé.

Prédicats du calcul serveur, et de lui seul :

- « Succès » seulement si les onze conditions du cahier §6.1 sont vraies ;
- « Conforme » ou « Écart » seulement pour une observation réelle et récente de la version en service ;
- « opérationnelle » seulement si la vérification de l’intégration est réelle et récente ;
- aucun écran ne dit l’appliance « prête » tant qu’aucun projet n’existe, ou tant qu’une étape obligatoire n’est pas réellement faite ;
- « Simulé » seulement pour ce que la démonstration produit ; une lecture ou une mise en service réelle garde ses libellés réels.

---

## 4. Préparation d’un worktree

Le contenu proposé pour `.cursor/worktrees.json` est dans ce fichier de configuration. Tant que I01 n’a pas livré le socle, la préparation réussit et indique qu’il n’y a rien à installer. Elle n’affiche pas un environnement prêt. I01 tourne lui-même dans un worktree : une préparation qui échouerait dès le départ bloquerait le socle.

Lorsque I01 aura livré le socle, la préparation devra, dans cet ordre :

1. installer les dépendances de `serveur/`, `interface/`, `integrations/` et `tests/e2e/` ;
2. copier l’environnement de développement d’exemple, sans secret réel ;
3. initialiser la persistance locale du worktree, distincte de celle d’un autre worktree ;
4. charger les données de démonstration du socle, puis des incréments déjà fusionnés ;
5. vérifier que le serveur et l’interface répondent, sinon échouer.

Chaque worktree a sa base, son coffre local et ses ports. Une collision de port fait échouer la préparation.

Les secrets de démonstration restent hors Git, hors journal, hors écran après saisie.

---

## 5. Risques et choix difficiles à changer plus tard

| Choix | Pourquoi il durcit | Risque si on se trompe |
|---|---|---|
| Calcul unique serveur des états, actions et libellés | Interface, tests, accueil et chiffres en dépendent dès I01 | Recopier les libellés dans l’interface |
| Exécuteur seul chemin d’écriture | Approbation, instantané, audit | Un second chemin rend l’approbation contournable |
| vCenter et GitHub en lecture seule | Le premier lot ne crée ni machine ni dépôt | Un jeton d’écriture ouvrirait un second chemin |
| Quatre états de version, branche mouvante refusée | Plan, empreinte, contrôle | Figer « dernière version » sans confirmation |
| Coffre : secret jamais relu | Tous les écrans d’accès | Réafficher un secret |
| Relais unique | Toute intégration y passe | Une sortie directe contourne la liste |
| IA facultative, contenu minimal | Le formulaire est un chemin complet | Envoyer l’inventaire ou le dépôt à l’IA |
| Coexistence démonstration / réel | Accueil, chiffres, Premiers pas | Mélanger les preuves |
| Clé et canal distincts, pas de migration | Identité du produit installé | Exposer une appliance v0.29.0 |
| Zones exclusives et contrat unique | Parallélisme des quatre agents | Fichier partagé sans propriétaire |
| Persistance locale par worktree | I03, I04, I05 en parallèle | Base commune, échecs croisés |
| Instantané applicatif | Retour arrière sans écriture vCenter | Promettre un cliché hyperviseur |
| Droits des tâches de fond identiques à la production | Collecte, lecture, exécution | Tests trop larges |
| Rien n’est supprimé | Journal, projets clos | Historique incomplet |

Erreurs historiques à ne pas reproduire, sans reprendre l’architecture de l’ancien produit : exécution simulée terminée en réussite ; lecture simulée présentée comme conforme ; « Premiers pas » qui dit prête sans projet ; page de demande qui affiche le résultat d’un autre objet ; capacité absente seulement dans un écran secondaire ; assistant ou mise à jour jamais exercés présentés comme vérifiés ; tests conditionnels.

---

## 6. Choix que Vincent doit valider explicitement

Les 26 décisions produit restent validées. Les choix ci-dessous sont d’architecture. Chacun a une réponse par défaut.

**A1. Pile de construction.** Défaut : interface web typée, serveur HTTP typé, base relationnelle locale. Les noms d’outils exacts seront ceux de I01, sans reprendre les modules de l’ancien produit.

**A2. Découpage des processus.** Défaut : exécuteur, relais et tâches de fond distincts du serveur. L’exécuteur n’administre pas la base. Le relais est la seule sortie réseau.

**A3. Isolation de l’exécuteur.** Défaut : processus isolé, sans privilège, avec seulement l’accès de l’exécution en cours.

**A4. Contrat d’échange.** Défaut : schéma unique, produit avec le serveur. `contrat/echange/` appartient à dev-serveur.

**A5. Arborescence des zones.** Défaut : `serveur/`, `interface/`, `integrations/`, `tests/e2e/`, `tests/jeux/`, `contrat/`. I01 les crée.

**A6. Propriétaire du schéma d’échange.** Défaut : dev-serveur, modification seulement après accord de l’orchestrateur en phase 3.

**A7. Durée de validité du plan.** Défaut : 24 heures, affichées avec le plan. Expiration sans prolongation silencieuse. Une observation devenue périmée bloque même un plan encore dans sa durée.

**A8. Fraîcheur d’une observation de machine.** Défaut : une observation cesse d’être récente après 60 minutes. Au-delà : « Lecture périmée depuis le… ». Hors démonstration, une mise en service réelle est alors bloquée.

**A9. Identité de mise à jour.** Défaut : identité, clé et canal distincts. Aucune publication sur l’ancien canal. Aucune migration. Une appliance v0.29.0 ne voit aucune version du nouveau produit.

**A10. Emplacement de la clé de signature.** Défaut : hors dépôt, hors interface, hors journal. Le dépôt public ne contient aucune clé privée.

**A11. Worktrees.** Défaut : sur un dépôt sans socle, la préparation réussit et indique qu’il n’y a rien à installer. Dès que I01 a livré le socle, elle installe les dépendances, charge les données de démonstration et vérifie, ou échoue. I01 porte le critère CA5 : un nouveau worktree se prépare sans intervention manuelle, avec dépendances et données de démonstration.

**A12. Ports et persistance par worktree.** Défaut : chaque worktree a sa base, son coffre local et ses ports. Collision : échec, pas de partage silencieux.

**A13. Certificats.** Déjà tranché par Q25. Rappel seulement.

**A14. Premier livrable d’installation.** Défaut : I01 pose connexion locale, premier compte, « Premiers pas », journal, catalogue, démonstration. L’installation guidée et la mise à jour restent dans l’architecture ; leur écran dit « non vérifié » tant qu’ils n’ont pas été exercés. Aucune ISO n’est promise par ce cadrage.

**A15. Secrets d’intégration.** Défaut : mêmes interdits que l’accès machine du coffre.

**A16. Clé d’hôte de la machine.** Défaut : jamais ignorée. Une clé inconnue ou changée bloque. La confirmation d’une clé nouvelle est une action humaine autorisée, auditée.

**A17. Liste du relais.** Défaut : l’administrateur configure les intégrations et la liste. Ajout ou retrait audité. Destination absente : blocage.

**A18. Relecture après « Résultat incertain ».** Défaut : lecture seule.

**A19. Exception de certificat pour la machine.** Défaut : non. L’exception est seulement vCenter.

Aucune de ces réponses ne donne la main à l’IA, n’ajoute de second chemin d’écriture, ni ne mélange les niveaux de preuve.

---

## 7. Douze contraintes obligatoires

| # | Contrainte | Où elle est tenue |
|---|---|---|
| 1 | Clé de signature et canal distincts | §2.6, A9, A10 |
| 2 | Une appliance v0.29.0 ne voit jamais une version du nouveau produit | §2.6 |
| 3 | L’ancien produit n’est pas migré | §2.6 |
| 4 | vCenter et GitHub en lecture seule | §2, §2.2 |
| 5 | L’exécuteur est le seul chemin d’écriture | §2, §2.2, A2, A3 |
| 6 | IA facultative ; besoin métier et noms déjà confirmés seulement | §2, Q8, Q24 |
| 7 | Secrets jamais transmis à l’IA, affichés après saisie ou écrits au journal | §2, §2.7 |
| 8 | Démonstration coexistable avec le réel, sans mélange des preuves | §2.5 |
| 9 | Zones pour les quatre agents | `docs/architecture/zones.md` |
| 10 | États, actions et libellés : source unique côté serveur | §3 |
| 11 | Worktrees préparables avec dépendances et données de démonstration | §4, A11 : sans socle, la préparation réussit et dit qu’il n’y a rien à installer ; après I01, elle installe, charge et vérifie, ou échoue. CA5 de I01. |
| 12 | Aucun code | Ce cadrage seulement |

---

## 8. Écarts de prompts d’incrément, sans rouvrir les décisions

- I04 : la branche mouvante est refusée dans tous les environnements, pas seulement en production.
- I06 à I11 : l’écran dit « Mettre en service une application ». Le résultat livré est l’application en service.
- I09 : le libellé d’état final est « Succès ».
- I02 : un approbateur est exigé lorsque l’environnement exige une approbation ; la production l’exige toujours.

Les contrats d’incrément suivront le cahier et le modèle validés.

---

## 9. Preuve

Cadrage seul. Aucun écran, aucune règle serveur, aucun test, aucune installation de worktree n’a été exercé. Le dépôt n’a pas de code applicatif. Niveau de preuve : non vérifié.
