-- ADR-0024 : découverte automatique des conteneurs Docker et des pods Kubernetes par SSH, en lecture seule.
-- Un compte `rackloom-discover` sur chaque Linux, sans mot de passe ni clé fixe : il n'accepte qu'un
-- certificat court signé par la CA de découverte (purpose 'discovery'), et sa connexion est forcée sur un
-- script de lecture. Les connexions sortent par le relais (endpoint approuvé `ssh`, port 22). Les clés d'hôte
-- relevées sont confirmées par un administrateur avant toute connexion authentifiée (invariant 25).

ALTER TABLE approved_endpoints DROP CONSTRAINT IF EXISTS approved_endpoints_scheme_check;
ALTER TABLE approved_endpoints ADD CONSTRAINT approved_endpoints_scheme_check
    CHECK (scheme IN ('https', 'http', 'ldaps', 'smtp', 'ssh'));

ALTER TABLE ssh_cas DROP CONSTRAINT IF EXISTS ssh_cas_purpose_check;
ALTER TABLE ssh_cas ADD CONSTRAINT ssh_cas_purpose_check CHECK (purpose IN ('lab', 'appliance', 'discovery'));
CREATE UNIQUE INDEX ssh_cas_one_active_discovery ON ssh_cas (purpose) WHERE active AND purpose = 'discovery';

ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_kind_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_kind_check
    CHECK (kind IN ('inventory_refresh', 'preflight', 'tf_plan', 'tf_apply', 'tf_state_read',
                    'guest_ready', 'ansible_configure', 'verify', 'reconcile', 'drift_scan',
                    'vm_restore', 'service_restart', 'lease_retire', 'tf_import',
                    'host_patch', 'patch_check', 'compliance_scan', 'rudder_import',
                    'directory_sync', 'app_deploy', 'access_apply', 'app_observe', 'infra_observe',
                    'discovery_run'));

CREATE TABLE discovery_settings (
    id smallint PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    interval_minutes integer NOT NULL DEFAULT 60 CHECK (interval_minutes IN (0, 15, 30, 60, 120, 240, 720, 1440)),
    include_vcenter_linux boolean NOT NULL DEFAULT true,
    updated_by uuid REFERENCES users(id),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE discovery_targets (
    id uuid PRIMARY KEY,
    address text NOT NULL UNIQUE CHECK (address ~ '^[A-Za-z0-9][A-Za-z0-9.-]{0,252}$'),
    port integer NOT NULL DEFAULT 22 CHECK (port BETWEEN 1 AND 65535),
    name text NOT NULL CHECK (char_length(btrim(name)) BETWEEN 1 AND 120),
    source text NOT NULL CHECK (source IN ('vcenter', 'manual')),
    vm_stable_id text CHECK (vm_stable_id IS NULL OR char_length(vm_stable_id) <= 120),
    guest_os text CHECK (guest_os IS NULL OR char_length(guest_os) <= 200),
    enabled boolean NOT NULL DEFAULT true,
    status text NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'key_to_confirm', 'key_changed', 'ready', 'ok',
        'not_installed', 'unreachable', 'refused', 'error')),
    status_detail text CHECK (status_detail IS NULL OR char_length(status_detail) <= 500),
    seen_key text CHECK (seen_key IS NULL OR char_length(seen_key) <= 1000),
    seen_fingerprint text CHECK (seen_fingerprint IS NULL OR char_length(seen_fingerprint) <= 80),
    seen_at timestamptz,
    key_confirmed_by uuid REFERENCES users(id),
    key_confirmed_at timestamptz,
    hostname text CHECK (hostname IS NULL OR char_length(hostname) <= 120),
    docker jsonb,
    kubernetes jsonb,
    last_run_at timestamptz,
    last_ok_at timestamptz,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE discovery_runs (
    id uuid PRIMARY KEY,
    job_id uuid REFERENCES jobs(id),
    mode text NOT NULL CHECK (mode IN ('cycle', 'test')),
    scheduled boolean NOT NULL DEFAULT false,
    targets integer NOT NULL DEFAULT 0,
    ok integer NOT NULL DEFAULT 0,
    failed integer NOT NULL DEFAULT 0,
    keys_seen integer NOT NULL DEFAULT 0,
    summary jsonb NOT NULL DEFAULT '{}'::jsonb,
    finished_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX discovery_runs_recent ON discovery_runs (finished_at DESC);

-- État courant : seule la dernière lecture réussie d'une machine est conservée (remplacée à chaque lecture).
CREATE TABLE discovered_workloads (
    id uuid PRIMARY KEY,
    target_id uuid NOT NULL REFERENCES discovery_targets(id) ON DELETE CASCADE,
    run_id uuid REFERENCES discovery_runs(id),
    runtime text NOT NULL CHECK (runtime IN ('docker', 'kubernetes')),
    namespace text CHECK (namespace IS NULL OR char_length(namespace) <= 253),
    name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 253),
    image text CHECK (image IS NULL OR char_length(image) <= 500),
    image_digest text CHECK (image_digest IS NULL OR char_length(image_digest) <= 500),
    state text NOT NULL CHECK (char_length(state) BETWEEN 1 AND 40),
    status_text text CHECK (status_text IS NULL OR char_length(status_text) <= 200),
    restarts integer,
    health text CHECK (health IS NULL OR char_length(health) <= 40),
    ports text CHECK (ports IS NULL OR char_length(ports) <= 500),
    owner text CHECK (owner IS NULL OR char_length(owner) <= 300),
    node text CHECK (node IS NULL OR char_length(node) <= 253),
    compose_project text CHECK (compose_project IS NULL OR char_length(compose_project) <= 200),
    compose_service text CHECK (compose_service IS NULL OR char_length(compose_service) <= 200),
    observed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX discovered_workloads_target ON discovered_workloads (target_id, runtime, name);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT, UPDATE ON discovery_settings TO rackloom_api;
        GRANT SELECT, INSERT, UPDATE, DELETE ON discovery_targets TO rackloom_api;
        GRANT SELECT ON discovery_runs TO rackloom_api;
        GRANT SELECT, DELETE ON discovered_workloads TO rackloom_api;
        GRANT DELETE ON approved_endpoints TO rackloom_api;
    END IF;
    -- Le worker relit les machines du vCenter, écrit les résultats et inscrit les endpoints `ssh` des machines
    -- retenues par la règle de l'administrateur.
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON discovery_settings TO rackloom_worker;
        GRANT SELECT, INSERT, UPDATE ON discovery_targets, discovery_runs TO rackloom_worker;
        GRANT SELECT, INSERT, DELETE ON discovered_workloads TO rackloom_worker;
    END IF;
END
$$;
