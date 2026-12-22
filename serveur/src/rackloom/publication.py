"""Publication du schéma d'échange et du catalogue lisible."""

from __future__ import annotations

import json
from pathlib import Path

from rackloom.api import creer_application
from rackloom.catalogue import catalogue_export
from rackloom.configuration import racine_worktree
from rackloom.horloge import HorlogeSysteme
from rackloom.integrations import IntegrationsMemoire
from rackloom.configuration import Configuration, charger


def publier(racine: Path | None = None) -> tuple[Path, Path]:
    racine = racine or racine_worktree()
    echange = racine / "contrat" / "echange"
    libelles = racine / "contrat" / "libelles"
    echange.mkdir(parents=True, exist_ok=True)
    libelles.mkdir(parents=True, exist_ok=True)
    try:
        cfg = charger()
    except Exception:
        cfg = Configuration(
            hote="127.0.0.1",
            port=8000,
            origine_interface="http://127.0.0.1:5173",
            base="postgresql+psycopg://rackloom@127.0.0.1:5432/rackloom_i01",
            session_inactivite_minutes=30,
            csrf_anonyme_minutes=15,
            racine=racine,
            fichier_secrets_demonstration=None,
        )
    application = creer_application(
        configuration=cfg,
        horloge=HorlogeSysteme(),
        integrations=IntegrationsMemoire(),
    )
    schema = application.openapi()
    chemin_schema = echange / "openapi.json"
    chemin_schema.write_text(
        json.dumps(schema, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    chemin_libelles = libelles / "catalogue.json"
    chemin_libelles.write_text(
        json.dumps(catalogue_export(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return chemin_schema, chemin_libelles
