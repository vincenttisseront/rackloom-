# ADR-0023 : accompagnement IA de chaque étape et dix-neuf évolutions des assistants

- Statut : **proposé** (Vincent peut l'amender). N'affaiblit aucun invariant : l'accompagnement ne produit que
  du besoin (catégorie A), chaque suggestion est revalidée comme une saisie, rien n'est appliqué sans un clic
  humain, et l'assistant n'approuve, ne publie et ne déclenche rien.
- Décideur : Vincent
- Liens : ADR-0022 (déploiement assisté, suites de prompts, instantané avant modification), F46 (banc
  d'évaluation), F47 à F50 (chat) ; invariants 1, 2, 7, 8, 12 à 14, 24, 26.

## Contexte

Le 2026-12-12, vingt évolutions des assistants sont proposées à Vincent. Il retient les dix-neuf autres que le
circuit de validation configurable (idée 7, abandonnée : l'approbation reste celle des politiques actuelles)
et demande d'**ajouter dans chaque assistant des appels IA d'accompagnement des étapes**, sur le modèle de
l'assistant de cadrage. En cours de route, il demande aussi l'état des serveurs et des conteneurs
d'infrastructure (Traefik…) avec une gestion des mises à jour de conteneurs automatique ou manuelle, puis une
passe de cohérence visuelle sur tous les écrans.

## Décision

### Accompagnement de chaque étape (module `coach/`)

1. **Registre des assistants.** `coach/registry.py` déclare les douze assistants de la WebUI (cadrage,
   application, livraison, accès, application des accès, confiance CI, lecture du dépôt, dépôts, plan
   d'assemblage, demande, import AWX, émetteur OIDC), leurs étapes et, par étape, les **seuls champs de
   besoin** que l'accompagnement voit et peut suggérer, chacun avec un type de contrôle. Tout autre champ est
   retiré avant l'appel ; une valeur technique (adresse IP, VLAN, réseau, datastore…) saisie dans un champ
   déclaré est retirée elle aussi et signalée à la personne.
2. **Suite versionnée.** Les consignes par étape vivent dans `catalog/prompts/accompagnement-etapes/` (cible
   `wizard_coach`), immuables une fois chargées. Au chargement, la suite doit couvrir toutes les étapes du
   registre et ses scénarios sont rejoués contre les mêmes contrôles que les suggestions : une suite qui
   échoue n'est pas chargée.
3. **Un conseil = conseils, questions, suggestions.** `POST /coach/assist` renvoie au plus trois conseils,
   deux questions et cinq suggestions `{champ, valeur, pourquoi}`. Le serveur revalide la réponse entière
   (schéma strict, champs de l'étape seulement, contrôles `coach/checks.py`, production jamais proposée sans
   demande explicite) : une seule valeur fautive fait refuser **tout** le conseil (`technical_value`,
   `locked_field`, `production_not_requested`, `schema_violation`, `invalid_suggestion`), consigné dans
   l'audit. Une suggestion n'est appliquée que par le bouton « Appliquer » ; l'humain relit le champ et
   publie lui-même.
4. **Traces.** Chaque tour est enregistré dans `coach_turns` (ajout seul : entrée filtrée, réponse retenue,
   contrôles, adaptateur, suite) et chaque décision « appliquée / écartée » dans `coach_feedback` (ajout seul,
   une fois par suggestion, par son auteur seulement). Ces décisions alimentent les statistiques de qualité
   de l'IA (évolution 15).
5. **Indisponibilité.** Assistant désactivé ou injoignable : les contrôles de l'étape restent affichés, le
   parcours continue sans IA. L'assistant fictif porte le badge « Simulé ». Aucun repli cloud.

### Validation en direct (évolution 5)

6. `POST /coach/check` contrôle un champ pendant la saisie, sans modèle ni trace : image épinglée par
   empreinte, port, chemin de santé, noms courts, variables (refus d'une valeur qui ressemble à un secret),
   volumes, dépôt et références Git, YAML (tabulations, coffre Ansible ou clé privée refusés, ligne et colonne
   de l'erreur), dates, adresses e-mail, texte libre sans adresse IP. Quand une correction sûre existe, le
   bouton « Corriger » la propose. Ces contrôles ne remplacent pas ceux de la publication, qui restent seuls à
   faire foi.

### Brouillons repris sur tous les appareils (évolution 1)

7. La saisie en cours de chaque assistant est enregistrée côté serveur (`wizard_drafts`), pour la personne
   seule, par assistant, projet et clé, avec l'étape atteinte et l'appareil. À l'ouverture, un brouillon plus
   récent est **proposé, jamais imposé** (« Reprendre » / « Repartir de l'état publié »). Un brouillon n'a
   aucune valeur : il ne crée, ne publie et ne réserve rien.
8. Garde-fous : 64 Kio au plus, aucun secret (clé ou contenu qui ressemble à un mot de passe, une clé
   privée, un coffre Ansible ou un jeton : 422 `secret_in_draft`), pas de contenu de fichier, révision
   optimiste (409 `draft_conflict` entre deux appareils), purge après 30 jours, hors périmètre du projet :
   404. L'accueil liste « Reprendre où vous en étiez ».

### Programme par vagues

Une PR, une migration et une version par vague ; chaque nouvel assistant reçoit accompagnement, brouillon et
validation en direct.

| Vague | Évolutions | État |
|---|---|---|
| 1 | Accompagnement de chaque étape, brouillons (1), validation en direct (5) | migration `0047`, 0.13.0 |
| 2 | Modèles de projets (2), phrase → parcours complet (3), duplication vers un autre environnement (6) | migration `0048`, 0.14.0 |
| 3 | Simulation à blanc (4), retour arrière en un clic (9), ordre déduit des dépendances (12) | migration `0049`, 0.15.0 |
| 4a | Fenêtres et gel (8), planification, rappels et récurrences (10) | migration `0050`, 0.16.0 |
| 4b | Dérive continue (11), état des serveurs et conteneurs d'infrastructure, mises à jour de conteneurs automatiques ou manuelles | migration `0051`, 0.17.0 |
| 5a | Tableau de bord (13), capacité et coût (14), délai de bout en bout (16) | migration `0052`, 0.18.0 |
| 5b | Qualité de l'IA (15), rapport hebdomadaire (17) | migration `0053`, 0.19.0 |
| 6a | Recherche globale (18), notifications Teams, Slack, e-mail (19) | migration `0054`, 0.20.0 |
| 6b | Rotation guidée des secrets (20) | migration `0055`, 0.21.0 |
| 7 | Passe de cohérence visuelle sur tous les écrans | aucune migration, 0.21.1 |

Décisions de la vague 2 :

- **Modèles de projets** (`catalog/blueprints/<slug>/<version>/blueprint.yaml`, schéma
  `rackloom.blueprint/v1`) : du besoin seulement (fiche, éléments du plan d'assemblage, squelette
  d'application : port d'écoute, chemin de santé, taille, exposition), avec trois paramètres `@nom`,
  `@titre`, `@environnement`. Le chargement refuse un texte technique, une production implicite, un
  paramètre inconnu et un modèle dont l'instanciation ne passe pas la validation du plan. Une version
  chargée est immuable (empreinte). Utiliser un modèle **ne publie rien** : il préremplit le plan
  d'assemblage (comparé à l'instantané avant publication), puis la fiche et l'application quand on les
  ouvre ; l'usage est consigné (`blueprint_uses`).
- **Parcours guidé** (`GET /projects/<p>/journey`) : les étapes du plan publié dans l'ordre de leurs
  dépendances, avec leur état réel (rien n'est mémorisé) et l'étape suivante ; chaque étape ouvre son
  assistant habituel, prérempli, avec un bandeau « Parcours guidé » pour revenir ou enchaîner.
- **Duplication vers un autre environnement** : une demande se duplique vers un environnement choisi
  (la production exige `confirm_production`) ; un environnement se duplique élément par élément (machines
  créées par une demande avec besoin, applications livrées). La cible **recalcule toute la technique**
  (résolveur, rendu des applications), affiche ses blocages lisibles et ouvre des demandes ordinaires,
  approuvées comme les autres ; une empreinte de prévisualisation périmée fait refuser l'élément. Rien ne
  s'exécute à la création (`env_duplications`, audit `environment.duplicate`).
- Chaque nouvel assistant (modèle, duplication) a son accompagnement dans la suite
  `accompagnement-etapes@1.1.0` ; la version 1.0.0 reste chargée sans contrôle de couverture.

Décisions de la vague 3 :

- **Ordre déduit des dépendances** : `registry.template_components` rend les composants dans l'ordre
  d'installation déduit de `depends_on` et des `requires_component` activés (tri topologique stable :
  l'ordre du template ne compte plus quand une dépendance l'impose), chacun avec ce qu'il attend
  (`after`). Une dépendance circulaire refuse le template au chargement. Les résolutions déjà enregistrées
  ne sont jamais recalculées (invariant 3) ; l'ordre est affiché dans le plan et le catalogue.
- **Simulation à blanc** (`POST /projects/<p>/dry-run` avec le même schéma de besoin, `POST
  /changes/<id>/dry-run`) : résolution, plan annoncé (création, suppression ou remplacement bloqués),
  approbateurs possibles, contrôles du point d'admission évaluables aujourd'hui en lecture seule et sans
  verrou (R010, R020, R080, R090 avec prochaine fenêtre, R095, R140), contrôles vérifiés seulement au
  démarrage réel (listés, jamais simulés), configuration dans l'ordre déduit, contrôles de santé, durée
  estimée. Aucune demande, révision, job ni réservation n'est créé ; seule une trace est consignée
  (`dry_runs`). L'admission réelle reste évaluée par le worker au démarrage (invariant 10).
- **Retour arrière en un clic** (`/projets/<p>/retour-arriere`) : un clic prépare une **demande
  ordinaire**, jamais exécutée seule. Application : livraison N-1 du même environnement, rendu recalculé,
  empreinte de l'aperçu exigée. Machine : besoin de la demande réussie précédente (source `rollback`),
  recalculé par le résolveur ; un retour qui supprimerait ou remplacerait une machine est **bloqué**
  (invariant 17). Les documents du projet gardent leur « Revenir à cette version ». Trace `rollbacks`,
  audit `rollback.prepare`.

Décisions de la vague 4a :

- **Calendrier du projet** (`/projets/<p>/calendrier`, `GET /projects/<p>/calendar`) : pour chaque
  environnement, l'état d'écriture du moment (gel d'urgence, gel planifié, hors fenêtre, ouvert), la
  prochaine ouverture, sept jours de fenêtres et de gels en heure locale, et les demandes qui attendent
  (approuvées retenues par `run_after`, ou planifiées pas encore approuvées). L'**impact** d'une fenêtre ou
  d'un gel se calcule avant l'enregistrement (`POST /projects/<p>/calendar/impact`, lecture seule) : demandes
  retardées (jamais annulées), première fenêtre qui ferme tout le reste, gel immédiat, production.
  L'enregistrement reste celui des calendriers F27 (droit approbateur, audit).
- **Heure d'exécution demandée** (`PUT /changes/<id>/schedule`) : un « pas avant » avec motif et rappel,
  modifiable tant que la demande n'est pas approuvée ; l'approbateur le voit sur la page de la demande.
  L'approbation programme le premier job d'écriture à max(heure demandée, prochaine ouverture du
  calendrier) ; ensuite l'heure est figée (409 `schedule_locked`). L'admission est toujours évaluée au
  démarrage réel (invariant 10). Historique en ajout seul (`change_schedules`), audit `change.schedule`.
- **Rappels** : la faucheuse du worker prévient le demandeur et l'approbateur avant le démarrage prévu, et
  le demandeur quand l'heure demandée est passée sans approbation (notifications dédoublonnées).
- **Récurrences** (`/projets/<p>/recurrences`) : une campagne de correctifs sur les machines enrôlées d'un
  déploiement, chaque semaine ou le n-ième jour du mois, à une heure locale. À chaque échéance, la faucheuse
  **ouvre la campagne en brouillon** au nom de la personne qui porte la récurrence, si elle a toujours le
  droit d'opérateur ; relecture, dépôt et approbation restent humains (invariants 9 et 12). Une échéance
  impossible (demande déjà en cours, droit retiré, aucune machine enrôlée) est consignée « ignorée » ; un
  droit retiré suspend la récurrence. Tables `recurring_plans` et `recurring_runs` (ajout seul), audit
  `recurrence.*`. Le test `test_faucheuse_sous_le_role_worker` exécute la faucheuse sous `rackloom_worker`.

Décisions de la vague 4b :

- **État et mises à jour** (`/projets/<p>/etat`, `GET /projects/<p>/fleet`) : une seule vue par projet,
  en lecture seule. Serveurs (état du service, dernière lecture de dérive), **conteneurs d'infrastructure**
  des hôtes d'applications (moteur Docker, Traefik : composant et image épinglés par le rôle du catalogue
  contre état observé, avec badge « Simulé ») et applications livrées (version en service, dernière version
  publiée, observation, livraison en attente). L'image attendue se lit dans les défauts du rôle du catalogue
  (`*_image`, empreinte sha256) ; le modèle n'en voit rien.
- **Observation des conteneurs d'infrastructure** : job de lecture `infra_observe` (classe lecture, admission
  au démarrage, aucune correction), table `infra_observations` en ajout seul. En démonstration la lecture est
  **simulée** ; aucun connecteur réel n'est livré ici.
- **Dérive continue** (`PUT /projects/<p>/fleet/checks`, 0, 60, 360 ou 1440 minutes, motif, droit
  opérateur) : la faucheuse du worker relit les machines (scan de dérive F09), met en file les observations
  des conteneurs et des applications. Bouton « Vérifier tout maintenant ». Rien n'est corrigé.
- **Remise en conformité** (`POST /projects/<p>/fleet/reconcile`) : toujours une demande ordinaire. Machine
  ou hôte : modification qui rejoue le besoin de la dernière demande réussie ; application : nouvelle
  livraison de la version en service (rendu recalculé, empreinte de l'aperçu vérifiée).
- **Mise à jour du socle d'un hôte** (`POST /projects/<p>/fleet/update`, élément `host:<déploiement>`) :
  dernière version **promue** du même template, choisie par Rackloom et **fixée sur la demande**
  (`changes.target_template_version_id`). Le résolveur la prend à la place de la version épinglée (source
  « mise à jour demandée ») ; une nouvelle version du besoin garde la même cible, jamais recalculée en silence
  (invariant 3). Le plan appliqué épingle la nouvelle version sur le déploiement. Aucune version plus récente
  de Traefik n'est inventée dans le catalogue : le mécanisme est testé avec une version de test publiée dans
  un catalogue temporaire.
- **Manuelle ou automatique** (`PUT /projects/<p>/fleet/policy`, par application et environnement, ou par
  hôte ; manuelle par défaut) : en automatique, la faucheuse **ouvre et dépose** la demande de mise à jour au
  nom de la personne qui a choisi ce mode, si elle a toujours le droit d'opérateur ; l'approbation reste
  humaine (invariants 9, 11, 12), le calendrier et l'admission s'appliquent. Une mise à jour n'est ouverte
  qu'une fois par version ; une impossibilité (droit retiré, secret manquant, demande en cours) est consignée
  « ignorée » (`update_runs`, ajout seul) et notifiée. Une version, une image ou une cible fournie par
  l'appelant est refusée (`locked_field`).
- Contrat `import-linter` : `fleet` n'importe ni approbations, ni worker, ni secrets.

Décisions de la vague 5a :

- **Tableau de bord** (`/tableau-de-bord`, `GET /dashboard`) : lecture seule, limitée aux projets de la
  personne (l'administrateur de plateforme sans rôle projet n'y voit aucun projet, décision D7). Par
  projet : demandes regroupées (à compléter, à approuver, approuvées en attente, en cours, à examiner),
  services, réussites et échecs sur 7 jours, écarts de configuration, mises à jour disponibles, baux à
  échéance sous 14 jours, environnements non inscriptibles (gel, hors fenêtre) et délai médian ; chaque
  point renvoie vers la page où l'on agit.
- **Délais de bout en bout** (`/delais`, `GET /insights/lead-times?days=7|30|90&project=`) : calculés sur
  `state_transitions` des demandes abouties de la période, en cinq étapes (préparation, plan, attente
  d'approbation, attente de démarrage, exécution) ; médiane, 9e décile, étape la plus longue, évolution par
  rapport à la période précédente, demandes les plus longues. Rien n'est estimé.
- **Capacité et coût** (`/capacite`, `GET /insights/capacity`) : allocation des déploiements actifs par
  projet et environnement, demandes résolues en attente, coût mensuel **seulement** avec un tarif déclaré
  (F29), sinon « non disponible ». Pour l'administrateur et l'auditeur global : marge des clusters et
  datastores de l'inventaire (badge « Simulé » si le connecteur l'est) et projection au rythme des 30
  derniers jours, avec la marge minimale du contrôle F05. Aucune réservation.
- Accompagnement des trois écrans (suite `accompagnement-etapes@1.5.0`) ; contrat `import-linter` :
  `insights` n'importe ni exécutions, ni approbations, ni worker, ni secrets. Migration `0052` : index des
  délais et des déploiements actifs.

Décisions de la vague 5b :

- **Qualité de l'IA** (`/admin/qualite-ia`, `GET /insights/ai-quality?days=7|30|90`) : réservée à
  l'administrateur, à l'auditeur global et aux auteurs de suites. Elle agrège ce que Rackloom consigne déjà
  (`coach_turns`, `coach_feedback`, `assembly_proposals`, `chat_messages.validation_outcome`,
  `chat_eval_reports`) en **comptes seulement** : conseils demandés, refus du serveur par motif,
  indisponibilités, suggestions appliquées, écartées ou sans décision, par assistant et par étape ; étapes à
  revoir (au moins 3 conseils et 20 % de refus) ; part simulée (assistant fictif). Aucune saisie, aucun
  conseil, aucune donnée de projet ne sort de l'écran. Un refus du serveur est présenté comme une protection
  qui a fonctionné.
- **Rapport hebdomadaire** (`/projets/<p>/rapports`, module `reports`) : composé par la faucheuse du worker
  à partir du lundi 7 h, heure du premier environnement du projet, pour la semaine révolue (lundi à
  dimanche) ; enregistré tel quel dans `weekly_reports` (ajout seul, une ligne par projet et par semaine).
  Contenu : demandes créées, réussies et en échec (titres et liens), délai médian et étape la plus longue,
  parc (déploiements, services en échec, écarts, mises à jour), usage de l'accompagnement, gels de la
  semaine suivante et baux à échéance. L'aperçu de la semaine en cours n'enregistre ni n'envoie rien.
- Abonnement par personne et par projet (`report_subscriptions`, ajout seul, la dernière ligne fait foi) :
  signalement **dans Rackloom** (notification `weekly_report`, lien vers le rapport). Les droits sont relus
  à l'envoi : un rôle retiré arrête le rapport. L'**e-mail** est affiché « non disponible » et refusé
  (`channel_unavailable`) jusqu'aux canaux de notification de la vague 6.
- Accompagnement des deux écrans (suite `accompagnement-etapes@1.6.0`) ; contrat `import-linter` :
  `reports` n'importe ni exécutions, ni approbations, ni worker, ni secrets. Migration `0053` : tables
  `weekly_reports` et `report_subscriptions`, type de notification `weekly_report`, lecture de
  `coach_turns` et `coach_feedback` par le worker.

Décisions de la vague 6a :

- **Recherche globale** (`GET /search?q=`, palette ⌘K ou Ctrl K, bouton « Rechercher… » du menu et de la
  barre mobile) : projets, demandes (titre ou référence `CHG-`), machines actives et applications, **limités
  aux projets visibles** de la personne (l'administrateur de plateforme sans rôle projet n'y trouve aucune
  donnée projet, D7), six résultats par groupe, plus les pages du menu auxquelles elle a droit. Une phrase de
  trois mots ou plus propose « Composer ce besoin avec l'assistant » : la phrase préremplit le plan
  d'assemblage du projet choisi, rien n'est créé. Lecture seule, sans index plein texte (`pg_trgm` écarté :
  extension non garantie sur l'appliance).
- **Canaux de notification** (`/admin/notifications`, administrateur) : Microsoft Teams (webhook de
  workflow, carte adaptative), Slack (webhook entrant) et e-mail (relais SMTP **avec STARTTLS ou TLS
  implicite seulement**). Un canal est aussi une ligne `connectors` : le profil `production` refuse un canal
  simulé (`simulated_in_production`) comme tout connecteur simulé. L'adresse du webhook et le mot de passe
  SMTP sont des **secrets scellés** (`secret://channels/<canal>/…`, réauthentification exigée), jamais
  relus par l'interface ; seul l'hôte est affiché et inscrit aux destinations approuvées (HTTPS 443, ou
  `smtp` sur le port du relais) : la sortie passe par le relais de sortie de l'appliance comme les autres
  connecteurs. Bouton « Envoyer un essai ».
- **Diffusion par projet** (`/projets/<p>/notifications`, administrateur du projet ou opérateur) : règles
  canal → catégories (demandes à approuver, échecs, réussites, calendrier, parc, rapports), retirables,
  jamais supprimées. **E-mails personnels** (`/mes-notifications`) : chacun choisit ses catégories, l'adresse
  est celle du compte (masquée à l'écran). Le rapport hebdomadaire peut désormais partir par e-mail.
- **Envoi** : la faucheuse du worker lit le journal d'événements après un curseur (verrou consultatif),
  **relit les droits au moment de l'envoi** (compte actif, projet visible, rôle approbateur pour « à
  approuver »), dédoublonne par canal et destinataire, puis envoie **hors transaction** (invariant 15) avec
  cinq essais espacés (2, 4, 8, 16 min) ; un envoi bloqué plus de 10 minutes est repris. Un message ne porte
  que le titre, le projet et un lien vers Rackloom : aucun journal, aucune valeur technique, aucun secret, et
  la mention « ce message n'approuve rien » (invariant 12). Les textes venant des demandes sont échappés pour
  Teams et Slack (invariant 14). Un canal simulé est consigné « simulé » sans rien envoyer (invariant 26).
- Accompagnement des deux assistants (suite `accompagnement-etapes@1.7.0`) ; contrats `import-linter` :
  `search` n'importe ni exécutions, ni approbations, ni worker, ni secrets, ni chat, ni connecteurs ;
  `channels` n'importe ni exécutions, ni approbations, ni worker, ni chat, ni demandes, ni résolveur.
  Migration `0054` : tables `notification_channels`, `notification_routes`, `email_preferences` (ajout
  seul), `channel_deliveries`, `channel_cursor`, schéma `smtp` des destinations approuvées.
- Niveau de preuve : webhooks Teams et Slack **testés localement** avec un transport HTTP de test, e-mail
  **testé localement** avec un relais SMTP local à STARTTLS ; envoi vers les vrais services Microsoft,
  Slack ou un relais d'entreprise **non vérifié**.

Décisions de la vague 6b :

- **Inventaire et échéances** (`/admin/secrets` pour l'administrateur et l'auditeur global, `/projets/<p>/secrets`
  pour les personnes du projet) : chaque secret que Rackloom garde, avec son âge, son échéance et son état
  (à jour, à renouveler sous 14 jours, à renouveler), **jamais sa valeur ni sa référence**. Âge maximal de 30,
  60, 90 (défaut), 180 ou 365 jours, pour la plateforme ou par projet (`secret_policies`, ajout seul, motif).
  Le secret du client SSO, le jeton du serveur Ollama et les clés de l'appliance sont listés « non
  disponible » : ils se renouvellent depuis leur écran ou par la procédure de sauvegarde hors ligne.
- **Identifiants de connecteurs** (vCenter, annuaire LDAPS, Rudder, Ipnoria, canaux de notification) : le
  parcours guidé reprend F43 et le complète. Nouvelle valeur scellée (réauthentification), contrôle propre au
  type tant que le clair est en mémoire (adresse https d'un webhook ; sinon « vérification après la
  bascule »), bascule, vérification (essai du canal, test de l'annuaire), **retour à l'ancienne valeur**
  tant qu'elle n'est pas retirée (la candidate est alors effacée), puis retrait qui **efface** l'ancienne
  valeur une fois les jobs en cours terminés. La nouvelle destination d'un webhook est inscrite aux
  destinations approuvées à la bascule et l'ancienne rétablie au retour. Pendant un renouvellement, la
  saisie directe du secret d'un canal est refusée (`rotation_in_progress`).
- **Secrets d'applications et identifiants de comptes de service** : une nouvelle valeur est une **nouvelle
  version** à sa propre référence (`project_secret_versions`, ajout seul). Chaque livraison ou pose d'accès
  fige la version qu'elle emporte (`secret_versions`) et le résolveur l'inscrit dans le rendu, donc dans
  l'empreinte que l'approbation couvre (invariants 3, 9, 16). Un environnement en service garde sa valeur ;
  « Livrer la nouvelle valeur » ouvre **une demande ordinaire par environnement ou machine**, rendu
  recalculé, approuvée comme les autres ; un lieu bloqué (production simulée, demande en cours) est signalé,
  jamais contourné. Remplacer un secret depuis la fiche de l'application crée aussi une version : plus aucun
  écrasement de ce qui tourne. L'ancienne valeur ne se retire que lorsqu'aucun environnement ni aucune
  demande ne l'utilise (`in_use` sinon) ; son chiffré est écrasé et `secret_retirements` garde la trace.
- **Rappels** : la faucheuse du worker (au plus une fois par heure) prévient 14 jours avant l'échéance puis à
  l'échéance, une fois par échéance : les administrateurs de plateforme pour les connecteurs, le référent,
  les administrateurs et les opérateurs du projet (jamais une identité de service) pour les secrets du
  projet. Notification `secret_rotation` et catégorie de diffusion « Secrets à renouveler » (Teams, Slack,
  e-mail personnel). **Rien n'est renouvelé seul.**
- Accompagnement des deux assistants (`secrets`, `secrets_projet`, suite `accompagnement-etapes@1.8.0`) : le
  modèle ne reçoit ni valeur, ni référence, ni hôte ; seulement l'étape, le motif et des codes d'état.
  Contrat `import-linter` : `rotation` n'importe ni exécutions, ni approbations, ni worker, ni chat, ni coach.
- Niveau de preuve : **testé localement** (`test_adr0023_vague6b.py`, rappels sous le rôle `rackloom_worker`,
  e2e `123-rotation-secrets`) ; livraisons et poses d'accès **simulées** comme dans leurs vagues d'origine ;
  aucun fournisseur réel appelé.

Choix déjà pris pour les vagues suivantes : « mise à jour automatique » d'un conteneur signifie que Rackloom
**ouvre seul la demande de livraison** de la nouvelle empreinte ; l'approbation reste humaine (invariants 9,
11, 12). Le retour arrière en un clic prépare une demande de retour à la version précédente, approuvée comme
les autres (invariant 17 : aucun retour automatique).

## Conséquences

- Le modèle ne voit jamais l'inventaire, un secret ni un champ hors registre ; le registre est la liste
  blanche relue en revue de code, et le contrat `import-linter` interdit à `coach` d'importer inventaire,
  secrets, exécutions, approbations, connecteurs et worker.
- Ajouter un assistant impose d'ajouter son entrée au registre **et** à la suite, sinon la suite n'est plus
  chargée : l'oubli se voit au chargement, pas en production.
- Les tables `coach_turns` et `coach_feedback` grossissent avec l'usage ; elles ne contiennent que du besoin
  filtré et masqué.
- Niveau de preuve de la vague 1 : **testé localement** (`test_adr0023_coach.py`, e2e `115-accompagnement`)
  avec l'assistant fictif ; **non vérifié** avec un modèle Ollama réel.
- Niveau de preuve de la vague 2 : **testé localement** (`test_adr0023_vague2.py`, e2e
  `116-modeles-parcours-duplication`) ; les livraisons et machines de la cible restent soumises aux
  connecteurs du profil (simulés en démonstration, refusés en production).
- Niveau de preuve de la vague 3 : **testé localement** (`test_adr0023_vague3.py`, e2e
  `117-simulation-retour-arriere`).
- Niveau de preuve de la vague 4a : **testé localement** (`test_adr0023_vague4a.py`, e2e
  `118-calendrier-planification`) ; correctifs des campagnes ouvertes : **simulés**.
- Niveau de preuve de la vague 4b : **testé localement** (`test_adr0023_vague4b.py`, dont la faucheuse sous
  le rôle `rackloom_worker`, e2e `119-etat-mises-a-jour`) ; observations des conteneurs et livraisons :
  **simulées** ; lecture réelle de Docker et Traefik sur un hôte : **non vérifiée**.
- Niveau de preuve de la vague 5a : **testé localement** (`test_adr0023_vague5a.py`, e2e
  `120-tableau-delais-capacite`) ; inventaire de la plateforme : **simulé**.
- Niveau de preuve de la vague 5b : **testé localement** (`test_adr0023_vague5b.py`, dont la faucheuse sous
  le rôle `rackloom_worker`, e2e `121-qualite-ia-rapport`) ; statistiques avec l'assistant fictif
  (**simulé**) ; envoi par e-mail : **non disponible**.
