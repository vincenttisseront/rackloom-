"""Commandes d'exploitation du serveur."""

from __future__ import annotations

import argparse
import sys

import uvicorn

from rackloom.base import session_bd
from rackloom.catalogue import libelle
from rackloom.configuration import charger
from rackloom.demarrage import DemarrageImpossible, preparer
from rackloom.donnees_demonstration import charger_demonstration
from rackloom.horloge import HorlogeSysteme
from rackloom.publication import publier


def principal(argv: list[str] | None = None) -> None:
    parseur = argparse.ArgumentParser(prog="rackloom-serveur")
    parseur.add_argument(
        "commande",
        choices=["demarrer", "migrer", "publier", "demonstration", "servir"],
    )
    args = parseur.parse_args(argv)
    if args.commande == "publier":
        schema, catalogue = publier()
        print(f"Schéma publié : {schema}")
        print(f"Catalogue publié : {catalogue}")
        return
    try:
        configuration = charger()
        preparer(configuration)
    except DemarrageImpossible as erreur:
        print(erreur.motif, file=sys.stderr)
        raise SystemExit(1) from erreur
    except RuntimeError as erreur:
        print(str(erreur), file=sys.stderr)
        raise SystemExit(1) from erreur

    if args.commande == "migrer":
        print("Les migrations non destructives sont appliquées.")
        return
    if args.commande == "demonstration":
        with session_bd() as session:
            chemin = charger_demonstration(session, HorlogeSysteme(), configuration)
        print(f"Données de démonstration chargées. Secrets locaux : {chemin}")
        return
    publier(configuration.racine)
    if args.commande in {"demarrer", "servir"}:
        uvicorn.run(
            "rackloom.api:app",
            host=configuration.hote,
            port=configuration.port,
            factory=False,
        )


if __name__ == "__main__":
    principal()
