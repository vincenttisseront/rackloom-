-- ADR-0022, vague 4 : pipeline CI sans secret long (DP13) et porte de qualité (DP16).
-- Un émetteur OIDC de CI est déclaré par l'administrateur (clés publiques seulement, versions
-- immuables). Un projet déclare quels dépôts et quelles branches peuvent proposer quelles
-- applications dans quels environnements. Le jeton OIDC de la CI est échangé contre une session
-- courte et étroite ; la CI propose, un humain approuve. Les verdicts d'analyse sont ajoutés
-- seulement et lus par la règle d'admission R150 au démarrage du job.

CREATE TABLE ci_issuers (
    id uuid PRIMARY KEY,
    slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z][a-z0-9-]{1,30}$'),
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE ci_issuer_versions (
    id uuid PRIMARY KEY,
    issuer_id uuid NOT NULL REFERENCES ci_issuers(id),
    version integer NOT NULL CHECK (version >= 1),
    digest text NOT NULL,
    definition jsonb NOT NULL,
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 500),
    previous_version integer,
    previous_digest text,
    snapshot jsonb,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (issuer_id, version),
    CHECK ((version = 1) = (previous_version IS NULL))
);
CREATE TRIGGER ci_issuer_versions_append_only
    BEFORE UPDATE OR DELETE ON ci_issuer_versions
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE project_ci_versions (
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
CREATE TRIGGER project_ci_versions_append_only
    BEFORE UPDATE OR DELETE ON project_ci_versions
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

-- Sessions courtes nées d'un échange OIDC : jeton haché, portée figée, jti à usage unique.
CREATE TABLE ci_sessions (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    ci_version integer NOT NULL,
    issuer_id uuid NOT NULL REFERENCES ci_issuers(id),
    user_id uuid NOT NULL REFERENCES users(id),
    token_hash text NOT NULL UNIQUE,
    jti_hash text NOT NULL UNIQUE,
    repository text NOT NULL,
    ref text NOT NULL,
    sha text,
    workflow text,
    environments text[] NOT NULL,
    apps text[] NOT NULL,
    deliveries integer NOT NULL DEFAULT 0,
    expires_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ci_sessions_project ON ci_sessions (project_id, created_at DESC);

-- Journal des échanges (acceptés ou refusés) : valeurs non fiables tronquées, jamais le jeton.
CREATE TABLE ci_attempts (
    id uuid PRIMARY KEY,
    project_id uuid REFERENCES projects(id),
    issuer_slug text,
    repository text,
    ref text,
    outcome text NOT NULL CHECK (outcome IN ('accepted', 'refused')),
    code text NOT NULL,
    session_id uuid REFERENCES ci_sessions(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ci_attempts_project ON ci_attempts (project_id, created_at DESC);
CREATE TRIGGER ci_attempts_append_only
    BEFORE UPDATE OR DELETE ON ci_attempts
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE quality_sources (
    id uuid PRIMARY KEY,
    slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z][a-z0-9-]{1,30}$'),
    title text NOT NULL,
    token_hash text NOT NULL UNIQUE,
    simulated boolean NOT NULL DEFAULT false,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz,
    revoked_by uuid REFERENCES users(id)
);

CREATE TABLE quality_verdicts (
    id uuid PRIMARY KEY,
    source_id uuid NOT NULL REFERENCES quality_sources(id),
    repository text NOT NULL,
    digest text NOT NULL CHECK (digest ~ '^sha256:[0-9a-f]{64}$'),
    verdict text NOT NULL CHECK (verdict IN ('pass', 'warn', 'fail')),
    counts jsonb NOT NULL,
    report_ref text,
    scanned_at timestamptz NOT NULL,
    received_at timestamptz NOT NULL DEFAULT now(),
    simulated boolean NOT NULL DEFAULT false
);
CREATE INDEX quality_verdicts_digest ON quality_verdicts (digest, received_at DESC);
CREATE TRIGGER quality_verdicts_append_only
    BEFORE UPDATE OR DELETE ON quality_verdicts
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON ci_issuers, ci_issuer_versions, project_ci_versions, ci_attempts TO rackloom_api;
        GRANT SELECT, INSERT, UPDATE ON ci_sessions TO rackloom_api;
        GRANT SELECT, INSERT, UPDATE ON quality_sources TO rackloom_api;
        GRANT SELECT, INSERT ON quality_verdicts TO rackloom_api;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON quality_sources, quality_verdicts TO rackloom_worker;
    END IF;
END $$;
