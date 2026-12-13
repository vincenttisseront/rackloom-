# Décisions d'architecture

Format : contexte, décision, conséquences, alternatives écartées, points à trancher. Un ADR accepté ne se modifie pas : on en écrit un nouveau qui le remplace.

| ADR | Sujet | Statut |
|---|---|---|
| [0001](0001-authentification-et-sessions.md) | Authentification, sessions, rôles | proposé |
| [0002](0002-state-terraform-et-plans.md) | State Terraform et plans | proposé |
| [0003](0003-isolation-des-runners.md) | Isolation des runners, launcher | proposé |
| [0004](0004-packaging-et-distribution.md) | Packaging Compose, systemd, ISO | proposé |
| [0005](0005-file-durable-postgresql.md) | File durable PostgreSQL, bail, heartbeat | proposé |
| [0006](0006-admission-unique-et-correlation.md) | Point d'admission unique, corrélation | proposé |
| [0007](0007-secrets-et-cles.md) | Secrets et clés de chiffrement | proposé |
| [0008](0008-resolveur-central.md) | Résolveur central, besoin et valeurs verrouillées | proposé |
| [0009](0009-modele-template-composant.md) | Templates Rackloom, registre de composants, images vSphere | proposé |
| [0010](0010-double-validation-publication.md) | Double validation avant publication (non implémentée) | proposé |
| [0011](0011-iso-autoinstall-assistant-console.md) | ISO par autoinstall sans question, assistant console | proposé |
| [0012](0012-mise-a-jour-appliance.md) | Mise à jour de l'appliance depuis la WebUI, releases signées | accepté |
| [0013](0013-relais-de-sortie-endpoints-approuves.md) | Relais de sortie vers les endpoints approuvés (vCenter, Ollama, Rudder) | accepté |
| [0014](0014-verification-certificat-desactivable.md) | Vérification du certificat désactivable (vCenter, Ollama externe) | accepté |
| [0015](0015-jeton-ollama-externe.md) | Jeton d'accès de l'Ollama externe derrière un proxy | accepté |
| [0016](0016-release-automatique.md) | Release automatique depuis main (modifie l'ADR-0012) | accepté |
| [0017](0017-source-des-comptes-sso-ou-ldaps.md) | Source des comptes : SSO OIDC ou annuaire LDAPS (étend l'ADR-0014) | accepté |
| [0018](0018-connecteur-ipnoria-enregistrement-dns.md) | Connecteur Ipnoria : enregistrement d'hôte, PTR et alias après un déploiement | proposé |
| [0019](0019-collecte-inventaire-periodique.md) | Collecte d'inventaire vCenter périodique (toutes les heures par défaut) | proposé |
| [0020](0020-utilisateurs-annuaire-individuels.md) | Utilisateurs de l'annuaire ajoutés individuellement (complète l'ADR-0017) | proposé |
| [0021](0021-connexion-mot-de-passe-annuaire.md) | Connexion par le mot de passe de l'annuaire et reprise des comptes locaux | proposé |
| [0022](0022-deploiement-de-projets-assiste.md) | Déploiement de projets assisté : cadrage, conteneurs, exposition, identités | proposé |
| [0023](0023-accompagnement-ia-et-evolutions.md) | Accompagnement IA de chaque étape, brouillons et validation en direct ; dix-neuf évolutions des assistants | proposé |
| [0024](0024-decouverte-ssh-conteneurs.md) | Découverte SSH des conteneurs Docker et des pods Kubernetes (compte en lecture seule, certificats courts) | proposé |
| [0025](0025-coffre-comptes-ssh-decouverte.md) | Coffre des comptes de service SSH de la découverte (mot de passe ou clé), compte par défaut et comptes par machine | proposé |
