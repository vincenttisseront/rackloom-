# Spécification fonctionnelle — Incrément I01 : socle, connexion, rôles et journal d’audit

Prompt `prompts/10-I01-socle.md`. Phase 1, analyste-produit. Aucun code. Niveau de preuve de ce texte : non vérifié.

Cette spécification s’appuie sur `docs/produit/` (cahier, modèle, cycles de vie, droits, vocabulaire, questions) et sur `docs/architecture/`. Les 26 décisions de `docs/produit/questions.md` s’appliquent. Elles ne sont pas reposées.

Vocabulaire de la constitution, partout. À l’écran : aucun code interne, aucun identifiant tronqué à la place d’un nom, aucun jargon de projet, ni « job », ni « déploiement », ni « serveur » pour le résultat livré.

---

## 1. Objectif et personas

### 1.1 Objectif

Sur une appliance neuve, une première personne crée le compte administrateur de plateforme, se connecte localement, et arrive sur « Premiers pas », qui dit ce qui manque réellement. L’administrateur crée des comptes locaux et attribue ou retire des rôles, avec une preuve d’identité récente. Un auditeur lit le journal d’audit, unique, en ajout seul, sans secret. Dès cet incrément, un catalogue unique fournit les états, les libellés et les actions offertes ; l’interface les affiche, elle ne les redéfinit pas. Le mode démonstration est activable et, tant qu’il est actif, un marquage permanent le dit. Un nouveau worktree se prépare sans intervention manuelle.

I01 rend l’appliance **utilisable pour se connecter, gérer les comptes et lire le journal**. Il ne rend pas l’appliance prête à recevoir une demande, et aucun écran ne le dit.

### 1.2 Ce qui existe et ce qui manque

Existe : le cadrage produit et l’architecture du premier lot, validés. Manque : tout écran, toute règle serveur, tout test de bout en bout du nouveau produit. I01 pose le socle. Les projets, vCenter, GitHub, l’IA, le coffre, les demandes et la mise en service appartiennent aux incréments suivants.

### 1.3 Personas concernés

| Persona | Attente dans I01 |
|---|---|
| Première personne, puis administrateur de plateforme | Amorcer l’appliance, se connecter, lire « Premiers pas », créer des comptes, attribuer et retirer les rôles globaux, activer ou désactiver le mode démonstration, lire le journal de plateforme. |
| Auditeur global | Lire le journal d’audit de la plateforme : filtres, noms et libellés lisibles, périmètre affiché, détail d’une entrée, aucun secret. |
| Personne sans rôle | Comprendre pourquoi elle ne voit rien et à qui s’adresser. Aucune donnée de projet. |
| Personne titulaire d’un compte local, sans encore de rôle de projet | Se connecter. En I01, aucun projet n’existe : elle n’accède à aucune donnée de projet. |
| Référent, opérateur, approbateur, auditeur de projet | Les rôles existent dans le modèle et dans le catalogue. Leur attribution réelle sur un projet appartient à I02, sauf l’auditeur de projet, que l’administrateur pourra attribuer dès qu’un projet existera. En I01, aucun projet n’existe. |

Une même personne peut cumuler des rôles, sauf lorsqu’une règle de séparation l’interdit. En I01, aucune approbation n’a lieu.

### 1.4 Écarts entre le prompt I01, le cahier et le découpage des incréments

- Le prompt I01 dit que l’administrateur « attribue des rôles globaux ou par projet ». `docs/produit/droits.md` réserve l’attribution d’opérateur et d’approbateur au référent, et I02 livre les projets. Réponse retenue pour I01 : l’administrateur attribue et retire les rôles globaux (administrateur de plateforme, auditeur global). Les rôles par projet figurent au catalogue. Sans projet, l’écran des rôles le dit, avec « non disponible » pour la création d’un projet. L’attribution d’opérateur et d’approbateur n’est pas offerte à l’administrateur.
- Le cahier place « Entrée Projets » et « projet courant rappelé » dans le socle du premier lot. I02 livre les projets. En I01, l’entrée « Projets » n’ouvre aucune création. Si elle est visible, elle dit qu’aucun projet n’existe et que la création est « non disponible ».
- Le prompt I01 et le cahier listent, dans « Premiers pas », connecter vCenter, connecter GitHub, connecter l’IA et créer un premier projet. Ces capacités ne sont pas livrées en I01. « Premiers pas » les liste comme manquantes, avec le niveau réel et « non disponible » à l’endroit où l’administrateur agirait.
- Le cahier parle d’appliance installable et de premier démarrage guidé. L’architecture A14 : I01 pose connexion locale, premier compte, « Premiers pas », journal, catalogue, démonstration. L’installation guidée, l’ISO et la mise à jour restent « non vérifié ». Aucune ISO n’est promise.
- Aucun de ces écarts ne donne la main à l’IA, n’ajoute de double validation, ni n’affaiblit l’honnêteté de « Premiers pas ».

---

## 2. Parcours nominal

Chaque étape est vue par la personne. Chaque écran dit qui doit agir et quelle est l’action suivante. Les actions offertes sont celles calculées par le serveur.

### 2.1 Appliance neuve : premier compte

1. La première personne ouvre l’interface. Aucun compte n’existe. L’écran de création du premier compte s’affiche. La connexion locale est le seul mode. SSO et annuaire sont affichés « non disponible ».
2. Elle saisit le nom affiché de la personne, l’identifiant de connexion et le secret de connexion, puis confirme le secret. Elle fournit la preuve d’identité exigée pour l’amorçage.
3. Elle valide. Le compte administrateur de plateforme est créé. Aucun secret d’amorçage, aucun secret de connexion, ne reste affiché.
4. L’écran de connexion s’affiche. Qui doit agir : la personne qui vient de créer le compte. Action suivante : se connecter.

### 2.2 Connexion et « Premiers pas »

5. L’administrateur se connecte avec l’identifiant et le secret du compte local.
6. Il arrive sur « Premiers pas ». L’écran liste ce qui manque réellement :
   - connecter vCenter — niveau : non configuré ; l’action de connexion est « non disponible » en I01 ;
   - connecter GitHub — niveau : non configuré ; l’action de connexion est « non disponible » en I01 ;
   - connecter l’IA (facultatif) — niveau : non configuré ; l’action est « non disponible » en I01 ; l’écran dit que l’appliance fonctionne sans IA ;
   - créer un premier projet — aucun projet n’existe ; la création est « non disponible » en I01.
7. Pour chaque étape, « Premiers pas » montre le niveau réel parmi : non configuré, configurée, joignable, vérifiée, opérationnelle, Simulé, non vérifié, non disponible. En I01, aucune intégration n’est opérationnelle. Aucune étape obligatoire n’est faite.
8. « Premiers pas » ne dit pas que l’appliance est prête. Aucun autre écran ne le dit. Un texte de fin, s’il existe, ne parle ni de prête, ni de mise en service réussie.
9. Qui doit agir : l’administrateur. Action suivante : lire le premier manque affiché. Les actions pour le traiter sont « non disponible » ; l’écran le dit à cet endroit, pas seulement dans une aide.

### 2.3 Comptes locaux et rôles globaux

10. L’administrateur ouvre l’écran des comptes. Il crée un compte local : nom affiché, identifiant de connexion, secret initial. Le secret n’est jamais réaffiché.
11. Le compte créé n’a aucun rôle, tant qu’aucun rôle ne lui a été attribué. L’écran le dit.
12. L’administrateur attribue le rôle d’auditeur global à ce compte. Avant d’enregistrer, il fournit une preuve d’identité récente.
13. L’écran des comptes montre le nom de la personne, l’état du compte et les rôles, avec les libellés du catalogue. Aucun code de rôle n’est visible.
14. Qui doit agir : l’administrateur, pour les comptes et les rôles globaux. Action suivante : attribuer un rôle, ou ouvrir « Premiers pas ».

### 2.4 Journal lu par l’auditeur

15. L’administrateur se déconnecte. L’auditeur se connecte avec le compte qui a reçu le rôle d’auditeur global.
16. L’auditeur ouvre le journal d’audit. Le périmètre affiché est « plateforme seule » : en I01, aucun projet n’existe.
17. Il voit, en noms et libellés lisibles, au minimum : la création du premier compte, les connexions, la création du compte, l’attribution du rôle. Chaque entrée a une date et heure, la personne, l’action, l’objet nommé. Aucun secret. Aucun code interne. Aucun identifiant tronqué à la place d’un nom.
18. Il filtre par personne, par action et par période. Le filtre par projet est proposé ; sans projet, il n’invente aucun projet.
19. Il ouvre le détail d’une entrée. Le détail reprend les mêmes libellés que la liste.
20. Qui doit agir : l’auditeur, pour lire. Action suivante : filtrer, ou ouvrir le détail d’une entrée.

### 2.5 Mode démonstration, dans le même parcours si l’administrateur l’active

21. L’administrateur active le mode démonstration, avec une preuve d’identité récente.
22. Un marquage permanent est visible sur tous les écrans, y compris la connexion, tant que le mode est actif. Le marquage dit que le mode démonstration est actif.
23. Seul ce que la démonstration produit est « Simulé ». En I01, aucune lecture d’inventaire ni aucune mise en service n’a lieu. « Premiers pas » continue de lister les manques. Une étape simulée, si elle apparaissait, resterait « Simulé » et ne clorait rien.
24. L’administrateur désactive le mode. Le marquage disparaît. L’activation et la désactivation entrent au journal, sans secret.
25. Qui doit agir : l’administrateur. Action suivante : lire « Premiers pas », ou poursuivre les comptes.

### 2.6 Personne sans rôle, après création d’un compte sans attribution

26. L’administrateur crée un compte et ne lui attribue aucun rôle.
27. Cette personne se connecte. Elle voit pourquoi elle ne voit rien et à qui s’adresser : un administrateur de plateforme. Elle ne voit aucune donnée de projet, aucun journal, aucune liste de comptes.
28. Qui doit agir : un administrateur de plateforme, pour attribuer un rôle. Action suivante, pour la personne sans rôle : s’adresser à un administrateur de plateforme.

### 2.7 Préparation d’un worktree (CA5)

29. Une personne prépare un nouveau worktree, sans intervention manuelle.
30. La préparation installe ce qu’il faut, charge les données de démonstration du socle, et vérifie que l’interface et le serveur répondent. En cas d’échec, elle s’arrête avec un motif lisible. Elle n’affiche pas un environnement prêt si la vérification a échoué.
31. Les données de démonstration permettent d’exercer connexion, comptes, rôles, journal et bandeau, sans secret réel, avec des identités en `*.demo.invalid`.
32. Résultat final visible : l’interface de ce worktree s’ouvre ; un compte de démonstration se connecte ; « Premiers pas » ou l’écran correspondant au rôle s’affiche ; aucun écran ne dit l’appliance prête.

---

## 3. Parcours alternatifs et erreurs

Pour chaque cas : message lisible, qui doit agir, action suivante. Aucun message ne contient de secret, de code interne, ni d’identifiant tronqué.

### 3.1 Amorçage et premier compte

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Appliance neuve, premier compte pas encore créé | L’écran de création du premier compte. SSO et annuaire : « non disponible ». | La première personne | Créer le compte administrateur de plateforme. |
| Secret et confirmation différents | Les deux saisies du secret ne correspondent pas. Aucun secret n’est répété dans le message. | La première personne | Saisir à nouveau le secret et sa confirmation. |
| Champ obligatoire manquant | Le champ manquant est nommé, en libellé lisible. | La première personne | Compléter le champ. |
| Preuve d’identité d’amorçage absente ou refusée | La preuve d’identité est exigée, ou elle a été refusée. Aucun secret n’apparaît. | La première personne | Fournir la preuve d’identité, ou recommencer l’amorçage. |
| Un compte existe déjà ; quelqu’un rouvre l’écran d’amorçage | Le premier compte existe déjà. L’amorçage n’est plus proposé. | La personne | Se connecter, ou s’adresser à un administrateur de plateforme. |
| Second essai d’amorçage alors que le premier a réussi | Même refus. Aucun second administrateur n’est créé par l’amorçage. | La personne | Se connecter. |
| Secret d’amorçage encore visible après usage | Interdit. L’écran ne le réaffiche pas. | L’administrateur, s’il constate le contraire : c’est un défaut | Aucune action d’utilisateur ne doit être nécessaire pour le masquer. |

### 3.2 Connexion locale

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Identifiant ou secret incorrect | La connexion a échoué. Le message ne dit pas si l’identifiant existe. Aucun secret n’est répété. | La personne | Vérifier la saisie, ou s’adresser à un administrateur de plateforme. |
| Compte retiré | Ce compte ne peut plus se connecter. | Un administrateur de plateforme | S’adresser à un administrateur. L’historique du compte reste lisible au journal. |
| Session expirée | La session a expiré. | La personne | Se reconnecter. |
| Tentative d’ouvrir un écran sans être connecté | La connexion est exigée. | La personne | Se connecter. |
| SSO ou annuaire cherché | « non disponible ». La connexion locale reste le seul mode. | La personne | Se connecter avec un compte local. |
| Déconnexion | La personne n’est plus connectée. L’écran de connexion s’affiche. | La personne | Se reconnecter si elle veut continuer. |

### 3.3 « Premiers pas »

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Aucun projet, intégrations absentes | La liste des manques, avec le niveau réel de chaque étape. Jamais « prête ». | L’administrateur | Lire le premier manque. Les actions non livrées sont « non disponible ». |
| Mode démonstration actif | Le marquage permanent. Les manques restent listés. Une étape simulée reste « Simulé ». | L’administrateur | Lire les manques. La démonstration ne clôt aucune étape obligatoire réelle. |
| Personne non administrateur ouvre « Premiers pas » | Refus explicite si l’écran est dans son périmètre sans le droit ; sinon l’écran n’existe pas pour elle. | La personne | Revenir à l’écran de son rôle. |
| Un écran quelconque affiche « prête » alors qu’aucun projet n’existe | Interdit. | L’administrateur, s’il le constate : c’est un défaut | Aucun parcours nominal ne doit produire ce texte. |

### 3.4 Comptes

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Identifiant de connexion déjà utilisé | Cet identifiant est déjà utilisé. Le nom de la personne déjà titulaire peut être montré à l’administrateur ; aucun secret. | L’administrateur | Choisir un autre identifiant, ou ouvrir le compte existant. |
| Secret initial trop faible, ou confirmation différente | Le motif lisible, sans répéter le secret. | L’administrateur | Saisir un autre secret. |
| Personne non administrateur tente de créer un compte | Refus explicite, motif lisible, qui peut agir : un administrateur de plateforme. | Un administrateur de plateforme | S’adresser à un administrateur. |
| Retrait d’un compte | Le compte est retiré. Il ne se connecte plus. Il n’est pas effacé. L’historique reste lisible. | L’administrateur | Confirmer le retrait. Preuve d’identité récente exigée (voir Q-I01-4). |
| Retrait du dernier administrateur de plateforme encore capable de se connecter | Refus. Il doit rester au moins un administrateur de plateforme capable de se connecter. | L’administrateur | Attribuer d’abord le rôle à une autre personne, puis retirer. |
| Un administrateur se retire lui-même alors qu’il est le dernier | Même refus. | L’administrateur | Désigner un autre administrateur avant de se retirer. |

### 3.5 Attribution et retrait de rôle

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Preuve d’identité récente absente | La preuve d’identité récente est exigée pour attribuer ou retirer un rôle. | L’administrateur | Fournir la preuve, puis confirmer. |
| Preuve d’identité récente refusée | La preuve a été refusée. Le rôle n’est pas modifié. Aucun secret n’apparaît. L’échec entre au journal, sans secret. | L’administrateur | Fournir à nouveau la preuve, ou abandonner. |
| Preuve trop ancienne | La preuve n’est plus récente. Le rôle n’est pas modifié. | L’administrateur | Fournir une nouvelle preuve d’identité. |
| Attribution d’un rôle global déjà détenu | Le rôle est déjà attribué. Aucun doublon. | L’administrateur | Revenir à la liste des comptes. |
| Retrait d’un rôle non détenu | Ce rôle n’est pas attribué à cette personne. | L’administrateur | Revenir à la liste des comptes. |
| Attribution d’opérateur ou d’approbateur par l’administrateur | Refus. Ces rôles sont attribués par le référent du projet. En I01, aucun projet n’existe ; la création de projet est « non disponible ». | Le référent, lorsque I02 aura livré les projets | En I01 : lire le motif. Aucune attribution de substitution. |
| Attribution d’un rôle par projet alors qu’aucun projet n’existe | Aucun projet n’existe encore. La création d’un projet est « non disponible ». | L’administrateur | Revenir aux rôles globaux, ou lire « Premiers pas ». |
| Personne non administrateur tente d’attribuer un rôle global | Refus explicite. Qui peut agir : un administrateur de plateforme. | Un administrateur de plateforme | S’adresser à un administrateur. |
| Auditeur tente d’attribuer ou de retirer un rôle | Refus explicite. L’auditeur ne fait que lire. | Un administrateur de plateforme | S’adresser à un administrateur. |
| Retrait du rôle d’administrateur au dernier administrateur | Refus. Voir 3.4. | L’administrateur | Attribuer d’abord le rôle à une autre personne. |

### 3.6 Journal d’audit

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Journal vide au tout premier instant, avant toute action | Le journal ne contient encore aucune entrée. | La première personne | Créer le premier compte. La création produit ensuite une entrée. |
| Filtre sans résultat | Aucune entrée ne correspond à ces filtres. Les filtres restent visibles. | L’auditeur ou l’administrateur | Élargir la période, ou retirer un filtre. |
| Filtre par projet alors qu’aucun projet n’existe | Aucun projet n’existe. Le périmètre affiché reste « plateforme seule ». | L’auditeur | Filtrer par personne, action ou période. |
| Personne sans droit d’audit tente d’ouvrir le journal | Hors périmètre : l’écran n’existe pas pour elle. Dans le périmètre sans le droit : refus explicite. | Un auditeur global, ou un administrateur pour le journal de plateforme | S’adresser à un administrateur si un rôle d’audit est nécessaire. |
| Auditeur de projet, alors qu’aucun projet n’existe | En I01, ce rôle ne peut pas encore être exercé sur un projet. | L’administrateur | Attribuer l’auditeur global si la lecture du journal de plateforme est voulue. |
| Tentative de modifier ou d’effacer une entrée | Refus. Le journal est en ajout seul. | Personne : l’action n’est pas offerte | Lire l’entrée. |
| Secret, jeton ou secret de connexion dans une entrée | Interdit. L’entrée nomme l’action, jamais le secret. | L’administrateur, s’il le constate : c’est un défaut | Aucune action d’utilisateur. |
| Entrée avec code interne ou identifiant tronqué à la place d’un nom | Interdit. | Même constat de défaut | Aucune action d’utilisateur. |

### 3.7 Droits, session, catalogue

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Personne sans rôle, connectée | Pourquoi elle ne voit rien ; à qui s’adresser : un administrateur de plateforme. Aucune donnée de projet. | Un administrateur de plateforme | S’adresser à un administrateur. |
| Action visible, droit absent | Refus explicite, motif lisible, qui peut agir. | La personne qui a le droit | S’adresser à cette personne. |
| Objet hors périmètre | L’objet n’existe pas. | La personne | Revenir à un écran de son périmètre. |
| Libellé manquant au catalogue | Le texte générique du catalogue serveur s’affiche. Jamais un code interne, jamais un texte inventé par l’écran. L’absence est un défaut serveur. | L’administrateur, s’il le constate | Aucune action d’utilisateur pour inventer le libellé. |
| L’interface proposerait une action absente de la réponse serveur | Interdit. L’écran n’offre que les actions reçues. | Constat de défaut | Aucune action d’utilisateur. |

### 3.8 Mode démonstration

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Activation ou désactivation sans preuve d’identité récente | La preuve est exigée. Le mode n’est pas modifié. | L’administrateur | Fournir la preuve, puis confirmer. |
| Personne non administrateur tente d’activer ou de désactiver | Refus explicite. Le bandeau, s’il est actif, reste visible en lecture. | L’administrateur | S’adresser à un administrateur. |
| Mode actif | Marquage permanent sur tous les écrans. | Toute personne connectée : lecture du marquage. L’administrateur : peut désactiver. | Lire le marquage. Ne pas prendre un objet simulé pour un objet réel. |
| « Premiers pas » en démonstration | Les manques restent. Jamais « prête ». Jamais « opérationnelle » pour une intégration seulement simulée. | L’administrateur | Lire les manques. |

### 3.9 Worktree

| Cas | Message | Qui doit agir | Action suivante |
|---|---|---|---|
| Préparation réussie | L’interface répond. Les données de démonstration du socle sont chargées. | La personne qui prépare | Ouvrir l’interface et se connecter. |
| Préparation en échec | Motif lisible. L’environnement n’est pas dit prêt. | La personne qui prépare | Corriger la cause nommée, puis relancer la préparation. |
| Intervention manuelle encore exigée | Interdit pour CA5. | Constat de défaut | La préparation doit aboutir sans cette intervention. |
| Deux worktrees | Chacun a ses données isolées. L’un ne voit pas les comptes de l’autre. | La personne qui prépare | Travailler dans le worktree préparé. |

---

## 4. Règles métier

**R1.** Sur une appliance sans aucun compte, la seule action offerte est la création du premier compte, qui devient administrateur de plateforme. Dès qu’un compte existe, l’amorçage n’est plus proposé.

**R2.** La création du premier compte exige une preuve d’identité. Aucun secret d’amorçage ne reste dans l’interface après usage.

**R3.** La connexion du premier lot est locale. SSO et annuaire sont affichés « non disponible » partout où une personne pourrait les chercher.

**R4.** Un secret de connexion est saisi, jamais réaffiché, jamais journalisé, jamais placé dans une URL, un message d’erreur ou une notification.

**R5.** Après connexion, l’administrateur de plateforme arrive sur « Premiers pas ». Les autres personnes arrivent sur l’écran de leur rôle : journal pour l’auditeur global ; explication pour la personne sans rôle.

**R6.** « Premiers pas » liste ce qui manque réellement : connecter vCenter, connecter GitHub, connecter l’IA (facultatif), créer un premier projet. Chaque étape montre son niveau réel.

**R7.** Une étape d’intégration obligatoire n’est faite que si elle est opérationnelle, c’est-à-dire vérifiée réellement et récemment. En I01, aucune ne l’est. « non disponible » n’est pas « faite ».

**R8.** Tant qu’aucun projet n’existe, aucun écran ne dit que l’appliance est prête. Tant qu’une étape obligatoire n’est pas réellement faite, aucun écran ne le dit non plus. « Premiers pas », l’accueil s’il existe, et tout autre écran suivent cette règle.

**R9.** Une capacité non livrée en I01 est affichée « non disponible » à l’endroit où la personne agirait, y compris sur « Premiers pas ». Elle n’est pas seulement mentionnée dans une aide.

**R10.** L’administrateur crée les comptes locaux. Un compte nouvellement créé n’a aucun rôle tant qu’aucun rôle ne lui a été attribué.

**R11.** L’administrateur attribue et retire les rôles globaux : administrateur de plateforme, auditeur global. Il n’attribue pas opérateur ni approbateur. Il ne se substitue pas au référent.

**R12.** Attribuer ou retirer un rôle exige une preuve d’identité récente. Sans cette preuve, ou si elle est refusée ou trop ancienne, le rôle n’est pas modifié.

**R13.** Il reste toujours au moins un administrateur de plateforme capable de se connecter. Le retrait de ce dernier compte, ou de son rôle, est refusé.

**R14.** Rien n’est supprimé. Un compte se retire. Un rôle se retire. L’historique reste lisible au journal. Un compte retiré ne se connecte plus.

**R15.** Une personne connectée sans rôle voit pourquoi elle ne voit rien et à qui s’adresser. Elle ne voit aucune donnée de projet, ni le journal, ni la liste des comptes.

**R16.** Les droits sont vérifiés par le serveur. Masquer un bouton n’est pas un contrôle. Hors périmètre : l’objet n’existe pas. Dans le périmètre sans le droit : refus explicite, motif lisible, qui peut agir.

**R17.** Le journal d’audit est unique, en ajout seul. Chaque action de I01 y produit une entrée : amorçage, connexion réussie, échec de connexion, déconnexion, création de compte, retrait de compte, attribution de rôle, retrait de rôle, échec de preuve d’identité, activation et désactivation du mode démonstration, refus de droit lorsqu’une écriture a été tentée.

**R18.** Une entrée de journal porte une date et heure, le nom de la personne, le libellé de l’action, le nom de l’objet. Aucun secret. Aucun code interne. Aucun identifiant tronqué à la place d’un nom.

**R19.** Le journal est filtrable par projet, personne, action et période. Le périmètre visible est affiché : en I01, « plateforme seule ». L’administrateur lit le journal de plateforme. L’auditeur global lit le journal de plateforme. Personne d’autre ne le lit.

**R20.** Un catalogue unique, côté serveur, définit chaque état, chaque libellé et chaque action offerte de I01. L’interface affiche ces champs. Elle ne calcule ni état, ni action, ni libellé. Elle n’invente aucune action. Elle ne traduit aucun code.

**R21.** Un libellé manquant s’affiche par le texte générique du catalogue serveur. L’interface l’affiche tel quel. L’absence de libellé est un défaut serveur.

**R22.** Chaque écran de I01 dit qui doit agir et quelle est l’action suivante, tels que le serveur les calcule.

**R23.** Le mode démonstration est activable et désactivable seulement par l’administrateur de plateforme, avec preuve d’identité récente. Tant qu’il est actif, un marquage permanent est visible sur tous les écrans, y compris la connexion.

**R24.** Seul ce que la démonstration produit est « Simulé ». En I01, le mode ne rend aucune intégration opérationnelle et ne crée aucun projet. « Premiers pas » ne mélange pas démonstration et réel.

**R25.** Le mode démonstration peut plus tard coexister avec des intégrations réelles. Dès I01, le marquage et le calcul du badge « Simulé » sont posés : le serveur calcule le badge ; l’interface l’affiche.

**R26.** Les actions offertes sont déjà filtrées par droits, état et mode démonstration. L’interface n’ajoute pas d’action, y compris une action de reprise inventée.

**R27.** Aucun code interne, identifiant tronqué, référence d’architecture, de lot ou de tâche n’est visible à l’écran, y compris dans le journal, les refus et « Premiers pas ».

**R28.** Un nouveau worktree se prépare sans intervention manuelle, avec les dépendances et les données de démonstration du socle. La préparation vérifie que l’interface et le serveur répondent, ou elle échoue. Elle n’affiche pas un environnement prêt en cas d’échec. Les données de démonstration n’utilisent aucun secret réel. Les identités de démonstration sont en `*.demo.invalid`.

**R29.** Les données d’un worktree sont isolées de celles d’un autre. Une préparation qui ne peut pas isoler échoue.

**R30.** I01 ne connecte ni vCenter, ni GitHub, ni l’IA. I01 ne crée aucun projet, aucune demande, aucune exécution. I01 n’installe pas l’appliance par une ISO et n’annonce aucune mise à jour comme vérifiée.

**R31.** L’IA n’intervient dans aucun parcours de I01. Aucune confirmation dans un chat n’attribue un rôle, n’ouvre une session, ni n’écrit au journal à la place d’une action authentifiée.

**R32.** Toute écriture de I01 passe par le serveur : identité, droit, preuve d’identité lorsque la règle l’exige, journal.

**R33.** Un échec de connexion ne révèle pas si l’identifiant existe.

**R34.** L’auditeur ne fait que lire. Il n’attribue aucun rôle, ne crée aucun compte, n’active pas le mode démonstration, ne modifie pas le journal.

**R35.** Le nom affiché de la personne est le libellé visible. L’identifiant de connexion sert à se connecter. Aucun identifiant interne ne remplace le nom à l’écran.

---

## 5. États visibles et libellés du vocabulaire

Chaque libellé ci-dessous appartient au catalogue unique. L’interface ne le redéfinit pas. Chaque état dit qui doit agir et l’action suivante.

### 5.1 Appliance et amorçage

| État | Libellé visible | Qui doit agir | Action suivante |
|---|---|---|---|
| Aucun compte | Créer le premier compte | La première personne | Créer le compte administrateur de plateforme |
| Premier compte créé, personne non connectée | Connexion | La personne titulaire | Se connecter |
| SSO ou annuaire | non disponible | La personne | Se connecter avec un compte local |

### 5.2 Compte local

| État | Libellé visible | Qui doit agir | Action suivante |
|---|---|---|---|
| Compte pouvant se connecter | Actif | Personne, tant que le compte sert | Se connecter, ou gérer les rôles si l’on est administrateur |
| Compte sans rôle | Sans rôle | Un administrateur de plateforme | Attribuer un rôle, ou, pour la personne, s’adresser à un administrateur |
| Compte retiré | Retiré | Personne pour reconnecter ce compte | L’historique reste lisible au journal |

### 5.3 Rôles (libellés, jamais de code)

| Rôle | Libellé visible | Portée en I01 |
|---|---|---|
| Administrateur de plateforme | Administrateur de plateforme | Globale |
| Auditeur global | Auditeur | Globale |
| Auditeur de projet | Auditeur | Un projet — attribution réelle dès qu’un projet existe (I02) |
| Référent | Référent | Un projet — I02 |
| Opérateur | Opérateur | Un projet — I02 |
| Approbateur | Approbateur | Un projet — I02 |
| Sans rôle | Sans rôle | Aucune |

### 5.4 « Premiers pas »

| Élément | Libellé visible | Sens en I01 |
|---|---|---|
| Écran | Premiers pas | Ce qui manque réellement |
| Intégration jamais renseignée | non configuré | vCenter, GitHub, IA |
| Capacité non livrée | non disponible | Connexion vCenter, GitHub, IA ; création de projet |
| IA facultative | L’appliance fonctionne sans IA | Le manque d’IA n’empêche pas la connexion ni les comptes |
| Aucun projet | Aucun projet n’existe | Créer un premier projet reste à faire ; l’action est « non disponible » |
| Interdit | prête | N’apparaît sur aucun écran tant qu’aucun projet n’existe |

Niveaux d’intégration déjà au catalogue, même si I01 n’en atteint aucun au-delà de « non configuré » : configurée, joignable, vérifiée, opérationnelle, non vérifié, Simulé.

### 5.5 Mode démonstration

| État | Libellé visible | Qui doit agir | Action suivante |
|---|---|---|---|
| Mode inactif | Aucun marquage de démonstration | L’administrateur, s’il veut exercer le mode | Activer le mode démonstration |
| Mode actif | Mode démonstration actif (marquage permanent, y compris avant connexion) | Toute personne : lire le marquage. L’administrateur : peut désactiver | Lire le marquage ; ne pas prendre le simulé pour du réel |
| Objet produit par la démonstration | Simulé | Personne pour une correction réelle | Lire le niveau de preuve |

### 5.6 Journal

| Élément | Libellé visible |
|---|---|
| Écran | Journal d’audit |
| Périmètre en I01 | plateforme seule |
| Ajout seul | Aucune action de modification ni d’effacement n’est offerte |
| Filtre sans résultat | Aucune entrée ne correspond à ces filtres |

Libellés d’action du journal, lisibles, sans code : création du premier compte ; connexion ; échec de connexion ; déconnexion ; création de compte ; retrait de compte ; attribution de rôle ; retrait de rôle ; preuve d’identité refusée ; activation du mode démonstration ; désactivation du mode démonstration ; action refusée.

### 5.7 Personne sans rôle

| État | Libellé visible | Qui doit agir | Action suivante |
|---|---|---|---|
| Connectée, sans rôle | Vous n’avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme. | Un administrateur de plateforme | S’adresser à un administrateur de plateforme |

### 5.8 Session

| État | Libellé visible | Qui doit agir | Action suivante |
|---|---|---|---|
| Non connectée | Connexion | La personne | Se connecter |
| Session expirée | La session a expiré | La personne | Se reconnecter |

### 5.9 Libellés d’honnêteté déjà posés, même s’ils n’apparaissent pas encore dans un parcours I01

Le catalogue contient dès I01 les libellés de `docs/produit/vocabulaire.md` nécessaires pour que les incréments suivants n’en créent pas un second : Succès ; Terminé (vérification incomplète) ; Terminé (simulé) ; Échec ; Résultat incertain ; Bloquée avant exécution ; Conforme ; Écart ; Lecture périmée ; Non observé ; Simulé ; Observation indisponible ; inventaire requis ; accès requis. I01 ne produit aucun de ces résultats de mise en service. Aucun écran de I01 n’affiche « Succès ».

---

## 6. Droits par rôle

Les droits sont ceux de `docs/produit/droits.md`, restreints à ce que I01 rend exerçable. Légende : **L** lecture · **A** action · **—** hors périmètre, l’objet n’existe pas · **R** dans le périmètre, refus explicite.

| Action | Sans rôle | Auditeur global | Administrateur de plateforme | Autre compte connecté, sans rôle d’admin ni d’audit |
|---|---|---|---|---|
| Créer le premier compte (appliance neuve) | A, la première personne, sans session | — | — | — |
| Se connecter, se déconnecter | A | A | A | A |
| Voir « Premiers pas » | — | — | L | — |
| Lister les comptes, créer un compte, retirer un compte | — | — | A | R si l’écran est atteint ; sinon — |
| Attribuer ou retirer un rôle global | — | R | A, avec preuve d’identité récente | R |
| Attribuer opérateur ou approbateur | — | R | R | R |
| Lire le journal de plateforme | — | L | L | — |
| Modifier ou effacer le journal | — | R | R | — |
| Activer ou désactiver le mode démonstration | — | R | A, avec preuve d’identité récente | R |
| Voir le marquage du mode démonstration | L, y compris avant connexion | L | L | L |
| Voir une donnée de projet | — | — | — (aucun projet en I01) | — |
| SSO, annuaire | non disponible | non disponible | non disponible | non disponible |

Précisions :

- L’administrateur lit le journal de plateforme. En I01, il n’existe pas de journal de projet.
- L’auditeur global lit le journal. Il n’administre pas les comptes.
- Une personne sans rôle ne voit ni comptes, ni journal, ni « Premiers pas ».
- Cumuler administrateur et auditeur est permis. Les droits s’additionnent. Le journal enregistre les actions d’administration.
- Aucun rôle n’exécute, n’approuve, ni ne met en service en I01 : ces actions n’existent pas encore.

Réponses serveur, inchangées :

| Situation | Réponse |
|---|---|
| Hors périmètre | L’objet n’existe pas |
| Dans le périmètre, action non permise | Refus explicite, motif lisible, qui peut agir |
| Personne sans rôle | Aucune donnée de projet ; pourquoi elle ne voit rien ; à qui s’adresser |

---

## 7. Critères d’acceptation

Chaque critère a un test de bout en bout Playwright, dans le navigateur, qui va jusqu’au résultat final affiché. Le test lit les libellés dans le catalogue serveur ou dans la réponse serveur. Il n’attend aucun libellé inventé par l’écran. Aucun test conditionnel. Aucun test ne s’arrête au clic. Chaque test affirme l’absence de code interne et l’absence de secret.

Jeu de départ de CA1 à CA4 : appliance neuve de test, aucun compte, mode démonstration inactif, sauf mention contraire. Identités de test en `*.demo.invalid`. Secrets de test hors dépôt, jamais journalisés.

### CA1 — Premier compte, connexion, compte, rôle, journal lu par un auditeur

Un test Playwright unique traverse, sans sauter d’étape :

1. Ouvrir l’appliance neuve. L’écran de création du premier compte est le résultat visible. SSO et annuaire : « non disponible ».
2. Créer le compte administrateur de plateforme, avec preuve d’identité. Aucun secret ne reste à l’écran.
3. Se connecter. Le résultat visible est « Premiers pas », avec les quatre manques, leurs niveaux réels, et jamais « prête ».
4. Créer un compte local. Le résultat visible est ce compte, nommé, sans rôle, secret non réaffiché.
5. Attribuer le rôle d’auditeur global, avec preuve d’identité récente. Le résultat visible est le rôle, en libellé, sur la fiche du compte.
6. Se déconnecter. Se connecter comme auditeur.
7. Ouvrir le journal d’audit. Le résultat final affiché : périmètre « plateforme seule » ; entrées lisibles pour la création du premier compte, la connexion, la création du compte et l’attribution du rôle ; noms des personnes ; aucun secret ; aucun code interne.

Le test échoue s’il s’arrête avant la lecture du journal par l’auditeur, ou si une entrée attendue manque.

### CA2 — Chaque action de l’incrément produit une entrée de journal lisible

Un test Playwright exerce chaque action de I01 et, pour chacune, ouvre le journal jusqu’au détail de l’entrée correspondante :

- création du premier compte ;
- connexion réussie ;
- échec de connexion ;
- déconnexion ;
- création d’un compte ;
- attribution d’un rôle ;
- retrait d’un rôle ;
- preuve d’identité récente refusée (le rôle reste inchangé à l’écran, et le journal le dit) ;
- retrait d’un compte ;
- activation du mode démonstration ;
- désactivation du mode démonstration ;
- refus d’une écriture tentée sans le droit.

Résultat final pour chaque action : l’entrée est visible, avec date et heure, nom de la personne, libellé d’action, nom d’objet. Aucun secret. Aucun code. Le test échoue si une action de la liste n’a pas d’entrée, ou si l’entrée n’est lisible qu’après avoir quitté le journal.

### CA3 — Aucun code interne n’est visible à l’écran

Un test Playwright parcourt tous les écrans de I01, dans les états du parcours nominal et dans au moins un refus de chaque famille (connexion, droit, preuve d’identité, journal vide de filtre) :

- création du premier compte ;
- connexion ;
- « Premiers pas » ;
- liste et fiche des comptes ;
- attribution et retrait de rôle ;
- écran de la personne sans rôle ;
- journal, liste et détail ;
- marquage du mode démonstration ;
- messages de refus.

Résultat final : sur chaque écran, le test ne trouve aucun code interne, aucun identifiant tronqué à la place d’un nom, aucune référence d’architecture, de lot ou de tâche, ni « job ». Les rôles, états et actions apparaissent uniquement par les libellés du catalogue. Un libellé absent du catalogue fait échouer le test.

### CA4 — Sans projet, aucun écran ne dit « prête »

Un test Playwright, sur une appliance où aucun projet n’existe, après amorçage et connexion de l’administrateur, puis de l’auditeur, puis d’une personne sans rôle, parcourt tous les écrans atteignables par chaque persona, y compris « Premiers pas », le journal, les comptes, et l’écran sans rôle.

Résultat final : le mot « prête », et toute formule qui dirait que l’appliance est prête, est absent de chaque écran. « Premiers pas » liste « créer un premier projet » comme manque. Le test échoue si un seul écran affirme le contraire, y compris en mode démonstration actif.

### CA5 — Un nouveau worktree se prépare sans intervention manuelle

Un test de bout en bout :

1. Part d’un worktree neuf.
2. Lance la préparation, sans intervention manuelle.
3. Constate que les dépendances et les données de démonstration du socle sont en place, ou que la préparation a échoué avec un motif lisible. Un échec silencieux fait échouer le test.
4. Ouvre le navigateur sur l’interface de ce worktree.
5. Se connecte avec le compte administrateur de démonstration du socle. Les données de démonstration du worktree incluent ce compte. CA1 à CA4 restent sur une appliance neuve sans compte, distincte de ce jeu.
6. Atteint le résultat final affiché : « Premiers pas », avec les manques listés. Aucun écran ne dit « prête ». Aucun secret n’apparaît.

Le test échoue si une étape manuelle est encore exigée, si l’interface ne répond pas, ou s’il s’arrête avant l’écran final.

### Critères complémentaires, également vérifiables par Playwright jusqu’au résultat final

Ces critères ne remplacent pas CA1 à CA5. Ils ferment les règles d’honnêteté et de droits de I01.

**CA6.** Une personne sans rôle, après connexion, voit pourquoi elle ne voit rien et à qui s’adresser. Elle ne voit ni comptes, ni journal, ni donnée de projet.

**CA7.** Mode démonstration actif : le marquage permanent est visible sur la connexion, « Premiers pas », les comptes et le journal. « Premiers pas » ne dit pas « prête ». Aucun objet réel n’est marqué « Simulé » du seul fait du bandeau.

**CA8.** Attribuer ou retirer un rôle sans preuve d’identité récente : le rôle affiché ne change pas. Le refus est lisible.

**CA9.** SSO et annuaire : « non disponible » sur l’écran de connexion et sur l’écran d’amorçage.

**CA10.** Un second amorçage, après création du premier compte, n’est plus proposé. L’écran de connexion est le résultat visible.

---

## 8. Hors périmètre

Hors I01, affiché « non disponible » ou « non vérifié » partout où une personne pourrait le chercher :

- création de projet, environnements, référent, ressources autorisées, entrée « Projets » complète, projet courant (I02) ;
- attribution d’opérateur et d’approbateur par le référent (I02) ;
- connexion vCenter, inventaire, collecte (I03) ;
- connexion GitHub, déclaration d’application, versions (I04) ;
- coffre, accès machine (I05) ;
- IA, assistant, phrase, formulaire de besoin (I06) ;
- plan, simulation à blanc, approbation, exécution, mise en service, retour arrière (I07 à I10) ;
- accueil « À moi d’agir », tableau de bord, notifications, écran unique des intégrations (I11) ;
- ISO, installation guidée de l’appliance, mise à jour signée, migration depuis l’ancien produit ;
- SSO et annuaire, hors le libellé « non disponible » ;
- création de machine, comptes sur la machine, Kubernetes, écriture vCenter ou GitHub ;
- relais de sortie exercé vers des destinations réelles ;
- laboratoire réel, première mise en service vérifiée.

I01 ne promet aucune de ces capacités. « Premiers pas » peut les nommer comme manques. Il ne les présente pas comme faites.

---

## 9. Réel, simulé, non vérifié à la fin de I01

| Capacité | Niveau attendu à la fin de I01 |
|---|---|
| Création du premier compte, connexion locale, déconnexion | Réel, sur l’appliance de test, vérifié par Playwright jusqu’à l’écran final. Pas une preuve d’installation ISO. |
| « Premiers pas » honnête, sans projet, jamais « prête » | Réel, vérifié par Playwright. Les manques vCenter, GitHub, IA et projet restent des manques. |
| Comptes locaux, attribution et retrait des rôles globaux, preuve d’identité récente | Réel, vérifié par Playwright. |
| Personne sans rôle informée | Réel, vérifié par Playwright. |
| Journal d’audit, ajout seul, filtres, périmètre, sans secret, sans code interne | Réel, vérifié par Playwright. |
| Catalogue unique des états, libellés et actions ; interface qui ne les redéfinit pas | Réel, vérifié par Playwright (libellés lus dans le catalogue ou la réponse serveur). |
| Mode démonstration, marquage permanent, badge « Simulé » calculé par le serveur | Réel pour l’interrupteur et le marquage. Ce que la démonstration produirait plus tard reste « Simulé ». En I01, aucune mise en service simulée n’est exercée. |
| Préparation d’un worktree, dépendances, données de démonstration | Réel sur le worktree de test, vérifié jusqu’à l’écran final. |
| Données de démonstration du socle | Simulé, lorsqu’elles produisent un objet de démonstration. Les comptes de démonstration servent à se connecter ; ils ne sont pas une preuve d’identité d’entreprise. |
| vCenter, GitHub, IA, coffre, projets, demandes, exécution | Non livré. « non disponible » ou manque listé. Non vérifié. |
| SSO, annuaire | non disponible. Non vérifié. |
| Installation ISO, premier démarrage d’appliance de production, mise à jour | Non vérifié. Aucune mise à jour n’est annoncée comme vérifiée. |
| Première mise en service vérifiée | Non vérifié. Le produit ne l’annonce pas. |
| Coexistence démonstration et intégrations réelles | Non vérifié : aucune intégration réelle en I01. |

Un test de démonstration ne déclare aucune de ces preuves réelles comme laboratoire. « Succès » n’apparaît nulle part en I01.

---

## 10. Questions tranchées au point de contrôle

L’orchestrateur a tranché ces questions. Aucune ne donne la main à l’IA, ni n’ajoute de double validation, ni ne choisit de technologie hors A1b.

### Q-I01-1. Preuve d’identité à l’amorçage

Quelle preuve d’identité la première personne fournit-elle pour créer le compte administrateur ?

**Réponse par défaut.** Elle choisit le secret de connexion du compte, le confirme, et valide. Aucun secret d’amorçage distinct n’est exigé. Aucun secret ne reste affiché après usage. Si un secret d’amorçage distinct était un jour exigé, il disparaîtrait de l’interface après usage et n’entrerait jamais au journal.

### Q-I01-2. Preuve d’identité récente

Que signifie « récente » pour attribuer ou retirer un rôle, retirer un compte, activer ou désactiver le mode démonstration ?

**Réponse par défaut.** La personne reconnecte son secret de connexion au moment de l’action. Une preuve fournie plus tôt dans la session ne suffit pas. Une preuve refusée ou absente laisse l’état inchangé. Le secret n’est ni réaffiché ni journalisé.

### Q-I01-3. Rôles par projet en I01

Le prompt I01 parle de rôles « globaux ou par projet », alors que I02 livre les projets. Que livre I01 ?

**Réponse par défaut.** I01 livre les comptes et les rôles globaux. Les rôles par projet sont au catalogue. Sans projet, l’écran le dit et n’offre pas l’attribution. L’administrateur n’attribue jamais opérateur ni approbateur. CA1 attribue le rôle d’auditeur global.

### Q-I01-4. Retrait d’un compte

Le retrait d’un compte exige-t-il une preuve d’identité récente ?

**Réponse par défaut.** Oui. Le retrait n’efface pas le compte. Le dernier administrateur capable de se connecter ne peut pas être retiré.

### Q-I01-5. Données de démonstration du worktree et CA1

Le worktree préparé contient-il déjà un administrateur, alors que CA1 part d’une appliance neuve ?

**Réponse par défaut.** CA1 à CA4 partent d’une appliance neuve sans compte. Le worktree préparé charge les données de démonstration du socle, dont un administrateur, un auditeur global et une personne sans rôle, identités en `*.demo.invalid`. CA5 se connecte avec l’administrateur de démonstration jusqu’à « Premiers pas ». Les deux jeux restent isolés. Aucun projet Finance ni Paie : ces projets appartiennent à I02. Le contrat d’architecte fixe les noms affichés de ces comptes.

### Q-I01-6. Durée de session

Quand une session expire-t-elle ?

**Réponse retenue.** La session expire après 30 minutes d’inactivité. L’écran dit que la session a expiré et demande de se reconnecter. La durée est une politique serveur, affichée nulle part comme un code. Elle n’est pas recopiée dans l’interface.

### Q-I01-7. Journal des lectures

La consultation du journal entre-t-elle elle-même au journal ?

**Réponse retenue.** Non en I01. Les écritures et les refus d’écriture y entrent. La lecture du journal par l’auditeur n’ajoute pas une entrée à chaque filtre. Cette réponse pourra être revue plus tard sans changer l’ajout seul.

### Q-I01-8. Bandeau avant connexion

Le bandeau de démonstration est-il visible avant connexion ?

**Réponse retenue.** Oui. Dès que le mode est actif, le bandeau est visible sur tous les écrans, y compris la connexion.

---

## 11. Preuve

Cadrage seul. Aucun écran, aucune règle serveur, aucun test n’a été exécuté pour cette spécification. Niveau de preuve : non vérifié.
