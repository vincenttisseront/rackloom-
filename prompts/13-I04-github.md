# Incrément I04 : connexion GitHub et applications

**Mode :** multi-agent (`/increment I04`)
**Dépend de :** I02
**Parallélisable avec :** I03 et I05, chacun dans son worktree
**Worktree :** `i04-github`

## Parcours

1. L'administrateur connecte GitHub en lecture et teste l'accès.
2. Dans un projet, un opérateur déclare une application en choisissant un dépôt accessible.
3. Rackloom lit le dépôt et indique si sa forme est supportée par le premier lot, avec un motif clair sinon.
4. Rackloom liste les versions disponibles.

## Règles

- Ce qui est lu dans le dépôt est marqué « lu », ce qui est déduit est marqué « déduit » et doit être confirmé.
- Dépôt inaccessible, vide, sans version ou de forme non supportée : message lisible, action suivante, qui peut résoudre.
- En production, seule une version publiée ou étiquetée est proposée.
- La création ou la modification de dépôts n'est pas disponible et n'est jamais suggérée.

## Critères d'acceptation

- CA1 Déclaration d'une application depuis un dépôt supporté, jusqu'à la liste des versions.
- CA2 Refus motivé d'un dépôt de forme non supportée.
- CA3 Une branche mouvante n'est jamais proposée pour la production.
- CA4 L'origine (lu, déduit, confirmé) est visible pour chaque information de l'application.

## Répartition multi-agent

| Phase | Agent | Tâche |
|---|---|---|
| 1 | analyste-produit | spec.md |
| 1 | architecte | contrat.md : application, dépôt, version, forme supportée |
| 3 | dev-integrations | connecteur GitHub en lecture, détection de forme, versions |
| 3 | dev-serveur | application, règles de version par environnement, journal |
| 3 | dev-interface | connexion GitHub, déclaration d'application, origine des informations |
| 3 | testeur-e2e | CA1 à CA4 |
| 4 | gardien-honnetete, gardien-securite, recetteur | vérification en parallèle |
