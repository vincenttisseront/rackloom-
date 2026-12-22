#!/usr/bin/env python3
"""Démarrage I01 des intégrations : coffre de test, sources de démonstration, faits.

Aucune sortie réseau. Aucun exécuteur. Aucun secret n'est écrit sur la sortie.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def _ajouter_chemin_integrations() -> None:
    racine = Path(__file__).resolve().parents[1]
    source = racine / "integrations" / "src"
    if str(source) not in sys.path:
        sys.path.insert(0, str(source))


def main() -> int:
    _ajouter_chemin_integrations()
    from rackloom_integrations.facade import (
        initialiser_coffre,
        lire_faits_integrations,
        lire_mode_demonstration,
    )

    coffre = initialiser_coffre()
    mode = lire_mode_demonstration()
    integrations = lire_faits_integrations()
    faits = {
        "coffre": coffre,
        "mode_demonstration": mode,
        "integrations": integrations,
    }
    if not coffre["coffre_present"]:
        motif = coffre.get("motif") or "Le coffre de test n'a pas pu être initialisé."
        print(motif, file=sys.stderr)
        print(json.dumps(faits, ensure_ascii=True), file=sys.stderr)
        return 1
    if mode.get("motif"):
        print(mode["motif"], file=sys.stderr)
        print(json.dumps(faits, ensure_ascii=True), file=sys.stderr)
        return 1
    print(json.dumps(faits, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
