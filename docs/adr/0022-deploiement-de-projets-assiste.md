# ADR-0022 : déploiement de projets assisté par l'IA (cadrage, conteneurs, exposition, identités)

- Statut : **proposé** (Vincent peut l'amender). N'affaiblit aucun invariant : le modèle ne produit que du
  besoin (catégorie A), le résolveur reste seul à produire des valeurs techniques, l'approbation et
  `admission.check` restent les seules portes, et chaque nouveau domaine a un seul chemin d'écriture.
- Décideur : Vincent
- Liens : ADR-0008 (résolveur), ADR-0009 (templates et composants), ADR-0013 (relais), ADR-0018 (Ipnoria),
  F02, F06, F15, F35, F46, F50, F57, F59, AT01, AT03 ; invariants 1 à 3, 5, 12 à 14, 17, 21, 22, 24, 26.

## Contexte

Vincent demande (2026-12-11) de « travailler très sérieusement sur les moyens de déployer des projets par
l'IA : les suites de prompts pour créer les contextes, les questions à poser pour les déploiements », pour des
déploiements via CI, AWX et Scanoria, des VM vCenter, des conteneurs sur des serveurs Docker, avec des
utilisateurs Linux, des comptes de service, des projets GitHub, des déclarations Traefik et des reverse proxy.
Vingt propositions ont été rédigées ; Vincent a répondu « vas-y pour l'ensemble », en demandant que tout soit
présenté en tableaux, listes et assistants guidés, avec un instantané avant chaque modification.

## Décision

1. **Tout commence par le cadrage.** Un projet porte une *fiche de contexte* versionnée (finalité, type
   d'application, responsable et suppléant, dépendances, exposition souhaitée, données personnelles,
   criticité, sauvegarde, fenêtre d'intervention, date de fin). Elle ne contient que du besoin : une adresse
   IP, un VLAN ou un champ technique est refusé (`locked_field`, `unknown_field`).
2. **Instantané avant modification.** Toute modification d'un objet déclaratif de ce programme (fiche projet,
   puis applications, routes, accès) montre d'abord l'état courant figé (version, empreinte, date) et la
   comparaison avant / après ; la publication exige la version de l'instantané montré (`stale_snapshot` sinon)
   et conserve l'instantané avec la nouvelle version. Revenir en arrière crée une nouvelle version au contenu
   de l'ancienne : jamais de réécriture, jamais de retour automatique (invariant 17).
3. **Suites de prompts versionnées.** Les questions et leur accompagnement vivent dans `catalog/prompts/`,
   immuables une fois chargées, avec des scénarios d'évaluation rejoués au chargement (une suite qui échoue
   n'est pas chargée). Elles ne donnent aucun droit et ne créent aucun job.
4. **Questionnaire dérivé du template.** Les questions d'une demande viennent du contrat `inputs` du template
   et de la politique d'environnement ; seules celles dont la réponse manque sont posées. Une suggestion tirée
   de la fiche projet reste une suggestion, confirmée par l'humain.
5. **Grille « prêt à déployer ».** Calculée côté serveur par environnement. Indicative par défaut ; une
   politique d'environnement peut l'exiger (`rules.readiness.required`), et la soumission est alors refusée
   (`readiness_incomplete`) tant qu'un point bloquant manque.
6. **Traçabilité.** À la soumission, la version de la fiche, la grille et la suite en vigueur sont figées et
   liées à la demande. La vue de traçabilité met côte à côte ce que l'assistant a proposé et ce que l'humain a
   enregistré ; une proposition n'est jamais une décision (invariant 12).
7. **Nouveaux domaines, un seul chemin d'écriture chacun** (vagues suivantes, mêmes règles) :
   - hôtes Docker et applications conteneurisées : images par empreinte, fichier Compose généré côté serveur
     et posé par le runner Ansible ; aucun `compose.yaml` fourni par le demandeur ;
   - routes Traefik : provider *file* posé par Ansible, profils d'exposition versionnés qui imposent leurs
     middlewares ; nom DNS par Ipnoria (ADR-0018) ;
   - comptes Linux : déduits des niveaux d'accès et de l'annuaire, posés par un rôle Ansible versionné, avec
     certificats SSH courts (F15) ; comptes de service avec secret scellé révélé au seul worker ;
   - CI : jeton OIDC du fournisseur de CI échangé contre une identité de service limitée (F35) ; Scanoria en
     règle d'admission ; création de dépôt GitHub par un connecteur limité ;
   - AWX : **voie A** retenue par défaut (rôles importés dans `catalog/ansible/`, AWX ne configure plus les
     hôtes gérés par Rackloom). La voie B (connecteur AWX) exigerait un nouvel ADR.

## Vague 2 : applications conteneurisées (DP07, DP09, DP17, DP18, DP20)

- **Hôte d'applications** : template `docker-host` 1.0.0 (composants `docker` et `traefik` 1.0.0, rôles
  `rackloom.docker` et `rackloom.traefik`). Traefik tourne en conteneur, image épinglée par empreinte,
  fournisseur *file* seul : aucune lecture des étiquettes Docker, aucun accès au socket, tableau de bord
  désactivé. Chargé au statut `validated` : la publication reste un acte du publicateur.
- **Définition d'application** (besoin seulement, versionnée, instantané avant modification) : nom, image
  `registre/chemin[:étiquette]@sha256:…`, port d'écoute dans le conteneur, chemin de santé, exposition
  (aucune, interne, partenaires, Internet), taille, variables non secrètes, noms des secrets, données à
  conserver. Refus `locked_field` pour tout champ technique (`host_port`, `labels`, `privileged`,
  `network`…), pour un registre désigné par une adresse IP et pour une adresse IP dans une variable ;
  `secret_in_env` pour une variable dont le nom ressemble à un secret ; `image_not_pinned` sans empreinte.
- **Secrets d'application** : référence dérivée `secret://projects/<projet>/apps/<app>/<nom>`, valeur scellée
  par l'API (jamais relue ni réaffichée), remise au conteneur sous forme de fichier (`<NOM>_FILE`).
- **Rendu** (`resolver/containers.py`, fonction pure) : Compose (réseau du projet, réseau d'entrée `rl-edge`
  si exposée, volumes nommés, limites par taille, `cap_drop: ALL`, `no-new-privileges`, aucun port publié sur
  l'hôte) et route Traefik (hôte `{app}.{projet}.{domaine}`, sources autorisées, en-têtes, limitation de
  débit). Chaque valeur porte sa provenance. Blocages lisibles : registre non approuvé, exposition au-delà
  de la fiche, Internet non autorisé par la politique, réseaux partenaires absents, secret non scellé, hôte
  absent ou non prêt.
- **Profils d'exposition** : `catalog/exposure/<slug>/<version>/profile.yaml`, immuables une fois chargés ;
  le profil Internet exige l'autorisation explicite de la politique (`rules.exposure.public_allowed`).
- **Politique d'environnement** : `rules.containers.allowed_registries` et `rules.exposure` (Internet,
  réseaux partenaires, domaine), modifiés par l'administrateur réauthentifié avec motif (nouvelle version).
- **Livraison** : une demande `app_deploy` sur l'hôte. Le plan est le rendu canonique : son SHA-256 est
  l'empreinte approuvée ; le worker refuse d'exécuter si l'empreinte de la livraison, celle du job et celle
  du plan diffèrent (`render_mismatch`, invariant 16). La livraison fige l'instantané de ce qui tournait.
- **Retour N-1** : nouvelle livraison préremplie (`rollback_of`), même plan et même approbation.
- **Exécution simulée** (badge « Simulé ») tant qu'aucun hôte Docker de laboratoire n'est validé ; la
  production la refuse (`simulated_in_production`). **DNS : non disponible** tant que l'ADR-0018 n'est pas
  accepté.

## Vague 3 : accès Linux, comptes de service, conteneurs observés (DP10, DP11, DP12)

- **Déclaration d'accès par projet** (besoin seulement, versionnée, instantané avant modification, retour à
  une version antérieure par une nouvelle version) : qui (rôle du projet ou personne déjà membre), niveau
  (lecture, exploitation, administration) et environnements ; comptes de service par nom, usage, besoin d'un
  répertoire de données et d'un secret. Tout identifiant, UID, groupe, shell, règle sudo ou clé fourni est
  refusé (`locked_field`) ; une personne hors projet est refusée (`subject_unknown`). Sans environnement
  coché, un accès vaut partout **sauf en production**, qui se demande explicitement (invariant 4).
- **Rendu** (`resolver/accounts.py`, fonction pure) : l'identifiant vient de l'annuaire (`directory_login`)
  ou de la partie locale de l'e-mail ; UID déterministes (personnes 200000+, comptes de service 300000+) ;
  groupes `rl-<code>-read|operate|admin|svc` ; comptes de service `svc-<code>-<nom>` sans shell ni SSH ni
  sudo. Le niveau « exploitation » donne des commandes **exactes** (état, redémarrage et journal des services
  du template), jamais de joker ; « administration » exige `rules.linux_access.admin_allowed` dans la
  politique de l'environnement. Fichiers rendus : sudoers, configuration `sshd` par groupe (mot de passe et
  clés désactivés, principaux SSH seulement), un fichier de principaux par personne. Blocages lisibles :
  machine absente, identifiant invalide, réservé ou en collision, UID en collision, administration non
  autorisée, secret de compte de service non scellé.
- **Aucune suppression** (invariant 17) : une personne qui n'a plus d'accès voit son compte **verrouillé**
  (groupes, sudo et principaux retirés, données conservées).
- **Secrets des comptes de service** : référence `secret://projects/<projet>/service-accounts/<nom>`, valeur
  scellée par l'API, jamais relue ni réaffichée.
- **Application** : une demande `access_apply` par machine, qui fige l'instantané de ce qui y est posé et le
  rendu. Le plan est le rendu canonique ; le worker refuse d'exécuter si les empreintes de l'application, du
  job et du plan diffèrent (`render_mismatch`). Exécution **simulée** (badge « Simulé ») ; la production la
  refuse (`simulated_in_production`). **Certificats SSH des personnes : non disponibles** tant qu'une
  autorité de certification d'entreprise n'est pas choisie.
- **Conteneurs observés** (DP10) : un job de lecture `app_observe` compare ce qui tourne (conteneur, image,
  nom d'hôte, redémarrages, santé) à la livraison en service : conforme, écart, ancien, jamais lu. Une
  lecture ne corrige rien ; un écart se règle par une nouvelle livraison approuvée. Lecture **simulée** tant
  qu'aucun hôte Docker de laboratoire n'est validé.

## Vague 4a : CI sans secret long et porte de qualité (DP13, DP16)

- **Émetteurs OIDC de CI** (administrateur réauthentifié, motif, versions immuables, instantané avant
  modification) : URL d'émetteur https, audience, noms des revendications (dépôt, référence, commit,
  pipeline ; modèles GitHub Actions et GitLab CI) et **clés publiques seulement** (`private_key_refused`
  sinon). Récupération automatique des clés : **non disponible** ; une rotation se fait par une nouvelle
  version, comparée clé par clé.
- **Confiance CI du projet** (besoin seulement, versionnée, retour à une version) : dépôt, références
  exactes ou famille d'étiquettes (`refs/tags/v*`, jamais toutes les branches), applications et
  environnements cochés explicitement ; la production n'y est jamais implicite.
- **Échange** (`POST /ci/oidc/exchange`, sans cookie) : signature vérifiée par les clés déclarées, émetteur,
  audience, durée de vie au plus une heure, `jti` à usage unique, dépôt et référence confrontés à la
  confiance publiée. Tout refus répond le même 401 `ci_token_refused` ; le motif précis est consigné et
  visible des membres du projet. Une session réussie dure 15 minutes et ne vaut que sur la route de
  livraison.
- **Livraison proposée** (`POST /ci/apps/<app>/deliveries`) : la CI ne fournit que l'image (épinglée) et
  l'environnement ; tout autre champ est refusé (`locked_field`). Une nouvelle image crée une version de
  l'application (auteur « CI (projet) », motif `CI dépôt@référence (commit)`), puis une demande de
  livraison soumise. L'approbation reste humaine (invariant 12) : une session CI n'atteint aucune autre
  route.
- **Porte de qualité** : une source d'analyse (Scanoria) dépose un verdict par empreinte d'image avec un
  jeton dédié (montré une fois, révocable) ; le verdict est une donnée non fiable (schéma strict, sans
  URL). La politique de l'environnement peut l'exiger (`rules.quality_gate` : critiques et hautes
  admises, âge maximal) ; l'aperçu de livraison bloque avec un motif lisible et la règle d'admission
  **R150** (`builtin@11`) le revérifie au démarrage du job (invariant 10). Un verdict simulé est refusé en
  production. Adaptateur Scanoria : **non vérifié** (contrat Rackloom documenté sur l'écran).

## Vague 4b : lecture du dépôt et dépôts GitHub standardisés (DP03, DP14)

- **Lecture du dépôt** (`/projets/<slug>/depot`) : des analyseurs déterministes (`repoprofile/analyzers.py`,
  aucun modèle) lisent au plus dix fichiers collés de la liste fermée (Dockerfile, Compose, `.env.example`,
  `package.json`, `pyproject.toml`, `requirements.txt`, `go.mod`) et en tirent des faits avec leur source
  (fichier et ligne) : port, sonde de santé, variables, secrets attendus (par le nom), volumes, nature de
  l'application, dépendances. Un fichier de valeurs (`.env`, `*.pem`) est refusé
  (`secret_file_refused`) ; aucune valeur de variable n'est lue ; seul le nom, la taille et l'empreinte de
  chaque fichier sont conservés. Un port publié, le mode privilégié, `network_mode: host`, des capacités
  ajoutées ou le socket du moteur sont montrés comme refusés, jamais repris. La personne coche les faits ;
  la reprise préremplit l'assistant habituel de l'application ou de la fiche, qui garde l'instantané et
  la comparaison avant publication. La lecture directe sur GitHub est **non disponible**.
- **Organisations GitHub autorisées** (administrateur réauthentifié, motif, versions immuables,
  instantané) et **gabarits de dépôt** versionnés dans `catalog/repos/` (immuables, visibilité privée ou
  interne seulement, branche protégée, revue obligatoire, contrôles requis, ni poussée forcée ni
  suppression). Gabarit livré : `app-conteneur` 1.0.0 (pipeline GitHub Actions sans secret long qui
  construit l'image, l'analyse et la propose par l'échange OIDC de la vague 4a).
- **Dossier de dépôts du projet** (`/projets/<slug>/depots`, besoin seulement : nom, organisation
  autorisée, gabarit, application, environnement de livraison ; tout réglage technique est refusé par
  `locked_field`) : assistant en trois étapes, instantané avant modification, comparaison et retour à une
  version. Le rendu (`resolver/repos.py`, fonction pure) donne les réglages, les fichiers et chaque valeur
  avec sa provenance (gabarit, fiche projet, politique de l'environnement, émetteur OIDC, réglages de
  l'appliance), ou des blocages lisibles (organisation retirée, fiche absente, registre ou émetteur
  manquant). La confiance CI manquante se déclare en un clic, préremplie dans l'assistant de la vague 4a.
  Le dossier rendu se télécharge en archive reproductible.
- **Création et réglage sur GitHub : non disponibles.** Ils attendent la définition de l'accès de
  l'appliance à GitHub (GitHub App limitée à la création et au réglage des dépôts, choix à confirmer par
  Vincent) ; ils passeront alors par une demande approuvée.

## Vague 5 : plan d'assemblage depuis une phrase (DP06) et import de rôles AWX (DP15, voie A)

- **Plan d'assemblage** (`/projets/<slug>/assemblage`) : une phrase devient un plan ordonné d'éléments de
  besoin (fiche, hôte d'applications, application, compte de service, nom interne, dépôt, confiance CI,
  demande de conception hors catalogue). L'assistant (fictif et marqué « Simulé » hors Ollama) ne produit
  qu'un brouillon ; le serveur le revalide comme une saisie (`assembly.validate_plan` : schéma fermé par type
  d'élément, `locked_field` pour tout champ technique, `technical_value` pour une valeur technique glissée
  dans un champ de besoin, `production_not_requested` si la production n'est pas confirmée élément par
  élément). Chaque proposition est consignée, retenue ou refusée, jamais appliquée.
- La personne relit les éléments dans un tableau éditable, compare avec l'instantané du plan en vigueur
  et publie une version (motif, empreinte, retour à une version qui crée une nouvelle version). **Publier ne
  crée rien.** Chaque ligne du plan en vigueur montre son état réel (en place, à faire, bloqué, non
  disponible, à concevoir) et ouvre l'assistant habituel, prérempli (fiche, demande d'hôte
  d'applications, application, compte de service, dépôt, confiance CI), qui garde sa propre comparaison et
  son approbation. Le nom interne reste **non disponible** tant que l'ADR-0018 n'est pas accepté ; l'hôte
  d'applications est bloqué tant que le template `docker-host` n'est pas publié.
- **Import de rôles AWX, voie A** (`/admin/import-awx`, auteur de templates) : les fichiers d'un rôle
  collés (ou un export de démonstration « Simulé ») sont lus sans exécution par des analyseurs
  déterministes (`awximport/analyzers.py`). Chiffré Vault, clé privée, binaire : refusés avant lecture.
  Chaque constat cite fichier et ligne ; sont bloquants notamment un playbook au lieu d'un rôle, une
  dépendance de rôle, une variable `ansible_*`, un secret en clair, la vérification de clé d'hôte SSH ou
  TLS désactivée, une délégation, `raw`/`script`/`expect`, un téléchargement exécuté. Les variables
  qu'AWX fournissait deviennent des paramètres bornés (`rackloom_params`), les autres restent fixes ; le
  rôle d'origine est conservé tel quel (`tasks/awx-main.yml`) derrière un contrôle des paramètres.
- Le dossier rendu (composant, contrat du rôle, rapport `IMPORT.md`) se télécharge en archive
  reproductible et entre au catalogue **par le dépôt** (revue), puis `rackloom catalog load` et une
  publication distincte : **la publication directe n'est pas disponible** (invariants 5 et 6). L'historique
  garde noms, tailles, empreintes, constats et choix, jamais le contenu. L'administrateur lit l'historique
  et le **périmètre à retirer d'AWX** (groupe d'inventaire `geres_par_rackloom`) pour qu'une machine gérée
  n'ait qu'un chemin d'écriture. La lecture directe dans AWX (voie B) est **non disponible** : elle exige
  un nouvel ADR.

## Choix pris par défaut, à confirmer par Vincent

| Question | Choix par défaut | Pourquoi |
|---|---|---|
| AWX | Voie A : import des rôles dans le catalogue | Un seul chemin d'écriture, empreintes dans le dossier d'exécution |
| Reverse proxy cible | Traefik, provider *file* posé par Ansible | Pas de labels Docker modifiables par l'application |
| Hôte Docker partagé entre projets | Non | Le périmètre d'un projet reste étanche (invariant 8) |
| GitHub App | Création de dépôts et réglages seulement, installation par dépôt ensuite | Fuite bornée |
| Grille « prêt à déployer » | Indicative partout, exigeable par environnement | Aucun parcours existant n'est bloqué sans décision |

## Conséquences

- L'assistant ne redemande plus ce que la fiche dit déjà ; l'approbateur voit d'où vient chaque valeur.
- Trois tables en ajout seul (`project_context_versions`, `prompt_suites`, `intake_traces`) ; `catalog load`
  charge aussi `catalog/prompts`.
- Niveau de preuve de la vague 1 : **testé localement** (PostgreSQL éphémère, assistant fictif SIMULÉ,
  parcours Playwright). Aucun modèle réel ni aucun déploiement externe.
- Vague 2 : quatre tables (`exposure_profiles`, `project_apps`, `app_versions` en ajout seul ;
  `app_releases`), un type de demande (`app_deploy`) et de job (`app_deploy`). Niveau de preuve : rendu,
  validation, plan, approbation et retour **testés localement** ; exécution sur l'hôte **simulée** ; rôles
  Docker et Traefik **non vérifiés** en laboratoire (paquets absents du dépôt local des nœuds de labo).
- Vague 3 : trois tables (`project_access_versions` et `app_observations` en ajout seul ; `access_applies`),
  un type de demande (`access_apply`) et deux types de job (`access_apply`, `app_observe`). Niveau de
  preuve : déclaration, rendu, blocages, plan, approbation, verrouillage et observation **testés
  localement** ; pose sur la machine et lecture des conteneurs **simulées** ; certificats SSH des personnes
  **non disponibles**.
- Vague 4a : six tables (`ci_issuers`, `ci_issuer_versions`, `project_ci_versions`, `ci_attempts`,
  `quality_verdicts` en ajout seul ; `ci_sessions`, `quality_sources`), une règle d'admission (R150,
  `builtin@11`). Niveau de preuve : **testé localement** avec un émetteur OIDC de test (clé générée à la
  volée) ; aucun fournisseur de CI ni aucune source d'analyse réels.
- Vague 4b : quatre tables en ajout seul (`repo_profiles`, `repo_templates`, `github_settings_versions`,
  `project_repo_versions`) ; `catalog load` charge aussi `catalog/repos`. Niveau de preuve : analyseurs,
  suggestions, dossier, rendu, archive et confiance préremplie **testés localement** ; lecture et création
  sur GitHub **non disponibles** ; actions du pipeline référencées par étiquette de version, non épinglées
  par empreinte et **non vérifiées** sur un vrai dépôt.
- Vague 5 : trois tables en ajout seul (`assembly_proposals`, `project_assembly_versions`, `awx_imports`).
  Niveau de preuve : validation du plan, propositions fictives et leurs refus, états, préremplissages,
  analyse AWX, rendu, archive et périmètre **testés localement** ; aucun modèle réel ; aucun AWX réel ;
  rôles importés **non vérifiés** sur une machine de laboratoire.

## Alternatives écartées

- **Laisser le modèle remplir la fiche seul** : le modèle propose, l'humain valide champ par champ.
- **Modifier la fiche en place** : on perdrait l'état remplacé ; la comparaison avant publication serait invérifiable.
- **Rendre la grille bloquante partout dès maintenant** : changerait des parcours existants sans décision de Vincent.
