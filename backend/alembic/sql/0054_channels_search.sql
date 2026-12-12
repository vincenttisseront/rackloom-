-- ADR-0023, vague 6a : notifications vers Teams, Slack et l'e-mail (évolution 19), recherche globale (18).
-- Un canal est un connecteur (mode réel ou simulé : le profil production refuse le simulé) ; sa destination
-- est un endpoint approuvé du relais de sortie (SMTP passe par un tunnel CONNECT).
ALTER TABLE approved_endpoints DROP CONSTRAINT IF EXISTS approved_endpoints_scheme_check;
ALTER TABLE approved_endpoints ADD CONSTRAINT approved_endpoints_scheme_check
    CHECK (scheme IN ('https', 'http', 'ldaps', 'smtp'));

CREATE TABLE notification_channels (
    id uuid PRIMARY KEY,
    connector_id uuid NOT NULL UNIQUE REFERENCES connectors(id),
    slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z][a-z0-9-]{1,40}$'),
    kind text NOT NULL CHECK (kind IN ('teams', 'slack', 'email')),
    title text NOT NULL CHECK (char_length(btrim(title)) BETWEEN 1 AND 120),
    enabled boolean NOT NULL DEFAULT true,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE notification_routes (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    channel_id uuid NOT NULL REFERENCES notification_channels(id),
    categories text[] NOT NULL CHECK (cardinality(categories) >= 1 AND categories <@
        ARRAY['approvals', 'failures', 'successes', 'calendar', 'fleet', 'reports']::text[]),
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz,
    revoked_by uuid REFERENCES users(id),
    CHECK ((revoked_at IS NULL) = (revoked_by IS NULL))
);
CREATE UNIQUE INDEX notification_routes_active ON notification_routes (project_id, channel_id)
    WHERE revoked_at IS NULL;

-- Choix personnel d'envoi par e-mail (ajout seul : la dernière ligne fait foi).
CREATE TABLE email_preferences (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id),
    categories text[] NOT NULL CHECK (categories <@
        ARRAY['approvals', 'failures', 'successes', 'calendar', 'fleet']::text[]),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX email_preferences_latest ON email_preferences (user_id, created_at DESC);
CREATE TRIGGER email_preferences_append_only
    BEFORE UPDATE OR DELETE ON email_preferences
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE channel_deliveries (
    id uuid PRIMARY KEY,
    channel_id uuid NOT NULL REFERENCES notification_channels(id),
    project_id uuid REFERENCES projects(id),
    user_id uuid REFERENCES users(id),
    event_id bigint REFERENCES events(id),
    category text NOT NULL CHECK (category IN ('approvals', 'failures', 'successes', 'calendar', 'fleet',
                                               'reports', 'test')),
    dedupe_key text NOT NULL CHECK (char_length(dedupe_key) BETWEEN 1 AND 200),
    payload jsonb NOT NULL,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'sending', 'delivered', 'simulated', 'failed', 'abandoned')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    last_error text CHECK (last_error IS NULL OR char_length(last_error) <= 300),
    created_at timestamptz NOT NULL DEFAULT now(),
    delivered_at timestamptz,
    UNIQUE (channel_id, dedupe_key)
);
CREATE INDEX channel_deliveries_due ON channel_deliveries (next_attempt_at) WHERE status IN ('pending', 'sending');
CREATE INDEX channel_deliveries_project ON channel_deliveries (project_id, created_at DESC);

-- Curseur du journal : on part de l'événement le plus récent, l'historique n'est pas rejoué.
CREATE TABLE channel_cursor (
    id smallint PRIMARY KEY CHECK (id = 1),
    last_event_id bigint NOT NULL DEFAULT 0,
    updated_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO channel_cursor (id, last_event_id) SELECT 1, COALESCE(max(id), 0) FROM events;

-- Recherche : par projet visible (index existants) ; aucune extension requise.
CREATE INDEX IF NOT EXISTS hosts_project ON hosts (project_id);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT, UPDATE ON notification_channels, notification_routes TO rackloom_api;
        GRANT SELECT, INSERT ON email_preferences, channel_deliveries TO rackloom_api;
        GRANT SELECT ON channel_cursor TO rackloom_api;
    END IF;
    -- La faucheuse du worker prépare et expédie les messages ; elle lit le secret scellé du canal.
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON notification_channels, notification_routes, email_preferences TO rackloom_worker;
        GRANT SELECT, INSERT, UPDATE ON channel_deliveries, channel_cursor TO rackloom_worker;
    END IF;
END
$$;
