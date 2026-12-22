"""Données de démonstration du socle. Identités *.demo.invalid. Secrets hors Git."""

from __future__ import annotations

import json
import os
import secrets
from pathlib import Path

from sqlalchemy.orm import Session

from rackloom.comptes import (
    appliance_amorcee,
    attribuer_role,
    creer_compte,
    creer_premier_compte,
    trouver_par_identifiant,
)
from rackloom.configuration import Configuration
from rackloom.droits import ROLE_AUDITEUR, role_global_actif
from rackloom.horloge import Horloge
from rackloom.sessions import charger_personne

COMPTES = [
    ("Admin Démo", "admin@rackloom.demo.invalid", "administrateur"),
    ("Auditeur Global", "auditeur@rackloom.demo.invalid", "auditeur"),
    ("Sans Rôle", "sans-role@rackloom.demo.invalid", None),
    ("Référent Finance", "referent.finance@rackloom.demo.invalid", None),
    ("Opérateur Finance", "operateur.finance@rackloom.demo.invalid", None),
    ("Approbateur Finance", "approbateur.finance@rackloom.demo.invalid", None),
    ("Opérateur et approbateur", "cumul.finance@rackloom.demo.invalid", None),
    ("Auditeur Finance", "auditeur.finance@rackloom.demo.invalid", None),
    ("Référent Paie", "referent.paie@rackloom.demo.invalid", None),
]


def _fichier_secrets(configuration: Configuration) -> Path:
    if configuration.fichier_secrets_demonstration:
        return configuration.fichier_secrets_demonstration
    donnees = os.environ.get("RACKLOOM_DONNEES")
    if donnees:
        return Path(donnees).expanduser().resolve() / "secrets-demonstration.json"
    return (configuration.racine / "integrations" / ".donnees" / "secrets-demonstration.json")


def charger_demonstration(
    session: Session,
    horloge: Horloge,
    configuration: Configuration,
) -> Path:
    fichier = _fichier_secrets(configuration)
    fichier.parent.mkdir(parents=True, exist_ok=True)
    if fichier.exists():
        secrets_locaux = json.loads(fichier.read_text(encoding="utf-8"))
    else:
        secrets_locaux = {
            identifiant: secrets.token_urlsafe(18) for _nom, identifiant, _role in COMPTES
        }
        fichier.write_text(json.dumps(secrets_locaux, indent=2) + "\n", encoding="utf-8")
        os.chmod(fichier, 0o600)

    admin_nom, admin_id, _ = COMPTES[0]
    if not appliance_amorcee(session):
        creer_premier_compte(
            session,
            horloge,
            nom_affiche=admin_nom,
            identifiant=admin_id,
            secret=secrets_locaux[admin_id],
            confirmation=secrets_locaux[admin_id],
        )
    admin = trouver_par_identifiant(session, admin_id)
    if admin is None:
        raise RuntimeError("Le compte administrateur de démonstration est absent.")
    admin = charger_personne(session, admin.id)
    assert admin is not None

    for nom, identifiant, role in COMPTES[1:]:
        existant = trouver_par_identifiant(session, identifiant)
        if existant is None:
            creer_compte(
                session,
                horloge,
                admin,
                nom_affiche=nom,
                identifiant=identifiant,
                secret=secrets_locaux[identifiant],
                confirmation=secrets_locaux[identifiant],
            )
        if role == "auditeur":
            cible = trouver_par_identifiant(session, identifiant)
            assert cible is not None
            if role_global_actif(cible, ROLE_AUDITEUR) is None:
                attribuer_role(
                    session,
                    horloge,
                    admin,
                    cible,
                    role="Auditeur",
                    portee="globale",
                    secret=secrets_locaux[admin_id],
                )
    return fichier
