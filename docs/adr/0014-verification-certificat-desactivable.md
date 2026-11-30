# ADR-0014 : vérification du certificat désactivable pour le vCenter et l'Ollama externe

- Statut : proposé (2026-11-30). **Assouplit l'invariant 25** : n'entre en vigueur qu'une fois accepté par Vincent.
- Décideur : Vincent
- Liens : ADR-0013 (relais de sortie), threat model K1 (usurpation du vCenter), T19.

## Contexte

Vincent demande un interrupteur pour couper la vérification du certificat TLS du vCenter, puis du serveur
Ollama externe : en laboratoire et sur bien des sites, le vCenter présente un certificat de sa propre
autorité (VMCA) ou un certificat auto-signé, et l'Ollama est derrière un proxy HTTPS au certificat interne.

L'invariant 25 interdisait jusqu'ici « toute option pour ignorer TLS ou la vérification de clé d'hôte SSH,
même en démo ». La voie existante (importer la CA dans l'écran) reste la bonne, mais elle suppose de
retrouver et coller le certificat racine, ce qui bloque la mise en route.

Risque : sans vérification, un équipement placé sur le chemin réseau entre l'appliance et le serveur peut
se faire passer pour lui (MITM). Pour le vCenter, il recevrait le compte et le mot de passe de lecture au
`POST /api/session`, et pourrait fournir un inventaire falsifié qui orienterait les placements. Pour
Ollama, il lirait le contexte filtré envoyé au modèle et pourrait renvoyer des propositions forgées (elles
restent revalidées côté serveur, invariant 13).

## Décision

1. **Un seul réglage, `verify_certificate`, sur deux écrans seulement** : `PUT /admin/vcenter` et
   `PUT /admin/ollama` (URL https). Actif par défaut ; seule la valeur `false` enregistrée le coupe. La
   route générique `/connectors/{id}` et le Rudder continuent de refuser tout champ de ce type (T19), et les
   noms `insecure`, `tls_verify`, `skip_tls_verify`, `thumbprint` restent refusés partout.
2. **Mêmes garde-fous que toute écriture de configuration** : administrateur de plateforme, réauthentification
   fraîche (step-up), CSRF. Le changement est tracé dans l'audit par une action dédiée,
   `connector.tls_verification_disabled` ou `connector.tls_verification_enabled`, en plus de
   `connector.update`.
3. **Ce qui reste exigé quand la vérification est coupée** : TLS 1.2 minimum (aucun repli en clair), endpoint
   approuvé et relais de sortie (ADR-0013 inchangé), secret scellé et révélé par le worker seul.
4. **Appliqué partout où le connecteur sort** : test de connexion, collecte d'inventaire du worker, sonde et
   liste des modèles Ollama, appels du chat au modèle.
5. **Signalé en permanence, jamais silencieux** :
   - un bandeau sur l'écran concerné et sur l'accueil (administrateurs) tant que la vérification est coupée ;
   - le résultat du test porte `tls_verified: false`, le badge « connexion non vérifiée » et l'empreinte
     SHA-256 du certificat présenté, à comparer avec celle affichée par le vCenter ;
   - le résultat de la collecte porte `tls_verified: false` et le précise dans son message ;
   - `GET /platform/status` expose `vcenter.verify_certificate` et `assistant.ollama_verify_certificate`.

Nouveau texte de l'invariant 25 : « Aucune option pour ignorer la vérification de clé d'hôte SSH, ni TLS
sauf l'exception de l'ADR-0014 (vCenter et Ollama externe : administrateur réauthentifié, audit dédié,
avertissement permanent). »

## Conséquences

- Un vCenter au certificat auto-signé se configure en quelques secondes ; le chemin recommandé (importer la
  CA, puis réactiver) reste affiché à côté de l'interrupteur.
- K1 n'est plus garanti par construction quand la vérification est coupée : il repose sur le réseau
  d'administration entre l'appliance et le vCenter. Le threat model le note.
- Le profil `production` n'interdit pas la désactivation. Option à décider : la refuser en production, ou
  exiger une raison écrite conservée dans l'audit.
- Évolution possible, plus sûre : remplacer la désactivation par l'épinglage de l'empreinte présentée au
  premier test (confiance au premier usage, confirmée par l'administrateur), qui protège ensuite contre un
  changement de certificat.

## Niveau de preuve

Testé localement : faux vCenter HTTPS et faux Ollama HTTPS sur 127.0.0.1 avec une CA de test jetable
(`tests/integration/test_tls_verification_toggle.py`). Non vérifié contre un vCenter ou un Ollama réels.
