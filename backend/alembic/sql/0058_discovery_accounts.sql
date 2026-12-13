-- ADR-0025 : coffre des comptes de service SSH de la découverte (mot de passe ou clé privée), compte par
-- défaut et comptes affectés à certaines machines. Le mode par certificats de l'ADR-0024 reste un compte comme
-- les autres (auth 'certificate', sans secret). Les secrets sont scellés (table secrets) et rattachés à un
-- connecteur `ssh_account` : ils suivent l'écran Secrets (âge, rotation guidée, retrait) sans jamais être relus
-- par l'API. Une installation qui avait créé l'autorité de découverte garde le certificat comme compte par défaut.

CREATE TABLE discovery_accounts (
    id uuid PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (char_length(btrim(name)) BETWEEN 1 AND 80),
    username text NOT NULL CHECK (username ~ '^[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}$'),
    auth text NOT NULL CHECK (auth IN ('certificate', 'password', 'key')),
    elevation text NOT NULL DEFAULT 'sudo' CHECK (elevation IN ('none', 'sudo', 'sudo_password')),
    connector_id uuid UNIQUE REFERENCES connectors(id),
    public_key text CHECK (public_key IS NULL OR char_length(public_key) <= 16384),
    public_fingerprint text CHECK (public_fingerprint IS NULL OR char_length(public_fingerprint) <= 80),
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((auth = 'certificate') = (connector_id IS NULL)),
    CHECK (elevation <> 'sudo_password' OR auth = 'password'),
    CHECK (auth <> 'certificate' OR elevation = 'sudo')
);
CREATE UNIQUE INDEX discovery_accounts_one_certificate ON discovery_accounts (auth) WHERE auth = 'certificate';

INSERT INTO discovery_accounts (id, name, username, auth, elevation)
VALUES (gen_random_uuid(), 'Certificats Rackloom', 'rackloom-discover', 'certificate', 'sudo');

ALTER TABLE discovery_settings ADD COLUMN default_account_id uuid REFERENCES discovery_accounts(id);
ALTER TABLE discovery_targets ADD COLUMN account_id uuid REFERENCES discovery_accounts(id);

INSERT INTO discovery_settings (id) SELECT 1 WHERE EXISTS (SELECT 1 FROM ssh_cas WHERE purpose = 'discovery' AND active)
ON CONFLICT (id) DO NOTHING;
UPDATE discovery_settings SET default_account_id = (SELECT id FROM discovery_accounts WHERE auth = 'certificate')
WHERE id = 1 AND EXISTS (SELECT 1 FROM ssh_cas WHERE purpose = 'discovery' AND active);

ALTER TABLE discovery_targets DROP CONSTRAINT IF EXISTS discovery_targets_status_check;
ALTER TABLE discovery_targets ADD CONSTRAINT discovery_targets_status_check
    CHECK (status IN ('new', 'key_to_confirm', 'key_changed', 'ready', 'ok', 'not_installed', 'auth_failed',
                      'no_account', 'unreachable', 'refused', 'error'));

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON discovery_accounts TO rackloom_api;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON discovery_accounts TO rackloom_worker;
    END IF;
END
$$;
