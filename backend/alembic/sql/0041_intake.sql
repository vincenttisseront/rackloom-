-- ADR-0022 : cadrage des projets. Fiche de contexte versionnée (instantané avant modification),
-- suites de prompts versionnées et traces de cadrage liées aux demandes. Trois tables en ajout seul.

CREATE TABLE project_context_versions (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    version integer NOT NULL CHECK (version >= 1),
    digest text NOT NULL,
    context jsonb NOT NULL,
    reason text NOT NULL,
    -- Instantané de l'état remplacé, figé avant la modification (comparaison avant / après).
    previous_version integer,
    previous_digest text,
    snapshot jsonb,
    suite_slug text,
    suite_version text,
    suite_digest text,
    restored_from integer,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, version),
    CHECK ((version = 1) = (previous_version IS NULL))
);
CREATE INDEX project_context_versions_current ON project_context_versions (project_id, version DESC);
CREATE TRIGGER project_context_versions_append_only
    BEFORE UPDATE OR DELETE ON project_context_versions
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE prompt_suites (
    id uuid PRIMARY KEY,
    slug text NOT NULL,
    version text NOT NULL,
    target text NOT NULL CHECK (target IN ('project_context', 'need')),
    title text NOT NULL,
    digest text NOT NULL,
    body jsonb NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (slug, version)
);
CREATE TRIGGER prompt_suites_append_only
    BEFORE UPDATE OR DELETE ON prompt_suites
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE intake_traces (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    change_id uuid REFERENCES changes(id),
    kind text NOT NULL CHECK (kind IN ('submission')),
    context_version integer,
    context_digest text,
    suite_slug text,
    suite_version text,
    suite_digest text,
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX intake_traces_change ON intake_traces (change_id, created_at);
CREATE TRIGGER intake_traces_append_only
    BEFORE UPDATE OR DELETE ON intake_traces
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON project_context_versions, prompt_suites, intake_traces TO rackloom_api;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON project_context_versions, prompt_suites, intake_traces TO rackloom_worker;
    END IF;
END $$;
