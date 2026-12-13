# ADR-0024 : découverte SSH des conteneurs Docker et des pods Kubernetes

- Statut : **proposé** (Vincent peut l'amender). N'affaiblit aucun invariant : la découverte ne fait que lire ;
  la clé d'hôte SSH est toujours vérifiée (invariant 25) ; la sortie des machines est une donnée non fiable
  (invariant 14) ; aucune transaction n'est ouverte pendant la connexion (invariant 15).
- Décideur : Vincent
- Complète F15 (certificats SSH courts), l'ADR-0019 (collecte d'inventaire cyclique) et la vague 4b de
  l'ADR-0023 (état des serveurs et conteneurs d'infrastructure, jusqu'ici simulé). Liens : invariants 7, 8, 14,
  15, 20, 22, 24, 25, 26, 27.

## Contexte

Vincent demande (2026-12-13) : « comment on configure le compte SSH qui va se connecter sur les Linux afin de
découvrir les docker/kubernetes et découvrir les conteneurs et les pods afin de peupler l'application. Tout doit
être en auto, le but : permettre des déploiements et des suivis de production faciles. »

Avant cet ADR, la lecture de Docker et de Traefik (`infra_observe`, `app_observe`) était simulée et Rackloom ne
connaissait des machines que ce que vCenter en dit. Aucun compte ne permettait de lire les conteneurs.

## Décision

1. **Un compte `rackloom-discover` par machine, sans mot de passe ni clé enregistrée.** Il n'accepte qu'un
   certificat utilisateur SSH de 15 minutes, signé par une autorité dédiée (`ssh_cas.purpose = 'discovery'`,
   clé privée scellée dans l'appliance, une seule active), dont le principal est `rackloom-discover@<adresse>` :
   un certificat émis pour une machine ne vaut pas pour une autre. Aucun secret durable n'est posé sur les
   machines ; retirer l'autorité coupe tout.
2. **Une seule commande possible.** `AuthorizedPrincipalsFile` impose `restrict,command="sudo -n
   /usr/local/libexec/rackloom-discover"` et un bloc `Match User` de sshd ajoute `ForceCommand`, sans terminal,
   redirection ni agent. La règle sudo n'autorise que ce script, sans argument. Le compte n'est jamais ajouté au
   groupe `docker` (qui vaut root). Kubernetes est lu avec un kubeconfig de compte de service limité à
   `get`/`list` (`/etc/rackloom/discover.kubeconfig`, posé par `--kubernetes`).
3. **Le script ne renvoie que l'utile.** Noms, images et empreintes, états, santé, ports publiés, redémarrages,
   projet Compose, espace de noms et propriétaire Kubernetes : jamais de variables d'environnement, de journaux,
   de montages ni de secrets. Côté serveur, un analyseur strict (4 Mio au plus, champs connus seulement, noms
   et images validés) écarte le reste et le compte.
4. **Installation par un script téléchargé dans la WebUI** (`/admin/decouverte`), idempotent, qui valide
   `sshd -t` et `visudo -c` avant d'activer, et affiche l'empreinte de la machine. `--remove` retire tout. Il se
   lance à la main ou par AWX, Ansible ou cloud-init.
5. **Clé d'hôte relevée, puis confirmée par un administrateur réauthentifié.** Le premier contact relève la clé
   ed25519 sans s'authentifier ; elle n'est utilisée qu'après confirmation (ancre de confiance, audit
   `discovery.key.confirm`). Une clé qui change bloque la machine (« clé changée ») jusqu'à une nouvelle
   confirmation (audit `discovery.key.replace` avec l'ancienne empreinte). Aucune option pour s'en passer.
6. **Machines : VM Linux allumées du vCenter (adresse lue par les VMware Tools) et ajouts manuels.** Adresse IPv4
   non réservée ou nom ; ni boucle locale ni IPv6 au premier pas. Chaque adresse est inscrite aux destinations
   approuvées (`ssh`, port 22) ; la connexion passe par le relais de sortie (CONNECT), vers ces seules
   destinations, depuis un runner éphémère sur le réseau `rn-egress`.
7. **Automatique.** Un passage planifié par la faucheuse du worker (60 minutes par défaut, réglable ; 0 =
   manuel), un bouton « Découvrir maintenant » et un « Tester la connexion » qui détaille chaque contrôle.
8. **Ce que la découverte alimente.** Les conteneurs et pods découverts (état courant seulement,
   `discovered_workloads`) ; l'état des hôtes d'applications (`infra_observe`) et des applications
   (`app_observe`) devient réel quand la machine a été lue il y a moins de 26 heures, sinon il reste simulé et
   le dit ; « Importer comme application » ouvre l'assistant d'application prérempli (nom, image par empreinte,
   port), sans rien livrer.

## Conséquences

- Un premier chemin de lecture réel vers les machines, sans second chemin d'écriture : Ansible reste le seul à
  configurer l'OS, la découverte n'écrit rien (invariant 22).
- Les installations existantes ne se connectent à rien tant qu'aucune autorité n'est créée et qu'aucune clé n'est
  confirmée.
- Niveau de preuve : **testé localement** contre un vrai sshd (certificat, mauvaise clé d'hôte, mauvais principal,
  relais de sortie, commande forcée, redirection refusée) ; **non vérifié** sur un parc réel ni avec un vrai
  Kubernetes.

## Rejeté

- **Clé SSH fixe** déposée sur les machines : secret durable, à faire tourner, valable partout.
- **Agent installé sur chaque machine** : un logiciel de plus à maintenir et un flux entrant vers l'appliance.
- **Groupe `docker`** pour le compte : équivalent root.
- **API Docker exposée sur TCP** : surface d'attaque sans commune mesure avec une lecture.
