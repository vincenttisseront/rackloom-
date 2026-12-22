# Zones de propriété

Prompt 03. Cadrage seul. Aucun code. Niveau de preuve : non vérifié.

Les quatre agents de réalisation d’un même incrément partagent un worktree. Les zones ci-dessous empêchent qu’ils modifient les mêmes fichiers. Si deux agents doivent modifier le même fichier partagé, les zones sont mal découpées : on corrige ce document plutôt que de gérer le conflit à la main.

Les incréments I03, I04 et I05, puis I10 et I11, tournent en plus dans des worktrees distincts. Les zones restent nécessaires à l’intérieur de chaque worktree.

Les dossiers nommés ici n’existent pas encore. I01 les crée, après fusion de ce cadrage. La pile A1b est validée : Python 3.12, FastAPI, Vue 3 + TypeScript, PostgreSQL locale, Alembic, Playwright.

Les 26 décisions produit ne sont pas rouvertes. Les états, actions offertes et libellés appartiennent à dev-serveur. L’interface les consomme, elle ne les redéfinit pas.

---

## 1. Dossiers possédés

| Agent | Dossiers possédés | Contenu |
|---|---|---|
| dev-serveur | `serveur/` | API FastAPI, droits, cycles de vie, catalogue des libellés, actions offertes, journal, persistance PostgreSQL, migrations Alembic, publication du schéma d’échange, calcul du niveau de preuve et de la fraîcheur, revalidation des suggestions, tests unitaires de ces règles |
| dev-interface | `interface/` | Écrans Vue 3 + TypeScript, navigation, assistant pas à pas, affichage des origines, des preuves et des actions reçues. Les types sont générés ou dérivés du schéma serveur. Aucun état, libellé ou action n’est redéfini. Les tests unitaires d’écran lisent le catalogue serveur ou la réponse serveur. |
| dev-integrations | `integrations/` | Connecteurs vCenter et GitHub, connecteur IA, filtre des secrets avant l’IA, coffre, exécuteur, relais, notifications, sources de démonstration, mise à jour de l’appliance, tests unitaires des connecteurs |
| testeur-e2e | `tests/e2e/`, `tests/jeux/` | Tests Playwright de bout en bout, jeux de données de recette, parcours de démonstration et parcours réel de test. Les types sont générés ou dérivés du schéma serveur. Chaque test vérifie le résultat final affiché. |

Chaque agent écrit les tests unitaires de sa zone dans sa zone. Les tests de bout en bout n’appartiennent qu’au testeur-e2e.

Aucun agent de réalisation ne modifie la zone d’un autre. Un besoin hors zone devient une demande à l’orchestrateur.

---

## 2. Fichiers et dossiers partagés

| Chemin | Propriétaire | Qui lit | Règle |
|---|---|---|---|
| `docs/increments/IXX/contrat.md` | orchestrateur, rédigé avec l’architecte en phase 1 | tous | Seule interface entre zones. Voir §3. |
| `docs/increments/IXX/spec.md` | orchestrateur, rédigé avec l’analyste-produit | tous | Lecture seule en phase 3. |
| `docs/architecture/architecture.md`, `zones.md`, `tests.md` | orchestrateur | tous | Hors phase 3 d’un incrément, sauf correction demandée. |
| `contrat/echange/` | dev-serveur | interface, integrations, tests | Schéma publié par FastAPI et le serveur. Les types de l’interface et des tests sont générés ou dérivés. Aucune seconde définition manuelle. |
| `contrat/libelles/` | dev-serveur | interface, tests | Export lisible du catalogue, produit par le serveur. Aucune copie éditable ailleurs. |
| `appliance/demarrage-serveur.*`, `appliance/environnement.exemple` | dev-serveur | tous, en exécution | Fichier d’exemple sans secret. |
| `appliance/demarrage-integrations.*` | dev-integrations | tous, en exécution | Relais, exécuteur, sources de démonstration. Fichier distinct de celui du serveur. |
| `docs/produit/` | orchestrateur | tous | Lecture seule pendant la réalisation. |
| `.cursor/`, `prompts/`, `AGENTS.md` | orchestrateur | tous | Les agents de réalisation ne les modifient pas. |
| `.cursor/worktrees.json` | orchestrateur | préparation des worktrees | Modifié seulement après validation, ou lorsque I01 rend les commandes vraies. |

---

## 3. Règle de modification du contrat

1. En phase 1, l’architecte propose `contrat.md`. L’orchestrateur le fige au point de contrôle.
2. En phase 3, un agent qui a besoin d’un écart le demande à l’orchestrateur. Il ne modifie pas `contrat.md` lui-même.
3. L’orchestrateur accepte ou refuse. S’il accepte, il fait modifier le contrat, puis informe dev-serveur, dev-interface, dev-integrations et testeur-e2e.
4. Un contrat déjà utilisé en phase 3 n’est modifié qu’à la demande de l’orchestrateur. La liste des agents à prévenir est jointe.
5. Le schéma d’échange (`contrat/echange/`) suit la même règle : modification par dev-serveur seulement après accord de l’orchestrateur, puis information des autres agents.
6. Les états, actions offertes et libellés appartiennent à dev-serveur. Un besoin d’affichage qui exigerait un nouvel état ou une nouvelle action est une demande de contrat, pas une invention d’interface.

---

## 4. Répartition type, I01 à I11

| Incrément | dev-serveur | dev-interface | dev-integrations | testeur-e2e |
|---|---|---|---|---|
| I01 | comptes, rôles, preuve d’identité, journal, catalogue, actions offertes, calcul du badge « Simulé » | premier compte, connexion, Premiers pas, comptes, journal | interrupteur de démonstration, faits de démonstration | CA1 à CA5 |
| I02 | cycle du projet, versions, droits, production jamais par défaut | projets, création, rôles, ressources, projet courant | inventaire de démonstration exposé au choix des ressources | CA1 à CA4 |
| I03 | fraîcheur, machine non observée, journal, libellés d’observation | connexion vCenter, inventaire | connecteur vCenter lecture, collecte, faits de lecture | CA1 à CA4 |
| I04 | application, règles de version, journal | connexion GitHub, déclaration, origines | connecteur GitHub lecture, forme, versions | CA1 à CA4 |
| I05 | droits, expiration, « accès requis », journal | enregistrement, test, renouvellement, retrait | coffre, test d’accès via le relais | CA1 à CA3 |
| I06 | dossier, grille, revalidation, brouillon, texte du bandeau d’IA | assistant, origines, questions une par une | connecteur IA, filtre des secrets, faits d’absence ou d’indisponibilité | CA1 à CA6 |
| I07 | plan, empreinte, validité, caducité | écran du plan, avant / après, simulation | simulation sans écriture, lecture de l’état en service | CA1 à CA4 |
| I08 | soumission, approbation, caducité, qui doit agir, texte de notification | page de demande, bloc Décision | envoi du canal, faits de notification | CA1 à CA4 |
| I09 | cycle de l’exécution, niveau de preuve, reprise | suivi, compte rendu, états finaux | exécuteur : admission, instantané, mise en service, contrôles, relecture | CA1 à CA5 |
| I10 | nature retour arrière, état, compteurs | état par environnement, demande de retour arrière | lecture de la version en service, retour arrière par l’exécuteur | CA1 à CA3 |
| I11 | listes, indicateurs, règles de notification, niveaux d’intégration calculés | accueil, tableau de bord, intégrations | canaux, faits des intégrations | CA1 à CA4 |

I03, I04 et I05 restent parallélisables entre worktrees : leurs écritures serveur portent sur des notions distinctes (inventaire, application, accès) derrière le même contrat de lecture d’intégration. I10 et I11 de même, après I09. Chaque worktree a sa base PostgreSQL isolée. Docker Compose sert uniquement au développement et aux worktrees.

---

## 5. Points de friction

- I01 : les sources de démonstration renvoient des faits. Le serveur calcule le badge « Simulé ». Le contrat I01 doit dire que l’interface reçoit le badge déjà calculé.
- I02 : tant que I03 n’est pas fusionné, seul l’inventaire de démonstration existe, marqué « Simulé ». Le serveur refuse de le présenter comme réel.
- I04 : le contrat suivra Q5, branche mouvante refusée partout.
- I06 : l’entrée d’écran est « Mettre en service une application ».
- Schéma d’échange : un seul propriétaire, dev-serveur.

---

## 6. Preuve

Cadrage seul. Aucune zone n’a encore de code. Niveau de preuve : non vérifié.
