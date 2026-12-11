# ADR-0021 : connexion par le mot de passe de l'annuaire et reprise des comptes locaux

- Statut : **proposé** (Vincent peut l'amender). Revient sur un point « Rejeté » de l'ADR-0017 (connexion par
  mot de passe LDAP) sans affaiblir d'invariant : l'API ne lit toujours pas le mot de passe du compte de
  service, et aucun appel à l'annuaire n'a lieu dans une transaction.
- Décideur : Vincent
- Complète l'ADR-0017 (source des comptes) et l'ADR-0020. Liens : ADR-0001, ADR-0013, ADR-0014, F12, F14,
  invariants 15, 24, 25.

## Contexte

Vincent demande (2026-12-11) :

1. « gère le cas où le compte local et le compte LDAP ont le même e-mail, du coup c'est le LDAP qui passe » ;
2. « comment sur la page de login on se connecte avec un compte LDAP ? ».

Avec l'ADR-0017, un compte local de même e-mail recevait les rôles de l'annuaire mais restait local : jamais
désactivé, mot de passe Rackloom conservé, deux identités pour une personne. Et un compte importé n'avait pas
de mot de passe Rackloom : il ne pouvait se connecter que par le SSO OIDC. Sans SSO, la page de connexion
n'offrait aucun moyen d'entrer avec un compte de l'annuaire.

## Décision

1. **L'annuaire prévaut sur un compte local de même e-mail (casse ignorée).** À la synchronisation, le compte
   local est repris : il garde son identifiant interne, son historique et ses rôles manuels, et devient un
   compte de l'annuaire (`provisioned_by = 'ldap'`, `external_id`, nom affiché, DN et identifiant recopiés).
   Dès lors il suit les règles de l'annuaire : rôles `ldap`, désactivation s'il est désactivé ou absent,
   garde-fous inchangés. Aucun doublon n'est créé. Audit `directory.user.takeover` ; l'aperçu et le
   résultat comptent les « comptes locaux repris ». Les identités de service ne sont jamais reprises.
2. **L'ancien mot de passe Rackloom d'un compte repris ne sert plus qu'en accès d'urgence (F14).** Il n'est
   pas effacé : pendant une intervention d'urgence ouverte depuis la console (annuaire en panne), il reste la
   porte de secours des comptes de l'allowlist. Hors urgence, la connexion et la réauthentification par ce
   mot de passe sont refusées comme des identifiants invalides.
3. **Connexion par le mot de passe de l'annuaire.** Quand l'annuaire est la source et son adresse approuvée,
   la page de connexion accepte « Identifiant ou adresse e-mail » : identifiant de l'annuaire
   (`sAMAccountName`, `uid`) ou e-mail, sans tenir compte de la casse. Rackloom vérifie le mot de passe par un
   **bind LDAPS de l'utilisateur sur son DN**, recopié par la synchronisation (migration `0040` :
   `users.directory_dn`, `users.directory_login`). Ni compte de service, ni recherche : l'API ne manie que le
   mot de passe saisi, le temps du bind, comme pour un compte local. Il n'est ni stocké, ni journalisé, ni
   audité.
4. **Même chemin réseau et mêmes règles TLS que la synchronisation.** Le bind passe par le relais de sortie
   (ADR-0013) vers l'endpoint approuvé, avec la CA importée, et suit l'interrupteur « Vérifier le certificat »
   de l'annuaire (exception de l'ADR-0014 étendue par l'ADR-0017, bandeau permanent inchangé). Désactiver la
   vérification expose aussi les mots de passe des utilisateurs à un serveur non authentifié : l'écran le dit.
5. **Invariant 15.** La route de connexion lit le compte dans une première transaction, la referme, fait le
   bind, puis ouvre la session dans une seconde transaction après avoir relu le compte (actif, humain, encore
   géré par l'annuaire, même DN). Même découpage pour la réauthentification (F12).
6. **Refus.** Mot de passe vide refusé avant tout appel (en LDAP, un bind simple sans mot de passe est un bind
   anonyme qui « réussit », RFC 4513 §5.1.2). Identifiant qui désigne deux comptes : personne n'est connecté.
   Compte désactivé dans Rackloom : refusé même si l'annuaire accepte. Limitation de débit comptée sur le
   compte, quel que soit l'identifiant saisi (évite aussi de verrouiller le compte Active Directory). Annuaire
   injoignable ou certificat refusé : 503 `directory_unavailable`, lisible, sans compter un échec.
7. **Saisie et diagnostic (0.7.1).** `DOMAINE\identifiant` et `identifiant@domaine` (UPN) désignent aussi
   l'identifiant seul ; l'e-mail exact prime. Chaque refus porte dans l'audit son motif (`reason` :
   `unknown_account`, `wrong_password`, `directory_rejected_password`, `directory_account_local_password`,
   `account_disabled`…) et, s'il n'a pas pu être tenté, pourquoi le bind n'a pas eu lieu (`directory` :
   `directory_dn_missing`, `endpoint_not_approved`, `ambiguous_identifier`…). La réponse au client reste
   « identifiants invalides ». Un compte de l'annuaire sans DN (importé avant la 0.7.0) déclenche une
   synchronisation au démarrage de l'API et à la tentative de connexion, au plus une toutes les 10 minutes.
8. **Accès d'urgence (F14) inchangé.** Si le SSO est marqué indisponible, seule une intervention active
   autorise une connexion, par l'annuaire comme en local. Une session d'urgence garde la réauthentification
   par mot de passe local.

## Conséquences

- On se connecte avec un compte de l'annuaire sans SSO ; le SSO reste possible en plus.
- Un compte importé avant cette version n'a pas encore de DN : la première synchronisation après la mise à
  jour le recopie (elle compte ces comptes en « mises à jour »).
- Un compte local d'administrateur dont l'e-mail existe dans l'annuaire devient un compte de l'annuaire à la
  synchronisation : son titulaire se connecte ensuite avec son mot de passe de l'annuaire.
- Une correspondance de compte de l'annuaire par e-mail vers un compte local déjà rattaché à un autre
  identifiant de l'annuaire reste ignorée (`email_conflict`), comme avant : rien n'est fusionné en silence.
- Niveau de preuve : **testé localement** (bind réel sur OpenLDAP 2.6 en LDAPS, tests d'intégration) ; non
  vérifié contre un Active Directory réel.

## Rejeté

- Rechercher le DN à la connexion avec le compte de service : l'API devrait révéler son mot de passe scellé.
- Effacer le mot de passe Rackloom d'un compte repris : un administrateur repris perdrait l'accès d'urgence.
- Bind « UPN » (`identifiant@domaine`) : propre à Active Directory, ne couvre pas OpenLDAP.
