-- ADR-0017 : source des comptes (SSO OIDC ou annuaire LDAPS), job directory_sync du worker.
-- Le mot de passe du compte de service de l'annuaire est scellé (ADR-0007) : aucune colonne ici.

CREATE TABLE identity_source_settings (
    id smallint PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    source text NOT NULL DEFAULT 'sso' CHECK (source IN ('sso', 'ldaps')),
    updated_at timestamptz NOT NULL DEFAULT now(),
    updated_by uuid REFERENCES users(id)
);
INSERT INTO identity_source_settings (id) VALUES (1) ON CONFLICT DO NOTHING;

-- Provenance du compte : création manuelle, première connexion SSO, annuaire, SCIM.
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS provisioned_by text NOT NULL DEFAULT 'local'
        CHECK (provisioned_by IN ('local', 'sso', 'ldap', 'scim'));
UPDATE users SET provisioned_by = 'scim'
    WHERE provisioned_by = 'local' AND id IN (SELECT user_id FROM scim_sync_events WHERE operation = 'create');
UPDATE users SET provisioned_by = 'sso'
    WHERE provisioned_by = 'local' AND id IN (SELECT user_id FROM role_bindings WHERE binding_source = 'oidc');

ALTER TABLE role_bindings DROP CONSTRAINT IF EXISTS role_bindings_binding_source_check;
ALTER TABLE role_bindings ADD CONSTRAINT role_bindings_binding_source_check
    CHECK (binding_source IN ('manual', 'oidc', 'ldap'));
CREATE INDEX role_bindings_ldap ON role_bindings (user_id)
    WHERE revoked_at IS NULL AND binding_source = 'ldap';

ALTER TABLE approved_endpoints DROP CONSTRAINT IF EXISTS approved_endpoints_scheme_check;
ALTER TABLE approved_endpoints ADD CONSTRAINT approved_endpoints_scheme_check
    CHECK (scheme IN ('https', 'http', 'ldaps'));

ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_kind_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_kind_check
    CHECK (kind IN ('inventory_refresh', 'preflight', 'tf_plan', 'tf_apply', 'tf_state_read',
                    'guest_ready', 'ansible_configure', 'verify', 'reconcile', 'drift_scan',
                    'vm_restore', 'service_restart', 'lease_retire', 'tf_import',
                    'host_patch', 'patch_check', 'compliance_scan', 'rudder_import',
                    'directory_sync'));

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT, UPDATE ON identity_source_settings TO rackloom_api;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON identity_source_settings TO rackloom_worker;
    END IF;
END $$;
