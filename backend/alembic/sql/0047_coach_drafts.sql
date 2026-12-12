-- ADR-0023, vague 1 : accompagnement IA des étapes de chaque assistant, brouillons repris sur n'importe
-- quel appareil, validation en direct (sans table).
-- Un tour d'accompagnement est consigné tel que le serveur l'a revalidé (ou refusé), jamais appliqué :
-- seule la publication de l'assistant fait foi. La décision de la personne sur chaque suggestion
-- (appliquée, écartée) est consignée à part, en ajout seul.
-- Un brouillon appartient à une seule personne, ne contient aucun secret et peut être remplacé ou supprimé.

-- Nouvelle cible de suite : l'accompagnement des étapes (catalog/prompts/accompagnement-etapes).
ALTER TABLE prompt_suites DROP CONSTRAINT prompt_suites_target_check;
ALTER TABLE prompt_suites ADD CONSTRAINT prompt_suites_target_check
    CHECK (target IN ('project_context', 'need', 'wizard_coach'));

CREATE TABLE coach_turns (
    id uuid PRIMARY KEY,
    wizard text NOT NULL CHECK (char_length(wizard) BETWEEN 1 AND 40),
    step text NOT NULL CHECK (char_length(step) BETWEEN 1 AND 40),
    project_id uuid REFERENCES projects(id),
    adapter text NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('ok', 'rejected', 'unavailable')),
    code text,
    simulated boolean NOT NULL,
    suite_slug text,
    suite_version text,
    input jsonb NOT NULL,
    tips jsonb NOT NULL,
    questions jsonb NOT NULL,
    suggestions jsonb NOT NULL,
    checks jsonb NOT NULL,
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX coach_turns_wizard ON coach_turns (wizard, created_by, created_at DESC);
CREATE INDEX coach_turns_project ON coach_turns (project_id, created_at DESC);
CREATE TRIGGER coach_turns_append_only
    BEFORE UPDATE OR DELETE ON coach_turns
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE coach_feedback (
    id uuid PRIMARY KEY,
    turn_id uuid NOT NULL REFERENCES coach_turns(id),
    suggestion_index integer NOT NULL CHECK (suggestion_index >= 0),
    field text NOT NULL,
    decision text NOT NULL CHECK (decision IN ('applied', 'dismissed')),
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (turn_id, suggestion_index)
);
CREATE TRIGGER coach_feedback_append_only
    BEFORE UPDATE OR DELETE ON coach_feedback
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE wizard_drafts (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id),
    wizard text NOT NULL CHECK (char_length(wizard) BETWEEN 1 AND 40),
    project_id uuid REFERENCES projects(id),
    key text NOT NULL CHECK (char_length(key) BETWEEN 1 AND 80),
    step integer NOT NULL CHECK (step BETWEEN 0 AND 20),
    title text,
    device text,
    data jsonb NOT NULL,
    revision integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE NULLS NOT DISTINCT (user_id, wizard, project_id, key)
);
CREATE INDEX wizard_drafts_user ON wizard_drafts (user_id, updated_at DESC);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON coach_turns, coach_feedback TO rackloom_api;
        GRANT SELECT, INSERT, UPDATE, DELETE ON wizard_drafts TO rackloom_api;
    END IF;
END $$;
