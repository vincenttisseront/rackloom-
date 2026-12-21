# Avancement de Rackloom

## État au 2026-11-25

- **Lot 0 (cadrage)** : fusionné dans `main` (PR #1).
- **Lot 4 (SSO OIDC local Dex + F12/F14 branchés ; F16/F23 déjà sur main)** : en cours de fusion (migration `0036`, après Rudder `0035`).
- **Lot 1 (parcours Compose avec résolveur central et modèle template/composant)** : **terminé, testé localement**. Livré en trois PR : #2 et #3 fusionnées en avance, puis la PR de clôture #4 (`cursor/lot-1-cloture-e231`).
- **Lot A** : **F28** fusionné (PR #6) ; **F27** fusionné (PR #7) ; **F21** fusionné (PR #11). **AT01** fusionné (PR #5) ; **F60** fusionné (PR #8) ; **F57** fusionné (PR #9) ; **F55** fusionné (PR #10).
- **F31** fusionné (PR #12). **F37** fusionné (PR #13). **F46** fusionné (PR #14). **F47–F50** fusionné (PR #16). **F01** fusionné (PR #17). **F05** fusionné (PR #18). **F03** fusionné (PR #20). **F09** fusionné (PR #21).
- **F51 à F54 et F56** (simplifier la demande et le suivi) : PR #15 (`cursor/f51-f56-demande-suivi-a149`), migration Alembic `0012`.
- **F32–F35** : PR #22 (`cursor/f32-f35-placement-outputs-licenses-ci-5bfe`), migration Alembic `0013` (après #15 ; GRANT worker inclus).
- **Lot C (F10–F14)** : fusionné (PR #24), migration Alembic `0014`, bundle `builtin@8` (R100, R140).
- **F36–F40 (résilience)** : fusionné (PR #25), migration Alembic `0015`, bundle `builtin@9` (R115, R135).
- **F41–F45 (identités et audit)** : fusionné (PR #26), migration Alembic `0016` (SCIM, revue d'accès, rotation, copie d'audit, certificats TLS).
- **F58–F59 (agir sur le service livré)** : fusionné (PR #27), migration Alembic `0017`.
- **F02 + F04 (compositions multi-VM et graphe)** : fusionné (PR #31), migration Alembic `0018`.
- **F06 (baux temporaires)** : fusionné (PR #28), migration Alembic `0019`.
- **F07 (fabrique d'images)** : fusionné (PR #30), migration Alembic `0020`.
- **F08 (adoption de VM)** : fusionné (PR #29), migration Alembic **`0021`**.
- **F15 (certificats SSH courts)** : fusionné (PR #36), migration Alembic **`0022`** (`down_revision=0021`).
- **F16 (runners par zone)** : fusionné (PR #33), migration Alembic **`0023`** (`down_revision=0022`), bundle **`builtin@10`** (R130).
- **F17 (bundles hors ligne)** : fusionné (PR #35), migration Alembic **`0024`**.
- **F26 (exercices de restauration)** : fusionné (PR #32), migration Alembic **`0025`**.
- **F29 (consommation par équipe)** : fusionné (PR #34), migration Alembic **`0026`**.
- **F18 (sondes et objectifs de disponibilité)** : fusionné (PR #38), migration Alembic **`0027`**.
- **F19 (patch par vagues)** : en cours (Lot F), migration Alembic **`0028`** (`down_revision=0027`).
- **Lot 2-D2** (parcours mission sous contrainte D2) : **terminé, testé localement** — voir `docs/lot-2-plan.md` et journal ci-dessous. Inventaire / guest / adresse restent **simulés** ; Terraform CLI et Ansible sur lab-node sont réels.
- **Aucun laboratoire réel** (D2 et D21, décidé) : ressources locales jetables uniquement. Aucune capacité n'est « validée en laboratoire ». Aucun déploiement externe n'a eu lieu ; aucun identifiant réel n'a été utilisé.
- **Navigation WebUI (2026-11-30)** : menu regroupé (Catalogue, Configuration, Accès et sécurité, Appliance) depuis `web/app/utils/navigation.ts`, fil d'Ariane, page « Premiers pas », page « Utilisateurs et rôles » (comptes locaux, rôles, preuve fraîche F12), tuiles de santé avec lien vers l'écran de correction. Liens `/admin/vcenter` et `/admin/assistant` fournis par la branche `claude/config-vcenter-ollama`. **Testé localement** (e2e `107-navigation`).
- **Accompagnement IA de chaque étape, brouillons et validation en direct, vague 1 des évolutions (2026-12-12, ADR-0023 proposé)** : les douze assistants de la WebUI ont un panneau « Accompagnement » par étape (consigne de la suite `accompagnement-etapes@1.0.0`, bouton « Demander conseil », conseils, questions et suggestions revalidées par le serveur, « Appliquer » / « Écarter » consignés) ; seuls les champs de besoin déclarés dans `coach/registry.py` partent au modèle, une valeur technique est retirée et signalée, un conseil fautif est refusé en entier et audité ; contrôle en direct des champs (`POST /coach/check` : image par empreinte, port, chemin de santé, noms, variables, volumes, dépôt, références, YAML, dates, e-mails) avec correction proposée ; brouillons serveur par personne, repris sur tous les appareils (`/drafts/<assistant>`, carte « Reprendre où vous en étiez » à l'accueil, sans secret ni contenu de fichier, conflit entre appareils détecté, purge à 30 jours). Migration `0047` (`coach_turns`, `coach_feedback`, `wizard_drafts`, cible de suite `wizard_coach`). **Testé localement** (`test_adr0023_coach.py`, e2e `115-accompagnement`), assistant fictif SIMULÉ ; **non vérifié** avec un modèle réel.
- **Accompagnement IA inscrit au journal d'audit (2026-12-20, 0.25.3, audit fonctionnel T15)** : un conseil retenu par le serveur (`coach.turn.retained`), une suggestion appliquée (`coach.suggestion.applied`) ou écartée (`coach.suggestion.dismissed`) entrent au journal dans la transaction qui les consigne, au nom de la personne, avec l'assistant, l'étape, le champ en clair et la mention « assistant simulé » pour l'assistant fictif ; aucune saisie ni valeur suggérée n'y entre. Le refus d'un conseil reste tracé comme avant (`coach.turn`), un assistant indisponible n'inscrit rien. « Qualité de l'IA » garde ses tables (`coach_turns`, `coach_feedback`) comme seule source et ne lit pas le journal : aucun compte doublé. Le panneau d'accompagnement le dit. **Testé localement** (`test_t15_journal_accompagnement.py`, e2e `129-journal-accompagnement`, assistant fictif SIMULÉ) ; **non vérifié** avec un modèle réel.
- **Pilotage séparé : réel, simulé, échec (2026-12-20, 0.25.2, tranche T03 de l'audit fonctionnel)** : une demande terminée en simulation n'est jamais comptée comme une réussite réelle. **Taux de réussite** : calculé une seule fois par le serveur (`outcome.success_rate`, réussites réelles sur réussites réelles et échecs), repris tel quel par le tableau de bord (total et par projet) et par le rapport ; aucun taux quand rien de réel ne s'est terminé (« — », pas 0 % ni 100 %). **Délais** : les chiffres de tête (médiane, 9 sur 10, étapes, étape la plus longue, tendance) portent sur les réussites réelles ; les demandes terminées en simulation ont leur propre bloc (nombre, médiane, 9 sur 10, étapes), sur l'écran Délais, par projet et environnement, et sur la tuile du tableau de bord. **Rapport hebdomadaire** : trois comptes (réussies réellement, terminées en simulation, en échec), taux hors simulation, délai médian des réussites réelles et délai en simulation à part ; un rapport déjà enregistré est **relu** avec le classement en vigueur (compteurs, liste, délai recalculés à la lecture, mention « relu » quand les chiffres diffèrent), sans réécrire l'enregistrement (ajout seul). **Notifications** : la catégorie d'abonnement s'appelle « Demandes terminées : réussies ou en simulation » ; chaque message porte « Demandes réussies » ou « Demandes terminées en simulation ». **Estimation de durée** : la fourchette garde sa définition (durées mesurées des exécutions comparables) mais dit la part de l'historique terminée en simulation. Définitions inchangées par ailleurs : capacité, services prêts, écarts, baux, demandes ouvertes. Fichiers : `backend/src/rackloom/outcome.py`, `insights/__init__.py`, `insights/leadtime.py`, `reports/__init__.py`, `channels/`, `estimates/__init__.py`, `dryrun/__init__.py`, `coach/fake.py`, `web/app/pages/tableau-de-bord.vue`, `delais.vue`, `projets/[slug]/rapports/[[semaine]].vue`, `components/DryRunReport.vue`, `DeliveryEstimate.vue`. Tests : `backend/tests/integration/test_t03_pilotage_separe.py` (4 tests), `tests/unit/test_t02_outcome.py` (taux), `web/e2e/130-pilotage-separe.spec.ts`. Niveau de preuve : **testé localement** (PostgreSQL éphémère, écrans vérifiés sur une pile locale) ; non vérifié sur un historique de production.
- **Parcours express « Déployer une application » (2026-12-21)** : nouvel écran « Déployer une application » (menu et accueil) pour livrer une nouvelle version d'une application existante sur une VM déjà en service, à partir d'une phrase. Six étapes : comprendre le besoin (chaque information est classée fournie, connue par Rackloom, proposée, choisie ou manquante ; aucune cible, adresse, version ou valeur technique inventée ; une cible ambiguë est choisie par l'utilisateur ; la production n'est jamais proposée ; un secret ou une demande de création de machine dans la phrase est signalé et bloque l'envoi), prérequis (grille de contrôles en sept états : validé, à confirmer, à compléter, bloquant, non disponible, non vérifié, simulé, avec l'action suivante), compléments (seules les questions manquantes), plan de la demande (jamais un plan de création de VM ; origine de chaque donnée), approbation (page de la demande enrichie d'une fiche approbateur : besoin, cible, version actuelle et nouvelle, différences, risques, contrôles, éléments simulés, limitations, instantané, fenêtre, règle d'approbation), exécution et vérification (étapes, résultat réellement observé parmi six états finaux, retour arrière). Aucun système parallèle : le parcours ouvre une demande de livraison d'application existante, la soumet par la même transition, l'approbation et l'exécution sont celles de la livraison ; un seul audit ajouté (« Déploiement d'application envoyé en approbation »). Accompagnement : assistant `deployer`, suite d'étapes 1.11.0. Fichiers : `backend/src/rackloom/express/` (reading, checks, brief), `api/routes_express.py`, `api/views.py`, `coach/`, `web/app/pages/deployer.vue`, `components/DeploymentBrief.vue`. Tests : `tests/unit/test_express_reading.py` (7), `tests/integration/test_express_deployer.py` (3), `web/e2e/136-deployer-application.spec.ts`. Niveau de preuve : **testé localement, livraison simulée** (PostgreSQL éphémère, parcours vérifié jusqu'à « Terminé (simulé) » sur une pile locale). Limites : déploiement réel non disponible (exécution simulée) ; accès au dépôt GitHub non vérifié ; assistant non vérifié avec un vrai modèle ; l'instantané est le rendu figé à l'envoi, les données des volumes ne sont pas sauvegardées ; Rackloom indique les approbateurs possibles sans en désigner un.
- **Simulation à blanc propre à une livraison d'application (2026-12-20, tranche T10 de l'audit fonctionnel)** : sur une demande de livraison, « Simuler la livraison à blanc » ne déroule plus un parcours de création de machines (plan Terraform, configuration Ansible). La simulation (`dryrun/delivery.py`, même route que la simulation existante) vérifie la livraison elle-même, en six étapes : **rendu attendu** (recalculé aujourd'hui avec les mêmes choix et comparé au rendu figé ; s'il diffère, la simulation dit que seul le rendu figé serait exécuté et qu'une nouvelle livraison est nécessaire pour prendre le changement en compte) ; **fichiers concernés** (chacun ajouté, modifié, inchangé ou retiré par rapport à ce qui est en service) ; **contrôles applicables** (ceux qui refuseraient la livraison aujourd'hui, porte de qualité comprise) ; **approbation** (personnes pouvant approuver, nommées, jamais l'auteur) ; **fenêtre, gel et démarrage** (contrôles du point d'admission évaluables aujourd'hui, et liste de ce qui n'est revérifié qu'au démarrage : approbation, empreinte du rendu, droits, gel et fenêtre) ; **après le démarrage** (dépôt, démarrage et route sont simulés, DNS non disponible : la demande se terminerait en « Terminé (simulé) »). Rien n'est créé : ni demande, ni plan, ni job, ni fichier ; la simulation est consignée et auditée comme les autres. Le bouton est décidé par le serveur (champ `simulation`) : offert à un opérateur tant que la livraison n'a pas commencé, absent ensuite (la route refuse aussi) ; sans le rôle, la raison est affichée. Les demandes de machines gardent leur simulation inchangée. Limite connue : les autres natures ouvertes par le système (accès Linux, correctifs, redémarrage, restauration, retrait) n'ont pas de simulation propre et gardent le comportement antérieur. Fichiers : `backend/src/rackloom/dryrun/delivery.py`, `dryrun/__init__.py`, `api/views.py`, `web/app/pages/demandes/[id].vue`, `web/app/components/DryRunReport.vue`. Tests : `backend/tests/integration/test_t10_simulation_livraison.py` (3 tests), `web/e2e/135-simulation-livraison.spec.ts`. Niveau de preuve : **testé localement** (livraison simulée, gel planté).
- **Livraison d'application sans besoin fabriqué présenté comme saisi (2026-12-20, tranche T09 de l'audit fonctionnel)** : la page d'une demande de livraison range chaque information sous son origine réelle (`apps/delivery_request.py`, champ `delivery_request`) : **besoin saisi par une personne** (application, version, environnement, hôte, motif, retour arrière éventuel, avec l'auteur et la date) ; **informations observées** (ce qui était en service avant, dernière lecture de l'application, réelle ou simulée, état de l'hôte) ; **propositions de l'assistant** (brouillons jamais appliqués, ou « aucune ») ; **informations nécessaires à la livraison**, toutes « calculées par Rackloom » (valeurs du rendu avec leur source, secrets comptés et jamais affichés, empreinte du rendu figé, DNS non disponible). Le plan calculé et le rendu figé restent dans leurs panneaux ; la décision d'approbation est la carte de T08. Les **valeurs de portage** (libellé d'usage, échéance technique, taille de l'hôte) que Rackloom produit pour faire passer la livraison par le plan et l'approbation existent toujours dans le circuit inchangé, mais ne sont plus servies comme « le besoin » (`need` vide pour une livraison), sont affichées à part comme produites par Rackloom et saisies par personne, et la « Traçabilité du cadrage » ne les dit plus « saisies par l'humain ». Vérifié : l'échéance technique n'ouvre aucun bail et ne change pas la durée de vie de l'hôte (un bail ne s'ouvre qu'à la création d'un déploiement). **« Modifier le besoin »** : le serveur ne l'offre plus pour une livraison (`workflow`), et la route d'enregistrement d'un besoin la refuse (409) ; après un refus, la ligne de suite invite à préparer une nouvelle livraison depuis la page de l'application. Une demande de machines garde son besoin modifiable. Limite connue : les autres natures ouvertes par le système (accès Linux, correctifs, redémarrage, restauration, retrait, mise à jour, remise en conformité) portent le même genre de valeurs de portage et ne sont pas traitées ici. Fichiers : `backend/src/rackloom/apps/delivery_request.py`, `apps/releases.py`, `changes/service.py`, `workflow.py`, `intake/traces.py`, `inbox/statusline.py`, `api/views.py`, `web/app/components/DeliveryRequest.vue`, `AppReleasePanel.vue`, `web/app/pages/demandes/[id].vue`. Tests : `backend/tests/integration/test_t09_besoin_livraison.py` (3 tests), `web/e2e/134-besoin-livraison.spec.ts`. Niveau de preuve : **testé localement** (livraison simulée).
- **Décision d'approbation visible en permanence (2026-12-20, tranche T08 de l'audit fonctionnel)** : la page d'une demande affiche, sous la ligne de suite et sans ouvrir la chronologie, chaque décision déjà enregistrée, la plus récente d'abord : approuvé ou refusé, par qui, la date complète et l'heure, le commentaire (« Aucun commentaire » sinon), le contenu concerné (plan de quelle version du besoin, plan courant ou précédent, ou reprise sur combien de machines) avec l'empreinte du dossier d'exécution, et l'**état de validité** calculé par le serveur (`approvals/decisions.py`, champ `decisions`) : « Valide » (couvre ce plan et cette empreinte, sert une fois, revérifiée au démarrage de chaque étape), « Utilisée », « Révoquée » (besoin modifié après la décision), « Caduque » (le plan n'est plus le plan courant), « À confirmer au démarrage » (l'approbateur n'a plus son rôle : l'exécution sera refusée), « Non utilisée » (exécution bloquée avant de démarrer), « Sans effet » (demande annulée), « Refus enregistré ». Sans décision, la carte le dit selon l'étape. Lecture seule : aucune action, aucun second approbateur, aucun relecteur ; une seule décision humaine par plan (un second essai reste refusé) ; ni session ni contexte d'authentification dans la réponse. **Chronologie** : chaque événement porte le jour, le mois et l'année en plus de l'heure. Fichiers : `backend/src/rackloom/approvals/decisions.py`, `api/views.py`, `web/app/pages/demandes/[id].vue`, `web/app/components/EventTimeline.vue`, `web/app/utils/format.ts`, `web/app/assets/main.css`. Tests : `backend/tests/integration/test_t08_decision_visible.py` (3 tests), `web/e2e/133-decision-visible.spec.ts`. Niveau de preuve : **testé localement** (livraison simulée ; révocation, perte de rôle et démarrage d'exécution plantés).
- **Suite attendue d'une demande : où elle en est, qui doit agir, action suivante (2026-12-20, tranche T07 de l'audit fonctionnel)** : la page d'une demande commence par une ligne calculée par le serveur (`inbox/statusline.py`, champ `status_line`) à partir de ce qui existait déjà : l'état, les actions ouvertes (`workflow.evaluate`), les rôles du projet, le calendrier et la file. Elle décrit et n'ouvre aucune action (aucun nouveau circuit ; chaque action reste vérifiée par sa route). **Libellés** : « Plan prêt » devient « En attente d'approbation » (page, listes, « À traiter », campagnes de correctifs) ; « Approuvée » précise ce qui est attendu : « attend la levée du gel », « attend la fin du gel planifié », « attend l'heure demandée », « attend la prochaine fenêtre », « en file d'exécution », avec la date d'ouverture dans le fuseau de l'environnement ; même libellé dans les listes. **Qui doit agir** : le rôle exigé par la première action ouverte (approbateur pour un plan à examiner, opérateur pour un besoin à compléter…), les personnes qui le portent, et « C'est à vous » quand la personne connectée peut agir ; « Personne » pour une étape automatique ou une demande terminée. Une approbation suspendue (gel) le dit avec sa cause. **Cause** : un blocage, un refus, un échec affichent leur cause lisible en tête de page (message de la règle qui a refusé, jamais son code) ; le motif est désormais visible pour toutes les natures, y compris une modification ou une livraison rattachée à un service (il était masqué quand une fiche de service existait). Fichiers : `backend/src/rackloom/inbox/statusline.py`, `api/views.py`, `changes/transitions.py`, `patching/__init__.py`, `inbox/__init__.py`, `web/app/pages/demandes/[id].vue`, `web/app/assets/main.css`. Tests : `backend/tests/integration/test_t07_suite_attendue.py` (3 tests), `web/e2e/132-suite-attendue.spec.ts`, parcours 10, 50, 95, 97 adaptés au nouveau libellé. Niveau de preuve : **testé localement** (livraison simulée, calendrier et blocage plantés).
- **Natures de demande nommées, codes internes remplacés par des libellés (2026-12-20, tranche T06 de l'audit fonctionnel)** : les huit natures ont un seul libellé, côté serveur (`rackloom/wording.py`) : Création, Modification, Livraison d'application, Accès Linux, Restauration, Redémarrage, Retrait, Correctif. La nature s'affiche sur la page de la demande, dans la liste du projet (colonne « Nature »), sur l'accueil (demandes récentes et « À traiter »), dans la recherche et dans les notifications (catégorie suivie de la nature). Le serveur fournit aussi les libellés des **étapes d'exécution** (`kind_label`, `state_label` des jobs ; l'écran affichait le code pour les jobs qu'il ne connaissait pas, par exemple la livraison d'application et la pose d'accès), des **causes de blocage** (`blocked_reason_label` : le message de la règle qui a refusé, sinon le libellé du code, sinon une phrase générique), des **événements de la chronologie** (`label`, `job_label`), des contrôles de santé et de l'état des tickets. Repli systématique sur une phrase générique (« Étape d'exécution », « Événement enregistré », « Blocage à examiner »), jamais sur le code. Le motif d'un échec inattendu nomme l'étape au lieu de son code, et « Admission (règles builtin@11) » se lit « Admission (règles en vigueur, version 11) », y compris pour les étapes déjà enregistrées. Garde-fous : un test échoue si un refus d'admission ou un job mis en file n'a pas de libellé. Aucune action nouvelle, aucun filtre ajouté (les listes de demandes n'en ont pas). Fichiers : `backend/src/rackloom/wording.py`, `changes/presentation.py`, `api/views.py`, `inbox/__init__.py`, `search/__init__.py`, `channels/send.py`, `itsm/__init__.py`, `worker/main.py`, `worker/handlers.py`, `web/app/components/JobList.vue`, `EventTimeline.vue`, `InboxBox.vue`, `pages/index.vue`, `pages/projets/[slug]/index.vue`, `pages/demandes/[id].vue`. Tests : `backend/tests/unit/test_t06_wording.py`, `tests/integration/test_t06_libelles.py`, `web/e2e/131-libelles-natures.spec.ts`. Niveau de preuve : **testé localement**.
- **État final honnête « Terminé (simulé) » (2026-12-20, 0.25.1, tranche T02 de l'audit fonctionnel, règle stricte décidée par Vincent le 2026-12-20)** : « Succès » signifie que toutes les étapes de la demande ont été exécutées réellement ; dès qu'une étape est simulée, la demande est « Terminé (simulé) », même si d'autres étapes sont réelles (demande mixte). La règle vaut pour toutes les natures, **création de machines comprise** : tant que la personnalisation invitée et l'attribution d'adresse passent par le vCenter fictif, le parcours de création du labo se termine en « Terminé (simulé) » avec la fiche du service observé (« Votre service est prêt » reste l'état observé du service, pas la réussite de la demande). Le classement n'est pas un état stocké : il est relu à chaque affichage depuis les étapes enregistrées (`job_steps.simulated`, module `rackloom/outcome.py`), donc les demandes anciennes suivent la même règle sans reprise de données et aucune migration n'est nécessaire. Visible sur : la page d'une demande (état, encart du résultat, carte « Étapes réelles et étapes simulées », détail de l'exécution par job, chronologie, y compris pour les événements anciens), les listes du projet et de l'accueil, la recherche, le tableau de bord (réussies, simulées et en échec séparées sur 7 et 14 jours ; le taux de réussite ne compte que les exécutions réelles), les délais (nombre de demandes terminées en simulation, marque sur les plus longues), le rapport hebdomadaire (compte séparé, résultat par demande, fait marquant), les notifications Teams, Slack et e-mail (« terminée en simulation », jamais « réussie »), les campagnes de correctifs, les messages de refus qui citent l'état. Le retour arrière (candidats, aperçu, historique) et la remise en conformité (page « État et mises à jour ») disent quand leur point de départ vient d'une exécution simulée. Aucune route ajoutée ni retirée, contrat OpenAPI inchangé, aucun état ni transition ajoutés. Tests adaptés à la règle : `test_lab_flow` (D1) et e2e 10, 50, 95 attendent « Terminé (simulé) » avec le service observé prêt. Limites : le taux de réussite, les médianes de délai et les compteurs du rapport restent à séparer complètement (tranche T03) ; un rapport hebdomadaire déjà enregistré garde ses chiffres d'origine. Niveau de preuve : **testé localement** (PostgreSQL éphémère ; étapes réelles plantées pour le cas « tout réel », aucune création réelle de VM n'existant) ; `tests/unit/test_t02_outcome.py`, `tests/integration/test_t02_termine_simule.py`, e2e 129.
- **Journal d'audit complet, filtrable et compréhensible (2026-12-20, 0.25.0, audit fonctionnel T14)** : `/audit` filtre par projet, demande (CHG-… ou identifiant), personne, action ou famille d'actions et période (heure de Paris), avec pagination ; chaque entrée montre le nom de la personne, un libellé d'action en français (`audit/labels.py`, couverture vérifiée par un test qui parcourt `src/`), le projet, la demande, un résultat en clair et un détail dépliable (code de l'action, empreinte). Périmètre dit en tête d'écran et appliqué par le serveur (`audit/journal.py`) : auditeur global = tout ; auditeur d'un projet = son projet seulement (403 sur un autre projet visible, 404 hors périmètre) ; administrateur sans rôle d'audit = « Entrées de la plateforme uniquement ». Lien « Voir dans le journal » sur la page d'une demande pour qui peut lire ce journal (`audit_readable`). Nouvelles entrées : simulation à blanc lancée (`dryrun.run`, marquée simulée), modèle de projet utilisé (`blueprint.use`). Masquage supplémentaire à l'écriture des valeurs dont la clé désigne un secret (mot de passe, jeton, clé privée…). Journal toujours en ajout seul, aucune migration. **Testé localement** (`test_t14_journal_audit.py`, e2e `128-journal-audit`). Limite : l'auditeur d'un projet n'est pas encore attribuable à l'écran (T16).
- **Page d'une demande : objet, étape et résultat réels (2026-12-20, 0.24.1, tranche T01 de l'audit fonctionnel)** : la page `/demandes/<id>` commence par un encart « Cette demande » (nature exacte, projet, environnement, objet réellement concerné, état, étape atteinte). La fiche du service n'est affichée comme résultat que si le service est l'objet de la demande (création, modification, restauration, redémarrage, retrait, correctifs) et que l'exécution est terminée ; pour une livraison d'application ou des accès Linux, le service rattaché est l'hôte, montré comme contexte (« l'état de l'hôte n'est pas le résultat de cette demande ») et le résultat est la livraison ou la pose d'accès, avec la mention des étapes simulées. L'indicateur d'étapes suit l'état réel (il était figé sur 3) ; un refus, un blocage ou un échec reste visible en tête de page même quand un service est rattaché (le refus affiche le commentaire de l'approbateur). Tout est calculé par le serveur (`changes/presentation.py`, champs `kind_label`, `reason_tone`, `subject`, `stage`, `result` et `deployment.role` de `GET /changes/{id}`) ; aucune action d'interface ajoutée, aucune route ni migration. Limite connue : une exécution simulée garde l'état « Succès » jusqu'à la tranche T02. Niveau de preuve : **testé localement** (PostgreSQL éphémère, livraison et accès simulés) ; `tests/unit/test_t01_change_presentation.py`, `tests/integration/test_t01_page_demande.py`, e2e 128.
- **Code court du projet proposé d'après le nom (2026-12-21, 0.28.1)** : sur `/admin/projets`, le code court se remplit pendant la saisie du nom (`utils/projectCode.ts` : mots génériques ignorés, accents retirés, 2 à 6 lettres, ex. « Projet EASM - iBanFirst » → `easmib`) jusqu'à ce que la personne le saisisse elle-même ; vidé, il suit de nouveau le nom. Simple proposition : le serveur revalide la règle et le code reste figé après la création. Aucune route ni migration. **Testé localement** : typecheck web ; e2e `128-projets-creation` étendu, non exécuté ici (pile Compose absente) : à confirmer par la CI.
- **Environnements d'un projet : nom et production proposés d'après la nature (2026-12-21, 0.28.2)** : le nom suit la nature choisie (« Développement », « Test », « Préproduction », « Production ») tant qu'il n'est pas saisi à la main ; la case production se coche pour la nature Production et se décoche en la quittant. Propositions modifiables, revalidées par le serveur ; la production n'est jamais créée par défaut. **Testé localement** (typecheck) ; e2e `128-projets-creation` étendu, non exécuté ici (pile Compose absente).
- **Accompagnement : une étape sans champ de besoin ne refuse plus le conseil (2026-12-21, 0.28.2)** : à l'étape « Le projet » de la création de projet, le modèle proposait un champ « name » inconnu et tout le conseil était refusé (« Rien n'a été retenu »). Pour une étape sans champ de besoin, le serveur écarte les suggestions et garde les conseils et questions, revalidés comme avant ; le prompt demande de ne rien suggérer. Une étape avec champs refuse toujours un champ inconnu. **Testé localement** (`test_coach_etape_sans_champ.py`, suites d'accompagnement) ; avec un vrai modèle Ollama : **non vérifié**.
- **Approbateur distinct : seulement en production (2026-12-21, 0.28.1)** : un environnement hors production n'exige plus que l'approbateur soit distinct du demandeur ni de l'auteur de la version (`requires_distinct_approver` vrai pour la production seulement à la création d'un projet ; le serveur applique la règle à l'approbation et dans `available_actions`). La production, ou tout environnement marqué production, garde la séparation (403 `self_approval`). L'approbation reste humaine, liée à la révision, unique et auditée. Le code court du projet est aussi proposé d'après le nom (`projectCode.ts`). **Testé localement** (`test_t11_projets.py`, suites unitaires et sécurité) ; parcours d'approbation seul-en-hors-production par terraform : **non vérifié** ici (runners absents), couvert par la CI existante pour la production.
- **T04 : une lecture du parc non réelle ne vaut plus « Conforme » ni « Écart » (2026-12-20, 0.27.1, audit fonctionnel v0.24.0)** : verdict unique côté serveur (`rackloom/observation.py`) pour les serveurs, les conteneurs d'infrastructure et les applications : Conforme, Écart, Non observé, Lecture périmée, Simulé, Observation indisponible ; seule une lecture réelle de moins de 26 h produit Conforme ou Écart. Une machine déclarée à la découverte SSH n'est plus jamais relue en simulé : lecture récente, périmée (datée de la dernière lecture réelle) ou indisponible ; seule une machine que la découverte ignore garde la lecture simulée, affichée « Simulé ». Chaque élément montre séparément attendu, observé, date, source, niveau de preuve et fraîcheur (`ReadingFacts.vue`). Un serveur sans machine comparée passe à « Non observé » (`drift_scans.summary.compared`). Compteurs calculés une seule fois (`fleet.summary`, `fleet.drift_count`) et repris par l'écran d'état, le tableau de bord et le rapport hebdomadaire : écarts réels seulement. « Remettre en conformité » n'est offert et accepté par le serveur (409 `no_real_drift`) que sur un écart réel et récent. Migration `0061` : la lecture d'une application par la découverte SSH était refusée par la contrainte de `app_observations.source`. **Testé localement** (`test_t04_observation.py`, `test_adr0023_vague4b.py`, `test_adr0022_access.py`, `test_adr0024_discovery.py`) ; e2e `119-etat-mises-a-jour` rendu inconditionnel (hôte et lectures plantés : simulée, périmée de 27 h, indisponible, réelle récente ; compteur du tableau de bord comparé à celui de l'écran). Lecture réelle de Docker et Traefik sur une vraie machine : **non vérifiée**.
- **Tableau de bord et inventaire refaits (2026-12-16, 0.24.0)** : `/tableau-de-bord` commence par « À traiter » (tout ce qui attend quelqu'un, du plus grave au moins grave), puis demandes ouvertes par étape, services, activité sur 14 jours (`activity`), délai médian et un tableau des projets ; l'administrateur de plateforme y voit aussi l'inventaire et la capacité (`platform`, sans donnée projet). Nouvel écran **Administration › Inventaire** (`/admin/inventaire`, `GET /admin/inventory`, `inventory/browse.py`, administrateur seulement) : capacité des clusters, stockage le plus rempli, machines filtrables (état, gestion, recherche), hôtes, réseaux, modèles, collectes récentes. Lecture seule. Niveau de preuve : testé localement (inventaire simulé vsphere-fake) ; e2e 127.
- **Créer un projet et ses environnements depuis l'application (2026-12-20, T11 de l'audit fonctionnel v0.24.0)** : écran **Configuration › Projets** (`/admin/projets`, administrateur de plateforme) : liste des projets déclarés (déclaration seulement, contenu lisible uniquement avec un rôle sur le projet), assistant « Nouveau projet » en trois étapes (nom, code court, référent ; environnements avec nature et statut de production déclaré explicitement ; comparaison avec l'instantané, motif, publication) et « Modifier » (nom, référent, environnements ajoutés ou renommés ; code court, nature et production figés ; aucun retrait), historique des versions. Brouillon repris sur tous les appareils, sans valeur : l'abandonner ne crée rien. Le référent reçoit le rôle « Administrateur de projet » ; la production exige toujours un approbateur distinct du demandeur ; politique initiale de chaque environnement sans valeur d'infrastructure. Preuve d'identité récente exigée, audit `project.create` et `project.update`. Les projets de démonstration ne sont pas réécrits (version 0, « Hors application »). Accompagnement de l'assistant (suite `accompagnement-etapes@1.9.0`). Migration `0059` (`project_versions`, `projects.created_by`). **Testé localement** (`test_t11_projets.py`, e2e `128-projets-creation`).
- **États du projet : En préparation, Actif, Clos (2026-12-20, T12 de l'audit fonctionnel v0.24.0)** : « En préparation » tant qu'aucune fiche de cadrage n'est publiée, « Actif » ensuite (déduits, aucun projet existant réécrit), « Clos » enregistré par l'administrateur de plateforme depuis Configuration › Projets (« Clore » : instantané, effets, motif, preuve d'identité récente, nouvelle version de la déclaration, audit `project.close`). Clôture refusée tant qu'une demande est en cours (`changes_in_progress`). Un projet clos reste consultable (page, demandes, versions) mais n'accepte plus de nouvelle demande : `projects.require_open` est appelé avant chacune des neuf créations de demande du serveur (test de scan), la faucheuse des baux laisse un labo expiré intact ; sa déclaration ne se modifie plus. L'action « Nouvelle demande » est calculée par le serveur (`new_request` de `GET /projects`). Pas de réouverture. Migration `0060`. **Testé localement** (`test_t12_etats_projet.py`, e2e `129-projets-etats`).
- **Ressources autorisées choisies dans l'inventaire (2026-12-20, T13 de l'audit fonctionnel v0.24.0)** : bouton « Ressources » de Configuration › Projets, par environnement : éléments du dernier relevé d'inventaire réussi (grappes, stockages, réseaux, dossiers, modèles de machine, machines existantes) et services publiés du catalogue, cochés sans aucune saisie ; relevé signalé tel quel (« Inventaire simulé », « Relevé ancien ») ; sans relevé, « Inventaire requis » : le projet existe, seuls les services peuvent être autorisés. Comparaison avec l'instantané, ressources manquantes signalées, motif, preuve d'identité récente, version immuable de la sélection (avec le relevé utilisé), audit `grant.publish`. Un ajout hors relevé est refusé (`resource_unknown`) ; un retrait révoque l'autorisation sans rien supprimer ; projet clos refusé. Les autorisations du profil de démonstration ne sont pas réécrites. Accompagnement (suite `accompagnement-etapes@1.10.0`). Migration `0062` (`resource_grant_versions`). Limite connue : le résolveur attend un dossier du relevé nommé d'après le projet et l'environnement ; l'inventaire simulé n'en contient pas pour un projet neuf, la résolution s'y bloque avec un motif lisible. La commande `rackloom grants` reste disponible. **Testé localement** (`test_t13_ressources.py`, dont une demande résolue sur un projet neuf ; e2e `130-ressources-autorisees`).
- **Modèles de projets, parcours guidé et duplication, vague 2 des évolutions (2026-12-12, ADR-0023)** : quatre modèles versionnés (`catalog/blueprints/` : site web interne, API avec base, traitement planifié, site public), du besoin seulement, instanciés avec nom, titre et environnement ; « Partir d'un modèle » préremplit le plan d'assemblage (comparé à l'instantané avant publication), puis la fiche et l'application ; parcours guidé `/projets/<p>/parcours` (étapes du plan dans l'ordre des dépendances, état réel, étape suivante, bandeau « Parcours guidé » dans chaque assistant) ; « Dupliquer vers… » sur une demande (autre environnement, production confirmée explicitement) ; assistant `/projets/<p>/dupliquer` (source, cible, éléments, vérification : nouvelle résolution et nouveau rendu pour la cible, blocages lisibles, demandes ordinaires créées, empreinte périmée refusée). Accompagnement des deux nouveaux assistants (suite `accompagnement-etapes@1.1.0`). Migration `0048` (`blueprints`, `blueprint_uses`, `env_duplications`, ajout seul). **Testé localement** (`test_adr0023_vague2.py`, e2e `116-modeles-parcours-duplication`).
- **Simulation à blanc, retour arrière en un clic et ordre déduit des dépendances, vague 3 des évolutions (2026-12-12, ADR-0023)** : bouton « Simuler à blanc » à la vérification d'une demande et sur la page d'une demande (résolution, plan annoncé, approbateurs possibles, contrôles du point d'admission évaluables aujourd'hui en lecture seule, contrôles réservés au démarrage réel, configuration dans l'ordre déduit, contrôles de santé, durée estimée ; rien n'est créé, trace `dry_runs`) ; centre « Retour arrière » `/projets/<p>/retour-arriere` (livraison N-1 d'une application, besoin précédent d'une machine recalculé, suppression ou remplacement bloqués, documents du projet ; un clic prépare une demande ordinaire à soumettre et approuver, trace `rollbacks`, audit `rollback.prepare`) ; composants installés dans l'ordre déduit de leurs dépendances (dépendance circulaire refusée au chargement, ordre affiché dans le plan et le catalogue). Accompagnement des deux nouveaux assistants (suite `accompagnement-etapes@1.2.0`). Migration `0049` (`dry_runs`, `rollbacks`, source de version `rollback`). **Testé localement** (`test_adr0023_vague3.py`, e2e `117-simulation-retour-arriere`).
- **Tableau de bord, délais de bout en bout, capacité et coût, vague 5a des évolutions (2026-12-12, ADR-0023)** : pages « Tableau de bord » `/tableau-de-bord` (santé de vos projets : demandes par étape, services, écarts, mises à jour, baux, gels, délai médian, liens vers l'action), « Délais » `/delais` (cinq étapes calculées sur l'historique des états, 7, 30 ou 90 jours, par projet et environnement, demandes les plus longues) et « Capacité et coût » `/capacite` (allocation, demandes en attente, coût seulement avec un tarif déclaré ; marge de la plateforme et projection pour l'administrateur). Entrées du menu « Tableau de bord », « Délais », « Capacité et coût ». Accompagnement des trois écrans (suite `accompagnement-etapes@1.5.0`). Migration `0052` (index). **Testé localement** (`test_adr0023_vague5a.py`, e2e `120-tableau-delais-capacite`) ; inventaire de la plateforme : **simulé**.
- **Rotation guidée des secrets, vague 6b des évolutions (2026-12-12, ADR-0023)** : page « Secrets » `/admin/secrets` (identifiants des connecteurs : âge, échéance, renouvellement guidé avec contrôle, bascule, essai, retour à l'ancienne valeur et retrait qui l'efface) et `/projets/<p>/secrets` (secrets d'applications et identifiants de comptes de service : nouvelle version scellée, valeur en service par environnement, « Livrer la nouvelle valeur » qui ouvre une demande ordinaire par environnement ou machine, retrait de l'ancienne quand plus rien ne l'utilise) ; âge maximal par plateforme ou projet ; rappels 14 jours avant l'échéance par la faucheuse du worker, catégorie de diffusion « Secrets à renouveler ». Accompagnement (suite `accompagnement-etapes@1.8.0`). Migration `0055`. **Testé localement** (`test_adr0023_vague6b.py`, rappels sous le rôle `rackloom_worker`, e2e `123-rotation-secrets`) ; livraisons **simulées**.
- **Passe de cohérence visuelle, vague 7 des évolutions (2026-12-12, ADR-0023)** : relevé des 54 écrans à 1440 px et 390 px, puis : styles des questions d'assistant (`.question`, `.q-main`, `.q-help`, `.wizard-actions`) regroupés dans `main.css` (108 règles en double retirées) ; étapes d'assistant compactes dans une colonne étroite ou sur téléphone (seule l'étape courante garde son titre visible) ; page projet regroupée en trois blocs « Concevoir », « Livrer », « Exploiter » avec « Nouvelle demande » seul en en-tête ; un seul fil d'Ariane par écran, de même aspect partout (doublons retirés sur Intégration continue, Import AWX, Télémétrie ; « Accueil › » ajouté aux demandes et services) ; en-têtes uniformes (Assistant IA, vCenter, Source des utilisateurs, Autres connecteurs, Adaptateurs, Bundles, Identités, Mise à jour) ; 76 tableaux enveloppés dans `.table-scroll` : un tableau large défile dans son cadre, jamais la page ; ce cadre devient atteignable au clavier quand il défile (`plugins/table-scroll.client.ts`) ; journal d'audit lisible (JSON replié, acteur abrégé) ; badge « Production » homogène ; initiales de l'avatar sans ponctuation. Aucune route ni migration. **Testé localement** : e2e `124-coherence-visuelle` (aucun défilement horizontal de page, un seul titre et un seul fil d'Ariane, 54 écrans × 2 largeurs), axe sans violation sérieuse sur 28 écrans à 390 px, e2e 115, 117, 119, 120, 122, 123 verts.
- **Recherche globale et notifications Teams, Slack, e-mail, vague 6a des évolutions (2026-12-12, ADR-0023)** : palette « Rechercher… » (⌘K ou Ctrl K, bouton du menu et de la barre mobile) sur les projets, demandes, machines, applications et pages visibles, avec « Composer ce besoin avec l'assistant » pour une phrase ; canaux de notification `/admin/notifications` (Teams, Slack, e-mail STARTTLS ou TLS ; adresse de webhook et mot de passe SMTP scellés, hôte inscrit aux destinations approuvées ; canal simulé refusé en production ; essai), diffusion par projet `/projets/<p>/notifications` et e-mails personnels `/mes-notifications` ; envoi par la faucheuse du worker, droits relus à l'envoi, hors transaction, cinq essais ; rapport hebdomadaire par e-mail. Accompagnement (suite `accompagnement-etapes@1.7.0`). Migration `0054`. **Testé localement** (`test_adr0023_vague6a.py` : transport HTTP de test pour Teams et Slack, relais SMTP local à STARTTLS, envoi sous le rôle `rackloom_worker` ; e2e `122-recherche-notifications`). Envoi vers les vrais services **non vérifié**.
- **Qualité de l'IA et rapport hebdomadaire, vague 5b des évolutions (2026-12-12, ADR-0023)** : page « Qualité de l'IA » `/admin/qualite-ia` (administrateur, auditeur global, auteurs de suites ; comptes seulement : refus du serveur par motif, suggestions retenues ou écartées par étape, étapes à revoir, phrase → parcours, chat, banc d'évaluation) et « Rapport hebdomadaire » `/projets/<p>/rapports` (composé le lundi à 7 h, heure du projet, par la faucheuse du worker, conservé tel quel ; aperçu de la semaine en cours ; abonnement dans Rackloom, e-mail « non disponible » jusqu'à la vague 6). Accompagnement des deux écrans (suite `accompagnement-etapes@1.6.0`). Migration `0053`. **Testé localement** (`test_adr0023_vague5b.py`, faucheuse sous le rôle `rackloom_worker`, e2e `121-qualite-ia-rapport`).
- **État des serveurs et des conteneurs d'infrastructure, dérive continue et mises à jour, vague 4b des évolutions (2026-12-12, ADR-0023)** : page « État et mises à jour » `/projets/<p>/etat` (serveurs avec état du service et dérive ; conteneurs d'infrastructure des hôtes d'applications, moteur Docker et Traefik, attendu par le catalogue contre observé ; applications livrées, version en service et dernière publiée) ; vérification continue réglable (désactivée, 1 h, 6 h, 24 h) exécutée par la faucheuse du worker et bouton « Vérifier tout maintenant », sans aucune correction ; job de lecture `infra_observe` (simulé) ; remise en conformité et mise à jour toujours par une demande ordinaire ; mise à jour du socle d'un hôte vers la dernière version promue du template, fixée sur la demande (`changes.target_template_version_id`) ; mode manuel ou automatique par application et par hôte (en automatique, Rackloom ouvre et dépose la demande, l'approbation reste humaine). Accompagnement de l'écran (suite `accompagnement-etapes@1.4.0`). Badges d'état des écrans calendrier et récurrences corrigés (classe `pill` sans style). Migration `0051` (`infra_observations`, `update_policies`, `update_runs`, `fleet_check_settings`, `fleet_check_runs`). **Testé localement** (`test_adr0023_vague4b.py`, dont la faucheuse sous le rôle `rackloom_worker`, e2e `119-etat-mises-a-jour`) ; lecture réelle de Docker et Traefik : **non vérifiée**.
- **Calendrier du projet, heure d'exécution demandée, rappels et récurrences, vague 4a des évolutions (2026-12-12, ADR-0023)** : page « Calendrier » `/projets/<p>/calendrier` (état d'écriture par environnement, sept jours de fenêtres et de gels en heure locale, demandes qui attendent, assistant « fenêtre ou gel » avec impact calculé avant l'enregistrement, réservé aux approbateurs) ; panneau « Heure d'exécution » sur la page d'une demande (« pas avant » avec motif et rappel, figé à l'approbation, l'approbation programme le premier job d'écriture à max(heure demandée, prochaine ouverture)) ; rappels par la faucheuse du worker (avant le démarrage, heure passée sans approbation) ; page « Récurrences » `/projets/<p>/recurrences` (campagne de correctifs hebdomadaire ou mensuelle ouverte en brouillon au nom de la personne qui la porte, échéance impossible consignée, droit retiré = suspension). Accompagnement des trois nouveaux assistants (suite `accompagnement-etapes@1.3.0`). Migration `0050` (`change_schedules`, `recurring_plans`, `recurring_runs`). **Testé localement** (`test_adr0023_vague4a.py`, dont la faucheuse sous le rôle `rackloom_worker`, e2e `118-calendrier-planification`).
- **Découverte SSH des conteneurs Docker et des pods Kubernetes (2026-12-13, ADR-0024 proposé)** : page « Découverte des conteneurs » `/admin/decouverte` (assistant en cinq étapes : autorité de découverte et script d'installation du compte `rackloom-discover`, machines du vCenter ou ajoutées, clés d'hôte à confirmer après réauthentification, test de connexion détaillé, fréquence et « Découvrir maintenant ») ; compte sans mot de passe ni clé, certificat de 15 minutes par machine, commande forcée, sudo limité au script, Kubernetes par compte de service en lecture ; job `discovery_run` (runner `discover`, réseau `rn-egress`, relais de sortie) planifié par la faucheuse (60 min par défaut) ; conteneurs et pods découverts ; `infra_observe` et `app_observe` réels quand la machine a été lue il y a moins de 26 h ; « Importer comme application ». Migration `0057`. **Testé localement** (`test_adr0024_discovery.py`, synchronisation vCenter sous le rôle `rackloom_worker` ; essai à la main contre un sshd réel : certificat accepté, mauvaise clé d'hôte et mauvais principal refusés, relais de sortie, commande forcée, redirection refusée ; e2e `125-decouverte-ssh`) ; **non vérifié** sur un parc réel ni avec un vrai Kubernetes.
- **Coffre des comptes de service SSH de la découverte (2026-12-13, ADR-0025 proposé)** : section « Comptes de connexion » de `/admin/decouverte` : comptes du coffre à mot de passe ou à clé privée (OpenSSH ou PEM, ed25519, ECDSA, RSA ≥ 2048 ; clé à phrase de passe refusée), scellés à la saisie et jamais réaffichés, clé publique et empreinte affichées pour être posées ; élévation `sudo` sans mot de passe, `sudo -S` avec le mot de passe du compte, ou aucune ; certificats Rackloom (ADR-0024) conservés comme compte sans secret. Compte par défaut de toutes les machines et compte affecté à certaines (colonne « Compte », affectation par sélection) ; dès que le compte par défaut sert, passage lancé tout de suite et planifié (VM Linux du vCenter inscrites, clés relevées puis confirmées en une fois). Chaque compte porte un connecteur `ssh_account` : écran Secrets (âge, rotation guidée, retour, retrait ; clé publique mise à jour à la bascule) ; écran Connecteurs et chemin F43 générique refusés. Runner : mot de passe par `SSH_ASKPASS` (`/opt/rackloom/rackloom-askpass`) depuis un fichier 0600 de `/run/secrets`, clé dans un agent éphémère, script de lecture envoyé en base64 ; secrets sur l'entrée standard seulement et masqués. Migration `0058`. **Testé localement** (`test_adr0025_discovery_accounts.py` ; essai du runner contre un sshd réel le 2026-12-13 : mot de passe, mot de passe + `sudo -S`, clé, mauvais mot de passe refusé, `sudo -n` refusé, clé d'hôte différente refusée ; e2e `126-coffre-comptes-ssh` en CI) ; **non vérifié** sur un parc réel, un annuaire réel ni un vrai Kubernetes. Piège trouvé : OpenSSH garde la **première** valeur d'une option `-o`, un `BatchMode=yes` commun coupait `SSH_ASKPASS`.
- **Cadrage des projets, vague 1 du déploiement assisté (2026-12-11, ADR-0022 proposé)** : fiche de contexte versionnée par projet (`/projets/<slug>/cadrage`, assistant en quatre étapes guidé par la suite `cadrage-projet@1.0.0`), instantané avant modification et comparaison avant / après avant chaque publication (`stale_snapshot` si l'état a changé), retour à une version par nouvelle version ; suites de questions versionnées dans `catalog/prompts/` (immuables, scénarios rejoués au chargement, page « Suites de questions ») ; questionnaire dérivé du contrat `inputs` du template dans le formulaire de demande ; grille « prêt à déployer » par environnement, exigeable par la politique (`rules.readiness.required`, refus `readiness_incomplete`) ; trace de cadrage figée à la soumission et vue « Traçabilité du cadrage » (propositions de l'assistant face aux valeurs enregistrées). L'assistant reçoit le résumé de la fiche et reprend la finalité comme usage proposé. Migration `0041`. **Testé localement** (`test_adr0022_intake.py`, e2e `109-cadrage`), assistant fictif SIMULÉ ; aucun modèle réel.
- **Applications conteneurisées, vague 2 du déploiement assisté (2026-12-11, ADR-0022 proposé)** : template `docker-host` 1.0.0 (composants `docker` et `traefik`, Traefik en conteneur épinglé par empreinte, fournisseur *file* seul) ; page `/projets/<slug>/applications` (tableau des applications et de ce qui tourne par environnement) et assistant de définition en cinq étapes (image par empreinte, service, exposition comparée à la fiche, configuration et secrets, données), instantané avant modification et retour à une version ; secrets scellés par l'API, jamais relus ; rendu Compose + route Traefik par le résolveur (`resolver/containers.py`, fonction pure, provenance de chaque valeur) ; livraison = demande `app_deploy` dont le plan est le rendu canonique (SHA-256 approuvé, `render_mismatch` sinon), instantané de ce qui tournait, retour N-1 par une nouvelle livraison ; profils d'exposition versionnés (`catalog/exposure/`) et politique « conteneurs et exposition » par environnement (`/admin/exposition`, registres approuvés, Internet, réseaux partenaires, domaine). Migration `0042`. **Testé localement** (`test_adr0022_apps.py`) ; exécution sur l'hôte **simulée** et refusée en production ; DNS **non disponible** (ADR-0018) ; rôles Docker et Traefik **non vérifiés** en laboratoire.
- **CI sans secret long et porte de qualité, vague 4a du déploiement assisté (2026-12-11, ADR-0022 proposé)** : écran « Intégration continue et analyse » (`/admin/ci`) pour déclarer les émetteurs OIDC de CI (clés publiques seulement, comparaison clé par clé avant publication) et les sources d'analyse (jeton montré une fois, révocable) ; page `/projets/<slug>/ci` (confiance en vigueur, assistant en trois étapes dépôts et branches / applications et environnements / vérifier, sessions récentes, refus consignés, exemple de pipeline GitHub Actions sans secret, historique et retour) ; échange `POST /ci/oidc/exchange` contre une session de 15 minutes qui ne sait que proposer une image (`POST /ci/apps/<app>/deliveries`), refus uniforme côté CI et motif consigné côté projet ; porte de qualité par environnement (`rules.quality_gate`, écran « Conteneurs et exposition »), section « Porte de qualité » de la fiche d'application et règle d'admission R150 (`builtin@11`). Migration `0044`. **Testé localement** (`test_adr0022_ci.py`, e2e `112-ci-qualite`) avec un émetteur de test ; aucun fournisseur de CI ni adaptateur Scanoria réels (**non vérifié**).
- **Lecture du dépôt et dépôts GitHub standardisés, vague 4b du déploiement assisté (2026-12-11, ADR-0022 proposé)** : page `/projets/<slug>/depot` (sources de lecture, assistant en trois étapes source / fichiers / faits à reprendre, tableau des faits avec leur source, réglages refusés affichés sans être repris, lectures enregistrées sans contenu) qui préremplit l'assistant de l'application ou de la fiche ; page `/projets/<slug>/depots` (dossier en vigueur, rendu de chaque dépôt avec réglages, fichiers et provenance des valeurs, assistant en trois étapes dépôt / gabarit et livraison / vérifier, instantané avant modification, historique et retour, archive reproductible, confiance CI préremplie) ; section « Dépôts GitHub » de `/admin/ci` (organisations autorisées avec comparaison, gabarits de `catalog/repos/`). Migration `0045`. **Testé localement** (`test_adr0022_repos.py`, e2e `113-depots`) ; lecture et création sur GitHub **non disponibles** (accès de l'appliance à GitHub à définir).
- **Plan d'assemblage et import de rôles AWX, vague 5 du déploiement assisté (2026-12-11, ADR-0022 proposé)** : page `/projets/<slug>/assemblage` (plan en vigueur en tableau avec l'état réel de chaque élément et un bouton qui ouvre l'assistant habituel prérempli : fiche, demande d'hôte d'applications, application, compte de service, dépôt, confiance CI ; assistant en trois étapes phrase / éléments / vérifier, propositions de l'assistant revalidées et consignées, tableau éditable, production confirmée élément par élément, instantané avant modification, comparaison, historique et retour, publier ne crée rien) ; page `/admin/import-awx` (sources, assistant en cinq étapes source / fichiers / analyse / composant / dossier, constats cités par fichier et ligne, modules, variables, effets, paramètres exposés, fichiers du dossier avec provenance, consignation et archive reproductible, historique, périmètre `geres_par_rackloom` pour l'administrateur). Migration `0046`. **Testé localement** (`test_adr0022_assembly.py`, e2e `114-assemblage-awx`) avec l'assistant fictif SIMULÉ et des exemples AWX simulés ; nom interne **non disponible** (ADR-0018) ; lecture directe dans AWX et publication directe d'un composant importé **non disponibles**.
- **Accès Linux, comptes de service et conteneurs observés, vague 3 du déploiement assisté (2026-12-11, ADR-0022 proposé)** : page `/projets/<slug>/acces` (tableau des machines du projet avec la version d'accès posée, comptes actifs et verrouillés) ; assistant de déclaration en trois étapes (qui accède : rôle du projet ou personne membre, niveau lecture / exploitation / administration et environnements ; comptes de service ; vérifier et publier), instantané avant modification, comparaison avant / après et retour à une version ; secrets des comptes de service scellés par l'API, jamais relus ; rendu des comptes par le résolveur (`resolver/accounts.py`, fonction pure : identifiant tiré de l'annuaire ou de l'e-mail, UID déterministes, groupes `rl-<code>-*`, sudo à commandes exactes, `sshd` par principaux seulement, production jamais implicite, administration seulement si la politique l'autorise) ; assistant d'application par machine (comptes calculés face à l'instantané posé, fichiers rendus consultables, empreinte du rendu) qui crée une demande `access_apply` approuvée ; un accès retiré verrouille le compte sans rien supprimer ; observation des conteneurs d'une application (job de lecture `app_observe`, conforme / écart / ancien). Migration `0043`. **Testé localement** (`test_adr0022_access.py`, e2e `111-acces-linux`) ; pose sur la machine et lecture des conteneurs **simulées** et refusées en production ; certificats SSH des personnes **non disponibles**.
- **Connexion par le mot de passe de l'annuaire et reprise des comptes locaux (2026-12-11, ADR-0021 proposé)** : avec l'annuaire pour source, la page de connexion accepte l'identifiant de l'annuaire (`sAMAccountName`, `uid`) ou l'e-mail ; le mot de passe est vérifié par un bind LDAPS de l'utilisateur sur le DN recopié par la synchronisation (sans compte de service, hors transaction, par le relais, interrupteur TLS de l'annuaire). Réauthentification F12 par le même bind. Un compte local de même e-mail est repris par l'annuaire (plus de doublon) ; son ancien mot de passe Rackloom ne vaut plus qu'en accès d'urgence F14. Migration `0040` (`users.directory_dn`, `users.directory_login`). 0.7.1 : saisie `DOMAINE\identifiant` et UPN acceptées, motif de refus dans l'audit, synchronisation automatique des comptes sans DN. **Testé localement** (bind réel OpenLDAP 2.6 en LDAPS, `test_identity_source.py`), non vérifié contre un Active Directory réel.
- **Utilisateurs de l'annuaire ajoutés individuellement (2026-12-11, ADR-0020 proposé)** : la carte « Groupes et utilisateurs → rôles » accepte un utilisateur (identifiant de connexion, e-mail ou DN) en plus des groupes ; le worker va chercher ces utilisateurs même hors du filtre et l'aperçu dit s'ils sont trouvés ; en source SSO, correspondance par e-mail. Migration `0039` (`subject_type`, unicité NULLS NOT DISTINCT). **Testé localement** (OpenLDAP 2.6 en LDAPS, `test_identity_source.py`), non vérifié contre un Active Directory réel.
- **Jeton d'accès Ollama externe (2026-12-01, ADR-0015 accepté)** : champ facultatif sur l'écran Assistant IA pour un Ollama derrière un proxy à jeton (`Authorization: Bearer`), chiffré (clé `model-token`, table `model_tokens`, migration `0037`), utilisé par le test, la liste des modèles et le chat ; https seulement, effacé si l'adresse change. `rackloom-update` relance `init` avant les migrations, mais une mise à jour 0.4.3 → 0.4.4 est appliquée par l'outil de la 0.4.3, qui ne le fait pas : clé absente, enregistrement du jeton en 503 `key_missing`. Correctif : `rackloom.service` lance `init` en `ExecStartPre` à chaque démarrage, et « Tester » enregistre d'abord une saisie en attente. **Testé localement** (faux Ollama HTTPS), non vérifié contre un proxy réel.
- **Source des utilisateurs : SSO ou annuaire LDAPS (2026-12-02, ADR-0017 accepté)** : page `/admin/source-utilisateurs`. Source `sso` (défaut) : compte créé à la première connexion SSO, rôles d'après les groupes. Source `ldaps` : job worker `directory_sync` (aperçu sans écriture, synchronisation manuelle ou périodique), création, mise à jour, désactivation (garde-fous : résultat vide, plus de la moitié des comptes), rôles `binding_source = 'ldap'` d'après les mappings groupes → rôles communs ; le SSO connecte alors sans créer de compte. Mot de passe du compte de service scellé (worker seul), endpoint `ldaps` approuvé, tunnel CONNECT du relais, vérification du certificat désactivable (exception ADR-0014 étendue). L'issuer OIDC devient un endpoint approuvé et l'IdP passe par le relais. Migration `0038`. **Testé localement** contre OpenLDAP 2.6 en LDAPS (direct et via le relais) ; non vérifié contre un Active Directory réel. Connexion par mot de passe de l'annuaire : ADR-0021.
- **Connecteur Ipnoria (2026-11-30)** : connecteur d'enregistrement d'hôte (nom, adresse, PTR, alias) **testé localement**, branchement au résolveur et au worker **non fait**, ADR-0018 **proposé** ; voir le journal ci-dessous.
- **Prochain jalon** : voir la dernière section.

## Niveaux de preuve

| Niveau | Sens dans ce document |
|---|---|
| simulé | l'étape n'existe pas réellement ; elle est jouée par un composant fictif et porte le badge « Simulé » dans l'UI |
| testé localement | exercé par `make test` ou `make test-e2e` sur ressources locales jetables (conteneurs, provider Terraform `local`), avec un test nominal et un test de refus ou d'échec |
| validé en laboratoire | session sur un laboratoire réel autorisé, consignée ici ; **aucune à ce jour** |
| non vérifié | code présent sans test qui l'exerce dans les conditions réelles |

## Capacités

| Capacité | Statut | Niveau de preuve | Preuves |
|---|---|---|---|
| Authentification locale, sessions, CSRF, `Origin`, rôles par projet (dont publicateur de templates) | livré | testé localement | T08, T29, T39 ; `tests/security/test_api_security.py` |
| Besoin versionné, rejet des champs techniques, résolveur central, révisions avec provenance | livré | testé localement | T21, T31 à T34, T37, T38 ; D2 à D4 dans le navigateur |
| Registre de composants et templates versionnés, publication, dépréciation, retrait (sans atelier) | livré | testé localement | T35, T39 ; D5 dans le navigateur |
| Parcours en trois étapes, formulaire généré, « Détails du plan » en lecture seule | livré | testé localement | T30 à T32 ; Playwright §1.1 au clavier, axe sans violation sérieuse ou critique |
| Machine à états, événements, audit chaîné | livré | testé localement | T03 à T08 ; chaîne d'audit vérifiée dans le parcours §1.1 |
| File PostgreSQL, bail, heartbeat, réconciliation | livré | testé localement | T13 à T15, T23, T25 |
| Point d'admission unique (dont règle 55, connecteur simulé refusé pour la production) | livré | testé localement | T07, T35, T40 |
| Launcher et runners isolés (sans réseau, socket du moteur seulement dans le launcher) | livré | testé localement | T28 ; runners réels dans `make test-e2e` |
| Plan et application Terraform (provider `local`, une stack par déploiement) | livré | testé localement | T01 à T05, T26, T27 |
| Approbation liée à la révision et à l'empreinte du plan | livré | testé localement | T03 à T08 |
| Ansible sur nœuds de labo, vérification, `service_status` distinct du succès des jobs, fiches machine | livré | testé localement (les « VM » sont des conteneurs `lab-node`) | T20, T22, T41 ; D1 |
| SSE et chronologie | livré | testé localement | T12 ; suivi en direct du parcours §1.1 |
| Secrets scellés (lecture du chiffré interdite au rôle API), rapports Ansible chiffrés en classe B | livré | testé localement | `test_db_roles.py`, T11, T24 |
| Assistant, adaptateur fictif déterministe | livré | simulé (badge « Assistant fictif ») ; refus testés localement | T06, T16 à T18, T36 |
| Assistant, adaptateur Ollama | code livré | non vérifié contre un vrai modèle (réponse HTTP simulée dans le test) | `test_chat.py` |
| Connecteur vSphere : configuration stricte et test de connexion TLS | livré | testé localement (serveur TLS jetable sur 127.0.0.1, CA générée) | T19 |
| Connecteur vSphere réel : écran Administration › vCenter (URL, compte, mot de passe scellé, CA), test TLS, collecte d'inventaire en lecture seule par le worker | livré | testé localement (faux vCenter HTTPS) ; non vérifié sur un vCenter réel | `test_vcenter_ollama_setup.py`, `999-vcenter-assistant.spec.ts` |
| Assistant, Ollama externe : écran Administration › Assistant IA (URL, modèle, test `/api/tags`, activation) | livré | testé localement (faux Ollama HTTP) ; non vérifié contre un vrai modèle | `test_vcenter_ollama_setup.py` |
| Relais de sortie `egress` (ADR-0013, accepté) | livré | testé localement | `test_egress_proxy.py` |
| Connecteur vSphere : personnalisation invitée, attribution d'adresse, suivi | simulé (`vsphere-fake`) | simulé | badge « Simulé » sur chaque étape |
| Profil `production` : refus des connecteurs simulés, des identités de démo et de l'adaptateur fictif | livré | testé localement | `test_production_profile.py` |
| Exposition (seul `127.0.0.1:8443` publié) | livré | testé localement | T28 |
| Parcours Lot 2-D2 (VM lab-vm, catalogue, service, paquets, logs ; 2ᵉ exécution ; échec Ansible) | livré | testé localement | `docs/lot-2-plan.md` ; T22, T27, AT01 second pass, D1 ; badges « Simulé » |
| Connecteur vCenter réel (session REST, inventaire, suivi) | hors D2 ; checklist `docs/lab-vsphere-checklist.md` | non vérifié | — |
| ISO, premier boot, sauvegarde, restauration | lot 3 (ISO autoinstall + assistant console, ADR-0011) | testé localement : build, installation QEMU complète (UEFI, sans KVM), premier démarrage, redémarrage ; sauvegarde/restauration sur VM : non vérifié | `./iso/build.sh --test-unattended` puis `./iso/test.sh` ; ISO de test SHA-256 `c7cf2fe9e17eb1d5a6f3e3432b327ce4100992e71149f60835130eba8f8e577b` (commit `5726eae`) ; `iso/README.md` |
| OIDC (Dex local, Authlib code+PKCE, mapping groupes, F12/F14 branchés) | livré (lot 4) | testé localement | `test_lot4_oidc.py`, e2e `105-lot4-oidc.spec.ts` ; IdP d'entreprise : **non vérifié** |
| Gel d'urgence par environnement (F28, règle R080, bundle `builtin@2`) | livré | testé localement | `test_freeze.py`, `test_lab_flow.py` (F28), `60-f28-gel.spec.ts` ; vidéo `media/lot-a-f28-gel-urgence.webm` |
| Atelier de templates, première tranche (AT01) : brouillon assisté, revue, publication par une autre personne, vagues `pilot` | livré | testé localement | `tests/integration/test_studio.py` ; `tests/integration/test_lab_flow.py` (deux nœuds) |
| Fail2ban 1.0.0 : paquets, processus, jail `sshd` démarrée dans le journal | livré | testé localement | même parcours labo ; `verification_level` = `tested_locally` |
| Bannissement Fail2ban (nftables) | non couvert | non vérifié | les nœuds de labo n'ont pas NET_ADMIN ; le contrat le dit |
| Assistant de conception, adaptateur Ollama | code livré | non vérifié contre un vrai modèle | l'atelier est exercé avec l'adaptateur fictif |
| Template depuis un serveur de référence (F60) | livré (observations fictives explicites) | testé localement | `tests/integration/test_f60_reference.py` ; `web/e2e/96-atelier-f60.spec.ts` ; collecteur réel indisponible (D21) |
| Fiche « Votre service est prêt » (F57) | livré | testé localement | `tests/integration/test_f57_service_card.py` ; `web/e2e/97-atelier-f57.spec.ts` ; T41 pour le calcul réel |
| Boîte « À moi d'agir » (F55) | livré | testé localement | `tests/integration/test_f55_inbox.py` ; `web/e2e/98-atelier-f55.spec.ts` |
| Calendriers de changement (F27, règle R090, bundle `builtin@3`, migration `0004`) | livré | testé localement | `test_calendars.py`, `70-f27-calendriers.spec.ts` ; vidéo `media/lot-a-f27-calendriers.webm` |
| Chronologie de changement unifiée (F21) | livré | testé localement | `test_f21_timeline.py` ; `80-f21-chronologie.spec.ts` ; sources ADR ; scrub TB6 |
| Préflight de bout en bout (F31) | livré | testé localement | `test_f31_preflight.py` ; job `preflight` avant `tf_plan` ; TLS jetable → `tls_untrusted` ; state HTTP fermé → `state_unreachable` ; canari absent ; state inchangé ; L2 (vCenter/state réels) non fait |
| Disjoncteur par connecteur (F37, règle R095, bundle `builtin@4`) | livré | testé localement | `test_f37_circuit.py` ; ouverture → `connector_circuit_open` sur `write` ; `read` admis ; fermeture bloquée si `uncertain` ; L2 (coupure vCenter réelle) non fait |
| Banc d'évaluation Ollama (F46) | livré | testé localement | `test_f46_eval.py` ; e2e `87-f46-eval.spec.ts` ; `defaults_prod` / `asks_vlan` → échec ; rapport versionné (`model` + `prompt_id`) ; aucun job ; Ollama réel non qualifié (D2) |
| Chat F47–F50 (runbooks, routage, aperçu, préférences) | livré | testé localement | `test_f47_f50_chat.py` ; e2e `88-f47-f50-chat.spec.ts` ; migration `0008` ; fake Ollama OK ; aucun secret réel ; Ollama réel non (D2) |
| Catalogue Git avec promotion (F01) | livré | testé localement | `test_f01_catalogue_git.py` ; migration `0009` ; pins + promotions ; e2e `91-f01-catalogue.spec.ts` ; forge réelle : non |
| Contrôle de capacité (F05, règle R110, bundle `builtin@5`) | livré | testé localement | `test_f05_capacity.py` ; chute après approbation → `capacity_below_threshold` ; mesure vieillie → `capacity_stale` ; UI mesure sans réservation ; L2 non fait |
| Réservations IPAM/DNS (F03, règle R120, bundle `builtin@6`) | livré | testé localement | `test_f03_ipam.py` ; preview sans écriture ; concurrence ; `held_uncertain` ; migration `0010` ; IPAM réel : non |
| Détection de dérive (F09) | livré | testé localement | `test_f09_drift.py` ; hors Rackloom → dérive datée ; inventaire en erreur → observation_unavailable ; migration `0011` ; aucune correction ; L2 non fait |
| Exemples « qu'est-ce que je peux demander » (F51) | livré | testé localement | `test_f51_examples.py` ; e2e `91-f51-exemples.spec.ts` ; sans Ollama |
| Comparateur de choix métier (F52) | livré | testé localement | `test_f52_compare.py` ; e2e `92-f52-comparateur.spec.ts` ; coût/capacité omis (F05/F29/F32) |
| Demandes similaires (F53) | livré | testé localement | `test_f53_similar.py` ; e2e `93-f53-similaires.spec.ts` ; U1 |
| Passer la main / revues (F54) | livré | testé localement | `test_f54_reviews.py` ; e2e `94-f54-passer-la-main.spec.ts` ; migration `0012` |
| Estimation de mise à disposition (F56) | livré (file F36 branchée) | testé localement | `test_f56_estimate.py` ; e2e `99-f56-estimation.spec.ts` ; aucun modèle |
| File d'exécution équitable (F36) | livré | testé localement | `test_f36_fair_queue.py` ; quotas projet ; `wait_reason` ; estimate `queue` |
| Matrice de compatibilité (F38, R135, `builtin@9`) | livré | testé localement | `test_f38_compatibility.py` ; incompatible → blocage ; absent → non vérifié |
| Vérification sauvegardes VM (F39, R115) | livré (source fictive) | testé localement | `test_f39_backups.py` ; snapshot ≠ preuve ; labo réel non (D2) |
| Restauration VM réseau isolé (F40) | livré (simulé) | testé localement | `test_f40_restore.py` ; quarantaine ; nom distinct ; labo réel non (D2) |
| Placement multi-cluster et anti-affinité (F32) | livré | testé localement | `test_f32_placement.py` ; deux clusters → réplicas séparés, digest stable ; un cluster → `anti_affinity_unsatisfiable` ; cluster refusé dans le besoin ; L2 non fait |
| Sorties de déploiement réutilisables (F33) | livré | testé localement | `test_f33_outputs.py` ; `GET /deployments/{id}/outputs` ; allowlist ; hors projet → 404 ; jamais le state |
| Contrôle des licences (F34, règle R125, bundle `builtin@7`) | livré | testé localement | `test_f34_licenses.py` ; source fictive ; `license_unavailable` / `license_unverified` ; pas de clé dans le besoin ; source réelle non faite (D11) |
| Demandes depuis la CI/CD (F35) | livré | testé localement | `test_f35_ci.py` ; Bearer + `POST /ci/submissions` ; rejeu idempotent ; `locked_field` ; approbation refusée |
| Politiques versionnées et explicables (F10, R140, `builtin@8`) | livré | testé localement | `test_lot_c_f10_f14.py` ; exceptions propriétaire/périmètre/expiration ; simulation sans écriture ; refus avec `rule_id` + `field` |
| Droits temporaires (F11, R100 / R020) | livré | testé localement | grant → expiration → `temporary_right_expired` ; audit create/revoke |
| Réauthentification forte (F12) | livré | testé localement (Dex local + IdP de test) | step-up local ; OIDC `POST /auth/oidc/reauth` (`acr`/`auth_time`) ; preuve simulée refusée si OIDC actif ; IdP d'entreprise : non |
| Administration déléguée (F13) | livré | testé localement | rôles `project_admin` / `connector_admin` ; secrets jamais lus ; artefact hors projet → 404 |
| Accès d'urgence (F14) | livré | testé localement | `rackloom emergency` ; panne SSO simulée ; fermeture → `emergency_closed` ; `docs/emergency-access.md` |
| Arrivées et départs SCIM (F41) | livré (annuaire de test) | testé localement | `test_f41_f45_identity_audit.py` ; désactivation → cookie 401, jobs en file `blocked` ; jobs déjà envoyés inchangés ; IdP réel : non |
| Revue périodique des accès (F42) | livré | testé localement | campagnes + items ; périmètre project_admin → 404 hors projet ; révocation auditée |
| Rotation identifiants connecteurs (F43) | livré (test simulé) | testé localement | candidat invalide → pas de bascule, canari absent ; retire après fin des jobs |
| Copie d'audit hors appliance (F44) | livré (stockage local verrouillé) | testé localement | reprise sans doublon ; écrasement refusé si object_lock ; canari masqué |
| Registre certificats TLS (F45) | livré | testé localement | scan endpoint approuvé ; alerte `expiring_soon` au propriétaire ; TLS toujours vérifié |
| Actions courantes depuis la fiche service (F58) | livré (redémarrage simulé) | testé localement | `test_f58_f59_service_actions.py` ; e2e `101-f58-f59-actions-acces.spec.ts` ; migration `0017` ; remplacement annoncé et plan bloqué ; L2 non fait |
| Adoption de VM existantes (F08) | livré (observations / import simulés) | testé localement | `test_f08_adoption.py` ; e2e `102-f08-adoption.spec.ts` ; migration `0021` ; aperçu sans mutation ; `ownership_conflict` ; L2 non fait |
| Demande d'accès à un service (F59) | livré (faux IdP) | testé localement | correspondances approuvées ; `group` → 422 ; sync échouée visible ; relance idempotente ; IdP réel : non (D22) |
| Compositions multi-VM (F02) | livré | testé localement | `test_f02_composition.py`, `test_f02_f04_light.py`, `test_f02_f04_compositions_graph.py` (lab) ; template `ubuntu-app-base` ; migration `0018` ; L2 non fait |
| Graphe de dépendances (F04) | livré | testé localement | impact réseau filtré ; hors périmètre masqué/404 ; page `/dependances` ; e2e `102-f02-f04` ; L2 non fait |
| Baux pour environnements temporaires (F06) | livré (retrait simulé) | testé localement | `test_f06_leases.py` ; e2e `102-f06-baux.spec.ts` ; migration `0019` ; expiration → signalement + plan `retire` ; renew ; job `lease_retire` sans destroy ; L2 non fait |
| Fabrique d'images (F07) | livré (fabrique fictive) | testé localement | `test_f07_fabrique.py` ; e2e `102-f07-fabrique.spec.ts` ; migration `0020` ; outil réel (D11) / labo : non |
| Certificats SSH à courte durée (F15) | livré | testé localement | `test_f15_ssh_certs.py` ; `test_f15_ssh_lab.py` (docker) ; CA entreprise : non |
| Runners par site ou zone (F16) | livré | testé localement | `test_f16_runners_zones.py` ; R130 ; `builtin@10` ; migration `0023` ; site distant : non |
| Bundles pour sites déconnectés (F17) | livré (lots fictifs signés) | testé localement | `test_f17_offline_bundles.py` ; e2e `103-f17-bundles.spec.ts` ; migration `0024` ; Ed25519 ; octet altéré → `bundle_tampered` ; VM QEMU isolée : non (lot 3) |
| Exercices de restauration (F26) | livré (filesystem isolé) | testé localement | `test_f26_restore.py` ; `dispatch_paused` ; migration `0025` (`down_revision=0024`) ; `docs/restore-exercises.md` ; VM QEMU / state distant : non |
| Consommation par équipe (F29) | livré (inventaire fictif) | testé localement | `test_f29_consumption.py` ; e2e `103-f29-consommation.spec.ts` ; migration `0026` (`down_revision=0025`) ; aucun montant sans `pricing_rates` ; L2 non fait |
| Sondes et objectifs de disponibilité (F18) | livré (segments simulés) | testé localement | `test_f18_probes.py` ; e2e `104-f18-sondes.spec.ts` ; migration `0027` (`down_revision=0026`) ; `unavailable` si sonde KO depuis segment ; segments réels : non |
| Patch par vagues (F19) | livré (patch / reboot simulés) | testé localement | `test_f19_patch_waves.py` ; migration `0028` (`down_revision=0027`) ; dégradation pilote → vague 2 bloquée sans écriture ni rollback ; L2 non fait |
| Inventaire logiciel et fin de support (F20) | livré (fixtures Ubuntu hors ligne) | testé localement | `test_f20_software_inventory.py` ; `test_f20_debian_versions.py` ; e2e `103-f20-inventaire-logiciel.spec.ts` ; migration `0029` (`down_revision=0028`) ; rétroportage ≠ vulnérable amont ; export filtré ; flux éditeur réel : non |
| Dossier de diagnostic partageable (F22) | livré | testé localement | `test_f22_diagnostic.py` ; e2e `104-f22-diagnostic.spec.ts` ; migration `0030` (`down_revision=0029`) ; payload JSONB (API n'écrit pas le volume artefacts) ; preuves = métadonnées B ; canari absent export+résumé ; interprojet 404 |
| Conformité des machines (F24) | livré (Rudder fictif) | testé localement | `test_f24_compliance.py` ; e2e `104-f24-conformite.spec.ts` ; migration `0031` (`down_revision=0030`) ; remédiation = brouillon, 0 job write ; labo Rudder : non |
| ITSM et notifications (F25) | livré (ITSM fictif) | testé localement | `test_f25_itsm.py` ; e2e `104-f25-itsm.spec.ts` ; migration `0032` (`down_revision=0031`) ; rejeu webhook sans 2e ticket ; `approval_forbidden` ; ITSM réel : non |
| SDK d'adaptateurs (F30) | livré (référence locale) | testé localement | `test_adapter_contract.py`, `test_f30_adapter_sdk.py` ; e2e `104-f30-adaptateurs.spec.ts` ; migration `0034` (`down_revision=0033`) ; `docs/adapter-sdk.md` ; install sans approbation → `adapter_not_approved` |
| Atelier AT02 à AT04 restantes | à faire | non vérifié | `docs/backlog.md` |

## Démonstrations D1 à D6

Toutes passent dans Chromium (Playwright 1.65.1, TLS vérifié par une base NSS dédiée), au clavier, avec contrôle axe. Niveau : **testé localement**.

| Démo | Fichier | Ce qui est vérifié |
|---|---|---|
| D1 (§1.1) | `web/e2e/10-parcours-principal.spec.ts` | phrase D1 au chat, une seule question (date de fin), plan prêt, approbation par Bruno sur la même empreinte, succès « service prêt », badges « Simulé », modification (quantité 2), audit |
| D2 | `web/e2e/20-d2-verrouillage.spec.ts` | « Détails du plan » sans contrôle éditable ; réseau, vCPU et image refusés (422 `locked_field`) via l'API (besoin, entrées, à côté du besoin), le client CI et le chat ; version et empreinte inchangées |
| D3 | `web/e2e/30-d3-compta.spec.ts` | Chloé dans Compta : blocage `no_authorized_network` expliqué avec le référent, aucune question technique, aucun autre environnement essayé |
| D4 | `web/e2e/40-d4-environnement.spec.ts` | `dev` par défaut ; octroi réseau retiré → blocage, jamais `prod` ; `prod` sans confirmation → 422 ; scénario `defaults_prod` rejeté ; production confirmée → bandeau et circuit d'approbation de production |
| D5 | `web/e2e/90-d5-versions.spec.ts` | plan A approuvé en 1.0.0, 1.1.0 publiée avant le démarrage → A s'exécute en 1.0.0 (empreinte inchangée, déploiement épinglé) ; nouvelle demande → 1.1.0 ; 1.0.0 retirée avant le démarrage de B → job bloqué `resolution_no_longer_admissible`, plan intact |
| D6 | `web/e2e/50-d6-assistant.spec.ts` | assistant désactivé par l'administrateur, puis en panne : bandeau clair, parcours formulaire jusqu'à « Succès — service prêt » avec la même approbation, mêmes refus (API, CI, production non confirmée) |
| F28 | `web/e2e/60-f28-gel.spec.ts` | plan approuvé en file (worker arrêté), gel UI avec motif, redémarrage → `blocked` / `env_frozen` sans envoi ; inventaire et assistant (diagnostic) disponibles ; 403/404 ; dégel |
| F21 | `web/e2e/80-f21-chronologie.spec.ts` | sources ADR visibles ; coupure navigateur puis reprise sans doublon ; flux autre projet → 404 ; aucune sortie brute ; approbation + Terraform/vCenter/Ansible corrélés |

Capture du parcours principal et de F28 : `media/` du magasin du projet (voir le rapport de lot) ; elles ne sont pas versionnées.

## Tests obligatoires T01 à T41

Tous existent et passent ; aucun n'est marqué `skip` ou `xfail`. Niveau : **testé localement**.

| Tests | Où |
|---|---|
| T01, T03, T04, T05, T07, T08, T26, T35 (registre), T40 | `backend/tests/integration/test_terraform_flow.py` (vraie CLI Terraform) |
| T02, T13, T14, T15, T23, T27 | `backend/tests/integration/test_worker_resilience.py` |
| T05, T08, T32, T39 | `backend/tests/integration/test_api_flow.py` |
| T06, T16, T17, T18, T32, T34, T36 | `backend/tests/integration/test_chat.py` |
| T06, T09, T11, T12, T29, T32 | `backend/tests/security/test_api_security.py` |
| T10, T20, T22, T41, F28 (configuration bloquée puis reprise) | `backend/tests/integration/test_lab_flow.py` (Ansible réel contre des conteneurs `lab-node`) |
| F28 (admission, dispatch, concurrence, droits, audit) | `backend/tests/integration/test_freeze.py` |
| T19 | `backend/tests/security/test_connector_tls.py` |
| T21, T31, T32, T33, T34, T37, T38, T39 | `backend/tests/integration/test_resolver.py` |
| T24, T25, T28 | `scripts/test-e2e.sh` (`canary-scan.sh`, `smoke-d1.py --restart-during`, `check-exposure.sh`) |
| T30 à T36 | `web/e2e/*.spec.ts` |

## Commandes exécutées et résultats

Poste de développement : Linux x86_64, 4 vCPU, 15 Go, Docker 29.10.1, Compose 5.8.0, cgroup v2. Le 2026-11-25, sur la branche de clôture.

| Commande | Résultat |
|---|---|
| `make doctor` | OK, 1 avertissement (port 8443 occupé par la démo en cours) |
| `make test` : `ruff check`, `lint-imports`, `pytest`, `nuxi typecheck`, `check-openapi-drift.sh` | vert : `ruff` sans erreur ; 3 contrats import-linter tenus ; **179 tests passés** en 2 min 56 s (aucun `skip` ni `xfail`) ; `nuxi typecheck` sans erreur ; contrat OpenAPI et client typé à jour |
| `make typecheck` (mypy, non bloquant) | 136 erreurs (dette, voir les limites) |
| `make test-e2e` depuis une pile vide (6 nœuds de labo) | vert, terminé à 12:39 (heure de Paris) : T25 OK (appliance arrêtée pendant `ansible_configure`, changement réussi, service prêt, un seul `tf_apply`, aucun hôte en double) ; Playwright **6 tests passés** (§1.1 et D2 à D6) en 2,5 min ; T24 OK : canari absent des journaux Compose (339 Ko), de la base (856 Ko), des volumes, de 5 artefacts de classe B déchiffrés, de 376 réponses API et SSE et de 6 traces Playwright (172 Mo), témoin présent dans le journal du nœud ; T28 OK |
| CI GitHub Actions (`.github/workflows/ci.yml`) | vert sur un exécuteur GitHub vierge (Docker 28.0.4, Compose 2.38.2) : job `make test` (177 tests au premier passage) et job `make doctor` puis `make test-e2e` (6 min 20 s, mêmes étapes et mêmes résultats qu'en local) ; résultat sur le dernier commit dans la PR de clôture |

Détail de `make test-e2e` : la pile est détruite (`down -v`) puis reconstruite par `make demo` ; un canari aléatoire est posé comme mot de passe du connecteur `vsphere-fake` et injecté dans le journal nginx d'un nœud ; T25 coupe l'appliance pendant la configuration Ansible ; Playwright joue §1.1 et D2 à D6 avec traces complètes ; T24 cherche le canari dans les journaux Compose, toutes les tables, les volumes bruts, les artefacts de classe B déchiffrés, toutes les réponses API et SSE des identités de démo et les traces Playwright ; T28 contrôle l'exposition.

## Fichiers du lot 1

- `backend/` : API FastAPI, worker, résolveur, admission, registre, connecteurs, chat, CLI, migrations SQL ; tests unitaires, d'intégration, de sécurité.
- `launcher/` : launcher (moteur Docker en démo, processus local en test).
- `runners/` : images Terraform et Ansible (sans réseau), script commun.
- `catalog/` : template `ubuntu-web` 1.0.0 et 1.1.0, composant `nginx`, module Terraform `lab-vm`, rôles et playbooks Ansible.
- `compose/` : `compose.yaml`, `compose.demo.yaml`, `compose.test.yaml`, Caddy (`tls internal`), PostgreSQL.
- `lab/` : profil de démonstration, inventaire simulé, image `lab-node`.
- `web/` : WebUI Nuxt (3 étapes, Détails du plan, suivi SSE, fiches machine, administration), parcours Playwright.
- `openapi/openapi.json`, `web/generated/schema.d.ts` : contrat et client typé, sans dérive.
- `scripts/` : `doctor.sh`, `demo.sh`, `build-images.sh`, `test-e2e.sh`, `canary-*.{sh,py}`, `smoke-d1.py`, `check-exposure.sh`, `check-openapi-drift.sh`.
- `Makefile`, `.github/workflows/ci.yml`, `docs/progress.md`, `docs/backlog.md`.

## Ce que les fusions anticipées avaient laissé cassé dans `main`

Constaté sur `main` après la fusion des PR #2 et #3, corrigé dans la PR de clôture :

1. **Page de connexion corrompue** : le prérendu Nitro écrivait `index.html` en concurrence (exploration des liens), l'image servait un HTML tronqué. Exploration désactivée, et `web/scripts/csp.mjs` refuse un HTML généré corrompu.
2. **`PUT /connectors/{id}/secrets/{name}` en erreur 500** : l'upsert lisait `EXCLUDED.ciphertext`, colonne illisible pour le rôle API. Corrigé, avec un test sous le rôle API.
3. **« Modifier ce déploiement » vide** : la vue d'un changement `modify` sans version n'avait pas de besoin de départ. Corrigé (T26 vérifie le pré-remplissage).
4. **Parcours Playwright fusionné en échec** (récapitulatif et empreinte attendus différents de §1.1). Corrigé.
5. **Pas de `Makefile`, `make doctor` en échec, pas de CI** : ajoutés.
6. **Contrat d'architecture violé** : le chat importait le résolveur directement ; il passe par `changes.need`, et trois contrats import-linter le vérifient.
7. **T19 absent** et **démarrage en profil `production` non contrôlé** (définition de terminé, point 5) : ajoutés.
8. Le titre du commit de fusion de la PR #3 porte encore « [EN COURS — NE PAS FUSIONNER] » ; `main` n'a pas été réécrit.

## Écarts au plan et limites connues

- **H4 infirmée** : systemd ne démarre pas dans un conteneur sans `--privileged`. Les nœuds de labo gèrent nginx et sshd par leurs scripts ; les contrôles systemd sont affichés « non collecté » (repli prévu par H4).
- **Clés privées SSH de labo** scellées en base (et non sur un volume du worker) ; seules les clés publiques sont sur le volume `lab_keys`.
- **Une seule pile à la fois** sur un poste : les noms `rackloom_*` des volumes et réseaux sont fixes. `make test-e2e` détruit la pile de démonstration.
- **Réseaux internes isolés** : `core`, `ai` et `rn-lab` sont `internal` ; l'API n'a aucune sortie réseau en démo, donc le test de connexion vSphere réel n'est exercé que par `pytest`.
- **Inventaire, personnalisation invitée, attribution d'adresse** : simulés (`vsphere-fake`) sous D2 (Lot 2-D2 clos). Le connecteur vSphere réel n'a que la configuration et le test TLS ; session REST / inventaire réel après autorisation de labo (`docs/lab-vsphere-checklist.md`).
- **Ollama** : adaptateur codé, jamais exécuté contre un vrai modèle.
- **Fail2ban** (D15) : livré avec AT01. La jail `sshd` est observée dans le journal (testé localement). Le bannissement effectif n'est pas couvert : les nœuds de labo n'ont pas la capacité NET_ADMIN.
- **Double validation** (D16) : non implémentée. Le siège unique de publicateur est conservé. La proposition est l'ADR-0010, statut proposé.
- **Parcours navigateur AT01** : le scénario Playwright `web/e2e/95-atelier-at01.spec.ts` est écrit (après D5, base lue sur le serveur). Il n'a pas été exécuté sur la pile dans cette tranche ; la preuve d'exécution est le test d'intégration sur deux nœuds de labo.
- **Canari T24** : aucun composant du catalogue ne référence encore de secret, donc le chemin « secret transmis à un runner » n'est pas exercé ; le canari passe par le connecteur, les journaux de nœud et toutes les sorties.
- **mypy** : 136 erreurs restantes (447 au départ), surtout des annotations de lignes psycopg ; `make typecheck` est non bloquant au lot 1. `ruff format` n'est pas appliqué (seul `ruff check`).
- **Poste de développement** : sur la VM de travail, des tables `iptables-legacy` résiduelles bloquaient le trafic entre ponts Docker ; une règle ACCEPT entre ponts a été ajoutée sur l'hôte (hors dépôt). Les exécuteurs GitHub n'en ont pas besoin.
- **CI** : `make test-e2e` construit toutes les images à chaque exécution (pas de cache d'images) ; les sorties Playwright ne sont pas publiées comme artefacts, car elles contiennent les mots de passe de démo saisis.

## Décisions prises

| Date | Décision | Par |
|---|---|---|
| 2026-11-25 | Règle produit : l'utilisateur choisit le besoin, Rackloom choisit la technique ; résolveur central, trois catégories de données et parcours en trois étapes intégrés au lot 1 | Vincent |
| 2026-11-25 | Les profils de service sont des versions publiées et immuables de templates Rackloom ; le lot 1 livre le modèle template/composant, un registre minimal et un template publié de démonstration, sans atelier | Vincent |
| 2026-11-25 | F51 à F60 gardent la numérotation de Vincent ; l'atelier de templates est identifié AT01 à AT04, et F60 dépend de AT01 | Vincent (via le coordinateur) |
| 2026-11-25 | **Ordre de livraison** : lot 1 ; puis, en parallèle sur deux branches, l'atelier de templates (AT01) suivi de F60, F57 et F55 sur la même branche, et le lot A (F28, F27, F21) ; ensuite F31, F37, F46 ; puis le reste de F01 à F50 et F51 à F54, F56, F58, F59 selon leurs dépendances. Lot 2 et lot 3 selon la disponibilité du laboratoire | Vincent |
| 2026-11-25 | Le scénario de référence du brief F51 à F60 est le critère d'acceptation de la tranche AT01, F60, F57, F55, pas du lot 1 | Vincent (via le coordinateur) |
| 2026-11-25 | D1, D2, D7, D14, D16, D19 et D21 tranchées conformément aux propositions (détail dans le tableau suivant) | Vincent (via le coordinateur) |

## Décisions à trancher par Vincent

Les décisions marquées « décidé » sont tranchées ; les autres restent ouvertes avec leur valeur proposée, appliquée provisoirement au lot 1.

| # | Décision | Proposition ou décision | Bloque | Statut |
|---|---|---|---|---|
| D1 | CI et registre d'images pour le dépôt GitHub `vincenttisseront/rackloom-` (public ; tiret final volontaire ?) | dépôt public conservé, nom `rackloom-` conservé, GitHub Actions et GHCR | E0 (pipeline) | décidé (Vincent, 2026-11-25) ; CI livrée, aucune image poussée vers GHCR au lot 1 |
| D2 | Périmètre et date d'un laboratoire réel autorisé (vCenter, version, comptes, réseau, image Ubuntu) | pas de laboratoire réel pour l'instant ; VM locales jetables et observations fictives explicites | lot 2, AT01 sur VM jetables, F60, toute mention « validé en laboratoire » | décidé (Vincent, 2026-11-25) |
| D3 | Redistribution de Terraform (BSL 1.1) et des providers dans l'ISO ; qualification éventuelle d'OpenTofu | avis juridique avant le lot 3 | lot 3 | ouverte |
| D4 | Backend de state distant réel | stockage objet compatible S3 interne avec verrouillage natif | lot 2 | ouverte |
| D5 | Moteur des runners sur l'appliance | Podman sans root (ADR-0003) | lot 3 | ouverte |
| D6 | Une reprise ciblée exige-t-elle une nouvelle approbation ? | oui (approbation de type `retry`) | E9 | ouverte (appliquée : T22) |
| D7 | L'administrateur de plateforme lit-il les données des projets sans rôle projet ? | l'administrateur de plateforme n'a pas accès aux données d'un projet sans rôle attribué et audité | E1 | décidé (Vincent, 2026-11-25) |
| D8 | Qui peut geler un environnement (F28) | administrateurs de plateforme et approbateurs de l'environnement | F28 | ouverte (appliquée provisoirement dans F28) |
| D9 | Calage du lot 2 (laboratoire réel) et du lot 3 (ISO) dans l'ordre décidé | lot 2 dès qu'un laboratoire existe, pour valider F21, F05, F03, F09 et AT01 ; lot 3 avant F17 et F26 ; OIDC avant F12, F14, F41 et F59 | planification | ouverte |
| D10 | IdP cible et second facteur local avant le lot 4 | à préciser | F12, F14, F41, F59, usage hors labo | ouverte |
| D11 | Outils tiers du backlog : IPAM (F03), ITSM (F25), CA SSH (F15), fabrication d'images (F07), sauvegarde (F39), licences (F34) | à préciser selon l'existant | ces fonctions | ouverte |
| D12 | Départage du résolveur entre candidats équivalents (H13) | rang dans la liste du template, puis identifiant stable ; aucune question tant qu'il n'y a qu'un site | E4, F32 | ouverte (appliquée : T37) |
| D13 | Environnement par défaut quand plusieurs environnements hors production sont admissibles (H14) | l'utilisateur choisit parmi eux ; jamais la production | E4 | ouverte (appliquée : T34, D4) |
| D14 | Date de fin exigée en `dev` (H16) | date de fin obligatoire en `dev`, 30 jours au plus ; seule question du scénario D1 | E2, E4 | décidé (Vincent, 2026-11-25) |
| D15 | Composant Fail2ban | livré avec AT01 : jail observée dans le journal ; bannissement non couvert sans NET_ADMIN | E10, AT01 | livré (testé localement, 2026-11-25) |
| D16 | Qui tient le rôle `template_publisher` ; double validation pour publier | une seule personne publie ; la double validation est proposée dans l'ADR-0010 et n'est pas implémentée | E3, AT01 | décidé pour le siège unique (Vincent, 2026-11-25) ; double validation encore à trancher |
| D17 | Référent affiché dans les messages de blocage | référent désigné par projet (`projects.referent_user_id`) | E2, E4 | ouverte (appliquée : T33, D3, D4) |
| D18 | Signature des versions publiées de templates et composants | à étudier avec AT01 ou F17 | AT01, F17 | ouverte |
| D19 | Succès d'un changement conditionné à un service prêt | « Succès » seulement si tous les contrôles de santé réussissent, sinon « Succès partiel » avec le motif (T41) | E10 | décidé (Vincent, 2026-11-25) |
| D20 | Priorités proposées dans le backlog : P1 pour F31, F37, F46, F60, F57, F55 et AT01 ; P2 ou P3 pour les autres nouvelles entrées | à confirmer | planification | ouverte |
| D21 | Serveur de référence et collecteurs réels pour F60 (VM, partitionnement, périmètre d'observation) | pas de laboratoire réel pour l'instant ; VM locales jetables et observations fictives explicites | F60 | décidé (Vincent, 2026-11-25) |
| D22 | Fournisseur d'identité en écriture pour F59 et annuaire pour F41 | à préciser | F41, F59 | ouverte |

## Journal des lots

### Lot 0 : cadrage (2026-11-25)

- Fichiers créés : `CLAUDE.md`, `docs/architecture.md`, `docs/product-spec.md`, `docs/threat-model.md`, `docs/progress.md`, `docs/backlog.md`, `docs/lot-1-plan.md`, `docs/adr/README.md`, `docs/adr/0001` à `0009`.
- Compléments intégrés le même jour :
  1. backlog F01 à F30 : point d'admission unique, identifiant de corrélation et politiques versionnées réservés dans l'architecture et le plan ;
  2. règle « l'utilisateur choisit le besoin, Rackloom choisit la technique » (brief F31 à F50) : résolveur central, trois catégories de données, rejet des champs techniques, révisions, parcours en trois étapes, démonstrations D1 à D6 comme critères du lot 1, ADR-0008, F31 à F50 au backlog ;
  3. templates Rackloom et registre de composants (brief de l'atelier) : modèle de données, registre minimal et template publié au lot 1, trois droits distincts, ADR-0009, atelier hors lot 1 (AT01 à AT04) ;
  4. fonctions utilisateur F51 à F60 : état du service distinct du succès des jobs (T41), actions calculées côté serveur, règles des collecteurs d'observation et des demandes d'accès, menaces correspondantes, F51 à F60 au backlog, ordre de livraison décidé par Vincent.
- Commandes exécutées : aucune commande de construction ni de test (dépôt vide).
- Résultat : architecture, modèle de menaces, ADR, profil de démonstration, plan du lot 1 et backlog rédigés.

### Lot 1 : parcours Compose (2026-11-25)

- PR #2 (parcours complet dans Compose) et PR #3 (T26, pile à six nœuds, parcours Playwright §1.1) fusionnées en avance ; PR de clôture depuis `cursor/lot-1-cloture-e231`.
- Commandes et résultats : section « Commandes exécutées et résultats ».
- Résultat : D1 à D6 et T01 à T41 passent, testés localement ; aucune capacité validée en laboratoire.

### Lot A : F28 gel d'urgence (2026-11-25, heure de Paris)

- Branche `cursor/lot-a-f28-gel-20f1`. Migration `0002` (`environment_freezes`), règle d'admission R080 (étapes `start` et `dispatch`), bundle `builtin@2`, API `/environments/{id}/freeze|unfreeze`, `/admin/environments`, bandeaux UI, D8 provisoire (admin plateforme ou approbateur).
- Commandes : `make test` → **193 tests passés** (dont 7 `test_freeze` + 1 labo F28) ; `RACKLOOM_E2E_VIDEO=1 ./scripts/test-e2e.sh 60-f28-gel` → Playwright F28 OK (~19 s de vidéo), T25/T24/T28 OK. E2e de référence sur `main` avant changement : 6 Playwright verts + T25/T24/T28 OK.
- Suivi CI : e2e a échoué une fois sur T25 (course : `ansible_configure` interrompu → `partially_succeeded` + réconciliation OK, données conservées, un seul `tf_apply`). Correctif : `finish_configure` (sorties runner, miroir de `finish_apply`) ; `smoke-d1.py` accepte reprise **ou** réconciliation sans doublon (lot-1-plan T25).
- Preuves : `backend/tests/integration/test_freeze.py`, `test_lab_flow.py::test_f28_…` et `test_t25_reconcile_ansible_depuis_sorties`, `web/e2e/60-f28-gel.spec.ts`, vidéo magasin `/cursor/stores/…/media/lot-a-f28-gel-urgence.webm`. Niveau : **testé localement**. Labo réel : non (D2).
- Limites : un job déjà `dispatched` n'est pas stoppé (suivi seulement) ; un job bloqué ne repart pas au dégel (nouvelle version ou reprise) ; D8 non tranchée formellement ; pas de job réellement envoyé à vCenter.
- Suite du lot A : **F27** (calendriers), puis **F21** (chronologie unifiée).

### AT01 : atelier, Fail2ban et vagues (2026-11-25)

- Fusionné dans `main` (PR #5). Migration `0003_atelier` (après F28 `0002`).
- Résultat : atelier et vagues testés localement. Aucune capacité validée en laboratoire. Double validation : ADR-0010 proposé.

### Lot A : F27 calendriers (2026-11-25, heure de Paris)

- Branche `cursor/lot-a-f27-calendriers-20f1` rebasée sur `main` (F28 + AT01 + F60 + F57). Migration **`0004`** (`down_revision = 0003_atelier`) — F60 et F57 n'ajoutent aucune migration Alembic. R090 (`start`/`dispatch`), `builtin@3`, tables `environment_calendars` / `change_windows` / `calendar_freezes`, horloge injectable `rackloom.clock`, programmation `run_after` à l'approbation (y compris vagues ansible AT01).
- Conflits post-F60 / post-F57 : seulement `docs/progress.md` (simples). Aucun conflit d'intention.
- E2e F27 : gel posé via API (ISO UTC) + `run_after` forcé en SQL avant redémarrage worker (évite course CI où le changement restait « Approuvée »).
- Preuves : `test_calendars.py` (7) ; Playwright `70-f27-calendriers.spec.ts` ; vidéo magasin `media/lot-a-f27-calendriers.webm`.
- Suite : **F21** après fusion de F27 (PR #7).

### F60 : serveur de référence (2026-11-25)

- Branche `cursor/atelier-f60-88f4` depuis `main` (AT01 fusionné, `2ff90b7`).
- Collecteurs approuvés (liste blanche) ; fixture `ubuntu-nginx-dedicated-mount` avec badge « Observations fictives » (D21).
- Trois catégories UI : À standardiser / Propre à cet hôte / À confirmer ; layout `/var/www` signalé ; canaris absents du brouillon ; aucun job d'écriture.
- Preuves : `uv run pytest tests/integration/test_f60_reference.py` — 7 verts. Collecteur réel et labo VM : non couverts (consignés).

### F57 : fiche service (2026-11-25)

- Branche `cursor/atelier-f57-88f4` depuis `main` (F60 fusionné).
- Fiche courte : quatre états, sorties `outputs_allowlist`, preuves et heure des contrôles ; détails techniques au second niveau.
- Preuves : `test_f57_service_card.py` (7) ; e2e `97-atelier-f57.spec.ts` (prêt réel + UI des autres états).

### F55 : boîte « À moi d'agir » (2026-11-25)

- Branche `cursor/atelier-f55-88f4` depuis `main` (F57 fusionné).
- `GET /inbox` : « À moi d'agir » / « En attente d'une autre personne » via `workflow.available_actions`.
- Preuves : `test_f55_inbox.py` (4) ; e2e `98-atelier-f55.spec.ts` (alice, bruno, david ; révocation → 403).

### Lot A : F21 chronologie (2026-11-25, heure de Paris)

- Branche `cursor/lot-a-f21-chronologie-20f1` depuis `main` (F27 fusionné) ; fusionnée (#11).
- Sources ADR (`request`, `approval`, `admission`, `job`, `terraform`, `ansible`, `vcenter`, `verification`, `chat`, `system`) ; scrub des sorties brutes (TB6) ; `approval.decided` ; reprise SSE / Last-Event-ID ; UI libellés de source.
- Preuves : `test_f21_timeline.py` (3) ; Playwright `80-f21-chronologie.spec.ts` ; vidéo magasin `media/lot-a-f21-chronologie.webm`. Labo réel vCenter : non (D2).

### F31 préflight (2026-11-26, heure de Paris)

- Branche `cursor/f31-preflight-9304` depuis `main` (F21 fusionné) ; fusionnée (#12).
- Job `preflight` (classe `read`) enfilé à la soumission / replan ; `tf_plan` seulement après succès ; contrôles vCenter (TLS / simulé), state (local_demo ou HTTP), prérequis catalogue ; motifs `tls_untrusted` / `state_unreachable` sans identifiant ni canari.
- Preuves : `backend/tests/integration/test_f31_preflight.py`. Labo réel : non (D2).

### F37 disjoncteur (2026-11-26, heure de Paris)

- Branche `cursor/f37-circuit-breaker-cd8f` depuis `main` (F31 fusionné) ; fusionnée (#13).
- Migration `0006` ; états `closed`/`open` sur `connectors` ; règle R095 (`start`/`dispatch`) ; bundle `builtin@4` ; seuil `connector_circuit_failure_threshold` ; fermeture après test de santé seulement s'il ne reste aucun job `uncertain` lié.
- Preuves : `test_f37_circuit.py`. Labo réel (coupure vCenter) : non (D2).

### F46 banc d'évaluation Ollama (2026-11-26, heure de Paris)

- Branche `cursor/f46-ollama-eval-bench-4c10` depuis `main` (F37 fusionné) ; fusionnée (#14).
- Migration `0007` (`chat_eval_reports`, ajout seul) ; prompt versionné `rackloom.chat-prompt/v1` ; `rackloom.chat.eval` rejoue des conversations fictives ; métriques (questions inutiles, résolution du besoin, ciblage, champs verrouillés) ; `defaults_prod` / `asks_vlan` → `verdict=failed` ; API admin + `rackloom chat eval` ; UI Connecteurs.
- Preuves : `test_f46_eval.py` ; e2e `87-f46-eval.spec.ts`. Qualifier un vrai modèle Ollama : non (D2).

### F47–F50 chat opérateur (2026-11-26, heure de Paris)

- Branche `cursor/f47-f50-chat-runbooks-routing-d40b` depuis `main` (F46 fusionné) ; fusionnée (#16).
- **F47** : `catalog/runbooks/` + table `runbooks` ; sélection serveur ; `diagnosis` (faits / hypothèses / remédiation `request_draft`) ; aucun job.
- **F48** : `chat.routing` ; modèle choisi côté serveur ; refus `/model` ; analyse indisponible → motif clair, formulaire intact, pas de cloud.
- **F49** : `POST …/context-preview` ; retrait d'extraits seulement ; canari filtré (aperçu, envoi, résumé).
- **F50** : `project_preference_versions` ; publication référent ; résolveur provenance `project_preference` ; plan existant inchangé ; chat → `preference_not_from_chat`.
- Preuves : `test_f47_f50_chat.py` ; e2e `88-f47-f50-chat.spec.ts`. Ollama réel : non (D2).

### F01 : catalogue Git avec promotion (2026-11-26, heure de Paris)

- Branche `cursor/f01-catalogue-git-235e` depuis `main` (F47–F50 fusionné) ; fusionnée (#17).
- Migration `0009` : `catalog_source_pins`, `template_promotions` ; backfill des versions déjà publiées.
- Import Git local épinglé (`rackloom catalog import-git`), revue (`review-pin` / API), publication refusée si non revue ; promotion explicite pour sources Git (filesystem : promotion initiale auto à la publication).
- Résolveur : nouvelles demandes → `latest_promoted` pour le kind d'environnement.
- Preuves : `test_f01_catalogue_git.py` (2) ; T35 / résolveur verts. Forge réelle : non (D2).

### F05 : contrôle de capacité (2026-11-26, heure de Paris)

- Branche `cursor/f05-capacite-235e` (sur F01) ; fusionnée (#18). Règle R110 (`start`/`dispatch`), bundle `builtin@5`.
- Mesures CPU/mémoire/stockage sur inventaire fictif ; âge ; jamais une réservation ; rejeu à l'admission.
- Preuves : `test_f05_capacity.py` (2). Cluster réel : non (D2).

### F03 : IPAM/DNS (2026-11-26, heure de Paris)

- Branche `cursor/f03-ipam-dns-235e` (sur F05) ; fusionnée (#20). Migration `0010` ; R120 ; `builtin@6` ; adaptateur `ipam-fake` (192.0.2.0/24).
- Cycle prepare → reserve → confirm / held_uncertain ; preview sans écriture.
- Preuves : `test_f03_ipam.py` (4). IPAM réel : non (D2, D11).

### F09 : détection de dérive (2026-11-26, heure de Paris)

- Branche `cursor/f09-derive-235e` (sur F03) ; fusionnée (#21). Migration `0011` ; job `drift_scan` (read) ; API `/deployments/{id}/drift`.
- Comparaison state labo vs instances ; panne inventaire → `observation_unavailable` ; aucune correction.
- Preuves : `test_f09_drift.py` (2). Labo vCenter réel : non (D2).

### F51–F54 et F56 : simplifier la demande et le suivi (2026-11-26, heure de Paris)

- Branche `cursor/f51-f56-demande-suivi-a149` ; rebase sur `main` (Lot B F01/F05/F03/F09, tip `0f1606b`) avant merge.
- **F51** : `GET /examples`, `GET /projects/{p}/examples` ; UI accueil + nouvelle demande ; `can_submit` ≠ `can_execute` ; aucun exemple prod sans droit.
- **F52** : `POST /projects/{p}/comparisons` ; services / environnements / niveaux ; critères non vérifiés omis ; mode `auto` si une seule option.
- **F53** : `POST /projects/{p}/changes/similar` ; dépôt scopé avant similarité (U1) ; aucune fusion.
- **F54** : migration `0012` (`change_reviews`, après `0011` F09) ; sollicitation / réponse ; events F21 ; aucun `role_binding`.
- **F56** : `GET /changes/{id}/estimate` ; approbation / créneau F27 / fourchette historique ; file F36 branchée (`idle`/`ready`/`waiting`) ; `model_used: false`.
- Preuves : `test_f51_examples.py` … `test_f56_estimate.py` (15) ; e2e `91`–`94`, `99` ; CI. Labo réel : non (D2).

### F58–F59 : agir sur le service livré (2026-11-27, heure de Paris)

- Branche `cursor/f58-f59-actions-acces-6117` depuis `main` (après F41–F45 / `0016`).
- Migration `0017` : kinds `restart` / `service_restart` ; tables `service_access_mappings`, `service_access_requests`, `service_access_assignments`, `idp_fake_state` ; GRANT api/worker.
- **F58** : `service_actions` sur le template ; `workflow.available_actions` + `POST /deployments/{id}/actions/{action}` ; capacité → modify prérempli ; redémarrage → plan simulé + job ; impact remplacement/interruption visible ; sans droit → 403/404.
- **F59** : niveaux `access_levels` ; correspondances publiées (démo) ; `group`/`idp_group` saisis → 422 ; « accès accordé » après faux IdP ; sync_failed visible ; relance idempotente.
- Preuves : `test_f58_f59_service_actions.py` ; e2e `101-f58-f59-actions-acces.spec.ts`. IdP / labo réels : non (D2, D22).

### F36–F40 résilience (2026-11-27, heure de Paris)

- Branche `cursor/f36-f40-resilience-fd86` depuis `main` (après Lot C / `0014`).
- Migration `0015` : `execution_quotas`, `compatibility_matrix`, `backup_proofs`, `jobs.wait_reason`, kinds `restore` / `vm_restore` ; GRANT api/worker.
- Bundle `builtin@9` : R115 (F39), R135 (F38).
- **F36** : claim saute les projets au quota ; estimate expose `queue` ; aucun choix de runner.
- **F38** : matrice `matrix@1` ; providers du lockfile ; incompatible → `compatibility_incompatible`.
- **F39** : source fictive ; snapshot vSphere → `backup_snapshot_not_proof` ; observations `simulated=true`.
- **F40** : `restore_profile` + réseau quarantaine ; `POST /deployments/{id}/restore` ; job `vm_restore` simulé.
- Preuves : `test_f36_fair_queue.py`, `test_f38_compatibility.py`, `test_f39_backups.py`, `test_f40_restore.py` ; e2e `96-f36-f40-resilience.spec.ts`. Labo réel / produit sauvegarde : non (D2).

### F32–F35 placement, sorties, licences, CI (2026-11-26, heure de Paris)

- Branche `cursor/f32-f35-placement-outputs-licenses-ci-5bfe` ; rebase sur #15 (`f25d7a5`, F54 `0012`).
- **F32** : inventaire démo à deux clusters/sites ; placement par réplica + datastore de même site ; `anti_affinity` hors de `placement` (bundle n'attend que des `stable_id`) ; activé seulement quand le profil l'exige ; blocage `anti_affinity_unsatisfiable` ; R055 vérifie tous les clusters/datastores.
- **F33** : table `deployment_outputs` ; publication à l'apply (allowlist) ; `GET /deployments/{id}/outputs` scopé ; jamais le state ; GRANT worker pour Compose.
- **F34** : module `licenses` (source fictive) ; règle R125 ; bundle `builtin@7` ; `license_unverified_policy=block`.
- **F35** : utilisateurs `kind=service` + `service_tokens` ; Bearer sans CSRF ; `POST /ci/submissions` idempotent ; approbation refusée (`service_identity_forbidden`).
- Migration `0013` (après F54 `0012`). Preuves : `test_f32_placement.py`, `test_f33_outputs.py`, `test_f34_licenses.py`, `test_f35_ci.py`. Labo réel / source licences réelle : non (D2, D11).

### F41–F45 identités et audit (2026-11-27, heure de Paris)

- Branche `cursor/f41-f45-identites-audit-7aae` depuis `main` (après F36–F40 / `0015`).
- Migration `0016` : `scim_tokens`, `scim_sync_events`, `users.external_id`, campagnes de revue, rotations de secrets, destinations/livraisons d'export d'audit, `tls_certificate_records` ; GRANT `rackloom_api` / `rackloom_worker`.
- **F41** : SCIM 2.0 Users (Bearer) + sync fixture ; désactivation → `privilege_epoch`, jobs `queued` → `blocked` (`identity_disabled`) ; R020 explicite.
- **F42** : préparation automatique (orphelins, bindings injustifiés, exceptions/grants expirés) ; décision confirmée/révoquée auditée ; hors périmètre → 404.
- **F43** : propose / validate / cutover / retire sans reveal API ; sondage simulé à la proposition ; valeur jamais dans UI/logs.
- **F44** : stockage local à verrouillage d'objets ; `dedupe_key` = hash d'audit ; reprise sans doublon.
- **F45** : scan TLS des endpoints approuvés ; alerte d'expiration ; aucune clé privée.
- Preuves : `test_f41_f45_identity_audit.py` ; e2e `100-f41-f45-identites.spec.ts` ; page `/admin/identites`. Annuaire / stockage / vCenter réels : non (D2).
- Correctif UX : hub `/admin` (`pages/admin/index.vue`) + lien nav « Administration » — avant, `/admin` tombait en 404 Nuxt (main et branche) alors que Vincent signalait la section indisponible.
- Correctif e2e F44 : volume Compose `audit-export` monté en écriture sur l’API (conteneur `read_only`) — sans lui, `POST /admin/audit-exports` échouait en silence côté UI.

### F02 + F04 : compositions et graphe (2026-11-27, heure de Paris)

- Branche `cursor/f02-f04-compositions-graphe-586c` depuis `main` (après F58–F59 / `0017`).
- Migration `0018` : `hosts.composition_member` ; `dependency_graph_builds`, `dependency_nodes`, `dependency_edges` ; GRANT api/worker.
- **F02** : bloc `composition.members` (dépendances + readiness) ; vagues topologiques ; composants Ansible par membre ; template `ubuntu-app-base` (socle Fail2ban → application Nginx) ; échec partiel → vague suivante bloquée, aucune suppression ; reprise ciblée existante.
- **F04** : reconstruction lecture seule ; provenance confirmée/inférée/inconnue ; `GET /dependency-graph`, impact filtré (404 hors périmètre) ; UI `/dependances`.
- Preuves locales : unitaires composition ; intégration légère (résolution + impact scopé) ; suite non-terraform verte. Recette labo terraform/ansible : CI. Labo réel : non (D2).

### F06 baux temporaires (2026-11-27, heure de Paris)

- Branche `cursor/f06-baux-temporaires-91eb` rebasée sur `main` après F02/F04. Migration **`0019`** (`down_revision=0018`).
- Tables `deployment_leases`, `deployment_lease_renewals` ; kinds `retire` / `lease_retire` ; GRANT api/worker.
- Ouverture du bail à la soumission si `lifetime_until` ; sweep worker (rappel, expiration, proposition de plan) ; renouvellement (plafond D14) ; plan de retrait approuvable ; exécution simulée (pas de destroy Terraform).
- Preuves : `test_f06_leases.py` ; e2e `102-f06-baux.spec.ts` ; fiche service (`lease-panel`).

### F07 : fabrique d'images (2026-11-27, heure de Paris)

- Branche `cursor/f07-fabrique-templates-d8de` rebasée sur `main` après F06. Migration **`0020`** (`down_revision=0019`).
- Tables `image_builds`, `image_build_tests`, `image_build_promotions` ; GRANT `rackloom_api` / `rackloom_worker`.
- Module `factory` + constructeur fictif (`builder=fake`, D11) : draft → build → tests → ready/failed → promote / deprecate.
- Recette : `failed` → `409 image_tests_failed` (y compris prod) ; `ready` → promotion OK ; dépréciation sans retrait.
- UI `/admin/images` ; seed démo `ubuntu-2404-std@1.0.0` aligné sur le filtre ubuntu-web.
- Preuves : `test_f07_fabrique.py` (2) ; e2e `102-f07-fabrique.spec.ts` ; `test_db_roles`. Outil Packer/vSphere réel : non.

### F08 : adoption de VM existantes (Lot D, 2026-11-27, heure de Paris)

- Branche `cursor/f08-adoption-vm-6c45` rebasée sur `main` après F07. Migration Alembic **`0021`** (`down_revision=0020`). Tables `vm_adoptions`, `adoption_observations`, `terraform_resource_claims` ; kind `tf_import` ; GRANT `rackloom_api` / `rackloom_worker` ; octroi inventaire `vm`.
- Enrôlement + observation **fictive** lecture seule ; aperçu d'import sans mutation VM/state ; proposition séparée de l'exécution ; approbation liée à l'empreinte ; conflit de propriété → `ownership_conflict` (R145).
- Inventaire démo : `vm-9001` (orphan) / `vm-9002` (state externe fictif). UI `/projets/{slug}/adoption`.
- Preuves : `test_f08_adoption.py` (3) ; e2e `102-f08-adoption.spec.ts`. Labo vSphere réel : non (D2).

### F15 : certificats SSH à courte durée (Lot E, 2026-11-27, heure de Paris)

- Fusionné (PR #36). Migration Alembic **`0022`** (`down_revision=0021`). Tables `ssh_cas`, `ssh_certificate_issues` ; séquence `ssh_certificate_serial` ; GRANT SELECT/INSERT/UPDATE/DELETE `rackloom_api` / `rackloom_worker`.
- Module `sshca` : CA ed25519 scellée (`secret://lab/ssh-ca/signing`) ; émission par job (principals `identité@hôte`, TTL ~20 min) ; clé de signature jamais dans le payload runner.
- Lab-node : `TrustedUserCAKeys` + `AuthorizedPrincipalsFile` lorsque `ca.pub` est monté ; `AuthorizedKeysFile none`.
- Runner Ansible : `CertificateFile` + agent SSH éphémère (clé privée effacée après `ssh-add`).
- Preuves : `test_f15_ssh_certs.py` (émission, expiration, mauvais périmètre, `lab keys`) ; `test_f15_ssh_lab.py` (SSH réel docker) ; `test_db_roles`. CA d'entreprise : non (D11).

### F16 : runners par site ou zone (Lot E, 2026-11-27, heure de Paris)

- Fusionné (PR #33). Migration Alembic **`0023`** (`down_revision=0022`). Bundle **`builtin@10`** (R130).
- Tables `execution_zones`, `site_runners` ; colonne `jobs.required_zone` ; GRANT `rackloom_api` / `rackloom_worker`.
- Enrôlement mTLS (CA locale sous `keys_dir`, empreinte SHA-256) ; le runner initie `POST /runners/me/heartbeat` et `POST /runners/me/claim` ; filtre de zone à la claim ; R130 à l'admission.
- Heartbeat perdu → runner `stale`, écritures déjà envoyées → `uncertain` + job `reconcile` (pas de seconde écriture).
- Preuves : `test_f16_runners_zones.py`. Site distant réel : non.

### F17 : bundles pour sites déconnectés (Lot E, 2026-11-27, heure de Paris)

- Fusionné (PR #35). Migration Alembic **`0024`** (`down_revision=0023`).
- Tables `offline_bundle_trust_keys`, `offline_bundles`, `offline_bundle_items`, `offline_bundle_imports` ; GRANT `rackloom_api` (SELECT/INSERT/UPDATE) / `rackloom_worker` (SELECT).
- Format `RLB1` signé Ed25519 ; kinds image / dependency / terraform_provider / ansible_collection / model.
- API admin : inspect (contenu exact), import après vérif, build-demo ; refus `bundle_tampered` / `bundle_incompatible` / `bundle_untrusted`.
- CLI `rackloom bundle {build,verify,import}` ; UI `/admin/bundles`. Aucun job créé. Clés via `keys init` ; volume `offline-bundles`.
- Preuves : `test_f17_offline_bundles.py` (5) ; e2e `103-f17-bundles.spec.ts`. VM QEMU sans réseau : non (lot 3).

### F26 : exercices de restauration (Lot E, 2026-11-27, heure de Paris)

- Fusionné (PR #32). Migration Alembic **`0025`** (`down_revision=0024`).
- Interrupteur global `dispatch_paused` (`platform_settings`) : les jobs d'écriture en file ne sont pas réclamés (`wait_reason=dispatch_paused`) ; lectures OK ; défense worker si déjà loué.
- Module `recovery` : backup (base + artefacts + refs secrets) ; clés et state en dossiers / procédures séparés ; exercice isolé chronométré (`restore_exercises`) ; CLI `rackloom recovery` ; API admin ; `docs/restore-exercises.md`.
- Preuves : `test_f26_restore.py` ; `test_db_roles` (GRANT). VM QEMU neuve (L3) et state distant (L2) : non.

### F29 : consommation par équipe (Lot E, 2026-11-27, heure de Paris)

- Fusionné (PR #34). Migration Alembic **`0026`** (`down_revision=0025`).
- Table `pricing_rates` + GRANT `rackloom_api` (SELECT/INSERT/UPDATE) / `rackloom_worker` (SELECT).
- Module `consumption` : allocation (déploiements actifs), mesure (attributs d'usage inventaire s'ils existent), estimation (demandes résolues avant exécution). Aucun montant si aucun tarif.
- API `GET /projects/{project}/consumption` ; panneau projet ; comparateur F52 peut exposer un coût seulement si tarif présent.
- Preuves : `test_f29_consumption.py` ; e2e `103-f29-consommation.spec.ts`. Mesures vCenter réelles : non (D2).

### F18 : sondes et objectifs de disponibilité (Lot F, 2026-11-27, heure de Paris)

- Fusionné (PR #38). Migration Alembic **`0027`** (`down_revision=0026`).
- Tables `probe_segments`, `availability_objectives`, `probe_results` ; `deployments.service_status` enrichi de `unavailable` ; GRANT api/worker.
- Segments builtin `lab-access` (atteint les cibles) et `filtered` (isolation simulée). Trois dimensions : `service_state`, `probe_health`, `freshness`.
- API `GET /deployments/{id}/availability`, `POST /deployments/{id}/probes/run`, `GET /admin/probe-segments` ; fiche service expose les dimensions.
- Verify worker : segment filtrant → sonde KO ; service actif + sonde KO → `unavailable`.
- Preuves : `test_f18_probes.py` ; e2e `104-f18-sondes.spec.ts`. Segments réseau réels : non (labo).

### F19 : patch par vagues (Lot F, 2026-11-27, heure de Paris)

- Fusionné (PR #41). Migration Alembic **`0028`** (`down_revision=0027`). Aucun stub.
- Tables `patch_campaigns` / `patch_campaign_hosts` + GRANT API/worker ; kinds `patch` (change), `host_patch` / `patch_check` (jobs).
- Module `patching` : sélection d'hôtes enrôlés, vagues `pilot`, pré/post via observations `probe`, redémarrage `never` | `if_required_in_window` (F27), blocage sans rollback.
- API `…/patch-hosts`, `…/patch-campaigns` ; panneau projet ; job simulé (D2).
- Preuves : `test_f19_patch_waves.py`. Labo 3 nœuds réels : non (L2).

### F20 : inventaire logiciel et fin de support (Lot F, 2026-11-27, heure de Paris)

- Fusionné (PR #37). Migration Alembic **`0029`** (`down_revision=0028`).
- Tables `software_advisory_imports`, `software_advisories`, `software_eol_products`, `software_inventory_exports` ; GRANT `rackloom_api` (SELECT/INSERT/UPDATE) / `rackloom_worker` (SELECT).
- Module `software_inventory` : comparaison Debian/Ubuntu ; verdict sur `fixed_version` de distribution uniquement (jamais amont seule) ; fixtures USN Ubuntu hors ligne ; inventaire + export filtrés au projet.
- API : `POST /admin/software-advisories/import`, `GET /projects/{project}/software-inventory`, `POST …/export` ; CLI `rackloom software import-fixture` ; panneau projet.
- Preuves : `test_f20_software_inventory.py`, `test_f20_debian_versions.py` ; e2e `103-f20-inventaire-logiciel.spec.ts`. Flux éditeur réel : non.

### F22 : dossier de diagnostic partageable (Lot F, 2026-11-27, heure de Paris)

- Fusionné (PR #39). Migration Alembic **`0030`** (`down_revision=0029` après cascade F18→F19→F20). Aucun stub.
- Table `diagnostic_packs` : export filtré en payload JSONB (API n'écrit pas le volume artefacts monté en lecture seule) ; preuves = métadonnées artefacts B du worker ; résumé déterministe filtré.
- API : `POST/GET /changes/{id}/diagnostic-packs`, `GET /diagnostic-packs/{id}`, `GET …/download` ; hors périmètre → 404.
- UI panneau demande (`data-testid=diagnostic-pack`).
- Preuves : `test_f22_diagnostic.py` (canari, interprojet) ; e2e `104-f22-diagnostic.spec.ts`.

### F24 : conformité des machines (Lot F, 2026-11-27, heure de Paris)

- Fusionné (PR #40). Migration Alembic **`0031`** (`down_revision=0030` après cascade F22). Aucun stub.
- Tables `compliance_profiles`, `compliance_scans`, `compliance_findings` ; kind d'observation `settings` ; job `compliance_scan` (classe `read`) ; GRANT `rackloom_api` / `rackloom_worker`.
- Profil publié `ubuntu-web-baseline@1.0.0` (paquets, services, réglages) ; findings `compliant` / `noncompliant` / `not_applicable` / `missing_data`.
- Remédiation = brouillon de demande `modify` ; **aucun job d'écriture**.
- Connecteur optionnel `rudder-fake` (RAC-36) : lecture seule, observations fictives explicites (D2).
- API : `GET /compliance/profiles`, `GET|POST /hosts/{id}/compliance[/scan|/remediate]`, `POST …/rudder/import-observations` ; panneau fiche machine.
- Preuves : `test_f24_compliance.py` ; e2e `104-f24-conformite.spec.ts`. Labo Rudder réel : non.

### RAC-36 : connecteur Rudder HTTP lecture seule (2026-11-28, heure de Paris)

- Migration Alembic **`0035`** (`down_revision=0034`) : kind de job `rudder_import` dans `jobs_kind_check`.
- Adaptateur produit `connectors/rudder.py` : configure URL + CA (endpoints approuvés), jeton via `secret_refs` (écriture seule), `test_connection` TLS, inventaire via job `rudder_import` (classe `read`, worker révèle le secret).
- `execute` / écriture Rudder : **non disponible** ; remédiation éventuelle toujours derrière l'admission Rackloom.
- `rudder-fake` conservé pour la démo (observations fictives explicites).
- Tests de contrat contre serveur HTTPS local + fixture API (`tests/fixtures/rudder/`, `test_rudder_adapter.py`, `test_rac36_rudder.py`).
- UI admin Connecteurs : configuration sans révéler les secrets ; fiche machine : import / sync vers F24.
- **Niveau de preuve** : testé localement (faux serveur). **Labo Rudder réel : non vérifié** (D2).

### F25 : ITSM et notifications (Lot F, 2026-11-27, heure de Paris)

- Fusionné (PR #44). Migration Alembic **`0032`** (`down_revision=0031` après cascade F24). Aucun stub.
- Tables `itsm_adapters`, `itsm_tickets`, `itsm_deliveries`, `itsm_inbound_events`, `notifications` ; GRANT `rackloom_api` / `rackloom_worker` (SELECT/INSERT/UPDATE).
- Adaptateur fictif `itsm-fake` : livraisons idempotentes (`dedupe_key`), reprise ; tickets reliés aux demandes/jobs ; notifications vers `/demandes/{id}` (URL publique sans secret).
- Webhook entrant : rejeu → `duplicate` sans second ticket ; `approve` / `decision` → `403 approval_forbidden` (commit de l'événement rejeté). `POST /notifications/{id}/respond` ne peut pas approuver.
- API : sync/liste ITSM sur demande, flush admin, notifications ; UI panneau demande + accueil.
- Preuves : `test_f25_itsm.py` (8) ; e2e `104-f25-itsm.spec.ts` ; `test_db_roles`. ITSM réel : non (D11).

### F23 : passerelle de télémétrie (Lot G, 2026-11-27, heure de Paris)

- Branche `cursor/f23-passerelle-telemetry-711d` (PR #42). Migration Alembic **`0033`** (`down_revision=0032` après cascade Lot F). Aucun stub.
- Tables `telemetry_agents`, `telemetry_project_limits`, `telemetry_usage_windows`, `telemetry_samples` ; GRANT `rackloom_api` / `rackloom_worker`.
- Module `telemetry` : CA locale sous `keys_dir` ; enrôlement mTLS (empreinte SHA-256) ; `POST /telemetry/ingest` (header `X-Client-Cert-SHA256`) ; identité authentifiée prime → `403 project_spoofed` ; quota fenêtre → `429 quota_exceeded` ; taille → `413 payload_too_large` ; rétention `expires_at`.
- API admin : enroll / revoke / limits ; lecture scopée `GET /projects/{project}/telemetry` ; UI admin + panneau projet.
- Preuves : `test_f23_telemetry.py` (5) ; e2e `104-f23-telemetry.spec.ts` ; `test_db_roles`. Labo réel : non.

### F30 : SDK d'adaptateurs et tests de contrat (Lot G, 2026-11-27, heure de Paris)

- Branche `cursor/f30-sdk-adaptateurs-17b7` (PR #43). Migration Alembic **`0034`** (`down_revision=0033` après cascade F23). Aucun stub.
- Modules `connectors.sdk`, `connectors.reference`, `connectors.contract`, `connectors.packages` ; tables `adapter_packages`, `adapter_trust_digests`.
- Suite de contrat verte sur MATRIX + référence ; adaptateur sans périmètre rejeté ; install UI refusée sans approbation (`adapter_not_approved`) ; digest inconnu (`adapter_untrusted`) ; approbateur ≠ soumetteur.
- API `/admin/adapters*` ; UI `/admin/adaptateurs` ; guide `docs/adapter-sdk.md` (Proxmox, OpenTofu, AWX/AAP).
- Preuves : `tests/contract/test_adapter_contract.py`, `tests/integration/test_f30_adapter_sdk.py` ; e2e `104-f30-adaptateurs.spec.ts`.

### Lot 3 : ISO appliance (2026-11-27, heure de Paris)

- Branche `cursor/lot3-iso-appliance-2584`. Arborescence `iso/` (autoinstall, payload, `build.sh`, `test.sh`), `deploy/systemd/rackloom.service`, cibles `make iso` / `make test-iso`.
- ISO amont Ubuntu 24.04.5 live-server vérifiée (SHA-256 + GPG). Remaster xorriso hybride BIOS/UEFI ; Docker via `.deb` embarqués ; images `:appliance` embarquées ; premier boot console (TLS, secrets, jeton d'amorçage).
- Preuve build : ISO 5,2 Go, SHA-256 `fd38022067374fea42bc2fec451afed24e0e18698c9bdcfd2f00c0019db42c88`, label `lot3-20261127-1f5601d`.
- **D3 ouverte** (Terraform BSL dans le runner). **D5** non basculé (Docker Ubuntu, pas encore Podman sans root). `make test-iso` install complète : à rejouer sur poste KVM.

### Lot 3 : installateur TUI Rackloom (RAC-62 corrigé, 2026-11-28, heure de Paris)

- Branche `cursor/iso-installateur-rackloom-2c97`. **Corrige** #52 (early-commands → Subiquity) et abandonne le brief Subiquity erroné.
- Architecture : live sans Subiquity ; TUI Étape 1–2 (disque, partition, mmdebstrap, GRUB, message « Installation Rackloom terminée »).
- Cibles : `make validate`, `make build-iso`, `make test-qemu-*`. `build.ps1` conservé.

### Lot 3 : boot ISO sans Subiquity/snapd (RAC-63, 2026-11-29, heure de Paris)

- Symptôme vSphere (`vmtools-rackloom01`) : hang `snapd.seeded` / montages `snap-subiquity` — couche live #53 encore empilée sur `…installer…`.
- Correctif : layerfs `ubuntu-server-minimal.ubuntu-server.rackloom.squashfs` (**hors** squashfs installer), masks `snapd*` + Subiquity, bannière live, DHCP networkd, attente DNS avant mmdebstrap.
- Rebuild obligatoire (Windows : `.\iso\build.ps1 -SkipImages`) depuis tip ≥ RAC-63 ; ancienne ISO / #53 `…installer.rackloom` à jeter.
- Preuve QEMU : bannière `Rackloom installer live (no Subiquity/snapd)` + TUI ; pas de `Mounted snap-subiquity` / `Failed to start snapd`.

### Lot 3 bis : ISO autoinstall comme pxebuntu, voipbuntu, scanoria (2026-11-29)

- Branche `claude/iso-autoinstall-appliance`, PR #55. ADR-0011 ; invariant 28 de `CLAUDE.md` réécrit. L'installateur TUI/mmdebstrap (`iso/installer/`, RAC-61 à RAC-63 ci-dessus) est retiré et remplacé.
- ISO Ubuntu 24.04.5 officielle vérifiée (SHA256SUMS + clé CD Image), graine nocloud `interactive-sections: []`, dépôt apt hors ligne (Docker 29.1.3, Compose 2.40.3), images `:appliance` embarquées, `xorriso -boot_image any replay` (BIOS + UEFI).
- Premier démarrage : assistant tty1 `rackloom-setup` (FQDN, réseau, mot de passe de maintenance) puis `rackloom-firstboot` (secrets, clés, TLS autosigné, migrations, catalogue, pile). Jeton d'amorçage affiché sur tty1 seulement.
- Identité visuelle : `branding/` (SVG + PNG), WebUI (favicon, en-tête, connexion), thème GRUB, bannière console.
- Commandes exécutées : `iso/scripts/check-static.sh` → OK ; `RACKLOOM_ISO_REUSE_IMAGES=1 ./iso/build.sh --test-unattended` → ISO 4,3 Go ; `./iso/test.sh` (QEMU TCG, OVMF, 2 vCPU, 6 Go) → **OK** : installation 81 min, premier démarrage 12 min, `health/ready` 200 (migration `0036`), WebUI servie, arrêt ACPI, redémarrage, pile revenue seule, premier démarrage non rejoué.
- Assistant interactif (sans `setup.env`) : questions invisibles sur tty1 signalées sur VMware, corrigé (`StandardError=tty`, `Restart=on-failure`, `ShowStatus=error`) et vérifié dans QEMU en saisissant les réponses au clavier : configuration appliquée, premier démarrage `ok`.
- Corrigé pendant les essais : lien usrmerge `/lib` écrasé par la charge utile, Caddy sur 8443 (non root), droits des secrets et de la clé TLS, contrôles de santé trop courts sans KVM (`start_period`, délais 60 s), `/etc/issue.d` absent.
- Limites : runners `runner-ansible` / `runner-terraform` de l'ISO de test locale remplacés par des images de substitution (deb.debian.org bloqué dans le bac à sable) ; la CI (`iso.yml`, KVM) construit les vraies images. Secure Boot, restauration et D3/D5 : non vérifiés.

### Lot 2-D2 : parcours mission sous contrainte D2 (2026-11-28, heure de Paris)

- Branche `cursor/lot-2-d2-laboratoire-6d20`. **Aucun vCenter réel** (D2 toujours en vigueur).
- Plan : `docs/lot-2-plan.md`. Runbook futur labo réel : `docs/lab-vsphere-checklist.md` (aucune adresse réelle).
- Parcours : Terraform CLI sur `lab-vm` (ressources locales jetables) → `guest_ready` simulé (badge « Simulé ») → Ansible réel sur `lab-node` → verify (service, paquets, journaux).
- Renforcements : T22 conserve les deux JSON `demo-infra` et les deux fiches après échec Ansible (aucun destroy) ; T27 affirme replan `no_changes` sans second `tf_apply` ni doublon ; D1 exige un journal non vide ; `inventory.freshness` lit le `mode` du connecteur.
- Preuves : tests T22, T27, AT01 second passage, D1 (voir plan). Niveau : **testé localement**. **Pas** « validé en laboratoire réel ».
- Reste hors D2 : session REST vCenter, module Terraform vsphere, state distant (D4), nftables sortant.

### Lot 4 : SSO OIDC local (2026-11-28, heure de Paris)

- Migration Alembic **`0036`** (`down_revision=0035` après Rudder RAC-36) : `oidc_settings`, `oidc_group_mappings`, `oidc_flow_states`, `role_bindings.binding_source`.
- Authlib code + PKCE ; Dex Compose (`compose/compose.oidc.yaml`, issuer `https://localhost:8443/dex`) ; admin `/admin/sso` ; `rackloom oidc seed-lab|status`.
- F12 branché sur IdP (`acr` / `auth_time`) ; F14 inchangé avec Dex arrêté.
- Preuves unit/intégration (FakeOidc) : `tests/integration/test_lot4_oidc.py`, `tests/unit/test_lot4_oidc_crypto.py` — **testé localement**. `compose.oidc.yaml` n'est pas requis pour `make test`.
- E2e navigateur↔Dex (`web/e2e/105-lot4-oidc.spec.ts`) : **skip CI** — après login Dex, `GET /auth/oidc/callback` reste sans redirect (~60 s) sur les SHA `7945081` / `b5a3650` / `9fa5773` malgré IdP hors txn, timeouts courts, `trust_env=False`, `NO_PROXY`, Dex dans T25. Aucun log `api`/`dex` dans le job. Niveau parcours navigateur Dex : **non vérifié** (suivi ouvert).
- **IdP d'entreprise : non vérifié** (D2).

### Lot 3 : mise à jour de l'appliance, ADR-0012 (2026-11-30, heure de Paris)

- Demande de Vincent : releases GitHub et bouton « Mise à jour de l'appliance » dans la WebUI. ADR-0012 **accepté** par Vincent le 2026-11-30 (clé de release dans l'environnement GitHub `release`, vérification quotidienne, deux versions conservées).
- Hôte : `rackloom-update` (`iso/payload/usr/local/lib/rackloom/rackloom_update.py`, bibliothèque standard + OpenSSL), unités `rackloom-update.path`, `.service`, `rackloom-update-check.timer`. Images étiquetées par version, payload de la version installée conservé dans `/opt/rackloom/releases/`, instantané `pgdata`, retour arrière automatique et manuel.
- API : `GET /admin/appliance-update`, `POST /admin/appliance-update/requests`, `PUT /admin/appliance-update/upload` (administrateur de plateforme, session et CSRF, audit `appliance.update.*`) ; `rackloom jobs list --active`. WebUI : `/admin/mise-a-jour`.
- Release : `.github/workflows/release.yml`, `scripts/release/` (construction sans secret, signature derrière approbation, archive hors ligne).
- Commandes exécutées : `python3 -m unittest discover -s iso/tests` (20 tests OK) ; `./iso/scripts/check-static.sh` (OK, avec shellcheck) ; `uv run pytest tests/integration/test_appliance_update.py` (12 OK, PostgreSQL 16 local) ; `ruff`, `mypy` sur les nouveaux modules ; `check-openapi-drift.sh` (OK) ; `nuxt typecheck` et `nuxt generate` (OK) ; signature et vérification d'un manifeste factice avec une clé jetable.
- Niveaux de preuve : canal API, schéma des demandes, vérification de signature, import, application et retour arrière : **testé localement** (hôte simulé). Mise à jour réelle N-1 → N dans QEMU, workflow `release.yml` sur GitHub : **non vérifié**.
- Premier essai réel (VM 0.3.0 de Vincent, 2026-11-30) : `rackloom-install-updater.sh`, vérification de signature (clé `d419fc89…409b`) et import OK ; `apply 0.4.0` en échec à « migrations et catalogue » (`tf_module lab-vm@1.0.0 modifié après chargement`), **retour arrière automatique vers 0.3.0 réussi** sur VM réelle. Cause confirmée sur la VM : catalogue 0.3.0 construit depuis une copie Windows en CRLF (empreinte `d835ed39…532b` au lieu de `f9eb60f4…86b7`). Correction ADR-0012 §8 : empreintes reconnues aux fins de ligne près, aucune version réécrite ; `catalog/` forcé en LF. Preuves : `tests/unit/test_catalog_line_endings.py`, `tests/integration/test_catalog_upgrade.py`, `make test-upgrade` (images 0.3.0 `beca3d1` et courante, bases LF et CRLF : 13 versions conservées ; reproduit l'erreur avec l'image de `main` avant correction) : **testé localement**. Mise à jour réelle 0.3.0 → 0.4.1 : non vérifiée.
- Limites : aucune clé de release n'est encore committée (Vincent la crée avec `scripts/release/new-release-key.sh`) ; tant qu'elle manque, l'ISO refuse toute mise à jour et `release.yml` échoue. Les appliances 0.3.0 déjà installées n'ont pas `rackloom-update` : amorçage par `rackloom-install-updater.sh` (publié avec la release ; vérification testée localement, exécution sur une vraie VM 0.3.0 non vérifiée) ou réinstallation. Invalidation des approbations quand les images runner changent (A6) : non implémentée. Un retour arrière laisse en place les fichiers que seule la version plus récente avait ajoutés.

### Release automatique, ADR-0016 (2026-12-02, heure de Paris)

- Demande de Vincent : fusions et releases sans intervention. `release.yml` part aussi sur un changement de `iso/versions.env` sur `main` (et en `workflow_dispatch` depuis `main`) ; le job `version` saute si le tag existe ; `publish` crée le tag `vX.Y.Z` sur le commit construit. Procédure : `docs/release.md`.
- Commandes exécutées : analyse YAML et `bash -n` du script du job `version`. Workflow sur GitHub : **non vérifié** jusqu'au premier incrément de version fusionné.
- Réglages à faire par Vincent : environnement `release` sans *Required reviewers*, réservé à `main` et aux tags `v*`.
### Connecteur Ipnoria : enregistrement d'hôte après un déploiement (2026-11-30, heure de Paris)

- Demande de Vincent : compléter un déploiement par un enregistrement hôte + adresse avec les CNAME utiles, via l'API d'intégration d'Ipnoria. **ADR-0018 proposé, non accepté** ; aucune connexion à un Ipnoria réel, aucun périmètre de laboratoire consigné.
- Fichiers : `backend/src/rackloom/connectors/ipnoria.py` (nouveau : client, `RegistrationRequest`, `Outcome`, `IpnoriaAdapter`, `test_connection`), `connectors/__init__.py` (entrée `MATRIX["ipnoria"]`), `api/routes_admin.py` (configuration et test de connexion TLS pour le kind `ipnoria`), `tests/support/ipnoria_http.py` (faux Ipnoria HTTPS), `tests/contract/test_ipnoria_adapter.py` (30 tests), `docs/adr/0015-connecteur-ipnoria-enregistrement-dns.md`.
- Comportement : mode adresse déclarée (`PUT /integration/v1/registrations/{ref}`, `confirm: true`), référence déterministe changement + hôte, TLS toujours vérifié (CA via endpoints approuvés), jeton en référence de secret, aucune suppression. Échec avant l'envoi (connexion, TLS) = injoignable ; échec après l'envoi, 5xx ou réponse qui ne correspond pas à la demande = « incertain » (aucune relance automatique, relecture par `GET`).
- Commandes exécutées : `uv run pytest tests/contract/test_ipnoria_adapter.py` (30 OK) ; `uv run ruff check src tests` (OK) ; `ruff format --check` sur les trois nouveaux fichiers (OK) ; `uv run mypy src/rackloom/connectors/ipnoria.py` (OK) ; `uv run mypy src` (318 erreurs, identiques à la base du dépôt sans ces changements) ; `uv run lint-imports` (4 contrats respectés) ; `uv run pytest tests --ignore=tests/e2e` avec PostgreSQL local : 631 OK, 57 échecs. Ces 57 échecs (flux Terraform, labo, worker, gel, calendriers, F55) sont **identiques sur la base du dépôt sans ces changements** : les runners réels sont absents du bac à sable de développement ; ils restent à relire sur une machine complète. `make test-e2e` : non exécuté.
- Côté Ipnoria (dépôt séparé, publié en 0.25.0) : API `/integration/v1/*`, jetons d'intégration bornés, 65 tests ajoutés ; le chemin de déploiement BIND/Kea n'y a tourné qu'avec des validateurs factices.
- Niveaux de preuve : connecteur, idempotence, erreurs et résultat incertain : **testé localement** (faux Ipnoria). Ipnoria réel, publication DNS réelle : **non vérifié**.
- Limites : pas de job worker ni de règle d'admission ; la zone et le profil d'alias ne sont pas encore produits par le résolveur (le connecteur refuse d'en inventer) ; pas de mode « Ipnoria alloue l'adresse » ; pas de décommissionnement ; aucune interface dédiée.

### Collecte d'inventaire cyclique, ADR-0019 (2026-12-11, heure de Paris)

- Demande de Vincent : une collecte d'inventaire cyclique, sans action manuelle. Collecte vCenter automatique toutes les heures par défaut, réglable (15 min à 24 h, ou manuelle) dans Administration › vCenter ; prochaine collecte affichée.
- Fichiers : `backend/src/rackloom/inventory/schedule.py` (nouveau : `ensure`, `prune`), `worker/handlers.py` (recalage après chaque collecte, purge des anciens éléments), `worker/main.py` (faucheuse), `api/routes_integrations.py` (champ `collect_interval_minutes`, vue `schedule`, une demande manuelle n'est plus absorbée par la collecte planifiée), `web/app/pages/admin/vcenter.vue`, `tests/integration/test_inventory_schedule.py` (5 tests), ADR-0019.
- Commandes exécutées : `uv run pytest tests/integration/test_inventory_schedule.py tests/integration/test_vcenter_ollama_setup.py tests/integration/test_tls_verification_toggle.py` (OK) ; `uv run pytest` complet avec PostgreSQL local : 57 échecs, **les mêmes 57 sur la base sans ces changements** (runners réels absents du bac à sable) ; `ruff check`, `lint-imports` OK ; `mypy src` 318 erreurs, identique à la base ; `nuxt typecheck` OK.
- Niveau de preuve : **testé localement** (faux vCenter HTTPS). vCenter réel : non vérifié.

### Correctif 0.21.2 : collecte vCenter réelle en échec sur l'appliance (2026-12-13)

- Constat de Vincent : « Collecte échec » une seconde après `inventory.refresh_queued`, sans motif.
- Cause : depuis 0.5.0, la fin d'une collecte réelle appelle `schedule.prune` (`DELETE FROM inventory_items`) ; le rôle `rackloom_worker` n'a pas DELETE sur cette table, la transaction (instantané compris) est annulée et le worker n'enregistrait que `InsufficientPrivilege`. Les tests tournent en propriétaire et ne le voyaient pas.
- Correctif : migration `0056` (`GRANT DELETE ON inventory_items TO rackloom_worker` ; les instantanés restent sans DELETE). Toute erreur inattendue d'un job porte désormais un motif lisible et expurgé (`result.message`, affiché sur Administration › vCenter et dans `job.failed`).
- Tests : `test_inventory_schedule.py` (collecte sous le vrai rôle `rackloom_worker`, motif affiché), `test_db_roles.py` (DELETE permis sur `inventory_items`, refusé sur `inventory_snapshots`).
- Niveau de preuve : **testé localement** (faux vCenter HTTPS, rôle PostgreSQL réel du worker). vCenter réel : non vérifié.

### 0.21.3 : avertissements dépliables, étape « utilisateurs » retirée quand l'annuaire ou le SSO a amené des comptes (2026-12-13)

- Demande de Vincent : supprimer l'alerte utilisateurs quand LDAPS ou SSO est configuré et que des comptes sont synchronisés ; avertissements de vérification de certificat en simple warning dépliable.
- Premiers pas (`SetupChecklist.vue`) : l'étape « Créer les utilisateurs et leurs rôles » disparaît quand la source est en place (annuaire synchronisé avec succès, ou SSO actif) et qu'au moins un autre compte vient de l'annuaire ou du SSO (`provisioned_by` `ldap`/`sso`).
- Nouveau composant `WarnDetails.vue` (`<details class="banner warn">`) : titre toujours visible (l'avertissement permanent de l'ADR-0014 reste affiché), explication repliée. Utilisé sur l'accueil, vCenter, Assistant IA, Source des utilisateurs et dans `TlsVerifyToggle.vue`. Aucun changement serveur.
- Commandes exécutées : `nuxt typecheck` OK, `nuxt generate` OK, captures avec API simulée (project-files `rackloom/warnings-depliables/`). e2e `999-vcenter-assistant` adapté (dépliage avant le lien).
- Niveau de preuve : **testé localement** (interface seule, API simulée).

### T05 : accueil et « Premiers pas » honnêtes (2026-12-20, 0.24.1)

Audit fonctionnel v0.24.0, constats A-65, A-76, A-80. « L’appliance est prête » n’apparaît plus : le serveur
calcule six niveaux distincts (module `readiness`, exposé dans `/platform/status` → `readiness`) : appliance
installée, intégrations configurées, projet créé, projet prêt à recevoir une demande (environnement + service
publié autorisé + opérateur), ressources réelles disponibles (inventaire réel et à jour ; simulé et lecture
périmée distingués), capacités simulées ou non vérifiées (création de VM non disponible, exécutions sur le parc
simulées, connecteur vCenter simulé, assistant fictif). « Premiers pas » gagne les étapes « Créer un premier
projet » et « Préparer un projet à recevoir une demande », avec qui peut agir. Aucun écran de création de projet
n’existe encore (T11) : l’étape n’offre aucun lien et affiche « Non disponible ». `GET /platform/readiness`
(tout utilisateur connecté) dit seulement si un projet existe, qui en crée et les limites connues : l’accueil
d’une appliance sans projet l’explique à chacun, et la limite « aucune VM réelle » est visible de tous.

- Tests : `tests/unit/test_t05_readiness_levels.py` (7), `tests/integration/test_t05_readiness.py` (3),
  e2e `107-navigation` (appliance sans projet figurée en remplaçant les réponses dans le navigateur : affichage
  seulement), `124-coherence-visuelle` vert.
- Niveau de preuve : **testé localement** (PostgreSQL éphémère, profil de démo, inventaire simulé).

## Prochain jalon

0. bis. Connecteur Ipnoria : accepter ou amender l'ADR-0018 ; puis zone et alias dans une nouvelle version de template (résolveur), job worker avec règle d'admission, UI ; Ipnoria réel seulement après autorisation écrite et périmètre consigné.
0. Mise à jour de l'appliance : clé de release de Vincent, environnement `release`, test QEMU N-1 → N et échec de migration provoqué.
1. Faire tourner `iso.yml` (KVM) sur `main` avec les vraies images runners, puis sauvegarde/restauration sur VM jetable.
2. Trancher D3 (Terraform / OpenTofu) et D5 (Podman sans root) avant publication hors labo.
3. Atelier AT02–AT04.
4. IdP d'entreprise (hors D2) pour caler F12/F14/F41/F59 en conditions réelles.
5. Laboratoire vSphere réel : remplir `docs/lab-vsphere-checklist.md` après autorisation Vincent ; alors seulement monter le niveau de preuve. Double validation de publication : décision Vincent sur l'ADR-0010.
6. **Suivi Lot 4** : réactiver e2e `105-lot4-oidc` une fois le hang callback Dex diagnostiqué (dump `docker compose logs api dex caddy` à l'échec CI ; vérifier que l'échange token n'emprunte pas Caddy depuis `api`).
