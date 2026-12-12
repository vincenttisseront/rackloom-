-- ADR-0023, vague 6b : rotation guidée des secrets (évolution 20).
-- Un secret de projet (application, compte de service) change de valeur par versions : la dernière version
-- sert aux nouvelles livraisons, ce qui est en service garde la version figée sur sa livraison jusqu'à ce
-- qu'une demande ordinaire, approuvée, la remplace. Jamais de bascule silencieuse (invariants 3, 9, 16).
CREATE TABLE project_secret_versions (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    kind text NOT NULL CHECK (kind IN ('app', 'service_account')),
    owner text NOT NULL CHECK (owner ~ '^[a-z0-9][a-z0-9_-]{0,62}$'),
    name text NOT NULL CHECK (name ~ '^[A-Za-z0-9_]{1,64}$'),
    ref text NOT NULL UNIQUE CHECK (ref LIKE 'secret://projects/%'),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 500),
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX project_secret_versions_latest ON project_secret_versions (project_id, kind, owner, name, created_at DESC);
CREATE TRIGGER project_secret_versions_append_only
    BEFORE UPDATE OR DELETE ON project_secret_versions
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

-- Version des secrets figée sur chaque livraison ou pose d'accès ({nom: id de version | "initial"}).
ALTER TABLE app_releases ADD COLUMN secret_versions jsonb;
ALTER TABLE access_applies ADD COLUMN secret_versions jsonb;

-- Retrait d'une ancienne valeur : le chiffré est effacé, la trace reste (ajout seul).
CREATE TABLE secret_retirements (
    id uuid PRIMARY KEY,
    ref text NOT NULL UNIQUE CHECK (ref LIKE 'secret://%'),
    project_id uuid REFERENCES projects(id),
    retired_by uuid NOT NULL REFERENCES users(id),
    retired_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER secret_retirements_append_only
    BEFORE UPDATE OR DELETE ON secret_retirements
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

-- Âge maximal avant renouvellement, pour la plateforme (project_id NULL) ou un projet (ajout seul).
CREATE TABLE secret_policies (
    id uuid PRIMARY KEY,
    project_id uuid REFERENCES projects(id),
    max_age_days integer NOT NULL CHECK (max_age_days IN (30, 60, 90, 180, 365)),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 500),
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX secret_policies_latest ON secret_policies (project_id, created_at DESC);
CREATE TRIGGER secret_policies_append_only
    BEFORE UPDATE OR DELETE ON secret_policies
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

-- Identifiants de connecteurs (F43) : retour à l'ancienne valeur tant qu'elle n'est pas retirée.
ALTER TABLE connector_credential_rotations DROP CONSTRAINT IF EXISTS connector_credential_rotations_status_check;
ALTER TABLE connector_credential_rotations ADD CONSTRAINT connector_credential_rotations_status_check
    CHECK (status IN ('proposed', 'validated', 'cutover', 'failed', 'retired', 'cancelled', 'reverted'));
ALTER TABLE connector_credential_rotations DROP CONSTRAINT IF EXISTS connector_credential_rotations_status_check1;
ALTER TABLE connector_credential_rotations ADD COLUMN reverted_at timestamptz;

-- Rappels : notification dédiée et catégorie de diffusion « secrets ».
ALTER TABLE notifications DROP CONSTRAINT IF EXISTS notifications_kind_check;
ALTER TABLE notifications ADD CONSTRAINT notifications_kind_check
    CHECK (kind IN ('itsm_ticket', 'change_update', 'job_update', 'weekly_report', 'secret_rotation'));
ALTER TABLE notification_routes DROP CONSTRAINT IF EXISTS notification_routes_categories_check;
ALTER TABLE notification_routes ADD CONSTRAINT notification_routes_categories_check
    CHECK (cardinality(categories) >= 1 AND categories <@
        ARRAY['approvals', 'failures', 'successes', 'calendar', 'fleet', 'reports', 'secrets']::text[]);
ALTER TABLE channel_deliveries DROP CONSTRAINT IF EXISTS channel_deliveries_category_check;
ALTER TABLE channel_deliveries ADD CONSTRAINT channel_deliveries_category_check
    CHECK (category IN ('approvals', 'failures', 'successes', 'calendar', 'fleet', 'reports', 'secrets', 'test'));
ALTER TABLE email_preferences DROP CONSTRAINT IF EXISTS email_preferences_categories_check;
ALTER TABLE email_preferences ADD CONSTRAINT email_preferences_categories_check
    CHECK (categories <@ ARRAY['approvals', 'failures', 'successes', 'calendar', 'fleet', 'secrets']::text[]);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON project_secret_versions, secret_retirements, secret_policies TO rackloom_api;
    END IF;
    -- La faucheuse lit les âges et prévient ; elle n'écrit aucun secret.
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON project_secret_versions, secret_retirements, secret_policies TO rackloom_worker;
    END IF;
END
$$;
