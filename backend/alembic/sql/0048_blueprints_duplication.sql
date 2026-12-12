-- ADR-0023, vague 2 : modèles de projets prêts à l'emploi, parcours guidé depuis une phrase ou un modèle,
-- duplication vers un autre environnement.
-- Un modèle publié est immuable (catalog/blueprints) ; l'utiliser ne crée rien : il préremplit le plan
-- d'assemblage, la fiche et l'application, que la personne relit et publie. Chaque utilisation est consignée.
-- Une duplication ouvre des demandes ordinaires (nouvelle résolution pour l'environnement cible,
-- approbation habituelle) ; elle est consignée avec ce qui a été créé ou refusé, élément par élément.

CREATE TABLE blueprints (
    id uuid PRIMARY KEY,
    slug text NOT NULL CHECK (slug ~ '^[a-z][a-z0-9-]{1,40}$'),
    version text NOT NULL CHECK (version ~ '^[0-9]+\.[0-9]+\.[0-9]+$'),
    title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 80),
    digest text NOT NULL,
    body jsonb NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (slug, version)
);
CREATE TRIGGER blueprints_append_only
    BEFORE UPDATE OR DELETE ON blueprints
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE blueprint_uses (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    blueprint_id uuid NOT NULL REFERENCES blueprints(id),
    name text NOT NULL,
    environment text NOT NULL,
    context jsonb NOT NULL,
    app jsonb NOT NULL,
    elements jsonb NOT NULL,
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX blueprint_uses_project ON blueprint_uses (project_id, created_at DESC);
CREATE TRIGGER blueprint_uses_append_only
    BEFORE UPDATE OR DELETE ON blueprint_uses
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE env_duplications (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    source_environment_id uuid NOT NULL REFERENCES environments(id),
    target_environment_id uuid NOT NULL REFERENCES environments(id),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 500),
    items jsonb NOT NULL,
    results jsonb NOT NULL,
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (source_environment_id <> target_environment_id)
);
CREATE INDEX env_duplications_project ON env_duplications (project_id, created_at DESC);
CREATE TRIGGER env_duplications_append_only
    BEFORE UPDATE OR DELETE ON env_duplications
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON blueprints, blueprint_uses, env_duplications TO rackloom_api;
    END IF;
END
$$;
