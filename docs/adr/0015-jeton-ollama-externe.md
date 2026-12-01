# ADR-0015 : jeton d'accès de l'Ollama externe placé derrière un proxy

- Statut : accepté (2026-12-01, Vincent). **Exception à la boîte scellée de l'ADR-0007 pour un seul secret.**
- Décideur : Vincent
- Liens : ADR-0007 (secrets et clés), ADR-0013 (relais de sortie), ADR-0014 (vérification du certificat),
  invariant 24.

## Contexte

Vincent signale que l'écran Assistant IA ne permet pas de saisir de clé API. Ollama n'a pas
d'authentification native, mais il est souvent publié derrière un proxy (reverse proxy nginx ou Caddy,
passerelle d'API, Open WebUI) qui exige un jeton dans l'en-tête `Authorization: Bearer <jeton>`. Sans ce
jeton, le test, la liste des modèles et le chat reçoivent un HTTP 401.

Difficulté : l'ADR-0007 scelle les secrets avec une clé publique, et seul le worker détient la clé privée.
L'API peut écrire un secret sans pouvoir le relire. Or c'est l'API qui appelle le modèle (chat, test de
connexion, liste des modèles), en direct et dans la requête de l'utilisateur. Un jeton scellé lui serait
illisible.

## Décision

1. **Champ facultatif `api_token` sur `PUT /admin/ollama`, en écriture seule.** Absent ou vide : le jeton
   enregistré est conservé. `clear_api_token: true` l'efface. La vue ne renvoie que `api_token: "défini"` et
   la date d'enregistrement, jamais la valeur. Mêmes garde-fous que le reste de l'écran : administrateur de
   plateforme, réauthentification fraîche, CSRF, audit `connector.update` avec `token_changed` et
   `token_cleared` (booléens seulement).
2. **Chiffrement relisible par l'API, pour ce jeton seulement.** AES-256-GCM avec une clé dédiée
   `model-token` (32 octets, 0600), créée par `rackloom keys init`, détenue hors base par l'API et le worker,
   sur le modèle de la clé `oidc-client` de l'ADR-0001. Le chiffré est lié au connecteur (données associées)
   et rangé dans une table à part, `model_tokens`, pour qu'aucune lecture générique des connecteurs ne
   l'emporte. Les autres secrets (mot de passe vCenter, jeton Rudder) restent scellés pour le worker seul.
3. **Le jeton ne part qu'au serveur enregistré, en https.** Refusé pour une URL http (il circulerait en
   clair). Effacé automatiquement quand l'adresse change (hôte, port ou schéma) : il faut le ressaisir pour
   un autre serveur. Il passe par l'endpoint approuvé et le relais de sortie (ADR-0013 inchangé) ; le
   relais fait un tunnel CONNECT et ne voit pas l'en-tête.
4. **Utilisé partout où l'API parle au modèle** : test de connexion, liste des modèles, appels du chat et
   banc d'évaluation. Un HTTP 401 devient un message lisible (« jeton refusé » ou « authentification
   exigée »). Un jeton enregistré mais illisible bloque l'appel au lieu de partir sans lui.
5. **Jamais exposé** : ni dans l'UI, ni dans l'audit, les événements, le dernier résultat de test, les
   journaux, ni dans ce que reçoit le modèle (l'en-tête n'est pas dans le contexte). Caractères visibles
   seulement, 4096 au plus, sans le préfixe « Bearer » : rien qui puisse casser l'en-tête.
6. **Mise à jour de l'appliance** : `rackloom-update` relance l'initialisation des clés (`init`) avant les
   migrations, comme le premier démarrage, pour créer `model-token` sur une appliance déjà installée.
   `keys init` ne remplace jamais une clé existante.

## Conséquences

- On peut brancher un Ollama publié derrière un proxy à jeton.
- Une compromission de l'API seule révèle ce jeton (et seulement lui) : c'est inévitable dès lors que l'API
  appelle le modèle elle-même. Le jeton ne donne accès qu'au serveur de modèles ; le threat model le note.
- Si la vérification du certificat est coupée (ADR-0014), un équipement placé sur le chemin peut capturer
  le jeton comme il capturerait le mot de passe vCenter. Le bandeau d'avertissement existant s'applique.
- Sauvegarde : `model-token` suit la procédure des clés (hors base). Sans elle, le jeton est à ressaisir.

## Alternatives écartées

- **Sceller le jeton et faire passer chaque appel au modèle par le worker** : garde l'ADR-0007 intact, mais
  rend le chat asynchrone (file, attente, relecture) et alourdit test et liste des modèles. Disproportionné
  pour un jeton qui n'ouvre que le serveur de modèles. Reste possible si la politique de secrets se durcit.
- **Faire injecter l'en-tête par le relais de sortie** : impossible en https sans intercepter le TLS.
- **Jeton dans l'URL ou dans la configuration en clair** : contraire à l'invariant 24.

## Niveau de preuve

Testé localement : faux Ollama HTTPS sur 127.0.0.1 qui exige un jeton, CA de test jetable
(`tests/integration/test_ollama_api_token.py`, `tests/unit/test_model_token_crypto.py`). Non vérifié contre un
proxy réel.
