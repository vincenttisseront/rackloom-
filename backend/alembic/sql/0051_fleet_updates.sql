-- ADR-0023, vague 4b : état du parc, dérive continue, conteneurs d'infrastructure et mises à jour.
-- Les lectures (dérive, observations) n'écrivent rien chez un fournisseur. Une mise à jour ou une remise en
-- conformité est une demande ordinaire ; une mise à jour du socle porte sa version cible, choisie par
-- Rackloom à la création et jamais recalculée. « Automatique » : la faucheuse ouvre et dépose la demande
-- au nom de la personne qui a choisi ce mode ; l'approbation reste humaine.

ALTER TABLE changes ADD COLUMN target_template_version_id uuid REFERENCES template_versions(id);

ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_kind_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_kind_check
    CHECK (kind IN ('inventory_refresh', 'preflight', 'tf_plan', 'tf_apply', 'tf_state_read',
                    'guest_ready', 'ansible_configure', 'verify', 'reconcile', 'drift_scan',
                    'vm_restore', 'service_restart', 'lease_retire', 'tf_import',
                    'host_patch', 'patch_check', 'compliance_scan', 'rudder_import',
                    'directory_sync', 'app_deploy', 'access_apply', 'app_observe', 'infra_observe'));

CREATE TABLE infra_observations (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    deployment_id uuid NOT NULL REFERENCES deployments(id),
    observed jsonb NOT NULL,
    simulated boolean NOT NULL,
    source text NOT NULL CHECK (char_length(source) BETWEEN 1 AND 40),
    job_id uuid REFERENCES jobs(id),
    observed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX infra_observations_deployment ON infra_observations (deployment_id, observed_at DESC);
CREATE TRIGGER infra_observations_append_only
    BEFORE UPDATE OR DELETE ON infra_observations
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE update_policies (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    environment_id uuid NOT NULL REFERENCES environments(id),
    subject text NOT NULL CHECK (subject ~ '^(app|host):[0-9a-f-]+(:[0-9a-f-]+)?$'),
    subject_label text NOT NULL CHECK (char_length(subject_label) BETWEEN 1 AND 200),
    mode text NOT NULL CHECK (mode IN ('manual', 'auto')),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 3 AND 500),
    set_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX update_policies_subject ON update_policies (subject, created_at DESC);
CREATE TRIGGER update_policies_append_only
    BEFORE UPDATE OR DELETE ON update_policies
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE update_runs (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    subject text NOT NULL,
    subject_label text NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('opened', 'submitted', 'skipped')),
    reason text NOT NULL CHECK (char_length(reason) BETWEEN 1 AND 500),
    change_id uuid REFERENCES changes(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX update_runs_project ON update_runs (project_id, created_at DESC);
CREATE INDEX update_runs_subject ON update_runs (subject, created_at DESC);
CREATE TRIGGER update_runs_append_only
    BEFORE UPDATE OR DELETE ON update_runs
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE fleet_check_settings (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    interval_minutes integer NOT NULL CHECK (interval_minutes IN (0, 60, 360, 1440)),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 3 AND 500),
    set_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX fleet_check_settings_project ON fleet_check_settings (project_id, created_at DESC);
CREATE TRIGGER fleet_check_settings_append_only
    BEFORE UPDATE OR DELETE ON fleet_check_settings
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE fleet_check_runs (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    source text NOT NULL CHECK (char_length(source) BETWEEN 1 AND 40),
    summary jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX fleet_check_runs_project ON fleet_check_runs (project_id, created_at DESC);
CREATE TRIGGER fleet_check_runs_append_only
    BEFORE UPDATE OR DELETE ON fleet_check_runs
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON infra_observations, update_policies, update_runs, fleet_check_settings,
            fleet_check_runs TO rackloom_api;
    END IF;
    -- La faucheuse du worker lance les vérifications échues et ouvre les mises à jour automatiques
    -- (dépôt compris : trace de soumission).
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT, INSERT ON infra_observations, update_runs, fleet_check_runs TO rackloom_worker;
        GRANT SELECT ON update_policies, fleet_check_settings TO rackloom_worker;
        GRANT INSERT ON intake_traces, app_releases TO rackloom_worker;
    END IF;
END
$$;
