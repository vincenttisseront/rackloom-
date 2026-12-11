# ADR-0017 : source des comptes, SSO OIDC ou annuaire LDAPS

- Statut : accepté (2026-12-02, Vincent, pour l'extension de l'exception TLS au point 3). **Élargit l'exception
  de l'ADR-0014 (invariant 25) à l'annuaire LDAPS.**
- Décideur : Vincent
- Liens : ADR-0001 (authentification et sessions), ADR-0007 (secrets et clés), ADR-0013 (relais de sortie),
  ADR-0014 (vérification du certificat), F41 (SCIM), lot 4 (SSO OIDC), invariants 7, 15, 24, 25.

## Contexte

Vincent demande d'importer et de synchroniser les utilisateurs, soit depuis le SSO, soit depuis un annuaire
LDAPS. Si la source est le SSO, l'intégration doit être automatique. Si la source est LDAPS, on doit pouvoir
garder le SSO de l'entreprise pour la connexion.

Existant : le SSO OIDC (lot 4) crée déjà le compte à la première connexion et remplace, à chaque connexion,
les rôles issus des groupes (`binding_source = 'oidc'`). SCIM (F41) existe pour les arrivées et départs
poussés par un IdP. Rien ne lit un annuaire. Deux limites gênent la demande :

1. Le SSO ne connaît un utilisateur qu'à sa connexion : il ne sait ni importer d'avance, ni désactiver un
   départ.
2. Sur l'appliance, l'API n'a pas de route sortante (ADR-0013) et les appels à l'IdP n'empruntaient pas le
   relais (`trust_env=False`) : un IdP d'entreprise était injoignable hors du Dex de laboratoire.

## Décision

1. **Deux sources, une seule active, indépendante de la méthode de connexion.** Réglage unique
   `identity_source` : `sso` (par défaut, comportement actuel) ou `ldaps`. La connexion reste toujours
   possible par SSO OIDC s'il est configuré, et par compte local (accès d'urgence F14 compris).
   - `sso` : le compte est créé à la première connexion SSO et ses rôles sont recalculés à chaque connexion
     depuis les groupes du jeton, sans étape manuelle.
   - `ldaps` : l'annuaire crée, met à jour et désactive les comptes ; ses groupes donnent les rôles. La
     connexion SSO n'accepte alors que les comptes déjà présents et actifs (rapprochement par e-mail) : elle
     ne crée plus de compte et ne touche plus aux rôles (`identity_not_provisioned` sinon).
2. **Mappings groupes → rôles communs aux deux sources.** La table `oidc_group_mappings` sert aux deux. Côté
   LDAPS, un mapping correspond au DN complet du groupe ou à son CN, sans tenir compte de la casse. Les
   rôles posés par l'annuaire portent `binding_source = 'ldap'` ; les rôles manuels ne sont jamais touchés.
3. **Connecteur `annuaire` (type `directory`).** Adresse `ldaps://hôte[:636]` uniquement (pas de LDAP en
   clair ni de StartTLS), DN du compte de service, base de recherche, filtre des utilisateurs, attributs
   (identifiant, e-mail, nom, groupes), préréglages Active Directory et OpenLDAP. L'adresse devient un
   endpoint approuvé (schéma `ldaps`) et passe par le relais de sortie en tunnel CONNECT. Certificat vérifié
   par défaut (chaîne, validité, nom d'hôte, TLS 1.2 minimum) ; l'autorité interne s'importe en PEM, comme
   pour le vCenter. Sur choix de Vincent (2026-12-02), l'exception de l'ADR-0014 s'étend à l'annuaire : même
   interrupteur « Vérifier le certificat » (`verify_certificate: false`), administrateur réauthentifié, audit
   `connector.tls_verification_disabled|enabled`, bandeau permanent sur l'écran et l'accueil, empreinte
   SHA-256 du certificat présenté dans le résultat. Le chiffrement TLS reste exigé.
4. **Le mot de passe du compte de service est scellé (ADR-0007 inchangé).** L'API l'écrit sans pouvoir le
   relire ; seul le worker le révèle. Il n'apparaît ni dans l'UI, ni dans l'audit, les événements, les
   journaux ou le résultat des jobs.
5. **La synchronisation est un job du worker, `directory_sync`, de classe lecture côté fournisseur.** Bind,
   recherche paginée (500 par page, 10 000 entrées au plus), puis écriture en base dans une transaction
   distincte (invariant 15). Deux modes : aperçu (`dry_run`, aucune écriture, nombre d'entrées, de créations,
   de mises à jour et de désactivations prévues, groupes vus) et synchronisation. Intervalle facultatif
   (15 min à 24 h) : le job se replanifie lui-même (`run_after`) ; `0` = manuel seulement.
6. **Règles de synchronisation.**
   - Identifiant stable : `external_id = "ldap:" + valeur` (`entryUUID`, `objectGUID` en hexadécimal…),
     puis rapprochement par e-mail.
   - Comptes gérés par l'annuaire : `provisioned_by` `ldap` ou `sso`. Absents de la recherche, ou désactivés
     dans Active Directory (`userAccountControl`, bit 2), ils sont désactivés comme par SCIM : sessions
     révoquées (`privilege_epoch`), jobs encore en file du demandeur bloqués, audit.
   - Un compte local (créé à la main, accès d'urgence) qui a le même e-mail reçoit les rôles de l'annuaire
     mais n'est jamais désactivé par la synchronisation. Les identités de service sont ignorées.
   - Garde-fou : une recherche vide alors que des comptes sont gérés par l'annuaire, ou plus de la moitié des
     comptes gérés à désactiver d'un coup (au-delà de 5), arrête la synchronisation sans rien écrire.
   - Profil `production` : les e-mails en `.invalid` sont ignorés.
7. **L'IdP OIDC passe par le relais de sortie.** L'hôte de l'issuer devient un endpoint approuvé (connecteur
   `sso-oidc`) à l'enregistrement ; les appels discovery, jeton et JWKS empruntent `HTTPS_PROXY` sauf pour
   un hôte en boucle locale ou listé dans `NO_PROXY` (Dex de laboratoire). Un IdP dont le point de jeton ou
   le JWKS est sur un autre hôte que l'issuer n'est pas pris en charge (refus lisible du relais).
8. **Audit.** `identity_source.change`, `directory.configure`, `directory.sync_queued`, puis par le worker
   `directory.sync` (compteurs seulement) et `directory.user.create|update|deactivate|reactivate`.

## Conséquences

- La page « Source des utilisateurs » choisit la source, configure l'annuaire, lance l'aperçu et la
  synchronisation, et porte les mappings groupes → rôles. « Premiers pas » propose l'une ou l'autre source.
- Un utilisateur importé par l'annuaire n'a pas de mot de passe local : sans SSO, il ne peut pas se
  connecter. L'écran le dit. La connexion par mot de passe LDAP (bind de l'utilisateur) n'est pas faite.
- Niveau de preuve : testé localement (OpenLDAP 2.6 en LDAPS, tests unitaires et d'intégration) ; non
  vérifié contre un Active Directory réel.

## Rejeté

- Connexion par mot de passe LDAP : l'API devrait relire le mot de passe du compte de service ou manier les
  mots de passe des utilisateurs ; hors demande. Repris par l'ADR-0021 (bind de l'utilisateur sur son DN, sans compte de service).
- LDAP en clair ou StartTLS : le mot de passe du compte de service circulerait en clair ou dépendrait d'une
  négociation rétrogradable.
