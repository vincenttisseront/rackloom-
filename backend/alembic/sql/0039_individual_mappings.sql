-- ADR-0020 : une correspondance vise un groupe (comportement d'origine) ou un utilisateur précis de
-- l'annuaire ou du SSO (identifiant de connexion, e-mail ou DN). Même table, même sens : sujet → rôle.

ALTER TABLE oidc_group_mappings
    ADD COLUMN IF NOT EXISTS subject_type text NOT NULL DEFAULT 'group'
        CHECK (subject_type IN ('group', 'user'));

-- L'unicité inclut désormais le type : « admins » peut désigner un groupe et un compte distincts.
DO $$
DECLARE
    name text;
BEGIN
    FOR name IN
        SELECT conname FROM pg_constraint
        WHERE conrelid = 'oidc_group_mappings'::regclass AND contype = 'u'
    LOOP
        EXECUTE format('ALTER TABLE oidc_group_mappings DROP CONSTRAINT %I', name);
    END LOOP;
END $$;
-- NULLS NOT DISTINCT : l'ancienne contrainte laissait passer les doublons à portée globale (NULL). Les
-- doublons déjà présents, identiques en tout, sont retirés en gardant le plus ancien.
DELETE FROM oidc_group_mappings m
    USING oidc_group_mappings older
    WHERE m.subject_type = older.subject_type AND m.idp_group = older.idp_group AND m.role = older.role
      AND m.project_id IS NOT DISTINCT FROM older.project_id
      AND m.environment_id IS NOT DISTINCT FROM older.environment_id
      AND (older.created_at, older.id) < (m.created_at, m.id);
ALTER TABLE oidc_group_mappings
    ADD CONSTRAINT oidc_group_mappings_subject_unique
        UNIQUE NULLS NOT DISTINCT (subject_type, idp_group, role, project_id, environment_id);
