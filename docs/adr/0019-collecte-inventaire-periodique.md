# ADR-0019 : collecte d'inventaire vCenter périodique

- Statut : **proposé** (Vincent peut l'amender). N'affaiblit aucun invariant : la collecte reste un job `read` admis par le worker.
- Décideur : Vincent
- Complète l'ADR-0013 (relais de sortie) et l'écran Administration › vCenter (PR #62).

## Contexte

L'inventaire vCenter n'était collecté que sur un clic « Collecter maintenant ». Au-delà de 24 h
(`inventory_max_age_hours`), il devient « ancien » et le résolveur bloque les placements : l'appliance
dépendait d'une action manuelle régulière. Vincent demande une collecte cyclique, sans intervention.

## Décision

1. **Collecte automatique par défaut, toutes les heures.** Le réglage `collect_interval_minutes` de la
   configuration du connecteur `vcenter` prend une valeur parmi 0 (manuelle), 15, 30, 60, 120, 240, 720
   et 1440 minutes. Absent (installations existantes), il vaut 60.
2. **Une seule collecte planifiée en file** (`inventory_refresh`, `payload.scheduled = true`,
   `max_attempts = 1`). Son heure est la fin de la dernière collecte terminée (manuelle ou automatique)
   plus l'intervalle. `inventory.schedule.ensure` planifie, recale ou annule ; il est idempotent et appelé
   par la faucheuse du worker (toutes les 10 s), à l'enregistrement de l'écran vCenter et à la fin de
   chaque collecte, réussie ou non.
3. **Pas de collecte planifiée** si le vCenter n'est pas réel et complet (adresse, compte, mot de passe),
   si l'intervalle vaut 0, ou si le disjoncteur du connecteur est ouvert : la planification reprend d'elle-même
   quand un test de connexion le referme. Un échec de collecte n'arrête pas la planification.
4. **Une demande manuelle n'est jamais absorbée par la collecte planifiée** : elle part tout de suite, et la
   suivante est recalée à sa fin.
5. **Rétention.** Après chaque collecte réelle, les éléments des instantanés antérieurs aux 3 derniers
   réussis sont supprimés ; les lignes `inventory_snapshots` (identifiant, date, nombre) restent, pour la
   provenance des révisions. Tous les lecteurs n'utilisent que le dernier instantané.
6. Le réglage passe par `PUT /admin/vcenter` (administrateur réauthentifié, audit `connector.update` avec
   l'intervalle). Les collectes automatiques ne créent pas d'entrée d'audit à la mise en file ; leur exécution
   est auditée comme une collecte manuelle (`inventory.refresh`, `scheduled: true`).

## Conséquences

- L'inventaire reste frais sans action humaine ; le seuil de 24 h ne bloque plus en usage normal.
- Charge : une session REST vCenter par intervalle, en lecture seule.
- Niveau de preuve : **testé localement** (faux vCenter HTTPS) ; non vérifié sur un vCenter réel.
