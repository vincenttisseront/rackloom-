-- ADR-0021 : connexion par le mot de passe de l'annuaire (bind LDAPS de l'utilisateur) et reprise des comptes
-- locaux de même e-mail. Le DN et l'identifiant sont copiés par la synchronisation : l'API vérifie le mot de
-- passe par un bind direct sur ce DN, sans le mot de passe du compte de service.

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS directory_dn text
        CHECK (directory_dn IS NULL OR char_length(directory_dn) BETWEEN 1 AND 1024),
    ADD COLUMN IF NOT EXISTS directory_login text
        CHECK (directory_login IS NULL OR char_length(directory_login) BETWEEN 1 AND 256);

CREATE INDEX IF NOT EXISTS users_directory_login ON users (lower(directory_login))
    WHERE directory_login IS NOT NULL;
