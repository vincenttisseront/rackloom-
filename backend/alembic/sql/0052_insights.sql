-- ADR-0023, vague 5a : tableau de bord, délais de bout en bout, capacité et coût (lecture seule).
-- Les délais se calculent sur l'historique des états : index par état d'arrivée et date.
CREATE INDEX IF NOT EXISTS state_transitions_to_state_at ON state_transitions (to_state, at);
CREATE INDEX IF NOT EXISTS deployments_active_created ON deployments (created_at) WHERE status = 'active';
