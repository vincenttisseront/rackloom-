-- ADR-0019 : la fin d'une collecte d'inventaire réelle purge les éléments des instantanés anciens
-- (`inventory.schedule.prune`, exécuté par le worker). Sans ce droit, la purge échoue et la
-- transaction entière est annulée : aucune collecte vCenter réelle n'aboutissait sur l'appliance.
-- Les lignes d'instantané (provenance) restent en ajout seul : aucun DELETE sur inventory_snapshots.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT DELETE ON inventory_items TO rackloom_worker;
    END IF;
END
$$;
