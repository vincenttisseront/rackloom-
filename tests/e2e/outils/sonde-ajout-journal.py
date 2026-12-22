"""Sonde de test : appelle le même chemin d'ajout que le serveur.

Aucun secret n'est écrit dans ce fichier. Les valeurs arrivent par l'entrée
standard, depuis le processus de test, hors Git.
"""

from __future__ import annotations

import json
import sys

from sqlalchemy import func, select

from rackloom.base import session_bd
from rackloom.erreurs import AjoutJournalRefuse
from rackloom.horloge import HorlogeSysteme
from rackloom.journal import ajouter
from rackloom.modeles import JournalEntree
from rackloom.secrets import enregistrer_valeur_secrete


def _compter() -> int:
    with session_bd() as session:
        return int(session.scalar(select(func.count()).select_from(JournalEntree)) or 0)


def _tenter(*, detail: str, objet: str, personne_nom: str) -> dict[str, object]:
    try:
        with session_bd() as session:
            ajouter(
                session,
                HorlogeSysteme(),
                action="refusee",
                objet=objet,
                personne=None,
                personne_nom=personne_nom,
                detail=detail,
            )
        return {"refuse": False, "motif": ""}
    except AjoutJournalRefuse as erreur:
        return {"refuse": True, "motif": erreur.motif}
    except Exception as erreur:
        return {"refuse": False, "motif": "", "erreur": type(erreur).__name__}


def main() -> int:
    brut = sys.stdin.read()
    if not brut.strip():
        print(json.dumps({"erreur": "sonde sans valeur secrète de test"}))
        return 2
    try:
        demande = json.loads(brut)
    except json.JSONDecodeError:
        print(json.dumps({"erreur": "sonde illisible"}))
        return 2

    secrets = demande.get("secrets")
    if not isinstance(secrets, list) or not secrets:
        print(json.dumps({"erreur": "aucune valeur secrète de test"}))
        return 2
    valeurs = [valeur for valeur in secrets if isinstance(valeur, str) and valeur]
    if not valeurs:
        print(json.dumps({"erreur": "aucune valeur secrète de test"}))
        return 2

    # Le parcours a déjà soumis ces valeurs au serveur. La sonde reconstitue
    # cette connaissance dans le processus qui appelle journal.ajouter.
    for valeur in valeurs:
        enregistrer_valeur_secrete(valeur)

    secret_detail = valeurs[0]
    secret_objet = valeurs[1] if len(valeurs) > 1 else valeurs[0]
    secret_nom = valeurs[0]
    avant = _compter()
    tentatives = [
        {
            "champ": "detail",
            "resultat": _tenter(
                detail=f"tentative {secret_detail}",
                objet="Journal d'audit",
                personne_nom="Personne non identifiée",
            ),
        },
        {
            "champ": "objet",
            "resultat": _tenter(
                detail="Le détail reste lisible.",
                objet=secret_objet,
                personne_nom="Personne non identifiée",
            ),
        },
        {
            "champ": "nom",
            "resultat": _tenter(
                detail="Le détail reste lisible.",
                objet="Journal d'audit",
                personne_nom=secret_nom,
            ),
        },
    ]
    apres = _compter()
    print(
        json.dumps(
            {
                "compte_avant": avant,
                "compte_apres": apres,
                "tentatives": tentatives,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
