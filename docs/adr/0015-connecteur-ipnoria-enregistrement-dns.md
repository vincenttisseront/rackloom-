# ADR-0015 : connecteur Ipnoria, enregistrement d'hôte (nom, adresse, PTR, alias) après un déploiement

- Statut : **proposé** (en attente d'acceptation par Vincent). Aucun déploiement vers un Ipnoria réel tant qu'il n'est pas accepté et qu'un périmètre de laboratoire n'est pas consigné dans `docs/progress.md`.
- Décideur : Vincent
- Précise l'invariant 22 (« pas de second chemin d'écriture ») pour le DNS et l'adressage ; ne l'affaiblit pas.

## Contexte

Un déploiement réussi laisse une machine sans nom résolvable. Il faut enregistrer son nom, son adresse, le pointeur inverse (PTR) et les alias (CNAME) utiles au serveur ou à l'application. Ipnoria (appliance DDI) expose pour cela une API d'intégration : jeton dédié, périmètre par espaces, zones et réseaux sources, idempotence par référence externe, états `reserved`, `confirmed`, `released`, publication DNS distincte (`not_published`, `pending_deploy`, `published`).

Les invariants 22 et 17 imposent qu'un seul composant écrive chaque domaine et qu'aucune suppression n'ait lieu en v1. Aucun propriétaire n'était désigné pour le DNS.

## Décision

1. **Ipnoria est l'unique propriétaire d'écriture du nom, de l'adresse, du PTR et des alias** d'un hôte déployé. Rackloom ne modifie jamais une zone autrement.
2. **Un connecteur `ipnoria`** (`connectors/ipnoria.py`, contrat F30) : URL et CA configurées comme endpoints approuvés (ADR-0013), jeton d'intégration stocké comme référence de secret, révélé au seul worker. TLS toujours vérifié : l'exception de l'ADR-0014 ne couvre pas Ipnoria.
3. **Mode adresse déclarée.** Rackloom connaît déjà l'adresse (cycle F03) et envoie `PUT /integration/v1/registrations/{ref}` avec `confirm: true`. La référence est déterministe (`external_ref` : changement + nom d'hôte) : un rejeu identique renvoie le même enregistrement, une charge utile différente est refusée (409).
4. **Aucune valeur technique inventée par le connecteur.** Zone, nom, adresse et alias viennent de la révision approuvée (résolveur, invariants 2 et 3). Le connecteur refuse tout champ absent de la révision ; il n'existe aucune zone ni aucun alias par défaut.
5. **Résultat inconnu = « incertain »** (invariant 18). Réponse perdue, 5xx, erreur après connexion ou réponse qui ne correspond pas à la demande (`mismatch`) : statut `uncertain`, aucune relance automatique. La réconciliation relit `GET /registrations/{ref}` (404 = rien n'a été créé) ; toute nouvelle écriture est une action humaine autorisée.
6. **Aucune suppression** (invariant 17). Le client expose `release`, qu'Ipnoria n'accepte que pour une réservation non confirmée (409 sinon) ; aucun chemin de Rackloom ne l'appelle en v1, et l'écriture demandée est toujours confirmée. L'ajout d'alias est additif.
7. **Honnêteté de l'état.** Un enregistrement confirmé n'est pas un nom publié : Rackloom affiche `dns.state` d'Ipnoria (« en attente de déploiement DNS » tant que la zone n'est pas poussée) et ne déclare jamais un service prêt sur cette base (invariant 26). Le déploiement de la configuration DNS (`autoApply`) est un réglage d'Ipnoria, jamais commandé par Rackloom.
8. **Exécution** : job d'écriture exécuté par le worker, appel HTTP hors transaction (invariant 15), évalué par `admission.check` au démarrage effectif (invariant 10). Sans Ipnoria configuré : « non disponible », pas de simulation silencieuse ; un connecteur simulé porterait le badge « Simulé » et serait refusé en profil `production`.

## Conséquences

- Un déploiement peut être complété par un enregistrement complet sans que le demandeur saisisse un nom DNS technique.
- Le jeton d'intégration est limité à des zones et des réseaux sources ; une fuite reste bornée et révocable côté Ipnoria.
- La limite de débit d'Ipnoria (par jeton, par nœud) peut renvoyer 429 : le connecteur en tient compte (`retry_after`) sans relancer seul.
- Niveau de preuve : **testé localement** (faux Ipnoria HTTPS, 30 tests de contrat côté Rackloom ; API d'intégration testée côté Ipnoria). **Ipnoria réel : non vérifié.**

## Alternatives écartées

- **Laisser Ansible écrire le DNS** : second chemin d'écriture, jeton exposé au runner (invariants 21, 22, 24).
- **Allocation d'adresse par Ipnoria en premier** : reportée ; l'adresse est déjà décidée par F03 dans le parcours actuel.
- **Désactiver la vérification TLS pour Ipnoria** : refusé (invariant 25).

## Points à trancher

1. Où déclarer la zone et le profil d'alias : nouvelle version de template et politique d'environnement (versions publiées immuables, invariant 5), produites par le résolveur.
2. Règle d'admission dédiée aux écritures Ipnoria (périmètre zone, environnement, gel F28).
3. Décommissionnement : suppression ou libération des enregistrements confirmés, hors v1.
4. Autorisation écrite de Vincent et périmètre de laboratoire pour un essai contre un Ipnoria réel.
