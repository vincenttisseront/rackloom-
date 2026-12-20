-- T12 : états fonctionnels du projet. « En préparation » et « Actif » se déduisent (fiche de cadrage
-- publiée ou non) ; « Clos » est enregistré : un projet clos reste consultable mais n'accepte plus de
-- nouvelle demande. Aucun projet existant n'est clos par cette migration.

ALTER TABLE projects ADD COLUMN closed_at timestamptz;
ALTER TABLE projects ADD COLUMN closed_by uuid REFERENCES users(id);
ALTER TABLE projects ADD COLUMN close_reason text CHECK (close_reason IS NULL OR char_length(close_reason) BETWEEN 1 AND 500);
ALTER TABLE projects ADD CONSTRAINT projects_closed_consistent
    CHECK ((closed_at IS NULL) = (close_reason IS NULL));
