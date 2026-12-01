-- ADR-0015 : jeton d'accès de l'Ollama externe placé derrière un proxy (en-tête Authorization: Bearer).
-- Chiffré par l'API avec la clé `model-token` (hors base) ; table à part pour qu'aucune lecture
-- générique des connecteurs (SELECT *) n'emporte le chiffré.

CREATE TABLE model_tokens (
    connector_id uuid PRIMARY KEY REFERENCES connectors(id) ON DELETE CASCADE,
    token_enc bytea NOT NULL CHECK (substring(token_enc FROM 1 FOR 4) = 'RLM1'::bytea),
    set_by uuid REFERENCES users(id),
    set_at timestamptz NOT NULL DEFAULT now()
);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON model_tokens TO rackloom_api;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON model_tokens TO rackloom_worker;
    END IF;
END $$;
