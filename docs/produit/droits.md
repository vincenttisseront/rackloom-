# Droits du premier lot

Prompt 02. Cadrage seul. Aucun code. Niveau de preuve : non vérifié.

Les 26 décisions de `docs/produit/questions.md` s’appliquent. Les droits sont vérifiés par le serveur. Masquer un bouton n’est pas un contrôle. Hors périmètre : l’objet n’existe pas. Dans le périmètre sans le droit : refus explicite.

---

## 1. Rôles

| Rôle | Portée | Attribué par |
|---|---|---|
| Administrateur de plateforme | globale | amorçage, puis un administrateur |
| Auditeur | globale, ou un projet | administrateur de plateforme |
| Référent | un projet | administrateur, à la création ou ensuite |
| Opérateur | un projet | référent |
| Approbateur | un projet | référent |
| Sans rôle | aucune | — |

Le demandeur est un opérateur. Une personne peut cumuler des rôles, sauf lorsqu’une règle de séparation l’interdit. Attribuer ou retirer un rôle exige une preuve d’identité récente et entre au journal.

L’administrateur crée les comptes et attribue les rôles globaux. Il désigne ou change le référent. Il n’attribue pas opérateur ni approbateur à la place du référent. Le référent attribue opérateur et approbateur. L’auditeur, global ou limité à un projet, est attribué par l’administrateur.

---

## 2. Visibilité de l’administrateur

L’administrateur de plateforme crée les projets et désigne le référent. Ensuite, sans rôle sur ce projet, il ne voit que l’existence : nom, référent, environnements, état. Pas les demandes, pas les applications, pas le journal du projet.

Même filtre pour l’accueil, le tableau de bord, les exports et les flux en direct. Un chiffre qu’on ne peut pas rouvrir dans le périmètre n’est pas affiché.

Il peut encore tenir l’enveloppe d’existence : désigner le référent, déclarer ou modifier les environnements, production jamais par défaut. Il ne choisit pas les ressources autorisées, n’attribue pas opérateur ni approbateur, ne lit pas les demandes.

Il peut enregistrer, tester, renouveler et retirer un accès machine, sans pour autant voir le contenu du projet. Le secret n’est jamais réaffiché.

S’il s’attribue un rôle sur le projet, y compris auditeur, il voit alors ce que ce rôle voit. L’acte est audité. Il ne contourne pas la séparation d’approbation. Il n’approuve pas à la place d’un approbateur.

Pour un blocage de plateforme (GitHub, vCenter, relais), il est nommé. Le contenu de la demande reste hors de son périmètre s’il n’a pas de rôle sur le projet.

---

## 3. Séparation auteur et approbateur

En production, et dès que l’environnement exige une approbation, l’auteur ne s’approuve pas. Une seule approbation. Aucun second approbateur, aucun relecteur, aucun circuit.

Cumuler opérateur et approbateur est permis. S’auto-approuver ne l’est pas lorsque la séparation s’applique. La page explique pourquoi. « Approbateur disponible » exclut l’auteur. S’il ne reste que l’auteur, le blocage est dit avant soumission.

L’approbation est une action de session, liée au plan et à son empreinte, à usage unique. L’IA n’approuve pas. « Oui » dans le chat ne vaut rien.

---

## 4. Matrice

Légende : **E** existence seulement · **L** lecture · **A** action · **—** hors périmètre, l’objet n’existe pas · **R** dans le périmètre, refus explicite · **S** secret jamais lu, seulement saisi ou remplacé.

### Plateforme

| Action | Sans rôle | Opérateur | Approbateur | Référent | Auditeur projet | Auditeur global | Admin sans rôle projet |
|---|---|---|---|---|---|---|---|
| Amorcer, comptes, rôles globaux | — | R | R | R | R | R | A |
| Intégrations vCenter, GitHub, IA, relais, notifications, mises à jour | — | R | R | R | L niveau | L niveau | A |
| Désactiver la vérification de certificat vCenter | — | R | R | R | R | R | A |
| Inventaire plateforme | — | — | — | L (pour autoriser) | — | — | L |
| Mode démonstration | L bandeau | L bandeau | L bandeau | L bandeau | L bandeau | L bandeau | A |
| Journal plateforme | — | — | — | — | — | L | L |
| Créer un projet, désigner le référent, déclarer les environnements | — | R | R | R | R | R | A |

### Projet

| Action | Sans rôle | Opérateur | Approbateur | Référent | Auditeur projet | Auditeur global | Admin sans rôle projet |
|---|---|---|---|---|---|---|---|
| Liste / fiche d’existence | — | L | L | L | L journal | L | E |
| Demandes, applications, observations du projet | — | L | L | L | L lecture seule | L lecture seule | — |
| Attribuer opérateur / approbateur | — | R | R | A | R | R | R |
| Ressources autorisées | — | L | L | A | L | L | — |
| Déclarer une application | — | A | R | A | R | R | — |
| Coffre : enregistrer, tester, renouveler, retirer | — | R | R | A / S | R | R | A / S sur la machine |
| Clore le projet | — | R | R | A | R | R | A |
| Journal du projet | — | — | — | — | L | L | — |

### Demande, approbation, exécution

| Action | Sans rôle | Opérateur | Approbateur | Référent | Auditeur | Admin sans rôle projet |
|---|---|---|---|---|---|---|
| Créer, brouillon, confirmer, simuler, soumettre | — | A | R sauf s’il est aussi opérateur | R sauf s’il est aussi opérateur | R | — |
| Confirmer la version proposée comme la plus récente | — | A | R sauf s’il est aussi opérateur | R sauf s’il est aussi opérateur | R | — |
| Voir un brouillon | — | Auteur seulement | — | Demandes soumises et blocages dont il est le recours | — | — |
| Lire une demande soumise du projet | — | L | L | L | L lecture seule | — |
| Approuver ou refuser | — | R | A si autre que l’auteur lorsque la séparation s’applique ; sinon R expliqué | R sauf s’il est aussi approbateur et autre que l’auteur | R | — |
| S’auto-approuver en production, ou si l’environnement l’exige | — | R | R | R | R | — |
| Seconde approbation | — | R | R | R | R | — |
| Exécuter | — | — | — | — | — | — |
| Relire un résultat incertain, nouvelle demande, retour arrière | — | A | R | A | R | — |

L’exécution n’est l’action d’aucun rôle humain : seul l’exécuteur écrit, après plan approuvé ou après soumission si l’environnement n’exige pas d’approbation, toujours après revérification au démarrage réel.

L’auditeur lit le journal et le détail d’une entrée. S’il ouvre une demande, c’est en lecture seule, dans son périmètre, sans secret et sans action. Ni l’auditeur de projet ni l’auditeur global n’écrit, n’approuve, n’exécute.

---

## 5. Personne sans rôle

Une personne connectée sans rôle voit pourquoi elle ne voit rien et à qui s’adresser. Elle ne voit aucune donnée de projet. Les projets n’existent pas pour elle.

---

## 6. Secrets, IA, journal, certificats

| Règle | Application |
|---|---|
| Secret | Jamais réaffiché, jamais journalisé, jamais envoyé à l’IA, jamais dans une URL, une erreur ou une notification |
| Phrase avec secret | Refus avant l’IA ; formulaire possible |
| Contenu IA | Besoin métier et noms déjà confirmés du périmètre de la personne |
| Suggestion | Revalidation serveur et confirmation humaine ; journalisée si retenue ou écartée |
| Version | « Dernière version » est proposée, affichée, puis confirmée par l’opérateur avant usage. L’IA ne fige pas la version du plan. |
| Chat | « Oui » ne soumet pas, n’approuve pas, n’exécute pas |
| Journal | Ajout seul ; aucun secret ; périmètre affiché |
| Certificat | Désactivation seulement pour vCenter, administrateur, preuve d’identité récente, audit dédié, avertissement permanent. Jamais pour GitHub, l’IA, les notifications ni les mises à jour. |

---

## 7. Réponses serveur

| Situation | Réponse |
|---|---|
| Objet d’un projet hors périmètre, y compris pour l’administrateur sans rôle | L’objet n’existe pas |
| Objet visible, action non permise | Refus explicite, motif lisible, qui peut agir |
| Auteur qui tente d’approuver alors que la séparation s’applique | Refus explicite, la page explique pourquoi |
| Personne sans rôle | Aucune donnée de projet ; pourquoi elle ne voit rien ; à qui s’adresser |

Un refus explicite ne doit jamais révéler une demande hors périmètre.

---

## 8. Projet clos

Les droits de lecture suivent les mêmes rôles. Rien n’est effacé. Plus aucune nouvelle demande.

---

## 9. Tâches de fond

Collecte d’inventaire, lecture GitHub et exécution n’empruntent pas les droits d’un administrateur. Elles tournent avec les droits exacts de production. Au démarrage réel : revérifier gel, droits, accès, version, plan identique à l’empreinte approuvée. Un droit retiré bloque avant exécution.

---

## 10. Preuve

Cadrage seul. Aucun écran, aucune règle serveur, aucun test n’a été exécuté. Niveau de preuve : non vérifié.
