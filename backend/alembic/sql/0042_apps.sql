-- ADR-0022, vague 2 : applications conteneurisées (DP07, DP09, DP17, DP18, DP20).
-- Une définition d'application ne contient que du besoin ; ses versions sont immuables.
-- Le rendu technique (Compose, routes Traefik, nom d'hôte) est produit par le résolveur, figé
-- dans la livraison et contrôlé par SHA-256 jusqu'à l'exécution.

ALTER TABLE changes DROP CONSTRAINT IF EXISTS changes_kind_check;
ALTER TABLE changes ADD CONSTRAINT changes_kind_check
    CHECK (kind IN ('create', 'modify', 'restore', 'restart', 'retire', 'patch', 'app_deploy'));

ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_kind_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_kind_check
    CHECK (kind IN ('inventory_refresh', 'preflight', 'tf_plan', 'tf_apply', 'tf_state_read',
                    'guest_ready', 'ansible_configure', 'verify', 'reconcile', 'drift_scan',
                    'vm_restore', 'service_restart', 'lease_retire', 'tf_import',
                    'host_patch', 'patch_check', 'compliance_scan', 'rudder_import',
                    'directory_sync', 'app_deploy'));

CREATE TABLE exposure_profiles (
    id uuid PRIMARY KEY,
    slug text NOT NULL CHECK (slug ~ '^[a-z][a-z0-9-]{1,40}$'),
    version text NOT NULL CHECK (version ~ '^\d+\.\d+\.\d+$'),
    exposure text NOT NULL CHECK (exposure IN ('internal', 'partner', 'public')),
    title text NOT NULL,
    body jsonb NOT NULL,
    digest text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (slug, version)
);
CREATE TRIGGER exposure_profiles_append_only
    BEFORE UPDATE OR DELETE ON exposure_profiles
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE project_apps (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    slug text NOT NULL CHECK (slug ~ '^[a-z][a-z0-9-]{1,30}$'),
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, slug)
);
CREATE TRIGGER project_apps_append_only
    BEFORE UPDATE OR DELETE ON project_apps
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE app_versions (
    id uuid PRIMARY KEY,
    app_id uuid NOT NULL REFERENCES project_apps(id),
    version integer NOT NULL CHECK (version >= 1),
    digest text NOT NULL,
    definition jsonb NOT NULL,
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 500),
    previous_version integer,
    previous_digest text,
    snapshot jsonb,
    restored_from integer,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (app_id, version),
    CHECK ((version = 1) = (previous_version IS NULL))
);
CREATE TRIGGER app_versions_append_only
    BEFORE UPDATE OR DELETE ON app_versions
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE app_releases (
    id uuid PRIMARY KEY,
    app_id uuid NOT NULL REFERENCES project_apps(id),
    app_version integer NOT NULL,
    project_id uuid NOT NULL REFERENCES projects(id),
    environment_id uuid NOT NULL REFERENCES environments(id),
    host_deployment_id uuid NOT NULL REFERENCES deployments(id),
    change_id uuid UNIQUE REFERENCES changes(id),
    exposure_profile text,
    rendered jsonb NOT NULL,
    rendered_digest text NOT NULL,
    previous_release_id uuid REFERENCES app_releases(id),
    snapshot jsonb,
    rollback_of uuid REFERENCES app_releases(id),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 500),
    state text NOT NULL DEFAULT 'planned'
        CHECK (state IN ('planned', 'approved', 'deployed', 'failed', 'cancelled', 'superseded')),
    simulated boolean NOT NULL DEFAULT true,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deployed_at timestamptz
);
CREATE INDEX app_releases_app ON app_releases (app_id, created_at DESC);
CREATE INDEX app_releases_host ON app_releases (host_deployment_id, state);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON exposure_profiles, project_apps, app_versions TO rackloom_api;
        GRANT SELECT, INSERT, UPDATE ON app_releases TO rackloom_api;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON exposure_profiles, project_apps, app_versions TO rackloom_worker;
        GRANT SELECT, UPDATE ON app_releases TO rackloom_worker;
    END IF;
END $$;
