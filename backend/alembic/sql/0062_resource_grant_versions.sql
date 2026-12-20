-- T13 : ressources autorisées d'un environnement choisies dans l'inventaire depuis l'application.
-- Chaque publication de la sélection est une version immuable (motif, état précédent, relevé
-- d'inventaire utilisé). Les autorisations existantes (profil de démonstration, ligne de commande)
-- ne sont pas réécrites : leur première modification à l'écran part de leur état courant.

CREATE TABLE resource_grant_versions (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    environment_id uuid NOT NULL REFERENCES environments(id),
    version integer NOT NULL CHECK (version > 0),
    digest text NOT NULL,
    selection jsonb NOT NULL,
    reason text NOT NULL CHECK (char_length(reason) BETWEEN 1 AND 500),
    previous_version integer,
    previous_digest text NOT NULL,
    snapshot jsonb NOT NULL,
    inventory_snapshot_id uuid REFERENCES inventory_snapshots(id),
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (environment_id, version)
);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON resource_grant_versions TO rackloom_api;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON resource_grant_versions TO rackloom_worker;
    END IF;
END
$$;
