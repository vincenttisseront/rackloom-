# Questions ouvertes du premier lot

Prompt 01. Ces questions attendent la validation de Vincent. Tant qu’elles ne sont pas tranchées, les réponses par défaut s’appliquent dans `docs/produit/cahier.md`.

Aucune de ces réponses ne donne la main à l’IA, ni n’ajoute de double validation.

---

## Questions du prompt

### Q1. Formes d’application supportées

Quelles formes d’application le premier lot accepte-t-il ?

**Réponse par défaut.** Une application conteneurisée décrite dans le dépôt. Toute autre forme est refusée avec un motif clair, l’action suivante, et la personne qui peut résoudre. Aucune conversion silencieuse.

### Q2. Définition d’une version

Qu’est-ce qu’une version que l’on peut demander ?

**Réponse par défaut.** Une version publiée ou une étiquette du dépôt, dans tous les environnements. Jamais une branche mouvante. « La dernière version » désigne la plus récente parmi les versions publiées ou les étiquettes. Si cet ordre ne permet pas de trancher, le demandeur choisit explicitement. Le prompt n’interdisait la branche mouvante qu’en production ; le cahier retient la même règle partout, voir Q5.

### Q3. Contrôles après mise en service par défaut

Que vérifie-t-on par défaut une fois l’exécution terminée ?

**Réponse par défaut.** L’application répond, et la version en service correspond à la version demandée. Les deux contrôles doivent réussir réellement pour autoriser « Succès ». Si l’un manque, le résultat est « Terminé (vérification incomplète) » ou un échec, jamais « Succès ».

### Q4. Contenu de l’instantané

Que contient l’instantané pris avant toute modification ?

**Réponse par défaut.** La version en service et sa configuration, suffisantes pour un retour arrière. Pas de cliché hyperviseur de toute la machine. S’il n’y a rien en service, l’instantané le dit. Si l’état en service est illisible, la demande est bloquée.

---

## Autres questions à trancher

### Q5. Branche mouvante hors production

Hors production, une branche mouvante peut-elle être demandée ?

**Réponse par défaut.** Non, au premier lot. Une version est une version publiée ou une étiquette, dans tous les environnements. Une branche mouvante est refusée avec un motif clair.

### Q6. Préparation de la machine existante

Le premier lot suppose-t-il une machine déjà joignable, déjà capable de recevoir la forme supportée, et déjà accessible par un accès enregistré dans le coffre, sans création de compte ni préparation par Rackloom ?

**Réponse par défaut.** Oui. Rackloom observe, teste l’accès, et bloque avec un motif si une condition manque. Il ne crée ni compte, ni machine, ni prérequis système.

### Q7. Qui enregistre l’accès à la machine

Qui enregistre dans le coffre l’accès que Rackloom utilisera, alors que le premier lot ne crée pas de compte sur la machine ?

**Réponse par défaut.** L’administrateur de plateforme ou le référent du projet. L’accès doit déjà exister sur la machine. Le secret n’est jamais réaffiché. Une machine sans accès valide affiche « accès requis » et bloque la mise en service.

### Q8. IA au premier lot

L’IA reste-t-elle facultative, y compris pour le parcours depuis une phrase, le formulaire restant un chemin complet ?

**Réponse par défaut.** Oui. IA absente ou non vérifiée : bandeau et libellé honnête ; le formulaire suffit. L’IA ne décide jamais, n’approuve jamais, n’exécute jamais.

### Q9. Sens de « dernière version » dans la phrase

Si le demandeur dit « la dernière version », que fait Rackloom ?

**Réponse par défaut.** Il propose la plus récente version publiée ou étiquette, marquée « connue de Rackloom » ou « proposée par l’assistant (à confirmer) ». Le demandeur confirme. Après confirmation, l’origine reste celle de la production, plus « confirmée par vous ». Si plusieurs candidates sont à égalité, choix explicite. Jamais une branche mouvante.

### Q10. Plusieurs correspondances

Que se passe-t-il si « l’équipe Finance », « l’application de facturation » ou « la VM de recette » correspondent à plusieurs objets ?

**Réponse par défaut.** Rackloom présente les correspondances issues de sources vérifiées et exige un choix. Aucune sélection silencieuse. Aucune invention. Si rien ne correspond, le dossier l’indique, avec qui peut agir.

### Q11. Portée d’une demande

Une demande peut-elle viser plusieurs applications ou plusieurs machines ?

**Réponse par défaut.** Non. Une demande appartient à un projet, vise un seul environnement, une seule application, une seule machine.

### Q12. Environnement de l’exemple directeur

« Recette » peut-il être traité comme de la production, ou l’inverse ?

**Réponse par défaut.** L’environnement porte explicitement s’il est de production. La production n’est jamais choisie par défaut. « Recette » n’est de la production que si l’environnement a été déclaré tel. Une cible indisponible bloque. Jamais de bascule.

### Q13. Approbation hors production

Hors production, l’approbation est-elle toujours exigée ?

**Réponse par défaut.** L’environnement déclare s’il exige une approbation. La production l’exige toujours, par une personne autre que l’auteur. Hors production, si l’approbation est exigée, la même séparation s’applique. Il n’existe ni second approbateur, ni relecteur, ni circuit configurable.

### Q14. Qui peut être demandeur et approbateur

Les personas « demandeur » et « approbateur » sont-ils des rôles distincts attribuables ?

**Réponse par défaut.** Oui. Au premier lot, les rôles par projet sont : référent, opérateur, approbateur. Le demandeur est un opérateur. L’approbateur est un rôle distinct. Un auditeur peut être global ou limité à un projet.

### Q15. Visibilité de l’administrateur de plateforme

Que voit l’administrateur d’un projet qu’il a créé, s’il n’a pas de rôle sur ce projet ?

**Réponse par défaut.** Il crée le projet et désigne le référent. Ensuite, il ne voit que l’existence : nom, référent, environnements, état. Pas les demandes, pas les applications, pas le journal du projet, sauf s’il reçoit un rôle, y compris un rôle d’auditeur.

### Q16. Hors périmètre d’un projet

Hors périmètre d’un projet, le serveur répond-il par une absence ou par un refus ?

**Réponse par défaut.** Hors périmètre : l’objet n’existe pas. Dans le périmètre sans le droit : refus explicite.

### Q17. Mode démonstration et critère de réussite

Le mode démonstration peut-il produire une « première mise en service réussie » ?

**Réponse par défaut.** Non. Il permet d’exercer tout le parcours. Ce que la démonstration produit est « Simulé ». L’état final d’une exécution de démonstration est « Terminé (simulé) ». Il n’est compté comme réussite nulle part.

### Q18. Démonstration et intégrations réelles

Le mode démonstration peut-il coexister avec des intégrations réelles sur la même appliance ?

**Réponse par défaut.** Oui, avec bandeau permanent. Chaque objet garde son niveau de preuve. Seul ce que la démonstration produit est « Simulé ». Une lecture ou une mise en service réelle garde ses libellés réels. Toute écriture de démonstration n’atteint aucune cible réelle. « Premiers pas », l’accueil et le tableau de bord ne mélangent pas les deux.

### Q19. Preuve de la première mise en service vérifiée

La démonstration peut-elle clore « première mise en service vérifiée » ? Tant qu’aucun laboratoire réel n’est autorisé, que dit le produit ?

**Réponse par défaut.** Non. La démonstration va au bout en « Terminé (simulé) ». Tant qu’aucun laboratoire réel n’est autorisé, la réussite réelle reste « non vérifié », et le produit ne l’annonce pas.

### Q20. Machine sans observation récente

Peut-on mettre en service sur une machine dont l’observation est périmée, absente ou simulée, hors mode démonstration ?

**Réponse par défaut.** Non pour une mise en service réelle. La grille affiche « Lecture périmée », « Non observé », « Observation indisponible » ou « Simulé », avec l’action suivante. En démonstration, la machine simulée peut être utilisée, marquée « simulé », et le résultat final reste simulé.

### Q21. Notifications du premier lot

L’e-mail est-il requis pour que le premier lot soit utilisable, ou l’accueil « À moi d’agir » suffit-il tant que le canal n’est pas vérifié ?

**Réponse par défaut.** L’accueil suffit. L’e-mail peut exister ; s’il n’est pas exercé en conditions réelles, il s’affiche « non vérifié ». Aucune notification ne qualifie de réussite un résultat simulé, et aucune ne contient de secret.

### Q22. Retour arrière dans le premier lot

Le retour arrière fait-il partie du premier lot, alors que l’objectif unique est la première mise en service ?

**Réponse par défaut.** Oui, comme suite de cette mise en service, sous forme de nouvelle demande. Il n’est pas exigé pour prononcer le premier « Succès ». Le plan doit déjà montrer que l’instantané le rend possible. S’il n’est pas encore livré, l’écran dit « non disponible ».

### Q23. Mise à jour et ancien produit

Le premier lot propose-t-il une migration depuis l’ancienne lignée ? Une appliance v0.29.0 peut-elle se voir proposer une version du nouveau produit ?

**Réponse par défaut.** Non. Canal et clé de signature distincts. Migration : « non disponible ». Une appliance v0.29.0 ne se voit jamais proposer une version du nouveau produit.

### Q24. Contenu envoyé à l’IA

L’IA peut-elle recevoir le contenu lu d’un dépôt GitHub ou l’inventaire vCenter ?

**Réponse par défaut.** Non. Elle ne reçoit que le besoin métier et les noms déjà confirmés, dans le périmètre de la personne. Aucun secret, aucun inventaire technique, aucun journal d’exécution.

### Q25. Désactivation de la vérification des certificats

La désactivation de la vérification des certificats est-elle permise au premier lot ?

**Réponse par défaut.** Seulement pour vCenter, par l’administrateur, avec preuve d’identité récente, audit dédié et avertissement permanent. Jamais pour GitHub, l’IA, les notifications ni les mises à jour.

### Q26. Phrase contenant un secret

Que fait Rackloom si la phrase du demandeur contient un secret ?

**Réponse par défaut.** La phrase est refusée avant tout envoi à l’IA, avec une explication lisible. Le parcours formulaire reste possible.
