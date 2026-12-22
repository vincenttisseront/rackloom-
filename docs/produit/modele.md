# Modèle fonctionnel du premier lot

Prompt 02. Cadrage seul. Aucun code. Niveau de preuve : non vérifié.

Ce modèle s’appuie sur `docs/produit/cahier.md`. Les 26 réponses de `docs/produit/questions.md` sont les décisions fonctionnelles du premier lot. Elles ne sont pas reposées. Leur sens n’est pas modifié.

Vocabulaire de la constitution, partout : Projet, Environnement, Machine, Ressource autorisée, Application, Version, Demande, Nature de la demande, Besoin, Plan de la demande, Approbation, Exécution, Étape, Instantané, Observation, Écart, Journal d’audit.

À l’écran, le résultat livré est l’application en service, ou la version en service. On ne dit ni « déploiement », ni « serveur », ni « job ». Une demande de mise en service n’est pas une « demande de déploiement ».

---

## 1. Notions

Le premier lot n’a qu’un objectif : mettre en service une application issue d’un dépôt GitHub sur une machine existante, relevée dans vCenter. Aucune notion inutile à ce lot n’est introduite.

### 1.1 Notions de la constitution

| Notion | Sens dans le premier lot |
|---|---|
| Projet | Périmètre de travail d’une équipe : nom, finalité, référent, environnements. États : en préparation, actif, clos. Un projet clos reste lisible et n’accepte plus de demande. Le nom du projet est toujours le libellé visible. |
| Environnement | Cible de mise en service d’un projet. Porte explicitement s’il est de production, et s’il exige une approbation. La production n’est jamais choisie par défaut et exige toujours une approbation par une personne autre que l’auteur. |
| Machine | Machine virtuelle déjà existante, relevée dans l’inventaire. Le premier lot n’en crée, n’en clone, n’en prépare et n’en supprime aucune. |
| Ressource autorisée | Machine qu’un environnement a le droit d’utiliser, choisie dans l’inventaire. Une machine issue d’un inventaire simulé reste marquée « simulé ». |
| Application | Application déclarée dans un projet, issue d’un dépôt GitHub lu en lecture seule. Forme du premier lot : application conteneurisée décrite dans le dépôt. |
| Version | Version publiée ou étiquette du dépôt, dans tous les environnements. Une branche mouvante n’est jamais une version. Le modèle distingue quatre états distincts : version sélectionnée explicitement, version proposée comme la plus récente, version confirmée par l’utilisateur, version utilisée dans le plan approuvé. |
| Demande | Intention d’une personne de produire un résultat, suivie de bout en bout sous une référence lisible. |
| Nature de la demande | Ce que la demande vise. Premier lot : « mettre en service une application ». Plus tard dans le même lot : « retour arrière ». |
| Besoin | Ce que le demandeur veut obtenir, exprimé sans valeur technique : projet, environnement, application, version, machine, moment souhaité. Chaque valeur montre son origine. |
| Plan de la demande | Ce qui sera modifié, figé, montré avant soumission : avant et après, instantané prévu, contrôles, limites, fenêtre, qui peut approuver. |
| Approbation | Décision humaine unique, lorsque l’environnement l’exige. Liée au plan, à son empreinte, aux cibles et au contenu prévu. Sert une seule fois. |
| Exécution | Réalisation d’un plan, par le seul chemin d’écriture de Rackloom, après revérification au démarrage réel. A sa propre référence lisible, visible depuis la demande. |
| Étape | Un acte de l’exécution, affiché en direct avec un libellé lisible. Une étape simulée porte « Simulé ». |
| Instantané | État en place, pris avant toute modification : version en service et sa configuration, ou mention explicite qu’aucune version n’était en service. Pas de cliché hyperviseur. Ne montre aucun secret. |
| Observation | Ce qui a été relevé, avec une source, une date et un niveau de preuve. Seule une observation réelle et récente produit « Conforme » ou « Écart ». |
| Écart | Différence entre la version attendue et la version observée, uniquement lorsque l’observation est réelle et récente. Corriger un écart passe par une nouvelle demande. |
| Journal d’audit | Journal unique, en ajout seul, sans secret. Transitions, décisions, suggestions de l’IA retenues ou écartées, simulations, exécutions, changements de réglages. |

### 1.2 Notions nécessaires, déjà présentes dans le cahier

| Notion | Sens |
|---|---|
| Personne | Compte local qui se connecte. Une personne peut cumuler des rôles, sauf séparation auteur / approbateur lorsque l’environnement l’exige. |
| Rôle | Droit donné à une personne, global ou par projet. Voir `docs/produit/droits.md`. |
| Inventaire | Ensemble des machines relevées, daté, avec source et niveau de preuve. Sans collecte : « inventaire requis ». |
| Accès | Accès déjà présent sur une machine, enregistré dans le coffre, testé, renouvelable, retirable. Le secret n’est jamais réaffiché, jamais envoyé à l’IA, jamais journalisé. Sans accès valide : « accès requis ». |
| Intégration | Connexion vers vCenter, GitHub, l’IA facultative, un canal de notification, le relais, la mise à jour. Niveaux : configurée, joignable, vérifiée, opérationnelle. |
| Relais | Sortie réseau unique, liste de destinations approuvées. Toute sortie y passe. |
| Simulation à blanc | Exercice du plan avant exécution. Entre au journal. Ne crée, ne réserve et n’approuve rien. Son résultat est marqué comme simulation. |
| Mode démonstration | Mode d’appliance, marquage permanent. Une démonstration produit uniquement des résultats « Simulé ». Une lecture ou une mise en service réelle garde ses libellés réels, même si le bandeau est visible. |
| Empreinte | Identité du plan figé. Affichée à l’approbateur et dans le bloc « Décision ». |
| Contrôle | Vérification après mise en service : l’application répond, et la version en service correspond à la version demandée. Les deux sont exigés pour « Succès ». |
| Suggestion | Brouillon de besoin produit par l’IA, ou valeur proposée. Reste « à confirmer » tant qu’un humain ne l’a pas retenue. |
| Application en service | Résultat livré : l’application, dans un environnement, à une version. |

### 1.3 Ce qui n’est pas une notion distincte

- **Changement.** Le plan de la demande et son empreinte jouent ce rôle.
- **Dossier.** C’est l’affichage du besoin.
- **Service, déploiement, serveur, job.** Interdits pour désigner le résultat livré ou une étape.
- **Second approbateur, relecteur, circuit.** Absents. Une seule approbation.
- **Préparation de machine, compte sur la machine, création de machine.** Hors premier lot, affichés « non disponible ».

---

## 2. Relations

```
Projet 1 ── * Environnement 1 ── * Ressource autorisée * ── 1 Machine
   │                │
   │                └── visé par * Demande
   ├── * Application 1 ── * Version
   └── * Demande 1 ── 1 Besoin (versions successives)
                      ├── 1 Plan de la demande (empreinte, durée de validité)
                      ├── 0..1 Approbation (si l’environnement l’exige)
                      └── 0..1 Exécution 1 ── * Étape
                                            └── 1 Instantané (avant toute modification)

Machine, Application en service, Intégration, Accès ── portent des Observations
Observation réelle et récente + version attendue ── peut produire Conforme ou Écart
Toute transition, décision, suggestion, simulation, exécution ── Journal d’audit
```

Cardinalités du premier lot :

- un projet a un ou plusieurs environnements ; un environnement appartient à un seul projet ;
- une application appartient à un seul projet ;
- une demande appartient à un seul projet et vise un seul environnement de ce projet ;
- une demande de mise en service porte sur une seule application de ce projet et une seule machine, ressource autorisée de l’environnement visé ;
- un besoin a des versions successives ; le plan courant correspond à une seule version du besoin ;
- une approbation porte sur un seul plan et une seule empreinte ;
- une approbation ouvre une seule exécution ;
- une exécution a une seule référence, visible depuis la demande.

---

## 3. Règles de relation

### 3.1 Une demande appartient à un projet et vise un seul environnement

1. Toute demande naît dans un projet. Elle ne change pas de projet.
2. Elle vise un seul environnement de ce projet. La production n’est jamais implicite. « Recette » n’est de la production que si l’environnement a été déclaré tel.
3. Si la phrase ou le formulaire désigne plusieurs projets ou plusieurs environnements, le refus est motivé. Aucune bascule vers un autre environnement, même si la cible demandée est indisponible.
4. Un projet clos, ou un projet qui n’est pas actif, n’accepte pas de nouvelle demande. Le motif, qui doit agir et l’action suivante sont affichés.
5. L’administrateur de plateforme sans rôle sur le projet ne voit que l’existence du projet : nom, référent, environnements, état. Il ne voit ni les demandes, ni les applications, ni le journal du projet.

### 3.2 Une demande de mise en service porte sur une application et une machine

1. La nature « mettre en service une application » porte sur une seule application du projet et une seule machine.
2. L’application est déjà déclarée dans le projet, lue depuis un dépôt GitHub accessible. La forme est une application conteneurisée décrite dans le dépôt. Toute autre forme est refusée avec un motif, l’action suivante et la personne qui peut résoudre.
3. La version est une version publiée ou une étiquette, identifiée avant le plan, dans tous les environnements. Une branche mouvante est refusée partout. Une version proposée comme la plus récente n’entre pas dans le plan tant qu’un humain ne l’a pas confirmée.
4. La machine est une ressource autorisée de l’environnement visé. Elle doit déjà être préparée hors Rackloom, joignable, accessible par un accès enregistré dans le coffre, et observée récemment. Rackloom ne prépare pas la machine dans le premier lot.
5. Hors démonstration, une observation périmée, absente, indisponible ou simulée de la machine bloque une mise en service réelle. En démonstration, la machine simulée peut être utilisée, marquée « Simulé », et le résultat final reste « Terminé (simulé) ».
6. Si la phrase demande plusieurs applications ou plusieurs machines, le refus est motivé.
7. Aucune machine n’est inventée. Plusieurs correspondances imposent un choix explicite.
8. La nature « retour arrière » est une nouvelle demande, même projet, même environnement, même application, même machine, à partir de l’instantané. Elle n’est proposée que si le point de départ est réel. S’il est simulé, l’écran le dit. Le retour arrière n’est jamais une suppression silencieuse.

### 3.3 Une approbation porte sur un plan précis et son empreinte, et ne sert qu’une fois

1. Lorsque l’environnement exige une approbation, et toujours en production, une seule approbation est donnée, par une personne autre que l’auteur de la demande. Il n’existe ni second approbateur, ni relecteur, ni circuit configurable.
2. L’approbation porte sur le plan affiché, son empreinte, les cibles (projet, environnement, application, version, machine) et le contenu prévu (avant, après, instantané, contrôles, fenêtre).
3. L’approbateur voit l’empreinte avant de décider. Après la décision, le bloc « Décision » reste affiché : qui, date et heure, commentaire, empreinte.
4. Une approbation sert une seule fois. Elle ne peut pas être réutilisée pour un autre plan, une autre demande, ni une seconde exécution.
5. Un refus exige un commentaire. Il clôt cette version du plan.
6. L’IA, le chat, une notification ou une simulation à blanc n’approuvent rien. « Oui » ou « fais-le » dans le chat ne vaut rien.
7. Si l’environnement n’exige pas d’approbation, la soumission peut ouvrir l’exécution, toujours après revérification au démarrage réel. En production, l’approbation par une autre personne reste obligatoire.

### 3.4 Modifier le besoin rend le plan et l’approbation caducs

1. Le plan est calculé pour une version précise du besoin. Modifier le besoin, y compris une valeur confirmée, produit une nouvelle version du besoin.
2. Dès cette modification, le plan précédent est caduc. S’il existait une approbation non encore utilisée, elle est caduque. L’écran le dit, nomme qui doit agir et l’action suivante.
3. Un plan caduc n’est ni soumis, ni approuvé, ni exécuté. Un nouveau plan, avec une nouvelle empreinte, doit être produit.
4. Confirmer une suggestion ne change pas l’origine de production ; l’affichage ajoute « confirmée par vous ».
5. Recalculer le plan en silence après soumission ou après approbation est interdit. Toute différence d’empreinte au démarrage réel bloque l’exécution.

### 3.5 Chaque approbation ouvre une seule exécution, référencée et visible

1. Une approbation utilisée ouvre une exécution et une seule. Cette exécution a une référence lisible, visible depuis la demande. Jamais un identifiant tronqué à la place d’un nom ou d’un libellé.
2. L’exécution n’applique que le plan approuvé, identifié par son empreinte, revérifié au démarrage réel : gel, droits, accès, version, identité du plan.
3. Si une condition échoue : « Bloquée avant exécution », motif en tête de page, action suivante. Un blocage levé permet de reprendre si le plan est inchangé et encore valide. Sinon, une nouvelle approbation est demandée, avec le motif.
4. Aucune étape de modification ne démarre avant que l’instantané soit pris et affichable. Si l’état en service est illisible, l’instantané est impossible et la demande est bloquée.
5. Si l’environnement n’exige pas d’approbation, la soumission ouvre de même une seule exécution, référencée et visible, après la même revérification.
6. Une reprise après « Résultat incertain » n’est pas une seconde exécution silencieuse. On relit l’état réel. Toute nouvelle écriture est une action humaine autorisée.
7. La page de la demande ne montre que le résultat de cette demande. L’état de la machine, ou l’état actuel de l’application, n’est jamais présenté comme le résultat de la demande.

### 3.6 Quatre états de la version

Ces quatre états ne se confondent pas. Une version plus récente apparue ensuite dans le dépôt ne remplace aucune d’elles en silence.

| État | Sens | Origine affichée | Peut entrer dans le plan |
|---|---|---|---|
| Version sélectionnée explicitement | Le demandeur a choisi une version publiée ou une étiquette, dans le formulaire ou parmi plusieurs candidates. Ce n’est ni une proposition de « dernière version », ni encore la version du plan approuvé. | « saisie par vous », ou « connue de Rackloom » si la liste vient de la source | Oui, pour calculer le plan, après identification |
| Version proposée comme la plus récente | Le demandeur a dit « dernière version ». Q9 : « Dernière version » désigne la version publiée ou étiquetée la plus récente selon la date fournie par la source. Rackloom affiche la version retenue. Si la date ne permet pas de trancher, choix explicite. Jamais une branche mouvante. | « connue de Rackloom », ou « proposée par l’assistant (à confirmer) » | Non |
| Version confirmée par l’utilisateur | Un humain a confirmé la version proposée comme la plus récente. Rackloom demande cette confirmation avant de l’utiliser. | Origine de production, plus « confirmée par vous » | Oui, pour calculer le plan |
| Version utilisée dans le plan approuvé | La version figée dans le plan, identifiée par l’empreinte. C’est celle que l’approbation autorise et que l’exécution revérifie. Elle peut venir d’une sélection explicite ou d’une version confirmée. | Valeur du plan, jamais présentée comme une nouvelle saisie | Déjà dans le plan approuvé |

Règles :

1. « Dernière version » ne devient jamais, à elle seule, la version du plan.
2. Rackloom affiche la version retenue et demande une confirmation humaine avant de l’utiliser.
3. Confirmer ne change pas une version proposée en « saisie par vous ».
4. Le plan fige la version retenue : sélectionnée explicitement, ou confirmée après proposition. Modifier cette version rend le plan et l’approbation caducs.
5. L’exécution n’applique que la version du plan approuvé. Une version plus récente dans le dépôt n’est pas substituée.
6. Le contrôle après mise en service compare la version en service à la version du plan approuvé.

### 3.7 Autres règles utiles au premier lot

- L’IA est facultative. Le formulaire produit le même besoin, avec les mêmes règles. L’IA ne reçoit ni secret, ni inventaire technique, ni contenu lu du dépôt, ni journal d’exécution. Une phrase contenant un secret est refusée avant tout envoi à l’IA.
- vCenter et GitHub sont lus, jamais écrits.
- Aucune désactivation de vérification de certificats hors vCenter. Pour vCenter : administrateur, preuve d’identité récente, avertissement permanent, audit dédié.
- Aucun secret n’entre au journal, à l’écran après saisie, dans une URL, une erreur, une notification ou un envoi à l’IA.
- Le canal et la clé de mise à jour sont distincts de l’ancien produit. Une appliance v0.29.0 ne se voit jamais proposer une version du nouveau produit.
- Rien n’est supprimé. On clôt, on retire ou on remplace. L’historique reste lisible.

---

## 4. Empreinte et durée de validité du plan

Le plan fige : projet, environnement, application, version du plan, machine ; l’avant avec source, date et niveau de preuve ; l’après ; ce qui change et ce qui ne change pas ; l’instantané prévu ; les contrôles ; les limites ; qui peut approuver ; la fenêtre ; la possibilité de retour arrière. La version du plan est la version sélectionnée explicitement, ou la version confirmée après proposition. Une version seulement proposée, non confirmée, n’entre pas dans le plan.

Dès que le plan est produit, il est figé par une empreinte. L’empreinte identifie le plan entier. L’approbation enregistre l’empreinte du plan vu. Au démarrage réel, Rackloom revérifie que le plan à exécuter a la même empreinte. L’empreinte n’est pas un secret. Elle n’est pas un identifiant tronqué affiché à la place du nom de la demande. Elle n’est pas une preuve que le résultat a été vérifié.

Le plan a une durée de validité affichée : date et heure de production, date et heure d’expiration. À l’expiration, le plan est expiré. Une approbation non encore utilisée devient caduque. On ne prolonge pas une empreinte en silence. La durée chiffrée n’est pas fixée dans ce modèle : seule la règle d’affichage, d’expiration et de non-prolongation est posée.

La durée de validité du plan est distincte de la fraîcheur d’une observation. Un plan encore dans sa durée peut être bloqué parce que l’observation de la machine n’est plus récente. Une observation encore récente ne prolonge pas un plan expiré.

| Cause | Effet sur le plan | Effet sur l’approbation | Suite |
|---|---|---|---|
| Besoin modifié | Plan caduc | Approbation non utilisée caduque | Nouveau plan, nouvelle empreinte ; nouvelle approbation si l’environnement l’exige |
| Durée de validité dépassée | Plan expiré | Approbation non utilisée caduque | Nouveau plan ; nouvelle approbation si exigée |
| Refus | Plan refusé | Décision de refus, commentaire obligatoire | Le demandeur lit le motif ; une suite est une modification ou une nouvelle demande |
| Condition fausse au démarrage réel | Plan inchangé, exécution empêchée | Approbation déjà donnée ; elle ne rouvre pas une seconde exécution | « Bloquée avant exécution ». Reprise possible si le plan est inchangé et encore valide. Sinon nouvelle approbation, avec le motif |

---

## 5. Niveau de preuve du résultat final

| Niveau de preuve | Sens | Libellé d’état final | Compté comme réussite |
|---|---|---|---|
| Réel vérifié | Les onze conditions du cahier §6.1 sont vraies, y compris une observation réelle et récente. | Succès | Oui, et seulement dans ce cas |
| Réel non vérifié | Les étapes ont réellement agi, mais la vérification est incomplète ou absente. | Terminé (vérification incomplète) | Non |
| Simulé | Au moins une étape est simulée, y compris un contrôle, ou l’exécution est une exécution de démonstration. | Terminé (simulé) | Non |

« Succès » n’est affiché que pour le niveau réel vérifié, et seulement si les onze conditions du cahier §6.1 sont vraies, y compris une observation réelle et récente. Une seule étape simulée rend le résultat final simulé. Une démonstration produit uniquement des résultats « Simulé ». Une observation simulée, périmée ou absente après l’exécution interdit « Succès ».

« Échec », « Résultat incertain » et « Bloquée avant exécution » ne sont pas des réussites.

Les listes, l’accueil, les notifications et le tableau de bord reprennent exactement le libellé et le niveau de preuve de la page de détail. Les chiffres se recalculent depuis ces pages. Un chiffre qu’on ne peut pas rouvrir dans le périmètre de la personne n’est pas affiché. « Réussies » ne compte que des « Succès » réels. Le délai jusqu’à l’application vérifiée ne compte que des « Succès » réels. Les écarts comptés sont seulement ceux d’observations réelles et récentes. Aucune notification ne qualifie de réussite un résultat simulé. Aucune notification ne contient de secret.

Une intégration n’est « opérationnelle » que si sa vérification est réelle et récente. Sinon le niveau inférieur reste affiché partout où elle intervient. Qui agit : l’administrateur. Action suivante : corriger l’intégration.

Tant qu’aucun laboratoire réel n’est autorisé, la première mise en service vérifiée reste « non vérifié ». Le produit ne l’annonce pas.

---

## 6. Preuve

Cadrage seul. Aucun écran, aucune règle serveur, aucun test n’a été exécuté. Niveau de preuve : non vérifié.
