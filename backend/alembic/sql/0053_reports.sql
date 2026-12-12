-- ADR-0023, vague 5b : rapport hebdomadaire par projet (évolution 17) et qualité de l'IA (évolution 15).
-- Un rapport composé ne change plus (ajout seul) ; un abonnement se remplace par une nouvelle ligne.
CREATE TABLE weekly_reports (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    week_start date NOT NULL CHECK (extract(isodow FROM week_start) = 1),
    timezone text NOT NULL CHECK (timezone ~ '^[A-Za-z0-9_+\-/]+$' AND length(timezone) BETWEEN 1 AND 64),
    body jsonb NOT NULL,
    source text NOT NULL CHECK (source IN ('schedule', 'manual')),
    generated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, week_start)
);
CREATE TRIGGER weekly_reports_append_only
    BEFORE UPDATE OR DELETE ON weekly_reports
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE TABLE report_subscriptions (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id),
    project_id uuid NOT NULL REFERENCES projects(id),
    channel text NOT NULL CHECK (channel IN ('app', 'email')),
    enabled boolean NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX report_subscriptions_latest ON report_subscriptions (project_id, user_id, created_at DESC);
CREATE TRIGGER report_subscriptions_append_only
    BEFORE UPDATE OR DELETE ON report_subscriptions
    FOR EACH ROW EXECUTE FUNCTION rackloom_refuse_mutation();

CREATE INDEX coach_turns_created ON coach_turns (created_at);

ALTER TABLE notifications DROP CONSTRAINT IF EXISTS notifications_kind_check;
ALTER TABLE notifications ADD CONSTRAINT notifications_kind_check
    CHECK (kind IN ('itsm_ticket', 'change_update', 'job_update', 'weekly_report'));

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON weekly_reports, report_subscriptions TO rackloom_api;
    END IF;
    -- La faucheuse du worker compose les rapports échus et prévient les abonnés.
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT, INSERT ON weekly_reports TO rackloom_worker;
        GRANT SELECT ON report_subscriptions TO rackloom_worker;
        -- Le rapport compte les tours d'accompagnement et les décisions de la semaine.
        GRANT SELECT ON coach_turns, coach_feedback TO rackloom_worker;
    END IF;
END
$$;
