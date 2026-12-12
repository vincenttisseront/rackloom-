-- ADR-0023, vague 4a : calendrier du projet, heure d'exécution demandée, rappels et récurrences.
-- Une heure demandée ne fait que retarder le premier job d'écriture créé à l'approbation ; elle ne
-- bouge plus une fois la demande approuvée. Une récurrence ouvre, à chaque échéance, une demande en
-- brouillon au nom de la personne qui la porte ; l'approbation reste humaine.

CREATE TABLE change_schedules (
    id uuid PRIMARY KEY,
    change_id uuid NOT NULL REFERENCES changes(id),
    project_id uuid NOT NULL REFERENCES projects(id),
    not_before timestamptz,
    remind_minutes integer NOT NULL DEFAULT 60 CHECK (remind_minutes IN (0, 15, 60, 240, 1440)),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 3 AND 300),
    set_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX change_schedules_change ON change_schedules (change_id, created_at DESC);
CREATE TRIGGER change_schedules_append_only
    BEFORE UPDATE OR DELETE ON change_schedules
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE recurring_plans (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    environment_id uuid NOT NULL REFERENCES environments(id),
    deployment_id uuid NOT NULL REFERENCES deployments(id),
    kind text NOT NULL CHECK (kind IN ('patch')),
    cadence text NOT NULL CHECK (cadence IN ('weekly', 'monthly')),
    weekday integer NOT NULL CHECK (weekday BETWEEN 0 AND 6),
    week_of_month integer CHECK (week_of_month BETWEEN 1 AND 4),
    time_local time NOT NULL,
    timezone text NOT NULL,
    title text NOT NULL CHECK (char_length(btrim(title)) BETWEEN 1 AND 120),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 3 AND 500),
    owner_id uuid NOT NULL REFERENCES users(id),
    next_due_at timestamptz NOT NULL,
    last_run_at timestamptz,
    paused_at timestamptz,
    paused_by uuid REFERENCES users(id),
    revoked_at timestamptz,
    revoked_by uuid REFERENCES users(id),
    state_reason text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((cadence = 'monthly') = (week_of_month IS NOT NULL))
);
CREATE INDEX recurring_plans_due ON recurring_plans (next_due_at) WHERE revoked_at IS NULL AND paused_at IS NULL;
CREATE INDEX recurring_plans_project ON recurring_plans (project_id, created_at DESC);

CREATE TABLE recurring_runs (
    id uuid PRIMARY KEY,
    plan_id uuid NOT NULL REFERENCES recurring_plans(id),
    project_id uuid NOT NULL REFERENCES projects(id),
    due_at timestamptz NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('opened', 'skipped', 'failed')),
    reason text NOT NULL CHECK (char_length(reason) BETWEEN 1 AND 500),
    change_id uuid REFERENCES changes(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX recurring_runs_plan ON recurring_runs (plan_id, due_at DESC);
CREATE TRIGGER recurring_runs_append_only
    BEFORE UPDATE OR DELETE ON recurring_runs
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON change_schedules, recurring_runs TO rackloom_api;
        GRANT SELECT, INSERT, UPDATE ON recurring_plans TO rackloom_api;
    END IF;
    -- La faucheuse du worker envoie les rappels et ouvre les demandes des récurrences échues.
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON change_schedules TO rackloom_worker;
        GRANT SELECT, UPDATE ON recurring_plans TO rackloom_worker;
        GRANT SELECT, INSERT ON recurring_runs TO rackloom_worker;
    END IF;
END
$$;
