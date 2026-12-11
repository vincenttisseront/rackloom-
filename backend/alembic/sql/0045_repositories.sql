-- ADR-0022, vague 4b : lecture du dépôt (DP03) et dépôts GitHub standardisés (DP14).
-- Une lecture de dépôt garde l'empreinte des fichiers lus et les faits extraits par des analyseurs
-- déterministes, jamais le contenu des fichiers ni la valeur d'une variable. Les gabarits de dépôt
-- sont des versions immuables du catalogue ; les organisations GitHub autorisées et le dossier de
-- dépôts d'un projet sont des déclarations versionnées, chacune avec l'instantané qu'elle remplace.

CREATE TABLE repo_profiles (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    source text NOT NULL CHECK (source IN ('pasted', 'demo', 'github')),
    label text NOT NULL CHECK (char_length(label) BETWEEN 1 AND 200),
    files jsonb NOT NULL,
    facts jsonb NOT NULL,
    digest text NOT NULL,
    simulated boolean NOT NULL,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX repo_profiles_project ON repo_profiles (project_id, created_at DESC);
CREATE TRIGGER repo_profiles_append_only
    BEFORE UPDATE OR DELETE ON repo_profiles
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE repo_templates (
    id uuid PRIMARY KEY,
    slug text NOT NULL,
    version text NOT NULL,
    title text NOT NULL,
    body jsonb NOT NULL,
    digest text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (slug, version)
);
CREATE TRIGGER repo_templates_append_only
    BEFORE UPDATE OR DELETE ON repo_templates
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE github_settings_versions (
    id uuid PRIMARY KEY,
    version integer NOT NULL UNIQUE CHECK (version >= 1),
    digest text NOT NULL,
    settings jsonb NOT NULL,
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 500),
    previous_version integer,
    previous_digest text,
    snapshot jsonb,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((version = 1) = (previous_version IS NULL))
);
CREATE TRIGGER github_settings_versions_append_only
    BEFORE UPDATE OR DELETE ON github_settings_versions
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE project_repo_versions (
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
CREATE TRIGGER project_repo_versions_append_only
    BEFORE UPDATE OR DELETE ON project_repo_versions
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON repo_profiles, repo_templates, github_settings_versions, project_repo_versions
            TO rackloom_api;
    END IF;
END $$;
