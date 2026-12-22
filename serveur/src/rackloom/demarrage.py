"""Démarrage : PostgreSQL, migrations non destructives, puis service."""

from __future__ import annotations

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from rackloom.base import postgres_repond, reinitialiser_moteur
from rackloom.catalogue import libelle
from rackloom.configuration import Configuration, charger


class DemarrageImpossible(Exception):
    def __init__(self, motif: str) -> None:
        super().__init__(motif)
        self.motif = motif


def _alembic(configuration: Configuration) -> Config:
    racine_serveur = Path(__file__).resolve().parents[2]
    cfg = Config(str(racine_serveur / "alembic.ini"))
    cfg.set_main_option("script_location", str(racine_serveur / "migrations"))
    cfg.set_main_option("sqlalchemy.url", configuration.base)
    os.environ["RACKLOOM_BASE"] = configuration.base
    return cfg


def verifier_migrations_non_destructives(configuration: Configuration) -> None:
    script = ScriptDirectory.from_config(_alembic(configuration))
    for revision in script.walk_revisions():
        module = revision.module
        if getattr(module, "non_destructive", False) is not True:
            raise DemarrageImpossible(libelle("motif.migration_impossible"))
        texte = Path(revision.path).read_text(encoding="utf-8").lower()
        avant_downgrade = texte.split("def downgrade")[0]
        for interdit in ("drop table", "drop column", "delete from"):
            if interdit in avant_downgrade:
                raise DemarrageImpossible(libelle("motif.migration_impossible"))
        for ligne in avant_downgrade.splitlines():
            compacte = " ".join(ligne.split())
            if "truncate" not in compacte:
                continue
            # Un déclencheur qui bloque TRUNCATE est additif. Un TRUNCATE réel ne l'est pas.
            if "before truncate" in compacte or "on truncate" in compacte:
                continue
            if compacte.startswith("truncate") or " truncate " in f" {compacte} ":
                raise DemarrageImpossible(libelle("motif.migration_impossible"))


def appliquer_migrations(configuration: Configuration | None = None) -> None:
    cfg = configuration or charger()
    if not postgres_repond(cfg):
        raise DemarrageImpossible(libelle("motif.base_indisponible"))
    verifier_migrations_non_destructives(cfg)
    try:
        command.upgrade(_alembic(cfg), "head")
    except Exception as erreur:
        raise DemarrageImpossible(libelle("motif.migration_impossible")) from erreur
    reinitialiser_moteur()


def preparer(configuration: Configuration | None = None) -> Configuration:
    cfg = configuration or charger()
    appliquer_migrations(cfg)
    return cfg
