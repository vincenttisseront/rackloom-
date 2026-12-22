# Référence historique : audit fonctionnel de Rackloom v0.24.0

> [!IMPORTANT]
> Document de référence en lecture seule. Il décrit les erreurs constatées dans l'ancienne version, à ne pas reproduire. Ne pas reprendre l'architecture, les noms internes ni les références (A-xx, ADR, lots) dans le nouveau produit. En cas de contradiction, la constitution (`.cursor/rules/00-constitution.mdc`) prévaut.

> [!NOTE]
> Le code audité correspond à l'étiquette Git `v0.24.0`. Le dernier état du dépôt avant le reset (v0.29.0) est conservé sous l'étiquette `archive/v0.29.0`. Ces versions ultérieures n'ont pas été auditées.

20 déc. 2026 · @Vincent

## Synthèse

Rackloom v0.24.0 tient ses principes là où l’on déclare (besoin métier, IA en brouillon, approbation humaine, aucune double validation) et les enfreint là où l’on affiche un résultat : une exécution simulée finit en « Succès », une lecture simulée du parc s’affiche « Conforme », et « Premiers pas » dit l’appliance prête alors qu’aucun écran ne permet de créer un projet.

Trois priorités en découlent, toutes d’honnêteté de l’affichage (principe 9) :

1.  Une réussite n’est affichée que si elle est vérifiée : état final distinct pour le simulé, chiffres de pilotage séparés.
2.  La page d’une demande dit vrai pour chaque nature de demande : aujourd’hui une livraison en brouillon affiche « Votre service est prêt ».
3.  Une lecture du parc qui n’est pas réelle et récente ne vaut ni « Conforme » ni « Écart ».
Rien n’a été codé ni modifié. L’application n’a pas été lancée : l’audit repose sur la lecture des écrans, des règles appliquées par le serveur, des tests de bout en bout et des captures de recette.

## Les onze capacités

| Capacité | État | Écart principal |
|---|---|---|
| Socle appliance | partiel | Installation et mise à jour présentes ; aucun test navigateur de la mise à jour ; « Premiers pas » déclare l’appliance prête sans projet (A-31, A-65) |
| Intégrations | partiel | vCenter lu mais aucune machine virtuelle réelle créée ; nom interne, création GitHub, lecture AWX non disponibles ; canaux de notification non vérifiés en réel (A-20, A-24 à A-26, A-29) |
| Identité | partiel | Comptes, rôles et annuaire en place ; connexion SSO sans test navigateur ; rôle par environnement et auditeur de projet non attribuables à l’écran (A-30, A-52) |
| Vagues 1 à 5 (déploiement assisté) | partiel | « Déclarer » est complet partout ; « exécuter » est simulé pour les applications et les accès Linux (A-21, A-22) |
| Accompagnement IA | complet avec l’assistant fictif | Non vérifié avec un modèle réel ; décisions « Appliquer / Écarter » absentes du journal d’audit (A-35, A-32) |
| Parcours et modèles | complet | Sans écart sur la partie documentaire (A-07) |
| Sécurité des changements | partiel | Simulation à blanc pour les seules demandes de machines ; instantané pour les seuls documents de projet et livraisons (A-33, A-34) |
| État du parc | partiel | Lecture simulée présentée « Conforme » quand la découverte réelle manque ou a vieilli (A-28, A-64) |
| Pilotage | complet en lecture | Les réussites comptées incluent les exécutions simulées (A-41, A-54) |
| Découverte SSH | partiel | Configuration et coffre couverts ; parc réel et Kubernetes non vérifiés (A-37) |
| Cohérence de l’interface | partiel | Mise en page homogène ; incohérences de sens sur la page d’une demande et dans le vocabulaire (A-40 à A-53) |

## Les dix principes face à l’existant

| # | Principe | Tenu | Non tenu ou fragile |
|---|---|---|---|
| 1 | L’utilisateur exprime un besoin métier | Oui : formulaire de besoin, fiche de cadrage, plan d’assemblage, applications, accès | Les préférences de projet acceptent une convention de nommage en texte libre (A-50) |
| 2 | L’IA ne produit pas de valeur technique | Oui : toute valeur technique proposée est refusée, le conseil entier est rejeté | Non vérifié avec un modèle réel (A-35) |
| 3 | Suggestion = brouillon validé par le serveur et confirmé par un humain | Oui : une suggestion non confirmée empêche la soumission ; « Appliquer » est un geste humain | Rien à signaler |
| 4 | Un parcours d’écriture contrôlé par domaine | Oui pour les demandes et les documents de projet | Aucun parcours pour créer un projet, un environnement ou ses ressources autorisées (A-23) |
| 5 | Instantané avant toute modification | Oui pour : cadrage, application, accès Linux, confiance CI, dépôts, plan d’assemblage, émetteurs, exposition, livraison d’application, pose d’accès | Non pour : modification de machines, correctifs, redémarrage, calendrier et gels, récurrences, mode des mises à jour, règles de diffusion, préférences, grille « prêt à déployer », rôles, connecteurs (A-34) |
| 6 | Simulation à blanc quand le domaine le permet | Oui pour une demande de machines | Livraisons et poses d’accès n’ont qu’un aperçu du rendu ; le bouton « Simuler à blanc » y déroule un parcours de machines (A-33, A-45) |
| 7 | L’approbation reste humaine | Oui : ni l’assistant, ni l’intégration continue, ni le mode automatique n’approuvent | Rien à signaler |
| 8 | Tout est audité | Oui pour les transitions d’une demande, les approbations, les publications, les refus de conseils IA | Conseils IA retenus, décisions « Appliquer / Écarter », simulations à blanc et usage d’un modèle sont tracés à part, pas dans le journal ; le journal se consulte mal (A-32) |
| 9 | Limitations visibles, jamais de réussite simulée | Bien tenu à l’échelle d’une étape : badges « Simulé », « non disponible », « non vérifié », « Ressource de labo » | Demande simulée en « Succès » ; lecture simulée « Conforme » ; « Votre service est prêt » sur une livraison en brouillon ; « L’appliance est prête » sans projet (A-40, A-41, A-64, A-65) |
| 10 | Pas de double validation | Oui : aucun relecteur, aucun second approbateur, aucun circuit configurable à l’écran ni dans les règles | Cinq documents du projet la disent encore « proposée » ou « à trancher » (A-55) ; voir la question Q3 |

## Périmètre et méthode

L’audit a été mené par un sous-agent Fable 5.2 en effort élevé, sur le dépôt à la version 0.24.0, puis contrôlé. Chaque constat porte un identifiant (A-01…, M-01…) ; le fichier joint « preuves » donne pour chacun l’écran, la règle serveur, le test ou la capture qui le fonde. Ce document-ci reste fonctionnel : il ne cite ni fichier ni élément technique.

| Marque | Sens |
|---|---|
| [V] | Vérifié : l’écran et la règle serveur ont été lus |
| [E2E] | En plus, un test de bout en bout dans le navigateur traverse le parcours |
| [CAP] | Visible sur une capture de recette |
| [D] | Déduit de la lecture, sans exécution : très probable, non observé |
| [AC] | À confirmer : indice insuffisant, ou affirmation tirée d’une note du projet |

Un parcours n’est dit « complet » que s’il a son écran, sa règle serveur et un test de bout en bout qui le traverse. Ces tests tournent sur des ressources locales de démonstration : « complet » ne veut jamais dire « validé sur une infrastructure réelle ».

Contrôle effectué après l’audit. Sept constats majeurs ont été relus directement dans l’application : la fin en « Succès » d’une livraison simulée (A-41), l’encart « service prêt » affiché sans condition de nature ni d’état (A-40), l’indicateur d’étapes figé (A-42), les natures de demande libellées « Création » (A-43), l’absence de création de projet hors jeu de démonstration (A-23), le repli sur une lecture simulée au-delà de 26 heures (A-64) et le texte « L’appliance est prête » (A-65). Tous sont confirmés.

Ce qui n’a pas été vérifié.

- Tout comportement réel : modèle de l’assistant, vCenter, annuaire, fournisseur d’identité, Teams, Slack, e-mail, Kubernetes, GitHub, Scanoria, Ipnoria, mise à jour de l’appliance, installation par l’ISO.
- Le comportement en production des natures simulées autres que la livraison.
- La reprise d’une demande après la levée d’un gel, et la péremption des brouillons de demande.
- Plusieurs écrans d’administration parcourus par recherche de mots seulement : atelier, images, adaptateurs, bundles, télémétrie, gouvernance, identités, adoption, récurrences.
- La plupart des tests de bout en bout récents ont été lus par leur titre et leurs commentaires, pas par leurs assertions.
- Les captures de recette des 11 et 12 décembre précèdent la 0.24.0.
1. Parcours déjà complets
Écran, règle serveur et test de bout en bout présents. Ressources de démonstration uniquement.

- A-01 Demander des machines, de la phrase au service vérifié. Besoin décrit (formulaire ou assistant), récapitulatif, soumission, plan, approbation par une autre personne sur l’empreinte affichée, exécution, contrôles de santé, « Succès : service prêt », puis modification et lecture du journal d’audit. [E2E]
- A-02 Verrouillage de la technique. Aucune valeur technique modifiable par l’écran, l’interface de programmation, l’intégration continue ou l’assistant ; blocage expliqué avec le référent quand aucune cible n’est autorisée ; jamais de bascule implicite vers la production. [E2E]
- A-03 Travailler sans assistant. Assistant désactivé ou en panne : bandeau clair, le formulaire suffit, mêmes règles. [E2E]
- A-04 Versions de services. Publier ou retirer une version ne modifie ni un plan approuvé ni un service existant ; un retrait bloque l’exécution avec un motif. [E2E]
- A-05 Gels, fenêtres et heure demandée. Gel d’urgence, gel planifié, fenêtres, impact calculé avant enregistrement, « pas avant » visible de l’approbateur. [E2E]
- A-06 Cadrage du projet. Fiche en quatre étapes, valeur technique refusée, instantané montré avant chaque publication, comparaison avant / après, retour à une version par une nouvelle version. [E2E]
- A-07 Plan d’assemblage, modèles et parcours guidé. Une phrase devient un plan proposé, revalidé par le serveur ; production refusée sans confirmation ; publier ne crée rien ; chaque ligne ouvre son assistant prérempli ; modèles de projets ; parcours guidé dans l’ordre des dépendances. [E2E]
- A-08 Accompagnement de chaque étape. Conseils, questions, suggestions à appliquer à la main, validation en direct d’un champ, brouillon repris sur un autre appareil. [E2E], avec l’assistant fictif.
- A-09 Simulation à blanc d’une demande de machines. Rien n’est créé ; la demande reste un brouillon. [E2E]
- A-10 Déclarations versionnées du projet. Accès Linux (déclaration), confiance de l’intégration continue, dossier de dépôts, émetteurs : assistant, instantané, comparaison, historique, retour. [E2E]
- A-11 Pilotage en lecture. Tableau de bord, délais, capacité et coût, rapport hebdomadaire, qualité de l’IA, recherche globale, inventaire. [E2E] ; voir A-41 et A-54 pour ce que comptent les chiffres.
- A-12 Comptes locaux et rôles. Création de compte, attribution et retrait de rôle avec preuve d’identité récente, menus selon le rôle. [E2E]
- A-13 Renouvellement guidé des secrets. Nouvelle valeur, bascule, essai, retour, retrait. [E2E]
- A-14 Découverte SSH : mise en place. Autorité, script d’installation, machines, clés d’hôte à confirmer, comptes du coffre, passage lisible. [E2E], contre un serveur de test (voir A-37).
2. Parcours partiellement implémentés
- A-20 Créer une vraie machine virtuelle. Le seul modèle de création du catalogue produit des « ressources de labo locales, pas des VM ». Le vCenter est lu (inventaire), jamais écrit. L’écran de vérification et le panneau du plan le disent ; l’accueil, « Premiers pas » et le tableau de bord non. [V]
- A-21 Livrer une application conteneurisée. Définition, rendu, aperçu, instantané de ce qui tournait, demande et approbation : présents. Le dépôt des fichiers, le démarrage du conteneur et la route sont simulés ; l’enregistrement du nom est sauté ; la production refuse la livraison. Le test de bout en bout s’arrête à l’aperçu de livraison. [V]
- A-22 Poser les accès Linux sur une machine. Même situation : déclaration complète, pose simulée, refusée en production, test arrêté à la publication de la déclaration. Certificats personnels non disponibles. [V]
- A-23 Créer un projet, un environnement, ses ressources autorisées. Aucun écran, aucune action : projets et environnements n’existent que par le jeu de démonstration ; les ressources autorisées se règlent en ligne de commande. L’écran des rôles affiche « Aucun projet n’existe encore sur l’appliance » sans issue. Le référent d’un projet ne se change pas non plus. [V]
- A-24 Dépôts GitHub et lecture d’un dépôt. Dossier rendu et téléchargeable ; création et réglage sur GitHub « non disponibles » ; lecture limitée à des fichiers collés. [V], affiché.
- A-25 Intégration continue et porte de qualité. Échange testé avec un émetteur de test ; aucun fournisseur réel ; adaptateur d’analyse d’images « non vérifié ». [V], affiché.
- A-26 Nom interne d’un service. « Non disponible » : le connecteur d’enregistrement de noms existe mais n’est branché à aucun parcours. [V], affiché.
- A-27 Retour arrière. Un clic prépare une demande ordinaire ; son exécution hérite des limites du domaine (simulée pour une application). Le test s’arrête à la demande préparée. [V]
- A-28 État du parc et mises à jour. Sans découverte SSH de moins de 26 heures, la lecture des conteneurs est simulée (« ce qu’un hôte conforme renverrait »). Le test de bout en bout comporte des étapes conditionnelles, donc peut réussir sans exercer la mise à jour. [V]
- A-29 Notifications Teams, Slack, e-mail. Canal simulé par défaut à la création ; envoi réel testé contre des services locaux seulement. [V] ; envoi vers les vrais services [AC].
- A-30 Connexion par le fournisseur d’identité. Le test navigateur est désactivé ; annuaire d’entreprise réel non vérifié. [V] / [AC]
- A-31 Socle. Amorçage : le test ne couvre que le refus d’un jeton invalide. Mise à jour de l’appliance : écran présent, aucun test navigateur ; passage réel d’une version à la suivante non vérifié. [V] / [AC]
- A-32 Journal d’audit. L’écran montre les 300 dernières entrées, sans filtre, sans détail, avec des codes d’action et un identifiant d’acteur tronqué. Un auditeur limité à un projet est refusé ; l’administrateur de plateforme ne voit que les entrées hors projet, sans que l’écran le dise. Conseils IA retenus, décisions « Appliquer / Écarter », simulations à blanc et usage d’un modèle sont conservés ailleurs et n’y figurent pas. [V]
- A-33 Simulation à blanc hors machines. Livraison d’application, pose d’accès, correctifs, redémarrage, remise en conformité, mise à jour : pas de simulation à blanc propre, seulement un aperçu du rendu pour les deux premières. [V]
- A-34 Instantané avant modification hors documents. Voir le principe 5 dans la synthèse. [V]
- A-35 Assistant réel. Tout l’accompagnement est exercé avec l’assistant fictif. [AC]
- A-36 Import de rôles AWX. Analyse et dossier complets ; l’entrée au catalogue passe hors de l’application, la publication directe est « non disponible » (choix assumé). [V], affiché.
- A-37 Découverte SSH en conditions réelles. « Non vérifié sur votre parc » est affiché ; Kubernetes réel non vérifié ; « Importer comme application » n’est traversé par aucun test navigateur. [V] / [AC]
3. Écrans ou actions incohérents
- A-40 « Votre service est prêt » sur une demande qui n’a rien livré. La page d’une demande affiche la fiche du service auquel elle est rattachée, quelles que soient sa nature et son état. Une livraison d’application en brouillon montre donc un grand encart vert « Votre service est prêt » : c’est l’état de l’hôte, pas celui de la livraison. [V] [CAP]
- A-41 « Succès » pour une exécution simulée. Livraison d’application, pose d’accès, correctifs, redémarrage, restauration, retrait : la demande se termine en « Succès ». Le mot « Simulé » n’apparaît que dans le détail des étapes. Les listes de demandes, l’accueil, le tableau de bord (« réussite sur 7 jours »), les délais et le rapport hebdomadaire comptent ces demandes comme des réussites. [V]
- A-42 Indicateur d’étapes figé. La page d’une demande affiche toujours « 3. Suivre le résultat », même pour un brouillon jamais soumis. [V] [CAP]
- A-43 Nature de la demande. Quatre natures sont nommées (création, modification, livraison d’application, accès Linux) ; restauration, redémarrage, retrait et correctifs s’affichent « Création ». [V]
- A-44 Traçabilité trompeuse d’une livraison. Pour entrer dans le circuit d’approbation, une livraison reçoit un besoin fabriqué par le système (usage, date de fin à quatorze jours, taille). La « Traçabilité du cadrage » le présente comme « Saisi par l’humain », et le bouton « Modifier le besoin » ouvre le formulaire de l’hôte. [V] [CAP]
- A-45 « Simuler à blanc » sur une livraison. Le bouton est proposé, mais la simulation déroule un parcours de machines (plan, configuration), pas la livraison. [D]
- A-46 Libellés techniques visibles. Types d’étapes d’exécution non traduits (onze sur vingt-quatre), motifs de blocage non traduits (au moins neuf), rôles « administrateur de projet » et « administrateur des connecteurs » affichés par leur code sur l’accueil, préférences de projet en notation brute, journal d’audit en codes. [V]
- A-47 Un mot pour deux choses, deux mots pour une chose. Demande / changement ; service / déploiement / serveur ; modèle (de projet, d’IA, de machine) ; plan (d’assemblage, de la demande) ; rôle (d’une personne, de configuration) ; dérive / écart ; publieur / publicateur. Détail dans le modèle fonctionnel plus bas. [V]
- A-48 Jargon de projet dans les textes. « au lot 1 », « (ADR-0018) », « (F26) » sont affichés aux utilisateurs. La date de fin est dite « non appliquée au lot 1 » alors qu’une gestion des échéances existe depuis. [V] ; second point [AC].
- A-49 Deux listes « à traiter ». L’accueil a « À moi d’agir », le tableau de bord a « À traiter ». Pour un administrateur sans projet, le tableau de bord annonce « les demandes, services et environnements de vos projets sont en ordre ». [V] [CAP]
- A-50 Préférences de projet. Le formulaire est montré à tout membre ; le refus n’arrive qu’à la publication. Il accepte une convention de nommage en texte libre. [V] [E2E]
- A-51 Se repérer. Pas d’entrée « Projets » dans le menu ni de rappel du projet courant hors du fil d’Ariane ; pas de liste des demandes, des services ou des machines tous projets confondus. [V]
- A-52 Rôles. Le serveur accepte un rôle limité à un environnement et un auditeur limité à un projet ; l’écran ne permet ni l’un ni l’autre, alors que son aide dit « global ou par projet ». [V]
- A-53 Dates. La chronologie d’une demande affiche l’heure sans la date ; toutes les heures sont affichées à l’heure de Paris, alors que le calendrier raisonne à l’heure de l’environnement. [V] ; effet hors de France [AC].
- A-54 Deux comptes d’écarts. Le tableau de bord compte les écarts des serveurs ; l’écran « État » compte serveurs et conteneurs d’infrastructure, y compris sur lecture simulée. [V] [CAP]
- A-55 Double validation. Aucun reste dans l’interface ni dans les règles. Les documents du projet la présentent encore comme « proposée » et « à trancher ». [V]
4. États manquants
- A-60 Projet. Aucun état : ni « en préparation », ni « clos ». [V]
- A-61 Demande en attente d’une personne. « Plan prêt » veut dire « en attente d’approbation » ; « Approuvée » recouvre l’attente d’une fenêtre, d’une heure demandée ou de la file. Le tableau de bord regroupe déjà mieux (« À approuver », « Approuvées, en attente de démarrage ») que la demande elle-même. [V]
- A-62 Fin simulée. Aucun état « terminé, non vérifié en réel ». [V]
- A-63 Décision et exécution. Après la décision, la page n’affiche plus qui a approuvé, quand, avec quel commentaire, sauf dans la chronologie. L’exécution existe côté serveur (une par approbation) mais n’est pas montrée comme telle : la rubrique « Exécution » liste des étapes. [V]
- A-64 Lecture périmée. Quand la découverte réelle a plus de 26 heures, l’état ne dit pas « lecture périmée » : il repasse à une lecture simulée, conforme par construction. [V]
- A-65 Premiers pas. Aucune étape « créer un projet » ; « L’appliance est prête » après les étapes obligatoires. [V]
- A-66 Après un échec. « Échec » est définitif ; aucune clôture, aucune suite proposée hors « Dupliquer » pour une création. Péremption des brouillons de demande : [AC].
- A-67 Service « prêt » sans contrôle. Une capture montre « Votre service est prêt, contrôles réussis » avec « 0 réussie(s) ». Origine probable : données de démonstration. [CAP] [AC]
5. Cas d’erreur non traités
- A-70 Motif masqué. Le bandeau de motif (échec du plan, blocage) n’est affiché que si la demande n’est rattachée à aucun service ; pour une modification ou une livraison, il faut chercher dans les étapes. [V]
- A-71 Blocage sans explication lisible. Disjoncteur d’un connecteur ouvert, capacité insuffisante, rendu différent du plan approuvé, compte désactivé, cible non approuvée : ces motifs s’affichent par leur code. [V]
- A-72 Échec définitif. Rien n’indique quoi faire ensuite ; pour une livraison, aucune action n’est offerte. [V]
- A-73 Reprise après un blocage levé. Une demande approuvée puis bloquée au démarrage (gel) ne repart pas seule ; il faut une nouvelle version, donc une nouvelle approbation. Comportement noté à la livraison du gel d’urgence ; état actuel [AC].
- A-74 Journal d’audit refusé ou partiel. Voir A-32. [V]
- A-75 Panneaux qui disparaissent. Sur la page d’un projet, une erreur de chargement de la consommation, des correctifs, de l’inventaire logiciel, de la télémétrie ou des préférences fait disparaître le panneau sans message. [V]
- A-76 Appliance sans projet. Aucun message d’orientation, aucune action possible (A-23). [V]
- A-77 Corriger un écart simulé. « Remettre en conformité » ouvre une vraie demande à partir d’un écart lu en simulation. [V] [CAP]
6. Limitations connues qui doivent être visibles
| # | Limitation | Visible aujourd’hui | À rendre visible |
|---|---|---|---|
| A-80 | Aucune machine virtuelle réelle n’est créée | Sur la vérification et le plan | Accueil, « Premiers pas », page du projet, fiche du service |
| A-81 | Exécutions simulées : application, accès, redémarrage, restauration, retrait, correctifs | Badge sur chaque étape et sur la livraison | État final de la demande, listes, chiffres de pilotage |
| A-82 | Lectures simulées du parc | Badge près de la date de lecture | Badge d’état lui-même, compteurs, actions de correction |
| A-83 | Notifications : vrais services non vérifiés | Non | Écran des canaux, à côté de « Réel » |
| A-84 | Découverte SSH : parc réel non vérifié | Oui | Ajouter Kubernetes réel et les limites connues |
| A-85 | Nom interne, création GitHub, lecture AWX, certificats personnels, analyse d’images | Oui, « non disponible » ou « non vérifié » | Regrouper sur un écran unique des intégrations |
| A-86 | Assistant : jamais exercé avec un modèle réel [AC] | Non | Écran de l’assistant et page « Qualité de l’IA » |
| A-87 | Connexion SSO : fournisseur d’entreprise et annuaire réel non vérifiés [AC] | En partie (écran SSO) | Écran « Source des utilisateurs » |
| A-88 | Mise à jour de l’appliance : jamais vérifiée de bout en bout sur une vraie machine [AC] | Non | Écran « Mise à jour » |
| A-89 | Date de fin, ports ouverts, sauvegarde : « résolus et affichés, non appliqués » | Oui | Reformuler sans jargon (A-48) |

7. Risques de régression
- A-90 L’état « Succès » sert de pivot. Le retour arrière, la remise en conformité, la duplication, les délais, le tableau de bord, le rapport et les notifications s’appuient sur « la dernière demande réussie ». Distinguer le simulé du réel (A-41) touche tous ces lecteurs.
- A-91 Une seule page pour huit natures de demande. Corriger la page pour les livraisons (A-40 à A-45) peut casser le parcours principal, dont le test attend « Succès : service prêt ».
- A-92 Les actions offertes sont calculées par le serveur. Toute règle ajoutée seulement à l’écran créerait une divergence ; c’est un acquis à ne pas contourner.
- A-93 Ajouter un assistant. Tout nouvel assistant doit être déclaré à l’accompagnement et à sa suite de consignes, sinon la suite entière n’est plus chargée et l’accompagnement disparaît partout.
- A-94 Tâches de fond. Une collecte d’inventaire a déjà échoué sur une appliance réelle alors que tous les tests passaient (droits de la tâche de fond plus étroits que ceux des tests). Rappels, envois, mises à jour automatiques et découverte sont exposés au même risque.
- A-95 Passe de cohérence visuelle. Un test impose à 54 écrans un seul titre, un seul fil d’Ariane et aucun défilement horizontal : tout nouveau bandeau ou état doit s’y conformer.
- A-96 Versions immuables. Consignes, modèles, profils et services sont figés par empreinte ; corriger un texte impose une nouvelle version, jamais une retouche.
- A-97 Libellés en double. Les états sont nommés à deux endroits (serveur et écran) ; un état ajouté d’un seul côté s’affiche par son code (A-46).
- A-98 Visibilité des projets. L’administrateur de plateforme ne voit aucun projet sans rôle ; un parcours de création de projet (A-23) doit trancher ce qu’il voit ensuite.
- A-99 Tests conditionnels ou désactivés. État du parc (étapes conditionnelles), connexion SSO (désactivé) : une régression peut y passer inaperçue.
8. Évolutions prioritaires
| Rang | Évolution | Pourquoi d’abord |
|---|---|---|
| 1 | E1 Une réussite n’est affichée que si elle est vérifiée | Principe 9 enfreint sur l’état final des demandes et sur tous les chiffres |
| 2 | E2 La page d’une demande dit vrai pour chaque nature de demande | Écran central, incohérent pour quatre natures sur huit |
| 3 | E3 Une lecture du parc non réelle ne vaut pas « Conforme » | Principe 9, et correction possible d’un écart imaginaire |
| 4 | E4 Créer un projet et ses environnements depuis l’application | Principe 4 ; sans cela une appliance installée reste vide |
| 5 | E5 Chaque état dit qui doit agir et ce qui s’est passé | Compréhension du cycle de vie, erreurs comprises |
| 6 | E6 Un journal d’audit complet et consultable | Principe 8 |
| 7 | E7 L’instantané et la simulation là où ils manquent | Principes 5 et 6 ; dépend de la question Q2 |

## E1. Une réussite n’est affichée que si elle est vérifiée

- Utilisateurs concernés. Opérateurs, approbateurs, responsables qui lisent le tableau de bord et le rapport, auditeurs.
- Problème traité. Une demande dont l’exécution est simulée se termine en « Succès » et compte comme réussite partout (A-41, A-62, A-81).
- Parcours nominal. L’opérateur ouvre une demande terminée. Si toutes ses étapes ont agi réellement et que le service est vérifié, il lit « Succès ». Si une étape était simulée, il lit « Terminé, simulé : rien n’a été modifié sur l’infrastructure », avec la liste des étapes simulées.
- Parcours alternatifs et erreurs. Demande mixte (une étape réelle, une simulée) : l’état simulé l’emporte et les deux listes sont montrées. Demande ancienne : relue avec la même règle. Service réel mais contrôles de santé indisponibles : comportement actuel conservé.
- Règles métier. Une demande n’est « Succès » que si aucune étape n’est simulée et si le service est prêt. Les chiffres de pilotage séparent « réussies », « terminées en simulation », « en échec ». Le retour arrière et la remise en conformité indiquent quand leur point de départ est une demande simulée.
- États visibles. Libellé final « Terminé (simulé) » sur la demande, dans les listes, sur l’accueil, le tableau de bord, les délais, le rapport, les notifications.
- Droits nécessaires. Aucun nouveau droit.
- Critères d’acceptation. (1) Une livraison d’application terminée hors production n’affiche « Succès » nulle part. (2) Le taux de réussite du tableau de bord ne compte aucune demande simulée. (3) Le parcours principal de machines affiche toujours « Succès : service prêt ». (4) Le rapport hebdomadaire sépare les trois catégories.
- Impact sur l’existant. Retour arrière, remise en conformité, duplication, délais, rapport, notifications de réussite (A-90). Dépend de la réponse à Q4.
## E2. La page d’une demande dit vrai pour chaque nature de demande

- Utilisateurs concernés. Opérateurs et approbateurs.
- Problème traité. La page a été pensée pour une création de machines ; pour une livraison, un accès, un redémarrage, elle affiche des blocs qui parlent d’autre chose (A-40, A-42 à A-46).
- Parcours nominal. L’opérateur ouvre une livraison d’application en brouillon. Il lit sa nature exacte, l’application et la version concernées, l’hôte visé, ce qui tournait avant, ce qui sera posé, et l’étape où il en est réellement. La fiche de l’hôte n’apparaît que comme contexte (« hôte : prêt »), pas comme résultat.
- Parcours alternatifs et erreurs. Nature inconnue de l’écran : libellé générique « Demande », jamais « Création ». Demande sans service rattaché : aucun encart de service. Étape ou motif sans libellé : un texte générique lisible, jamais un code.
- Règles métier. L’encart de résultat ne s’affiche qu’une fois l’exécution terminée et porte sur l’objet de la demande. « Modifier le besoin » et la traçabilité du cadrage ne s’affichent que si un humain a saisi un besoin. « Simuler à blanc » n’est proposé que si la simulation porte sur la nature de la demande. L’indicateur d’étapes suit l’état réel.
- États visibles. Les huit natures nommées ; étape courante exacte ; tous les types d’étapes d’exécution et motifs de blocage en clair.
- Droits nécessaires. Inchangés.
- Critères d’acceptation. (1) Une livraison en brouillon n’affiche aucun « Votre service est prêt ». (2) Les huit natures ont leur libellé. (3) Aucun code technique dans la rubrique « Exécution » pour les vingt-quatre types d’étapes. (4) La traçabilité d’une livraison ne contient aucune valeur « saisie par l’humain » que personne n’a saisie. (5) Le test du parcours principal reste vert.
- Impact sur l’existant. Page partagée par toutes les natures (A-91) ; à découper en tranches par bloc.

## E3. Une lecture du parc non réelle ne vaut pas « Conforme »

- Utilisateurs concernés. Opérateurs, responsables d’exploitation.
- Problème traité. Sans découverte réelle récente, l’état affiche une lecture simulée, conforme par construction, ou un écart simulé que l’on peut « corriger » (A-28, A-54, A-64, A-77, A-82).
- Parcours nominal. L’opérateur ouvre « État et mises à jour ». Pour chaque élément il lit : attendu, observé, date et source de la lecture. Une lecture réelle récente donne « Conforme » ou « Écart ». Sans lecture réelle, il lit « Non observé » ; lecture réelle trop ancienne, « Lecture périmée depuis le… ».
- Parcours alternatifs et erreurs. Appliance de démonstration : les lectures simulées restent possibles mais leur état est « Simulé », jamais « Conforme » ni « Écart ». Découverte en panne : l’élément passe à « Lecture périmée » et le motif renvoie à l’écran de découverte.
- Règles métier. Seule une lecture réelle et récente produit un état de conformité. Les compteurs d’écarts ne comptent que des lectures réelles. « Remettre en conformité » exige un écart réel.
- États visibles. Conforme, Écart, Non observé, Lecture périmée, Simulé, Observation indisponible.
- Droits nécessaires. Inchangés.
- Critères d’acceptation. (1) Aucun « Conforme » sur une lecture simulée. (2) Le compteur d’écarts de l’écran « État » et celui du tableau de bord donnent le même nombre et excluent le simulé. (3) Le bouton de remise en conformité est absent sur un écart simulé. (4) Une découverte arrêtée depuis plus de 26 heures fait apparaître « Lecture périmée ».
- Impact sur l’existant. Tableau de bord, rapport hebdomadaire, mode automatique des mises à jour, test de bout en bout de l’état du parc (à rendre non conditionnel).
## E4. Créer un projet et ses environnements depuis l’application

- Utilisateurs concernés. Administrateur de plateforme ; futurs référents.
- Problème traité. Une appliance installée n’a aucun projet et aucun moyen d’en créer (A-23, A-65, A-76).
- Parcours nominal. L’administrateur ouvre « Projets », choisit « Nouveau projet », donne un nom, un code court et un référent, puis déclare les environnements (nom, nature, production ou non). Il vérifie le récapitulatif et publie. Le projet apparaît à « Premiers pas » comme étape faite ; il attribue ensuite les rôles. Les ressources autorisées de chaque environnement se choisissent dans l’inventaire collecté, dans une étape distincte.
- Parcours alternatifs et erreurs. Code déjà pris : refus avec le champ en cause. Référent sans compte actif : refus. Inventaire jamais collecté : le projet se crée, l’étape des ressources affiche « inventaire requis ». Abandon en cours : brouillon repris, rien n’est créé.
- Règles métier. Un environnement de production exige toujours un approbateur distinct du demandeur (règle actuelle, voir Q3). La production n’est jamais créée par défaut. Aucune suppression : un projet ou un environnement se clôt, il ne s’efface pas. Chaque création ou modification est versionnée, montre l’état précédent, exige un motif et est auditée. L’assistant, s’il accompagne, ne voit que le nom et la finalité.
- États visibles. Projet : en préparation (aucune fiche de cadrage publiée), actif, clos. « Premiers pas » : étape « Créer un premier projet ».
- Droits nécessaires. Création et clôture : administrateur de plateforme, avec preuve d’identité récente. Ce que l’administrateur voit ensuite du projet : question Q1.
- Critères d’acceptation. (1) Sur une appliance neuve, un administrateur crée un projet et un environnement sans ligne de commande. (2) Le projet est visible de son référent. (3) « Premiers pas » ne dit « prête » que si un projet existe. (4) Création, modification et clôture figurent au journal d’audit. (5) Les projets de démonstration existants restent inchangés.
- Impact sur l’existant. Écran des rôles, « Premiers pas », accueil, tableau de bord, recherche, accompagnement (A-93), visibilité (A-98). Deux domaines touchés : projets, puis ressources autorisées ; le second dépend du premier et de l’inventaire.

## E5. Chaque état dit qui doit agir et ce qui s’est passé

- Utilisateurs concernés. Opérateurs, approbateurs.
- Problème traité. Les états de la demande ne disent pas qui a la main ; la décision d’approbation disparaît de la page ; les erreurs n’indiquent pas la suite (A-53, A-61, A-63, A-66, A-70 à A-73).
- Parcours nominal. En tête de la demande, une ligne permanente : où en est-on, qui doit agir, quelle est l’action suivante. Après la décision, un bloc « Décision » reste affiché : qui, quand (date et heure), commentaire, sur quel contenu. En fin d’exécution, un compte rendu : ce qui était prévu, ce qui a été fait, ce qui a été vérifié.
- Parcours alternatifs et erreurs. Plan en échec, plan expiré, refus, blocage au démarrage, résultat incertain, échec définitif : chacun affiche la cause lisible, la personne attendue (demandeur, approbateur, administrateur, ou « attente d’une fenêtre ») et l’action possible. Échec définitif : « Dupliquer pour recommencer » quand c’est permis, sinon l’explication de l’impasse.
- Règles métier. La ligne d’état est calculée par le serveur avec les actions offertes. Aucune action nouvelle n’est créée : on nomme celles qui existent. Le motif est affiché quel que soit le rattachement de la demande à un service.
- États visibles. Libellés d’attente explicites : « En attente d’approbation » (aujourd’hui « Plan prêt »), « Approuvée, en attente de la fenêtre du… », « Approuvée, démarrage prévu le… », « Approuvée, en file ».
- Droits nécessaires. Inchangés.
- Critères d’acceptation. (1) Pour chacun des dix-neuf états, la page nomme qui doit agir. (2) Une demande approuvée affiche l’approbateur, la date et le commentaire sans ouvrir la chronologie. (3) Un blocage au démarrage affiche son motif en tête de page, y compris pour une modification ou une livraison. (4) La chronologie affiche la date.
- Impact sur l’existant. Tableau de bord et boîte « À moi d’agir » (mêmes regroupements à réutiliser), notifications (mêmes libellés), tests qui attendent « Plan prêt ».

## E6. Un journal d’audit complet et consultable

- Utilisateurs concernés. Auditeurs (globaux et de projet), administrateur de plateforme.
- Problème traité. Certaines décisions ne sont pas au journal ; le journal est une liste brute, refusée à l’auditeur de projet (A-32, A-74).
- Parcours nominal. L’auditeur ouvre le journal, filtre par projet, demande, personne, action et période, lit le nom de la personne et un libellé d’action en clair, ouvre le détail d’une entrée. Depuis une demande, un lien « Voir dans le journal » applique le filtre.
- Parcours alternatifs et erreurs. Auditeur de projet : le journal s’ouvre sur son projet. Administrateur sans rôle d’audit : l’écran dit « entrées de la plateforme uniquement ». Aucun résultat : message vide explicite. Chaîne rompue : alerte actuelle conservée.
- Règles métier. Entrent au journal, en plus de l’existant : conseil IA retenu, suggestion appliquée ou écartée, simulation à blanc lancée, modèle de projet utilisé. Le journal reste en ajout seul. Aucune saisie ni aucun secret n’y entre.
- États visibles. Périmètre affiché : tous projets, un projet, plateforme seule.
- Droits nécessaires. Inchangés ; l’auditeur de projet devient attribuable à l’écran (A-52).
- Critères d’acceptation. (1) Un auditeur de projet lit le journal de son projet et rien d’autre. (2) Appliquer puis écarter une suggestion produit deux entrées. (3) Les filtres fonctionnent. (4) Aucune entrée n’affiche un identifiant tronqué à la place d’un nom.
- Impact sur l’existant. Test du parcours principal (il lit le journal), vérification de la chaîne, écran « Qualité de l’IA » (mêmes sources, à ne pas doubler).

## E7. L’instantané et la simulation là où ils manquent

- Utilisateurs concernés. Opérateurs, approbateurs, administrateurs.
- Problème traité. Les principes 5 et 6 ne sont tenus que pour une partie des domaines (A-33, A-34).
- Parcours nominal. Avant de soumettre une modification de machines, des correctifs ou un redémarrage, l’opérateur voit « ce qui est en service aujourd’hui » à côté de « ce qui sera en service ». Avant de soumettre une livraison ou une pose d’accès, il peut lancer une simulation à blanc qui dit : le rendu passerait-il, qui pourrait approuver, une fenêtre ou un gel bloquerait-il, que contrôlera-t-on au démarrage. Pour un réglage (calendrier, mode des mises à jour, règles de diffusion, préférences, grille), l’écran montre l’état en vigueur avant d’enregistrer.
- Parcours alternatifs et erreurs. État en vigueur modifié entre-temps : refus et rechargement (règle déjà en place pour les documents). Simulation impossible faute d’information : elle dit ce qui manque.
- Règles métier. Celles déjà appliquées aux documents de projet : état précédent conservé avec la nouvelle version, motif, comparaison, jamais de réécriture. Une simulation ne crée, ne réserve et n’approuve rien.
- États visibles. « En vigueur depuis le… », « Sera remplacé par… » ; résultat de simulation par étape.
- Droits nécessaires. Ceux de l’action simulée ou préparée.
- Critères d’acceptation. Par domaine traité : (1) l’état en vigueur est affiché avant la validation ; (2) un état périmé fait refuser l’enregistrement ; (3) la simulation ne laisse aucune demande ni étape ; (4) le bouton « Simuler à blanc » d’une livraison ne parle plus de machines.
- Impact sur l’existant. Un domaine par tranche. Périmètre exact suspendu à Q2.

## Modèle fonctionnel central

Ce modèle décrit l’application telle qu’elle existe, avec les mots réellement affichés. Rien n’est ajouté à l’interface.

Le « changement » n’est pas un objet à part : c’est le plan de la demande, figé par son empreinte et approuvé par une personne (en accent). Une demande appartient à un projet et vise au plus un environnement. Une livraison d’application est une demande rattachée à l’hôte qui reçoit l’application, pas à l’application : c’est la source des incohérences A-40 et A-44.

## Les treize concepts et leurs mots

| # | Concept | Définition | Mot affiché aujourd’hui | Synonymes et ambiguïtés constatés |
|---|---|---|---|---|
| M-01 | Utilisateur | Une personne qui se connecte, connue par un compte local, le fournisseur d’identité ou l’annuaire | « Compte », « Utilisateur », « personne » | Selon sa place : « demandeur », « approbateur », « référent » (désigné par projet), « responsable » (d’un service). Seul approbateur est un rôle attribuable |
| M-02 | Rôle | Un droit donné à un utilisateur, sur toute la plateforme ou sur un projet | Par projet : Opérateur, Approbateur, Administrateur de projet, Administrateur des connecteurs. Plateforme : Auditeur, Auteur de templates, Publieur de templates, Administrateur de plateforme | « Rôle » désigne trois choses : le droit d’une personne, le « niveau d’accès » aux machines, le « rôle » de configuration importé d’AWX. « Publieur » à l’écran, « publicateur » dans les documents |
| M-03 | Projet | Le périmètre de travail d’une équipe : un nom, un code court, un référent ; tout ce qui est demandé ou livré lui appartient | « Projet » | Sa description métier s’appelle « Cadrage du projet », « fiche projet » ou « fiche de contexte » selon l’écran |
| M-04 | Environnement | Une cible de livraison d’un projet, avec sa politique, son calendrier et ses ressources autorisées | « Environnement », badge « Production » | Sans ambiguïté |
| M-05 | Application | Une application conteneurisée déclarée par le projet, versionnée, livrée par environnement | « Application », « Application conteneurisée » | Dans le cadrage, « l’application » désigne le projet lui-même |
| M-06 | Composant ou service | Service : ce que l’on peut demander au catalogue. Composant : une brique logicielle d’un service | « Service » dans le formulaire ; « Template » dans le catalogue ; « Composant » dans le plan et l’état du parc | « Service » désigne quatre choses : l’offre du catalogue, le résultat livré, un service système d’une machine, un « compte de service ». Le résultat livré s’appelle aussi « Déploiement » et « Serveur » |
| M-07 | Demande | L’intention d’une personne de créer ou modifier quelque chose, exprimée en besoin, suivie de bout en bout sous une référence | « Demande », avec sa référence | Huit natures existent, quatre sont nommées (A-43) |
| M-08 | Plan d’assemblage | La liste ordonnée, versionnée, de ce qu’il faut au projet ; le publier ne crée rien | « Plan d’assemblage », « votre plan » | « Plan » désigne aussi le plan d’une demande, c’est-à-dire ce qui sera exécuté |
| M-09 | Changement | Ce qu’une demande va modifier, figé et approuvé | N’est pas un objet affiché ; le mot apparaît dans quelques textes | Demande et changement sont un seul objet. Le contenu figé s’appelle « plan », et son identité « empreinte du dossier » |
| M-10 | Exécution | La réalisation d’un plan approuvé, en une suite d’étapes | « Exécution » : à la fois un état de la demande et la rubrique qui liste les étapes | Il existe une exécution par approbation, avec son propre état, non montrée. Les étapes sont appelées « jobs » dans plusieurs textes |
| M-11 | Inventaire | Ce que la plateforme d’hébergement contient réellement, relevé périodiquement et daté | « Inventaire » (administration) | « Inventaire logiciel » et « conteneurs découverts » sont deux autres relevés. Les « machines » d’un projet sont des fiches distinctes de l’inventaire |
| M-12 | État attendu | Ce qui devrait être en place d’après ce qui a été demandé et approuvé | Pas de mot unique : « Attendu », « en service », « en vigueur », « version épinglée par le catalogue » | Trois sources selon l’objet : le dernier plan appliqué (machines), la livraison en service (application, accès), la version en vigueur d’un document de projet |
| M-13 | État observé | Ce qui a été réellement relevé, avec sa date, sa source et son niveau de preuve | « Observé », « État du service », « Santé », « Dérive », « Écart », « lu le… » | « Dérive » (machines) et « Écart » (conteneurs) nomment la même idée. Une observation peut être « Simulé » |

Autres mots à double sens : « Modèle » (modèle de projet, modèle de l’assistant, modèle de machine ; et « template » pour un service, « gabarit » pour un dépôt), « Parcours » (parcours guidé d’un projet, étapes d’un assistant), « Instantané » (état figé avant modification, relevé d’inventaire).

## Relations vérifiées

| # | Relation | Règle constatée | Certitude |
|---|---|---|---|
| M-20 | Utilisateur et rôle | Un utilisateur peut cumuler plusieurs rôles. Sans rôle, « la personne ne voit rien ». Attribuer ou retirer un rôle exige une preuve d’identité récente | [V] [E2E] |
| M-21 | Rôle et projet | Quatre rôles se donnent par projet, quatre sur toute la plateforme. Le serveur sait aussi limiter un rôle à un environnement et un auditeur à un projet ; l’écran ne le propose pas | [V] |
| M-22 | Administrateur de plateforme et projet | Il ne lit aucune donnée de projet sans rôle sur ce projet | [V] [CAP] |
| M-23 | Projet et environnement | Un projet a un ou plusieurs environnements ; un environnement appartient à un seul projet. La production n’est jamais choisie par défaut et exige un approbateur distinct du demandeur | [V] [E2E] |
| M-24 | Projet et ses documents (cadrage, plan d’assemblage, accès, confiance CI, dépôts) | Un document par projet, versionné ; la version en vigueur est la dernière publiée ; revenir en arrière crée une nouvelle version | [V] [E2E] |
| M-25 | Projet et application | Une application appartient à un projet ; ses versions sont immuables ; elle est livrée par environnement | [V] |
| M-26 | Service et composant | Un service publié assemble des composants versionnés, installés dans l’ordre de leurs dépendances | [V] [E2E] |
| M-27 | Demande, projet, environnement | Une demande appartient à un projet et vise au plus un environnement | [V] |
| M-28 | Demande et service | Une création porte sur un service du catalogue. Toutes les autres natures portent sur un service déjà déployé | [V] |
| M-29 | Demande et application | Une livraison d’application est une demande rattachée à l’hôte qui recevra l’application, pas à l’application | [V] [CAP] |
| M-30 | Demande, besoin, résolution | Une demande garde chaque version de son besoin et chaque résolution technique calculée par Rackloom ; aucune n’est réécrite | [V] |
| M-31 | Demande et plan (changement) | Le plan est calculé pour une version du besoin ; il a une durée de validité et une empreinte. Modifier le besoin rend le plan et l’approbation caducs | [V] [E2E] |
| M-32 | Plan et approbation | Une approbation porte sur un plan et son empreinte, sert une fois, est donnée par un approbateur du projet qui n’a pas rédigé la version | [V] [E2E] |
| M-33 | Approbation et exécution | Chaque approbation ouvre une exécution et une seule. Une reprise après succès partiel demande sa propre approbation | [V] |
| M-34 | Exécution et étapes | Une exécution est une suite d’étapes ; chacune est contrôlée au moment où elle démarre réellement | [V] |
| M-35 | Création et service déployé | Une création réussie donne un service déployé, épinglé sur la version du service, avec ses machines | [V] [E2E] |
| M-36 | Inventaire et résolution | La résolution d’une demande s’appuie sur le dernier relevé d’inventaire, dont elle garde la référence et la date, et sur les ressources autorisées de l’environnement | [V] |
| M-37 | État attendu et état observé | Comparés à trois endroits : contrôles de santé d’un service, dérive d’une machine, conteneurs d’un hôte et d’une application. Une comparaison ne corrige rien : corriger passe par une demande | [V] [CAP] |
| M-38 | Plan d’assemblage, demandes et documents | Chaque ligne du plan ouvre l’assistant habituel ; le plan lui-même ne crée ni demande ni ressource. Son avancement est recalculé à chaque affichage | [V] [E2E] |

## Les huit questions de l’utilisateur

| # | Question | Où l’application répond aujourd’hui | Où elle ne répond pas |
|---|---|---|---|
| M-40 | Où suis-je ? | Fil d’Ariane « Accueil › Projet › écran » ; sous-titre d’une demande « Projet / environnement » ; badge « Production » | Pas d’entrée « Projets » ni de projet courant dans le menu ; sur la page d’une demande, l’indicateur d’étapes est toujours sur 3 (A-42, A-51) |
| M-41 | Qu’est-ce que je demande ? | Formulaire « Votre besoin » avec l’origine de chaque valeur ; récapitulatif en une phrase ; titre de la demande | La nature exacte pour quatre natures sur huit ; pour une livraison, le besoin affiché est celui de l’hôte (A-43, A-44) |
| M-42 | Qu’est-ce qui est attendu ? | Colonne « Attendu » de l’état du parc ; « en service » d’une application ; « en vigueur » d’un document ; « Vérifications » du récapitulatif | Pas de vue unique par environnement ; trois mots différents (M-12) |
| M-43 | Qu’est-ce qui est observé ? | Fiche du service (contrôles de santé datés), fiche machine (origine de chaque information), état du parc (« lu le… », « Simulé »), inventaire | Une lecture simulée s’affiche « Conforme » ; une lecture périmée n’est pas signalée comme telle (A-64) |
| M-44 | Qu’est-ce qui doit encore être validé ? | Bandeau des suggestions non confirmées ; « À moi d’agir » et « En attente d’une autre personne » ; « À traiter » du tableau de bord ; grille « prêt à déployer » ; état de chaque ligne du plan d’assemblage | L’état de la demande ne nomme pas l’attente (« Plan prêt », « Approuvée ») ; deux listes concurrentes (A-49, A-61) |
| M-45 | Qu’est-ce qui sera modifié ? | « Création / Conservé » du récapitulatif ; « Risques et limites » ; machines et action dans le plan ; fichiers « Modifié / Inchangé » d’une livraison ; comparaison avant / après des documents ; simulation à blanc | Pas d’« avant » pour une modification de machines, des correctifs, un redémarrage ; simulation à blanc limitée aux machines (A-33, A-34) |
| M-46 | Qui doit approuver ? | « En attente d’approbation par un approbateur du projet autre que vous » ; ligne « Approbation » du récapitulatif ; nombre d’approbateurs possibles dans la simulation à blanc ; « Passer la main » | Aucun nom n’est affiché ; rien ne signale qu’aucun approbateur n’existe, hors simulation ; l’auteur qui ne peut pas approuver n’en lit pas la raison [D] |
| M-47 | Que s’est-il réellement passé ? | Chronologie en direct avec la source de chaque événement ; étapes avec badge « Simulé » ; résultat par machine ; contrôles de santé ; journal d’audit | État final « Succès » même en simulation ; décision d’approbation visible seulement dans la chronologie, sans date ; motif d’échec masqué pour une demande rattachée à un service ; journal d’audit réservé et brut (A-41, A-63, A-70, A-32) |

## Cycles de vie

## Projet et environnement

Le projet n’a aujourd’hui aucun état. Il existe ou n’existe pas ; il ne se crée, ne se modifie ni ne se clôt dans l’application (M-50). Trois états calculés existent déjà autour de lui et peuvent servir sans rien inventer : fiche de cadrage publiée ou non, grille « prêt à déployer » par environnement, avancement du plan d’assemblage. États manquants : « en préparation », « actif », « clos » (proposition N-1).

L’environnement, lui, a ses états : Ouvert, Dans une fenêtre, Hors fenêtre, Gel planifié en cours, Gelé (gel d’urgence). Ils sont déclenchés par un approbateur ou un administrateur de plateforme, ou par l’horloge. [V] [E2E]

## Demande

Dix-neuf états, tels qu’ils sont nommés à l’écran (M-51). [V]

| État affiché | Sens | Qui y fait entrer | Sorties possibles |
|---|---|---|---|
| Brouillon | Besoin enregistré et résolu, pas soumis | Opérateur | Précisions requises, Résolution impossible, Validée, Annulée |
| Précisions requises | Une réponse manque | Rackloom, à l’enregistrement | Brouillon, Résolution impossible, Annulée |
| Résolution impossible | Aucune cible autorisée ; motif et référent affichés | Rackloom, à l’enregistrement | Brouillon, Précisions requises, Annulée |
| Validée | Soumise, plan pas encore lancé (état bref) | Opérateur (« Soumettre ») | Plan en cours, Annulée |
| Plan en cours | Calcul du plan | Rackloom | Plan prêt, Échec du plan, Succès (rien à changer), Annulée |
| Échec du plan | Le plan n’a pas pu être calculé | Rackloom | Brouillon, Précisions requises, Résolution impossible, Annulée |
| Plan prêt | En attente d’approbation | Rackloom | Approuvée, Refusée, Plan expiré, Brouillon (besoin modifié), Annulée |
| Plan expiré | Durée de validité dépassée | L’horloge | Plan en cours, Brouillon, Annulée |
| Refusée | Refus motivé | Approbateur | Brouillon, Annulée |
| Approuvée | Approuvée, pas encore démarrée (fenêtre, heure demandée, file) | Approbateur | Exécution, Bloquée à l’admission, Plan expiré, Brouillon (approbation perdue), Annulée |
| Bloquée à l’admission | Refusée au moment de démarrer (gel, droit retiré, version retirée, contenu différent de l’approuvé) | Rackloom, au démarrage réel | Brouillon, Précisions requises, Résolution impossible, Annulée |
| Exécution | Étapes en cours | Rackloom | Vérification, Succès partiel, Échec, Résultat incertain, Plan expiré, Annulée |
| Vérification | Contrôles de santé | Rackloom | Succès, Succès partiel, Échec, Résultat incertain, Exécution (vague suivante) |
| Succès | Terminé, service prêt | Rackloom | Plan en cours (« Nouvelle planification ») |
| Succès partiel | Créé mais configuration incomplète | Rackloom | Exécution (reprise demandée par l’opérateur puis approuvée) |
| Échec | Définitif | Rackloom | Aucune |
| Résultat incertain | On ne sait pas si l’écriture a eu lieu | Rackloom | Réconciliation |
| Réconciliation | Relecture de l’état réel | Rackloom, ou un exploitant | Exécution, Vérification, Échec, Résultat incertain |
| Annulée | Définitif | Opérateur ou approbateur, avant l’exécution | Aucune |

Règles transverses constatées : toute transition est horodatée, attribuée et auditée ; l’annulation d’une étape en cours est une demande d’annulation, sans garantie ; les actions offertes pour chaque état sont calculées par le serveur. [V] [E2E]

Manquants ou ambigus (M-52) :

1.  « Plan prêt » ne dit pas « en attente d’approbation ».
2.  « Approuvée » confond trois attentes : fenêtre, heure demandée, file.
3.  « Succès » ne distingue pas réel et simulé (A-41).
4.  « Validée » est un état de passage que l’utilisateur n’a pas à connaître.
5.  « Échec » n’offre aucune sortie ni clôture ; seule une création peut être dupliquée.
6.  Après « Bloquée à l’admission », il faut repasser par le brouillon et une nouvelle approbation, même si la cause a disparu. [AC]
7.  Les huit natures de demande partagent ces dix-neuf états, alors que plusieurs n’ont pas de sens pour une livraison (« Résolution impossible », « Précisions requises »). [D]

## Changement

Le changement n’a pas d’existence propre : son cycle de vie est celui du plan de la demande et de l’approbation (M-53). [V]

| Objet | États existants | Qui déclenche |
|---|---|---|
| Plan | Prêt ; expiré ; remplacé (nouvelle version du besoin) ; refusé ; bloqué (il supprimerait ou remplacerait quelque chose) ; sans changement ; appliqué ; en échec | Rackloom, l’horloge, l’approbateur (refus) |
| Approbation | En attente ; approuvée ; refusée ; remplacée | Approbateur ; Rackloom quand le besoin change |
| Reprise | En attente ; approuvée ; refusée | Opérateur (demande), approbateur (décision) |
| Livraison d’application | Demande ouverte ; Approuvée ; Déployée (simulé) ; Échouée ; Annulée ; Remplacée | Suit la demande |
| Pose d’accès | Demande ouverte ; Approuvée ; Appliquée (simulée) ; Échec ; Annulée ; Remplacée | Suit la demande |

Le plan et l’approbation ne sont pas affichés avec leurs propres états : l’utilisateur ne voit que l’état de la demande. Manque : un affichage permanent de la décision (qui, quand, commentaire), voir A-63.

## Exécution

| Niveau | États existants | Qui déclenche |
|---|---|---|
| Exécution (une par approbation) | En attente ; en cours ; réussie ; réussie partiellement ; en échec. Non affichés | L’approbation l’ouvre, Rackloom la fait avancer |
| Étape | En file ; Pris en charge ; En cours ; Terminé ; Échec ; Bloqué ; Incertain ; Annulé | Rackloom ; opérateur ou approbateur pour une demande d’annulation |
| Machine dans une exécution | Créée ; Sans adresse ; Injoignable ; Préparation vérifiée ; Configurée ; Configuration en échec ; Vérifiée ; Vérification en échec ; Vague non lancée ; Hors de la liste approuvée | Rackloom |
| Service déployé | En attente ; actif ; en échec ; abandonné | Rackloom |
| État du service | Prêt ; Créé, pas prêt ; Échec ; Vérification indisponible ; Indisponible ; Non vérifié | Contrôles de santé |
| Santé d’une machine | Sain ; En erreur ; Inaccessible ; Données anciennes ; Non collecté | Collecte |

Manquants ou ambigus (M-55) : l’exécution n’a ni écran ni référence ; une demande rejouée (« Nouvelle planification », reprise) a plusieurs exécutions que rien ne distingue à l’écran ; une étape « Terminé » peut être simulée, ce que seul un badge sur la ligne indique.

## Erreurs

Aujourd’hui, l’erreur n’est pas un objet : elle se lit dans l’état de ce qui a échoué (M-56). [V]

| Famille | Comment elle se montre | Qui doit agir |
|---|---|---|
| Saisie refusée (valeur technique, production non confirmée, secret dans une variable, image non épinglée) | Message sous le champ, rien n’est enregistré | La personne qui saisit |
| Conseil de l’assistant refusé | Conseil rejeté en entier, parcours inchangé, inscrit au journal | Personne |
| Assistant indisponible | Bandeau, le formulaire suffit | Personne ; administrateur pour réparer |
| Besoin incomplet ou sans cible | « Précisions requises », « Résolution impossible » avec le référent | Demandeur, ou référent |
| Plan impossible ou périmé | « Échec du plan », « Plan expiré » | Demandeur |
| Décision négative | « Refusée » avec commentaire obligatoire | Demandeur |
| Refus au démarrage | « Bloquée à l’admission » et motif sur l’étape | Demandeur, approbateur ou administrateur selon le motif |
| Exécution en échec | « Échec », « Succès partiel », « Résultat incertain » | Demandeur (reprise), exploitant (réconciliation) |
| Intégration en panne | Test de connexion en échec, disjoncteur ouvert, collecte en échec avec motif, passage de découverte en erreur | Administrateur |
| Lecture impossible | « Observation indisponible », « Injoignable », « Non collecté » | Administrateur ou opérateur |

Manquants (M-57) : l’écran ne dit pas toujours qui doit agir ni quoi faire ; plusieurs motifs s’affichent par leur code (A-71) ; le motif peut être masqué (A-70) ; aucune erreur n’a de suivi « prise en charge / résolue ». Voir la proposition N-4.

## Concepts manquants proposés

Rien n’est ajouté ici : ce sont quatre propositions à accepter ou refuser avant tout changement d’interface.

| # | Proposition | Pourquoi elle est nécessaire | Ce qu’elle n’est pas |
|---|---|---|---|
| N-1 | État du projet : en préparation, actif, clos | Sans lui, on ne peut ni créer un projet proprement ni en fermer un sans l’effacer (A-23, A-60). « En préparation » se déduit déjà de l’absence de fiche publiée. | Ni un nouveau document, ni un nouveau rôle |
| N-2 | Niveau de preuve du résultat d’une demande : réel vérifié, réel non vérifié, simulé | L’information existe étape par étape ; elle manque au niveau où l’utilisateur lit le résultat (A-41). | Pas un vingtième état de fond : un qualificatif du résultat final, repris par les chiffres |
| N-3 | Fraîcheur d’une observation : récente, périmée, absente | Elle existe pour l’inventaire et les machines (« Données anciennes ») ; elle manque pour les conteneurs, où une lecture simulée la remplace (A-64). | Pas une nouvelle source d’observation |
| N-4 | Suite attendue d’un état : qui doit agir et quelle action | Les actions sont déjà calculées par le serveur ; il manque leur traduction en « à qui le tour » (M-44, M-57). | Ni un objet « erreur », ni un suivi d’incident |

Concepts volontairement non proposés :

- Un objet « changement » distinct de la demande. Le plan et son empreinte jouent déjà ce rôle. Il suffit de nommer les choses : demande pour l’intention, plan de la demande pour ce qui sera modifié, exécution pour ce qui a été fait. Le mot « changement » peut disparaître des textes affichés.
- Un objet « état attendu ». Il se lit déjà dans le dernier plan appliqué, la livraison en service et la version en vigueur ; il manque un mot commun, pas un objet.
- Un second niveau d’approbation ou un relecteur. Abandonné ; rien dans ce modèle ne le réintroduit.
Vocabulaire recommandé, sans concept nouveau : Service pour l’offre du catalogue et Service déployé pour le résultat (au lieu de déploiement, serveur) ; Modèle de projet en toutes lettres ; Plan d’assemblage et Plan de la demande en toutes lettres ; Écart pour machines et conteneurs ; Demande partout où « changement » est affiché ; Publieur dans les documents comme à l’écran.

## Questions réellement bloquantes

Quatre questions que la lecture de l’application ne tranche pas. Chacune porte une réponse par défaut, retenue si rien n’est dit.

| # | Question | Ce qu’elle bloque | Réponse par défaut proposée |
|---|---|---|---|
| Q1 | Qui crée un projet et ses environnements, et que voit ensuite cette personne du projet ? Il a été décidé que l’administrateur de plateforme ne lit aucune donnée de projet sans rôle. | E4, T11 à T13 | L’administrateur de plateforme crée le projet et désigne le référent ; il n’en voit ensuite que l’existence (nom, référent, environnements, état), pas le contenu |
| Q2 | Le principe 5 (instantané avant toute modification) vise-t-il aussi les modifications de machines et les réglages, ou seulement les documents de projet et les livraisons comme aujourd’hui ? | E7, T17, T19 | Oui pour les machines et les réglages de projet ; les réglages de plateforme (rôles, connecteurs) restent couverts par le journal d’audit |
| Q3 | L’abandon de la double validation vise-t-il seulement le relecteur de publication et le circuit configurable (tous deux absents), ou aussi la règle actuelle « une seule approbation, par une personne autre que l’auteur », obligatoire en production ? | E4, E5, T24 | Seulement le relecteur et le circuit configurable ; l’approbation unique par une autre personne est conservée, ce n’est pas une double validation |
| Q4 | Hors production, une livraison simulée doit-elle aller au bout avec un état final honnête, ou être refusée comme en production tant que l’exécution réelle n’existe pas ? | E1, T02 | Elle va au bout et finit en « Terminé (simulé) » : les démonstrations et la recette restent possibles |

## Backlog proposé

Une tranche touche un seul domaine fonctionnel. Priorités : P0 honnêteté de l’affichage, P1 parcours et compréhension, P2 confort et cohérence. Ordre conseillé des cinq premières : T01, T02, T03, T04, T05.

| Id | Domaine | Tranche | Priorité | Justification | Dépendances | Vérification |
|---|---|---|---|---|---|---|
| T01 | Suivi d’une demande | La fiche d’un service n’est plus affichée comme résultat d’une demande qui ne le concerne pas ou qui n’a pas abouti | P0 | A-40, principe 9 | Aucune | Une livraison en brouillon n’affiche aucun « service prêt » ; parcours principal inchangé |
| T02 | Suivi d’une demande | État final « Terminé (simulé) » pour toute demande dont une étape est simulée | P0 | A-41, A-62 | Q4 | Aucune livraison simulée n’affiche « Succès », page et listes |
| T03 | Pilotage | Tableau de bord, délais et rapport séparent réussi, simulé, échec | P0 | A-41 | T02 | Le taux de réussite exclut le simulé |
| T04 | État du parc | Une lecture simulée ou périmée ne donne ni « Conforme » ni « Écart » ; compteurs et correction réservés au réel | P0 | A-64, A-77, A-82 | Aucune | Les quatre critères de E3 |
| T05 | Socle | « Premiers pas » et l’accueil disent ce qui manque : aucun projet, machines réelles non disponibles | P0 | A-65, A-80 | Aucune | « Prête » n’apparaît jamais sans projet |
| T06 | Suivi d’une demande | Les huit natures de demande nommées ; types d’étapes et motifs de blocage en clair | P1 | A-43, A-46, A-71 | Aucune | Aucun code visible sur un jeu couvrant chaque nature et chaque motif |
| T07 | Suivi d’une demande | Ligne « où en est-on, qui doit agir, action suivante » pour les dix-neuf états ; indicateur d’étapes exact ; motif toujours en tête | P1 | A-42, A-61, A-70, A-72 | T06 | Revue état par état |
| T08 | Suivi d’une demande | Bloc « Décision » permanent ; chronologie avec date | P1 | A-63, A-53 | Aucune | Approbateur, date et commentaire lisibles sans la chronologie |
| T09 | Applications | Une livraison n’emprunte plus un besoin fabriqué : traçabilité propre, pas de « Modifier le besoin » | P1 | A-44 | T01 | Aucune valeur « saisie par l’humain » non saisie |
| T10 | Sécurité des changements | Simulation à blanc propre aux livraisons d’application, sinon bouton retiré | P1 | A-33, A-45 | T09 | La simulation d’une livraison ne mentionne aucune machine |
| T11 | Projets | Créer un projet et ses environnements, avec version, motif, audit | P1 | A-23, principe 4 | Q1, Q3 | Critères 1, 2, 4, 5 de E4 |
| T12 | Projets | États du projet : en préparation, actif, clos | P1 | A-60 | T11 | Un projet clos n’accepte plus de demande et reste lisible |
| T13 | Ressources autorisées | Choisir dans l’inventaire les ressources qu’un environnement peut utiliser | P1 | A-23 | T11 | Un projet neuf peut résoudre une demande sans ligne de commande |
| T14 | Audit | Journal filtrable, noms et libellés en clair, ouvert à l’auditeur de projet, périmètre affiché | P1 | A-32, A-74 | T16 | Critères 1, 3, 4 de E6 |
| T15 | Accompagnement IA | Conseils retenus, suggestions appliquées ou écartées, simulations et usage de modèles inscrits au journal | P1 | A-32, principe 8 | Aucune | Critère 2 de E6 |
| T16 | Identité | Attribuer un auditeur à un projet et un rôle à un environnement ; rôles nommés partout | P2 | A-52, A-46 | Aucune | Les huit rôles ont un libellé sur l’accueil ; un rôle limité à un environnement s’attribue à l’écran |
| T17 | Sécurité des changements | « Avant / après » sur une modification de machines, des correctifs, un redémarrage | P2 | A-34 | Q2 | L’état en service est affiché avant la soumission |
| T18 | Sécurité des changements | Simulation à blanc des poses d’accès Linux | P2 | A-33 | T10 | La simulation ne crée rien et nomme les contrôles |
| T19 | Réglages du projet | État en vigueur montré avant d’enregistrer : calendrier, mode des mises à jour, règles de diffusion, préférences | P2 | A-34, A-50 | Q2 | Un état périmé fait refuser l’enregistrement ; le formulaire des préférences n’est montré qu’à qui peut publier |
| T20 | Intégrations | Un écran unique : chaque intégration avec son niveau de preuve et ses limites | P2 | A-83 à A-88 | Aucune | Chaque ligne de la rubrique 6 y figure |
| T21 | Vocabulaire | Un mot par notion dans tous les écrans ; plus de jargon de projet | P2 | A-47, A-48 | Modèle fonctionnel validé | Relecture des textes contre le glossaire |
| T22 | Navigation | Entrée « Projets », projet courant rappelé, une seule liste « à traiter » | P2 | A-49, A-51 | T11 | Le projet courant est lisible sur chaque écran de projet |
| T23 | Page du projet | Un panneau en erreur affiche son erreur au lieu de disparaître | P2 | A-75 | Aucune | Panne provoquée de chaque panneau |
| T24 | Documents du projet | Écrire que la double validation est abandonnée ; retirer « à trancher » | P2 | A-55, principe 10 | Q3 | Plus aucune mention « proposée » |
| T25 | Tests | Traversée complète d’une livraison et d’une pose d’accès dans le navigateur ; test de l’état du parc non conditionnel ; test de connexion SSO réactivé | P2 | A-21, A-22, A-28, A-30, A-99 | T02, T04 | Les parcours partiels deviennent vérifiables |
