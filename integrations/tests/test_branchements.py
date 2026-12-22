from __future__ import annotations

import json
import socket

from pathlib import Path

from rackloom_integrations import facade
from rackloom_integrations.branchements import BranchementsI01
from rackloom_integrations.demonstration import SourcesDemonstration
from rackloom_integrations.faits import texte_contient_interdit

from tests.conftest import HorlogeFixe


def test_faits_non_branches(horloge: HorlogeFixe) -> None:
    faits = BranchementsI01(horloge=horloge).lire()
    assert faits.vcenter.branche is False
    assert faits.github.branche is False
    assert faits.ia.branche is False
    assert faits.vcenter.identifiant == "vcenter"
    assert faits.github.identifiant == "github"
    assert faits.ia.identifiant == "ia"
    assert faits.date == "2026-12-22T09:40:00+00:00"
    assert texte_contient_interdit(faits.en_dict()) is None


def test_demonstration_active_ne_branche_rien(
    worktree: Path, horloge: HorlogeFixe
) -> None:
    sources = SourcesDemonstration(
        chemin=worktree / "donnees" / "demonstration.json",
        horloge=horloge,
        identite=str(worktree),
    )
    assert sources.activer().succes is True
    faits = BranchementsI01(horloge=horloge).lire()
    assert faits.vcenter.branche is False
    assert faits.github.branche is False
    assert faits.ia.branche is False


def test_aucune_sortie_reseau(horloge: HorlogeFixe, monkeypatch) -> None:
    def interdit(*_args, **_kwargs):
        raise AssertionError("sortie réseau interdite en I01")

    monkeypatch.setattr(socket, "create_connection", interdit)
    monkeypatch.setattr(socket.socket, "connect", interdit)
    faits = BranchementsI01(horloge=horloge).lire()
    assert faits.vcenter.branche is False


def test_facade_renvoie_uniquement_des_faits(worktree: Path) -> None:
    mode = facade.lire_mode_demonstration()
    coffre = facade.initialiser_coffre()
    integrations = facade.lire_faits_integrations()
    for fait in (mode, coffre, integrations, facade.activer_sources_demonstration()):
        assert texte_contient_interdit(fait) is None
        serialise = json.dumps(fait)
        assert "secret" not in serialise.lower()
    relu = facade.lire_coffre()
    assert relu["coffre_present"] is True
    assert set(relu) == {"coffre_present", "date", "motif"}
    assert set(mode) == {"sources_demonstration_actives", "date", "motif"}
    assert integrations["vcenter"]["branche"] is False
    assert integrations["github"]["branche"] is False
    assert integrations["ia"]["branche"] is False
