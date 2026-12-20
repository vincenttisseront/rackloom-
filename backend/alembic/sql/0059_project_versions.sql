-- T11 : créer un projet et ses environnements depuis l'application.
-- Chaque création ou modification de la déclaration d'un projet (nom, code court, référent,
-- environnements) est une version immuable, avec motif, état précédent conservé et auteur.
-- Les projets du profil de démonstration n'ont aucune version : leur première modification part
-- de leur état courant (version 0), rien n'est réécrit ici.

CREATE TABLE project_versions (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects(id),
    version integer NOT NULL CHECK (version > 0),
    digest text NOT NULL,
    declaration jsonb NOT NULL,
    reason text NOT NULL CHECK (char_length(reason) BETWEEN 1 AND 500),
    previous_version integer,
    previous_digest text,
    snapshot jsonb,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, version)
);

ALTER TABLE projects ADD COLUMN created_by uuid REFERENCES users(id);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_api') THEN
        GRANT SELECT, INSERT ON project_versions TO rackloom_api;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rackloom_worker') THEN
        GRANT SELECT ON project_versions TO rackloom_worker;
    END IF;
END
$$;
