-- ADR-0023, vague 3 : simulation à blanc, retour arrière en un clic, ordre déduit des dépendances.
-- Une simulation ne crée ni demande, ni révision, ni job, ni réservation : seule sa trace est consignée
-- (résultat, étape bloquante, codes), pour l'historique du projet et les statistiques de la vague 5.
-- Un retour arrière ouvre une demande ordinaire (livraison N-1 d'une application, ou besoin précédent
-- d'une machine recalculé par le résolveur), qui suit le dépôt, le plan et l'approbation habituels.

ALTER TABLE request_versions DROP CONSTRAINT request_versions_source_check;
ALTER TABLE request_versions ADD CONSTRAINT request_versions_source_check
    CHECK (source IN ('webui', 'chat', 'api', 'ci', 'duplicate', 'rollback'));

CREATE TABLE dry_runs (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    environment_id uuid REFERENCES environments(id),
    change_id uuid REFERENCES changes(id),
    subject text NOT NULL CHECK (subject IN ('need', 'change')),
    outcome text NOT NULL CHECK (outcome IN ('pass', 'blocked', 'incomplete')),
    blocked_at text CHECK (blocked_at IS NULL OR char_length(blocked_at) BETWEEN 1 AND 40),
    codes jsonb NOT NULL DEFAULT '[]'::jsonb,
    digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX dry_runs_project ON dry_runs (project_id, created_at DESC);
CREATE TRIGGER dry_runs_append_only
    BEFORE UPDATE OR DELETE ON dry_runs
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE rollbacks (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    environment_id uuid NOT NULL REFERENCES environments(id),
    kind text NOT NULL CHECK (kind IN ('app', 'vm')),
    subject text NOT NULL CHECK (char_length(subject) BETWEEN 1 AND 200),
    from_ref text NOT NULL CHECK (char_length(from_ref) BETWEEN 1 AND 80),
    to_ref text NOT NULL CHECK (char_length(to_ref) BETWEEN 1 AND 80),
    change_id uuid NOT NULL REFERENCES changes(id),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 500),
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX rollbacks_project ON rollbacks (project_id, created_at DESC);
CREATE TRIGGER rollbacks_append_only
    BEFORE UPDATE OR DELETE ON rollbacks
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON dry_runs, rollbacks TO rackloom_api;
    END IF;
END
$$;
