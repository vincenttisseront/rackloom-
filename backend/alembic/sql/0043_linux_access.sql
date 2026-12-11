-- ADR-0022, vague 3 : accès Linux tirés de l'annuaire (DP11), comptes de service (DP12) et
-- observation des conteneurs en lecture seule (DP10).
-- La déclaration d'accès ne contient que du besoin ; ses versions sont immuables. Le rendu (comptes,
-- UID, groupes, sudo, principaux SSH) est produit par le résolveur, figé dans l'application et
-- contrôlé par SHA-256 jusqu'à l'exécution. Un compte sans accès est verrouillé, jamais supprimé.

ALTER TABLE changes DROP CONSTRAINT IF EXISTS changes_kind_check;
ALTER TABLE changes ADD CONSTRAINT changes_kind_check
    CHECK (kind IN ('create', 'modify', 'restore', 'restart', 'retire', 'patch', 'app_deploy', 'access_apply'));

ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_kind_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_kind_check
    CHECK (kind IN ('inventory_refresh', 'preflight', 'tf_plan', 'tf_apply', 'tf_state_read',
                    'guest_ready', 'ansible_configure', 'verify', 'reconcile', 'drift_scan',
                    'vm_restore', 'service_restart', 'lease_retire', 'tf_import',
                    'host_patch', 'patch_check', 'compliance_scan', 'rudder_import',
                    'directory_sync', 'app_deploy', 'access_apply', 'app_observe'));

CREATE TABLE project_access_versions (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    version integer NOT NULL CHECK (version >= 1),
    digest text NOT NULL,
    declaration jsonb NOT NULL,
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 500),
    previous_version integer,
    previous_digest text,
    snapshot jsonb,
    restored_from integer,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, version),
    CHECK ((version = 1) = (previous_version IS NULL))
);
CREATE TRIGGER project_access_versions_append_only
    BEFORE UPDATE OR DELETE ON project_access_versions
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE access_applies (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    environment_id uuid NOT NULL REFERENCES environments(id),
    host_deployment_id uuid NOT NULL REFERENCES deployments(id),
    change_id uuid UNIQUE REFERENCES changes(id),
    access_version integer NOT NULL,
    rendered jsonb NOT NULL,
    rendered_digest text NOT NULL,
    previous_apply_id uuid REFERENCES access_applies(id),
    snapshot jsonb,
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 500),
    state text NOT NULL DEFAULT 'planned'
        CHECK (state IN ('planned', 'approved', 'applied', 'failed', 'cancelled', 'superseded')),
    simulated boolean NOT NULL DEFAULT true,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    applied_at timestamptz
);
CREATE INDEX access_applies_host ON access_applies (host_deployment_id, state);
CREATE INDEX access_applies_project ON access_applies (project_id, created_at DESC);

CREATE TABLE app_observations (
    id uuid PRIMARY KEY,
    app_id uuid NOT NULL REFERENCES project_apps(id),
    environment_id uuid NOT NULL REFERENCES environments(id),
    release_id uuid NOT NULL REFERENCES app_releases(id),
    host_deployment_id uuid NOT NULL REFERENCES deployments(id),
    observed jsonb NOT NULL,
    simulated boolean NOT NULL,
    source text NOT NULL CHECK (source IN ('simulated', 'collect')),
    job_id uuid REFERENCES jobs(id),
    observed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX app_observations_app ON app_observations (app_id, environment_id, observed_at DESC);
CREATE TRIGGER app_observations_append_only
    BEFORE UPDATE OR DELETE ON app_observations
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON project_access_versions TO rackloom_api;
        GRANT SELECT, INSERT, UPDATE ON access_applies TO rackloom_api;
        GRANT SELECT ON app_observations TO rackloom_api;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON project_access_versions TO rackloom_worker;
        GRANT SELECT, UPDATE ON access_applies TO rackloom_worker;
        GRANT SELECT, INSERT ON app_observations TO rackloom_worker;
    END IF;
END $$;
