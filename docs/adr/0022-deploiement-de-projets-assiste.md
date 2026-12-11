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

## Alternatives écartées

- **Laisser le modèle remplir la fiche seul** : le modèle propose, l'humain valide champ par champ.
- **Modifier la fiche en place** : on perdrait l'état remplacé ; la comparaison avant publication serait invérifiable.
- **Rendre la grille bloquante partout dès maintenant** : changerait des parcours existants sans décision de Vincent.
