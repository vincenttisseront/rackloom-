# Proposition de CI du nouveau produit

Document d’architecture. Proposition seulement. Ce fichier n’active aucun workflow.

GitHub Actions est désactivé sur le dépôt. L’absence de contrôles CI sur une pull request est donc attendue. Les preuves actuelles sont les tests locaux du worktree.

Cette proposition ne crée aucun fichier sous `.github/workflows`. Elle ne publie rien. Elle n’utilise aucun secret de signature, aucune clé de mise à jour, aucun jeton vCenter, GitHub ou IA.

Niveau de preuve de ce texte : non vérifié. Aucun workflow n’a été exécuté.

---

## 1. Objectif

Vérifier, sur chaque proposition de fusion du nouveau produit :

- les tests serveur ;
- les tests d’interface ;
- les tests d’intégrations ;
- les parcours Playwright de l’incrément.

La CI constate. Elle ne fusionne pas, ne publie pas d’image, ne signe pas, n’installe pas d’ISO, ne déploie pas.

---

## 2. Déclencheurs proposés

- pull request vers `main` ;
- poussée sur une branche d’incrément.

Pas de déclenchement de publication. Pas de planification de mise à jour d’appliance.

---

## 3. Environnement proposé

- Ubuntu 24.04, Python 3.12, Node.js LTS, pnpm ou npm selon le verrou déjà présent dans chaque zone.
- PostgreSQL locale du job, jamais SQLite.
- Docker Compose seulement pour la base et les services de test du worktree, comme en développement.
- Secrets de test générés dans le job, hors Git, jamais journalisés. Identités en `*.demo.invalid`.
- Aucun secret de dépôt n’est requis pour ces tests. Aucun secret de signature n’est lu.

Préparation proposée : `bash compose/preparer-worktree.sh`, sans intervention manuelle. En cas d’échec, le job s’arrête avec le motif de la préparation. Il n’annonce pas un environnement prêt.

---

## 4. Étapes proposées

Ordre proposé, chaque étape bloquante :

1. Préparer le worktree de test.
2. Tests serveur : `cd serveur && .venv/bin/pytest -q`.
3. Tests d’interface : `cd interface && pnpm test && pnpm typecheck`.
4. Tests d’intégrations, avec le `.env` du worktree : `cd integrations && set -a && source ../.env && set +a && .venv/bin/pytest -q`.
5. Parcours Playwright : `cd tests/e2e && set -a && source ../../.env && set +a && npm test`.

Les commandes exactes suivent les scripts déjà présents dans chaque zone. Un test `skip`, `fixme` ou `xfail` fait échouer le job.

---

## 5. Ce que cette CI ne fait pas

- Aucune étape de publication d’image, de paquet, d’ISO ou de documentation.
- Aucune signature, aucun secret de signature, aucun canal de mise à jour.
- Aucun appel vCenter, GitHub, IA ou déploiement.
- Aucune fusion automatique.
- Aucune déclaration « validé en laboratoire réel ». Un job vert prouve au plus « testé localement » sur le runner.

ISO, premier démarrage d’appliance et mise à jour restent « non vérifié ». Cette CI ne les exerce pas.

---

## 6. Activation

L’activation exigerait un fichier sous `.github/workflows` et la réactivation de GitHub Actions sur le dépôt. Cette proposition ne fait ni l’un ni l’autre.

Tant que Actions reste désactivé, une pull request sans contrôle CI n’est pas un échec de recette. Les résultats à joindre sont ceux des tests locaux.
