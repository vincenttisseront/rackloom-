-- ADR-0022, vague 5 : plan d'assemblage depuis une phrase (DP06) et import de rôles AWX (DP15, voie A).
-- Une proposition de l'assistant est consignée telle que le serveur l'a revalidée (ou refusée), jamais
-- appliquée : seul le plan publié par une personne fait foi, avec l'instantané qu'il remplace.
-- Un import AWX garde l'empreinte des fichiers lus, les constats et les choix de l'auteur, jamais le
-- contenu des fichiers ; le dossier rendu entre au catalogue par le dépôt, après revue.

CREATE TABLE assembly_proposals (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    sentence text NOT NULL CHECK (char_length(sentence) BETWEEN 1 AND 500),
    adapter text NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('ok', 'rejected', 'unavailable')),
    code text,
    elements jsonb NOT NULL,
    questions jsonb NOT NULL,
    simulated boolean NOT NULL,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX assembly_proposals_project ON assembly_proposals (project_id, created_at DESC);
CREATE TRIGGER assembly_proposals_append_only
    BEFORE UPDATE OR DELETE ON assembly_proposals
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE project_assembly_versions (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    version integer NOT NULL CHECK (version >= 1),
    digest text NOT NULL,
    plan jsonb NOT NULL,
    proposal_id uuid REFERENCES assembly_proposals(id),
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
CREATE TRIGGER project_assembly_versions_append_only
    BEFORE UPDATE OR DELETE ON project_assembly_versions
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE awx_imports (
    id uuid PRIMARY KEY,
    source text NOT NULL CHECK (source IN ('pasted', 'demo', 'awx')),
    label text NOT NULL CHECK (char_length(label) BETWEEN 1 AND 200),
    files jsonb NOT NULL,
    findings jsonb NOT NULL,
    choices jsonb NOT NULL,
    component text NOT NULL,
    dossier_digest text NOT NULL,
    blocked boolean NOT NULL,
    simulated boolean NOT NULL,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX awx_imports_created ON awx_imports (created_at DESC);
CREATE TRIGGER awx_imports_append_only
    BEFORE UPDATE OR DELETE ON awx_imports
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON assembly_proposals, project_assembly_versions, awx_imports TO rackloom_api;
    END IF;
END $$;
