from __future__ import annotations

from pathlib import Path

from rackloom_integrations.demonstration import SourcesDemonstration
from rackloom_integrations.faits import texte_contient_interdit

from tests.conftest import HorlogeFixe


def test_lecture_initiale_inactive(worktree: Path, horloge: HorlogeFixe) -> None:
    sources = SourcesDemonstration(
        chemin=worktree / "donnees" / "demonstration.json",
        horloge=horloge,
        identite=str(worktree),
    )
    fait = sources.lire()
    assert fait.sources_demonstration_actives is False
    assert fait.date == "2026-12-22T09:40:00+00:00"
    assert fait.motif is None
    assert texte_contient_interdit(fait.en_dict()) is None


def test_activation_puis_relecture(worktree: Path, horloge: HorlogeFixe) -> None:
    sources = SourcesDemonstration(
        chemin=worktree / "donnees" / "demonstration.json",
        horloge=horloge,
        identite=str(worktree),
    )
    changement = sources.activer()
    assert changement.succes is True
    assert changement.sources_demonstration_actives is True
    assert changement.motif is None
    relu = sources.lire()
    assert relu.sources_demonstration_actives is True
    assert relu.date == changement.date
    assert texte_contient_interdit(changement.en_dict()) is None
    assert texte_contient_interdit(relu.en_dict()) is None


def test_desactivation_confirmee(worktree: Path, horloge: HorlogeFixe) -> None:
    sources = SourcesDemonstration(
        chemin=worktree / "donnees" / "demonstration.json",
        horloge=horloge,
        identite=str(worktree),
    )
    sources.activer()
    changement = sources.desactiver()
    assert changement.succes is True
    assert changement.sources_demonstration_actives is False
    assert sources.lire().sources_demonstration_actives is False


def test_activation_idempotente(worktree: Path, horloge: HorlogeFixe) -> None:
    sources = SourcesDemonstration(
        chemin=worktree / "donnees" / "demonstration.json",
        horloge=horloge,
        identite=str(worktree),
    )
    premier = sources.activer()
    second = sources.activer()
    assert second.succes is True
    assert second.sources_demonstration_actives is True
    assert second.date == premier.date


def test_lecture_impossible_renvoie_motif(worktree: Path, horloge: HorlogeFixe) -> None:
    chemin = worktree / "donnees" / "demonstration.json"
    chemin.parent.mkdir(parents=True)
    chemin.write_text("{ceci n'est pas du json", encoding="utf-8")
    sources = SourcesDemonstration(chemin=chemin, horloge=horloge, identite=str(worktree))
    fait = sources.lire()
    assert fait.sources_demonstration_actives is False
    assert fait.motif is not None
    assert "illisible" in fait.motif
    changement = sources.activer()
    assert changement.succes is False
    assert changement.sources_demonstration_actives is False


def test_etat_d_un_autre_worktree_refuse(worktree: Path, horloge: HorlogeFixe) -> None:
    chemin = worktree / "donnees" / "demonstration.json"
    sources = SourcesDemonstration(chemin=chemin, horloge=horloge, identite=str(worktree))
    sources.activer()
    autre = SourcesDemonstration(
        chemin=chemin,
        horloge=horloge,
        identite=str(worktree / "autre"),
    )
    fait = autre.lire()
    assert fait.sources_demonstration_actives is False
    assert fait.motif is not None
    assert "worktree" in fait.motif
    changement = autre.activer()
    assert changement.succes is False
