-- T04 : une lecture d'application par la découverte SSH (ADR-0024) est enregistrée comme telle. La contrainte
-- d'origine (0043) n'acceptait que « simulated » et « collect » : la lecture réelle était refusée à l'insertion.
ALTER TABLE app_observations DROP CONSTRAINT app_observations_source_check;
ALTER TABLE app_observations ADD CONSTRAINT app_observations_source_check
    CHECK (source IN ('simulated', 'collect', 'ssh-discovery'));
