# ADR-0012 : mise à jour de l'appliance depuis la WebUI

- Statut : accepté par Vincent (lot 3, 2026-11-30). Précise le point 8 d'ADR-0004 ; ajoute une frontière de confiance (API → hôte).
- Décideur : Vincent

## Contexte

Vincent demande (2026-11-30) que l'appliance se mette à jour depuis des releases publiées sur GitHub, avec un bouton « Mise à jour de l'appliance » dans la WebUI.

Aujourd'hui aucun mécanisme n'existe. L'ISO pose les images dans `/opt/rackloom/images` (tar.gz contrôlés par `images.sha256`), `load-images.sh` les charge sous l'étiquette mobile `:appliance`, et `rackloom.service` lance `docker compose` sur `/opt/rackloom/compose/compose.yaml`. Changer de version suppose donc de remplacer des images, le fichier Compose, parfois des scripts hôte, puis de migrer la base : rien de cela n'est faisable depuis un conteneur de la pile, et c'est voulu.

Contraintes :

- L'API et le worker n'ont ni accès au moteur de conteneurs ni réseau sortant (`rackloom_core` est interne). Seul le `launcher` parle au moteur, et seulement pour des runners (invariant 20, R10).
- Les sites déconnectés doivent pouvoir se mettre à jour (ADR-0004 §5, F17).
- Une mise à jour ne crée aucun job et ne touche pas le parc (ADR-0004 §8).
- Une mise à jour ratée ne doit pas laisser l'appliance hors service, ni la base dans un schéma que l'ancienne version ne sait pas lire.
- Le dépôt est public : les releases le sont aussi.

Les bundles F17 ne suffisent pas tels quels : leur paire Ed25519 est générée **sur chaque appliance** par `rackloom keys init`. Ils prouvent qu'un lot vient de cette appliance, pas qu'il vient de l'éditeur. Leur format (manifeste JSON canonique, empreintes SHA-256, signature Ed25519 détachée) est repris, avec une autre racine de confiance.

## Décision

### 1. Release signée par l'éditeur

Un tag `vX.Y.Z` sur `main` déclenche `.github/workflows/release.yml` (depuis l'ADR-0016 : l'incrément de `RACKLOOM_VERSION` sur `main` suffit, le workflow crée le tag), qui publie une release GitHub contenant :

| Fichier | Contenu |
|---|---|
| `rackloom-X.Y.Z.manifest.json` | format `rackloom.appliance_release.v1`, version, `min_from_version`, commit, date, et pour chaque autre fichier son nom, sa taille et son SHA-256 |
| `rackloom-X.Y.Z.manifest.sig` | signature Ed25519 du manifeste (octets exacts du fichier) |
| `rackloom-X.Y.Z-images-<nom>.tar.gz` | une archive par image (backend, launcher, web, runners, postgres), étiquetée `rackloom/<nom>:X.Y.Z` |
| `rackloom-X.Y.Z-payload.tar.gz` | `compose/`, unités systemd et scripts hôte de la version |
| `rackloom-X.Y.Z-update.tar` | les fichiers ci-dessus réunis, pour les sites sans Internet |
| `rackloom-X.Y.Z-amd64.iso`, `.sha256`, SBOM | installation neuve (ADR-0004 §7) |

Une archive par image tient sous la limite de 2 Gio par fichier de release et évite de retélécharger une image inchangée.

**Clé de release** : une paire Ed25519 dédiée, distincte des clés F17 et de toute clé d'appliance. La clé privée est un secret GitHub de l'environnement `release`, protégé par une **approbation manuelle de Vincent** avant chaque publication (remplacée par l'ADR-0016 : environnement réservé à `main` et aux tags `v*`, sans approbation). La clé publique est versionnée (`deploy/release-keys/<key_id>.pub`) et posée par l'ISO dans `/usr/share/rackloom/release-keys/`. Plusieurs clés publiques peuvent coexister pour la rotation ; une clé se retire par une release signée par une clé encore valide.

### 2. Service de mise à jour sur l'hôte

Un programme hôte `rackloom-update` (root, hors conteneur, au même niveau que `rackloom.service` et `rackloom-firstboot` qui pilotent déjà Compose) fait tout le travail privilégié :

- `check` : lit la dernière release sur `https://api.github.com/repos/vincenttisseront/rackloom-/releases` (URL dans `/etc/rackloom/update.conf`, désactivable), télécharge et vérifie le **manifeste seul**. Timer systemd quotidien, plus à la demande.
  - Si l'API répond 403 ou 429 pour limite de requêtes (60 par heure et par adresse publique sans jeton, souvent partagée par tout un site), `check` se replie sur la page web `https://github.com/<dépôt>/releases/latest` (redirection vers le tag) et sur les liens `releases/download/vX.Y.Z/<fichier>`, non comptés par cette limite. La confiance ne change pas : le manifeste reste vérifié par sa signature ; seules les notes de version manquent. Tout échec de téléchargement indique l'URL (sans paramètres) et le code HTTP, et l'heure de reprise si GitHub limite l'adresse.
- `download` : télécharge les fichiers listés, vérifie taille et SHA-256 de chacun contre le manifeste signé. Rien n'est chargé dans Docker avant cette vérification.
- `import FICHIER` : même vérification pour une archive `-update.tar` déposée hors ligne.
- `apply X.Y.Z` : applique une version déjà téléchargée et vérifiée (point 4).
- `rollback` : revient à la version précédente conservée (point 5).

Chaque étape revérifie la signature : l'hôte ne fait confiance ni à l'API, ni au réseau, ni au fichier déposé.

### 3. Canal étroit entre l'API et l'hôte

L'API ne parle pas au moteur de conteneurs et n'exécute rien sur l'hôte. Elle **dépose une demande** ; l'hôte la lit, la valide et décide.

- Répertoire hôte `/var/lib/rackloom/update/` : `requests/` monté en écriture dans l'API (et seulement elle), `status/` monté en lecture seule. Le worker, le launcher et les runners n'y ont pas accès.
- Une demande est un fichier JSON de schéma fermé : `{"request_id", "action": "check" | "download" | "apply" | "rollback", "version"?, "requested_by", "audit_id"}`. `version` doit correspondre à `^\d+\.\d+\.\d+$` et désigner une version déjà vérifiée par l'hôte. Aucun champ ne contient de chemin, d'URL, de commande ou d'option. Taille bornée, une demande à la fois, champ inconnu = refus.
- Une unité `rackloom-update.path` surveille `requests/` et lance `rackloom-update.service`, qui consomme la demande et publie l'état dans `status/state.json` : version courante, version disponible, étape en cours, journal lisible, résultat.
- Côté API : route réservée à l'**administrateur de plateforme**, session et CSRF, auditée (invariant 7), comme toute écriture. Elle refuse si des jobs sont en cours d'exécution, sauf confirmation explicite que le worker attendra leur fin.
- Dépôt hors ligne depuis la WebUI : l'administrateur téléverse le `-update.tar` ; l'API l'écrit dans `incoming/` (taille bornée) sans l'ouvrir, puis dépose une demande `import`. C'est l'hôte qui vérifie.

Un compte API compromis peut au pire demander l'application ou le retour arrière d'une version **signée par l'éditeur** déjà présente sur la machine. Il ne peut ni fournir une image, ni désigner une source, ni exécuter une commande.

### 4. Application

1. Vérifications : signature, empreintes, `min_from_version` ≤ version courante, version visée > courante, place disque (images + copie de la base + marge).
2. `docker load` des images étiquetées `X.Y.Z` (les images de la version courante restent présentes).
3. Le payload est posé dans `/opt/rackloom/releases/X.Y.Z/`. `/opt/rackloom/compose` devient un lien vers `releases/<version courante>/compose` ; `RACKLOOM_IMAGE_TAG` dans `appliance.env` désigne la version.
4. Arrêt propre : le worker cesse de réclamer des jobs et attend la fin de ceux en cours (borne de temps, au-delà : refus, rien n'est changé), puis la pile s'arrête.
5. **Copie de la base** : instantané du volume `rackloom_pgdata` pile arrêtée, dans `/var/lib/rackloom/update/snapshots/<version courante>/`. Les volumes de clés, d'artefacts, de state Terraform et d'audit ne sont pas touchés par une mise à jour.
6. Bascule du lien et de l'étiquette, démarrage de PostgreSQL, `rackloom migrate` avec la nouvelle image, chargement du catalogue, démarrage de la pile, attente de `/api/v1/health/ready`.
7. Succès : état « à jour », événement d'audit, nettoyage des versions au-delà des deux dernières.

Aucune étape ne crée de job ni ne touche vCenter, Terraform ou Ansible (ADR-0004 §8). Un job interrompu par l'arrêt reste soumis à la réconciliation habituelle (invariant 18).

### 5. Retour arrière

- **Automatique** si une étape de 6 échoue (migration, démarrage, santé dans le délai) : arrêt, restauration de l'instantané `pgdata`, lien et étiquette ramenés à l'ancienne version, redémarrage, état « échec, revenu à X.Y.W » avec le journal.
- **Manuel** (bouton « Revenir à X.Y.W », ou `rackloom-update rollback`) vers la version précédente conservée, avec sa copie de base. L'écran dit clairement que les données écrites depuis la mise à jour seront perdues.
- Pas de retour vers une version arbitraire : seulement la précédente, celle dont on possède les images et l'instantané.
- Si le retour arrière échoue lui-même, l'hôte s'arrête dans un état explicite, la bannière console l'indique, et la procédure de restauration (ADR-0004 §9) s'applique. Aucun « succès » n'est inventé (invariant 26).

### 6. WebUI

Page **Administration › Mise à jour de l'appliance** (administrateur de plateforme) : version installée, dernière version disponible et ses notes de version, date de la dernière vérification, bouton « Vérifier maintenant », bouton « Télécharger » puis « Mettre à jour vers X.Y.Z » avec confirmation, téléversement d'une archive hors ligne, progression lue depuis l'état publié par l'hôte, historique, bouton de retour arrière. La page se recharge seule après le redémarrage de la pile. Mise à jour non disponible (pas de service hôte, environnement de développement) : affichée « non disponible ».

### 7. Mise à niveau des appliances existantes

Les appliances installées avant cet ADR (0.3.0 et antérieures) n'ont ni `rackloom-update` ni images versionnées. Elles passent une fois par l'archive `-update.tar` et le script d'amorçage publié avec la release (`sudo bash rackloom-install-updater.sh rackloom-X.Y.Z-update.tar`, qui vérifie la signature avant toute écriture et affiche l'empreinte des clés à comparer avec le dépôt), ou par réinstallation de l'ISO. Ensuite, tout passe par la WebUI.

### 8. Catalogue construit sous Windows (complément du 2026-11-30)

Premier essai réel 0.3.0 → 0.4.0 : la 0.3.0 avait été construite depuis une copie Windows (`core.autocrlf`), son catalogue enregistré avec des fichiers en CRLF. La 0.4.0, construite en LF, apportait les mêmes versions octet pour octet différentes, et `catalog load` refusait `lab-vm@1.0.0` « modifié après chargement » (retour arrière automatique réussi).

Les contrôles d'empreinte d'un arbre de fichiers (`catalog load`, préflight, worker avant de copier un module, un playbook ou un rôle) reconnaissent désormais le contenu enregistré **aux fins de ligne près** : octets exacts, fichiers texte en LF ou fichiers texte en CRLF (heuristique de Git : pas d'octet nul dans les 8000 premiers octets). Les fichiers binaires et tout autre octet restent comparés exactement. Aucune version enregistrée n'est réécrite : sa ligne en base, son empreinte et les révisions qui la citent restent telles quelles (invariant 5). `.gitattributes` impose `eol=lf` sur `catalog/` et `check-static.sh` refuse un catalogue en CRLF, pour que la différence ne se reproduise pas. `make test-upgrade` (CI) migre et charge une base 0.3.0 en LF puis en CRLF avec l'image courante.

## Conséquences

- Nouvelle frontière de confiance API → hôte, ajoutée au modèle de menaces (§3.11, MU1 à MU6 : release falsifiée, demande forgée, rejeu, mise à jour ratée, clé de release volée, archive piégée).
- L'invariant 20 n'est **pas** affaibli : aucun conteneur supplémentaire n'accède au moteur ; l'API gagne un dépôt de fichiers à schéma fermé, pas un accès au moteur ni à l'hôte. Cet ADR le consigne parce qu'il élargit ce que l'API peut provoquer sur l'hôte.
- L'ISO change : images étiquetées par version, arborescence `/opt/rackloom/releases/`, clé publique de release, unités `rackloom-update.*`. `make validate` et `make test-iso` s'appliquent (invariant 28), complétés par un test de mise à jour : installer N-1, mettre à jour vers N, vérifier la santé, provoquer un échec de migration, vérifier le retour arrière.
- `compose.yaml` référence `${RACKLOOM_IMAGE_TAG}` au lieu de `:appliance`.
- La sécurité des mises à jour repose sur la clé de release : sa perte bloque les mises à jour, son vol permet de signer une version malveillante. D'où l'environnement GitHub protégé, la rotation prévue et l'audit de chaque publication.
- Durée d'indisponibilité : quelques minutes par mise à jour (arrêt, copie de la base, migrations). Pas de mise à jour sans interruption en v1.

## Alternatives écartées

- **Socket Docker monté dans l'API ou un conteneur « updater » dans la pile** : donne root à un composant exposé ou à un conteneur de plus ; contraire à l'invariant 20.
- **Passer par le launcher** : son API est étroite par conception (runners éphémères, liste blanche d'images) ; y ajouter « remplacer l'appliance » le transformerait en service d'administration générique.
- **Watchtower ou `docker compose pull` depuis un registre** : pas de migration ordonnée, pas de retour arrière de la base, ne fonctionne pas hors ligne, confiance déléguée au registre.
- **Paquets `.deb` et dépôt apt** : écarté par ADR-0004 ; ne résout ni les images ni la base.
- **Réutiliser la clé F17** : générée par appliance, elle ne prouve pas l'origine éditeur.
- **Mise à jour automatique sans clic** : une mise à jour coupe le service quelques minutes et peut demander un retour arrière ; elle reste une décision de l'administrateur. La vérification de disponibilité, elle, est automatique.

## À trancher

1. Clé de release dans un environnement GitHub protégé avec approbation de Vincent (proposé), ou signature hors ligne sur le poste de Vincent puis téléversement de la signature.
2. Vérification quotidienne de disponibilité activée par défaut (proposé), ou désactivée par défaut sur les sites sensibles.
3. Nombre de versions conservées pour le retour arrière : deux (proposé).
