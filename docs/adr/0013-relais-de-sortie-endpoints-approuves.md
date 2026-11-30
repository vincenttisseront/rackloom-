# ADR-0013 : relais de sortie vers les endpoints approuvés (vCenter, Ollama, Rudder)

- Statut : proposé (2026-11-30), à accepter par Vincent. Précise K2 (threat model) et les flux N4 et N9 (architecture).
- Décideur : Vincent

## Contexte

Vincent veut configurer depuis la WebUI son vCenter (collecte de l'inventaire) et un serveur Ollama de son réseau (assistant). Sur l'appliance installée par l'ISO, l'API et le worker ne sont reliés qu'au réseau `rackloom_core`, interne et sans passerelle : aucun appel vers un vCenter, un Ollama ou un Rudder ne peut aboutir. Les écrans seuls ne suffisaient donc pas.

Contraintes :

- K2 : un connecteur ne doit pas devenir un relais vers un hôte arbitraire (SSRF). Seuls les endpoints définis par un administrateur (`approved_endpoints`) sont légitimes.
- T28 : l'hôte ne doit avoir aucune route vers PostgreSQL ou l'API. Rattacher l'API ou le worker à un pont routé l'exposerait.
- Invariant 24 : aucun secret dans les journaux, variables d'environnement des runners, arguments.
- Pas de nouvelle image à embarquer dans l'ISO si on peut l'éviter (mise à jour hors ligne, ADR-0012).

## Décision

1. **Un service `egress`** (image `rackloom/backend`, `python -m rackloom.egress`), seul relié à la fois à `core` et à un nouveau réseau routé `rackloom_egress`. L'API et le worker restent sur `core` uniquement.
2. **L'API et le worker sortent par `HTTPS_PROXY` / `HTTP_PROXY=http://egress:3128`**, `NO_PROXY` couvrant les services internes. urllib, httpx et la sonde TLS de `connectors.vsphere` respectent ces variables.
3. **Le relais n'ouvre que les endpoints approuvés** : `CONNECT hôte:port` (HTTPS de bout en bout, le relais ne voit ni le contenu ni les identifiants) et HTTP en forme absolue pour un endpoint approuvé en `http`. Tout le reste reçoit 403 ; le journal ne porte que l'hôte, le port et la décision.
4. **La liste vient de la base sans que le relais y accède** : l'API réécrit `allow.json` (volume `rackloom_egress_allow`, lecture seule pour le relais) au démarrage et à chaque approbation d'endpoint. Le relais n'a ni rôle PostgreSQL, ni clé, ni secret.
5. **Collecte d'inventaire vCenter dans le worker**, comme l'import Rudder (RAC-36) : seul le worker révèle le mot de passe, l'appel REST a lieu hors transaction (invariant 15), en lecture seule (`/api/session` puis listes `/api/vcenter/*`, vCenter 7.0 U2+). Le runner vSphere dédié prévu par l'architecture reste une évolution possible ; il n'est pas nécessaire pour une lecture.

## Conséquences

- La WebUI peut configurer un vCenter et un Ollama réels ; la promesse K2 « filtrage sortant » est tenue au niveau réseau dès maintenant, sans attendre nftables.
- Une sortie vers un hôte non approuvé échoue avec un message lisible (« sortie réseau refusée par le relais »).
- Un IdP OIDC externe devra être approuvé de la même manière (non fait ici : en v0.4, l'API n'avait de toute façon aucune sortie).
- Les runners gardent leurs réseaux propres (invariant 20) : ils ne passent pas par ce relais.
- Le relais est un point unique de sortie : s'il tombe, les tests et collectes échouent avec « hôte injoignable » ; rien d'autre n'est affecté.
- Niveau de preuve : relais et collecte testés localement (faux vCenter HTTPS, faux Ollama HTTP) ; non vérifiés contre un vCenter ou un Ollama réels. `make test-iso` n'a pas pu tourner dans la session de développement (pas de KVM) ; le workflow ISO le rejoue sur la PR.
