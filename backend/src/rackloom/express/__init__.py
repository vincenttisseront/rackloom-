"""Parcours express « Déployer une application » : une phrase, six étapes, les objets existants.

Le parcours ne crée aucun objet propre. Il lit la phrase de la personne (`reading`), en tire ce que
Rackloom sait déjà, vérifie les prérequis (`checks`), présente le plan de déploiement calculé par la
livraison d'application existante, puis ouvre une demande `app_deploy` ordinaire et la soumet au plan :
la même demande, le même plan de la demande, la même approbation humaine unique, la même exécution et le
même journal d'audit que la livraison préparée depuis la page de l'application. La page de la demande
présente ensuite ce déploiement à l'approbateur et suit son exécution (`brief`).

Règles : rien n'est inventé (une cible, une version, une adresse ou un secret absent de Rackloom reste
manquant) ; une cible ambiguë est choisie par la personne ; tout ce qui n'est pas vérifié est dit ; une
exécution simulée ne devient jamais un succès ; les actions offertes restent calculées par le serveur.
"""
