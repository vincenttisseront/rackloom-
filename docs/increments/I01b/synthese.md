# Synthèse I01b

Date : 22 décembre 2026.  
Branche : `cursor/i01b-consolidation-08da`.  
HEAD : `c1cf567`.  
Base : `main` à `d7a7ee4`.

I01b consolide I01 sans nouvelle fonctionnalité. I02 n'est pas lancé. Aucune fusion.

## Objectif

Corriger les réserves I01 de droits (2, 4, 5, 7, 14, 16), de journal (3, 6, 9, 10, 12, 13, 14, 16, 23) et le doublon d'écran (19, 22). Laisser les autres réserves dans `docs/increments/I01/reserves.md`.

## Ce qui est livré

- Hors périmètre, y compris à l'écriture : « L'objet n'existe pas. »
- `/projets` d'une personne sans rôle ne montre plus l'écran Sans rôle.
- Jeton anonyme consommé après usage. Durée 15 minutes, preuve serveur.
- Mode démonstration sans session : aucune action d'administration.
- Journal : qui doit agir = nom du lecteur ; « Filtrer » offert ; niveau de preuve sur chaque ligne ; détail retiré hors filtre ; ajout seul y compris `TRUNCATE` ; ajout secret refusé.
- Chaque action offerte apparaît une fois. CA2 de I01 passe vingt fois de suite, `--retries=0`.

## Recette

Deux passes. Verdict : **accepté avec réserves**. Voir `recette.md`, `rapport-honnetete.md`, `rapport-securite.md`, `reserves.md`.

Preuves locales : 86 tests serveur, 62 tests d'interface, 16 tests d'intégrations, 31 parcours Playwright, CA2 vingt fois.

## Hors périmètre

Réserves I01 n° 1, 8, 11, 15, 17, 18, 20, 21. ISO, premier démarrage, mise à jour : non vérifiés.

## Suite

Ouvrir la pull request I01b, sans la fusionner. Ordre prévu : #138, puis I01b, puis I02.
