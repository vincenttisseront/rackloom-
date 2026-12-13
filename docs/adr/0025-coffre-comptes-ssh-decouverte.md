# ADR-0025 : coffre des comptes de service SSH de la découverte

- Statut : **proposé** (Vincent peut l'amender). Amende l'ADR-0024 : la clé SSH fixe qu'il écartait devient
  possible, à la demande de Vincent, comme compte du coffre ; le certificat court reste disponible et reste le
  mode recommandé quand on peut poser le script. N'affaiblit aucun invariant : la clé d'hôte est toujours vérifiée
  (invariant 25) ; les secrets sont scellés, jamais renvoyés, journalisés, audités ni montrés à l'assistant
  (invariants 12, 24) ; la découverte ne fait que lire (invariant 22).
- Décideur : Vincent
- Liens : ADR-0024 (découverte SSH), ADR-0019 (collecte d'inventaire cyclique), ADR-0023 vague 6b (rotation
  guidée des secrets), ADR-0013 (relais de sortie). Invariants 7, 12, 14, 15, 20, 22, 24, 25, 26, 27.

## Contexte

Vincent demande (2026-12-13) : « ajoute la gestion du vault des comptes de services SSH (mot de passe ou clé), puis
via l'inventaire on a un compte par défaut pour se connecter mais on peut créer d'autres comptes pour certaines
machines ; une fois que le compte par défaut est configuré il y a une découverte auto sur les machines Linux
remontant de vCenter ».

La 0.22.0 ne connaît qu'un compte, `rackloom-discover`, posé par un script sur chaque machine et joint par
certificat court. Sur un parc existant, les machines ont souvent déjà un compte d'exploitation (annuaire, compte
local) avec un mot de passe ou une clé : poser un script partout est un préalable lourd.

## Décision

1. **Des comptes, dont un par défaut.** Table `discovery_accounts` : nom, identifiant Linux, authentification
   (`certificate`, `password`, `key`) et élévation (`none`, `sudo` sans mot de passe, `sudo_password` avec le mot
   de passe du compte). Le certificat de l'ADR-0024 est un compte comme les autres, sans secret. Un **compte par
   défaut** (`discovery_settings.default_account_id`) sert à toutes les machines ; un autre compte peut être
   **affecté à certaines machines** (`discovery_targets.account_id`), à l'unité ou par sélection. Le premier compte
   du coffre devient le compte par défaut s'il n'y en a pas ; une installation qui avait créé l'autorité de
   découverte garde le certificat par défaut.
2. **Secrets scellés à la saisie.** Mot de passe (une ligne, 1024 caractères au plus) ou clé privée OpenSSH ou PEM
   (ed25519, ECDSA, RSA ≥ 2048 ; une clé protégée par une phrase de passe est refusée avec la commande pour la
   retirer). La clé est relue une fois pour en déduire la clé publique et son empreinte (affichées pour être posées
   sur les machines), puis scellée avec la boîte de l'appliance : l'API ne peut plus la lire. Chaque compte porte un
   connecteur `ssh_account` dont `secret_refs` pointe vers le secret : il apparaît dans l'écran **Secrets** (âge,
   rappels, rotation guidée avec bascule, retour et retrait) et nulle part ailleurs ; l'écran Connecteurs ne les
   liste pas. Le chemin de rotation générique F43 est refusé pour ces comptes (la valeur ne serait pas contrôlée).
   Supprimer un compte efface son secret (chiffré écrasé) ; un compte par défaut ou affecté ne se supprime pas.
3. **Connexion.** Le worker déchiffre les secrets nécessaires au passage et les remet au runner éphémère sur son
   entrée standard, avec masquage dans les sorties ; `job.json` ne contient que l'identifiant, le type
   d'authentification et la commande. Mot de passe : remis à OpenSSH par `SSH_ASKPASS` depuis un fichier 0600 de
   `/run/secrets` (tmpfs), effacé en fin de passage ; avec `sudo_password`, `sudo -S` le lit sur l'entrée standard
   de la session. Clé : chargée dans un agent SSH éphémère, jamais laissée sur le disque. Clé d'hôte vérifiée
   contre l'ancre confirmée (`StrictHostKeyChecking=yes`), relais de sortie, endpoints approuvés : inchangés.
4. **Même lecture, envoyée.** Le compte du coffre n'a pas de commande forcée : Rackloom envoie son propre script de
   lecture (celui de l'ADR-0024, encodé en base64, lancé par `sh`, sous `sudo` si demandé). Aucune valeur saisie
   n'entre dans la commande. Kubernetes : le kubeconfig posé par le script d'installation s'il existe, sinon celui
   que le compte (ou root) lit déjà (`k3s.yaml`, `~/.kube/config`, `admin.conf`) ; seules des commandes `get` et
   `list` sont lancées. La sortie reste relue strictement.
5. **Automatique dès que le compte par défaut sert.** Choisir ou créer le compte par défaut planifie la découverte
   et lance un passage tout de suite : les VM Linux allumées du vCenter sont inscrites, leurs clés d'hôte relevées.
   Sans compte par défaut ni compte affecté, rien n'est planifié et la machine affiche « Aucun compte de
   connexion ». **La confirmation des clés d'hôte reste humaine** (invariant 25) : elle se fait en une fois pour
   toutes les machines relevées (« Tout sélectionner », « Confirmer »), puis la lecture suit.
6. **Messages lisibles.** « Identifiants refusés par la machine », « connexion acceptée mais sudo refusé pour ce
   compte », « secret du compte absent ou retiré » ; le test de connexion nomme le compte utilisé.

## Conséquences

- Un secret durable existe désormais côté appliance pour les comptes du coffre ; il est valable sur toutes les
  machines où ce compte existe. Le risque est borné par le scellement, la rotation guidée, le retrait et le relais
  vers les seules machines retenues ; le certificat court reste le choix sans secret durable.
- Un compte du coffre peut avoir plus de droits que la lecture (sudo complet) : Rackloom n'envoie que son script,
  mais c'est la configuration sudo de la machine qui borne le compte. L'écran le dit.
- Niveau de preuve : **testé localement** (tests d'intégration avec un client SSH qui imite OpenSSH, et essai du
  runner contre un vrai sshd : mot de passe, mot de passe avec `sudo -S`, clé, mauvais mot de passe, `sudo -n`
  refusé, clé d'hôte différente) ; **non vérifié** sur un parc réel, un Active Directory réel ou un vrai Kubernetes.

## Rejeté

- **Désactiver la vérification de clé d'hôte « pour que tout soit automatique »** : interdit (invariant 25).
- **Confirmer automatiquement la première clé vue (TOFU silencieux)** : une machine usurpée au premier contact
  recevrait le mot de passe ; la confirmation reste une action d'un administrateur réauthentifié.
- **`sshpass` ou mot de passe en argument ou en variable d'environnement** : visible dans la table des processus
  ou l'environnement ; `SSH_ASKPASS` lit un fichier 0600 en tmpfs.
- **Phrase de passe de clé conservée** : un second secret pour un seul usage ; la clé est stockée déchiffrée mais
  scellée.
