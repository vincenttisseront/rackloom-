# ADR-0020 : utilisateurs de l'annuaire ajoutés individuellement

- Statut : **proposé** (Vincent peut l'amender). N'affaiblit aucun invariant : les rôles restent posés par le
  serveur, depuis une correspondance créée par un administrateur réauthentifié et auditée.
- Décideur : Vincent
- Complète l'ADR-0017 (point 2, correspondances groupes → rôles).

## Contexte

Avec l'ADR-0017, un compte importé de l'annuaire LDAPS ne reçoit de rôle que par ses groupes, et seuls les
comptes que ramène le filtre de recherche sont importés. Vincent demande de pouvoir ajouter des utilisateurs
de l'annuaire un par un, et pas seulement des groupes : donner un rôle à une personne précise sans créer un
groupe dans l'annuaire, ni élargir le filtre.

## Décision

1. **Une correspondance vise un groupe ou un utilisateur.** La table `oidc_group_mappings` gagne
   `subject_type` (`group` par défaut, ou `user`) ; l'unicité porte sur (type, sujet, rôle, portée), NULL
   compris (migration `0039`, qui retire les doublons identiques que l'ancienne contrainte laissait passer).
   API inchangée hormis le champ facultatif `subject_type` de `POST /admin/oidc/mappings`.
2. **Désignation d'un utilisateur de l'annuaire** : identifiant de connexion (nouvel attribut `attr_login`,
   `sAMAccountName` pour Active Directory, `uid` pour OpenLDAP), e-mail ou DN, sans tenir compte de la casse.
3. **Un utilisateur ajouté individuellement est importé même hors du filtre.** À chaque aperçu ou
   synchronisation, le worker cherche chacun de ceux que le filtre n'a pas ramenés : lecture de l'entrée pour
   un DN, sinon recherche sous la base (`objectClass=person` et identifiant ou e-mail, valeur échappée). Une
   réponse ambiguë (plusieurs entrées) ou absente le laisse « introuvable » ; rien n'est deviné. Au plus 200
   utilisateurs ainsi désignés : au-delà, un groupe s'impose.
4. **Mêmes règles de vie que les autres comptes de l'annuaire** : création, mise à jour, désactivation s'il
   disparaît (y compris quand sa correspondance est retirée et qu'aucun filtre ne le ramène), garde-fous de
   l'ADR-0017 inchangés. Ses rôles portent `binding_source = 'ldap'`.
5. **Source SSO** : une correspondance d'utilisateur s'applique à la connexion si elle égale l'e-mail ou le
   `preferred_username` du jeton.
6. **Écran** : la carte « Groupes et utilisateurs → rôles » propose « Un groupe » ou « Un utilisateur » ;
   le résultat de l'aperçu et de la synchronisation liste les utilisateurs ajoutés individuellement, trouvés
   ou introuvables. Audit `oidc.mapping.create` avec `subject_type`.

## Conséquences

- Une recherche LDAP de plus par utilisateur désigné et non ramené par le filtre, à chaque synchronisation.
- Niveau de preuve : **testé localement** (OpenLDAP 2.6 en LDAPS, tests d'intégration) ; non vérifié contre
  un Active Directory réel.

## Rejeté

- Choisir l'utilisateur dans une liste lue en direct dans l'annuaire : l'API ne parle pas à l'annuaire (le
  mot de passe du compte de service n'est révélé qu'au worker, ADR-0017 point 4). L'aperçu dit si chaque
  utilisateur désigné a été trouvé.
