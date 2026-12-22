from __future__ import annotations

import json
from pathlib import Path

from rackloom_integrations.coffre import CoffreTest, NOM_CLE
from rackloom_integrations.faits import texte_contient_interdit

from tests.conftest import HorlogeFixe


def _coffre(racine: Path, horloge: HorlogeFixe) -> CoffreTest:
    return CoffreTest(
        coffre=racine / "donnees" / "coffre",
        cles=racine / "donnees" / "cles",
        horloge=horloge,
        identite=str(racine),
    )


def test_coffre_absent_avant_initialisation(worktree: Path, horloge: HorlogeFixe) -> None:
    fait = _coffre(worktree, horloge).lire()
    assert fait.coffre_present is False
    assert fait.motif is not None
    serialise = json.dumps(fait.en_dict())
    assert "secret" not in serialise.lower()
    assert texte_contient_interdit(fait.en_dict()) is None


def test_initialisation_isolee_sans_secret_renvoye(worktree: Path, horloge: HorlogeFixe) -> None:
    coffre = _coffre(worktree, horloge)
    fait = coffre.initialiser()
    assert fait.coffre_present is True
    assert fait.motif is None
    serialise = json.dumps(fait.en_dict())
    cle = (worktree / "donnees" / "cles" / NOM_CLE).read_bytes()
    assert cle
    assert cle.hex() not in serialise
    assert str(cle) not in serialise
    assert (worktree / "donnees" / "coffre").is_dir()
    assert (worktree / "donnees" / "cles").is_dir()
    assert (worktree / "donnees" / "coffre").resolve() != (worktree / "donnees" / "cles").resolve()
    magasin = worktree / "donnees" / "coffre" / "magasin"
    assert magasin.is_dir()
    assert list(magasin.iterdir()) == []


def test_deux_worktrees_ont_des_coffres_distincts(
    tmp_path: Path, horloge: HorlogeFixe
) -> None:
    premier = tmp_path / "wt1"
    second = tmp_path / "wt2"
    premier.mkdir()
    second.mkdir()
    coffre1 = _coffre(premier, horloge)
    coffre2 = _coffre(second, horloge)
    assert coffre1.initialiser().coffre_present is True
    assert coffre2.initialiser().coffre_present is True
    cle1 = (premier / "donnees" / "cles" / NOM_CLE).read_bytes()
    cle2 = (second / "donnees" / "cles" / NOM_CLE).read_bytes()
    assert cle1 != cle2
    usurpe_init = CoffreTest(
        coffre=premier / "donnees" / "coffre",
        cles=premier / "donnees" / "cles",
        horloge=horloge,
        identite=str(second),
    )
    fait_init = usurpe_init.initialiser()
    assert fait_init.coffre_present is False
    assert fait_init.motif is not None
    assert "isolé" in fait_init.motif
    usurpe = CoffreTest(
        coffre=premier / "donnees" / "coffre",
        cles=premier / "donnees" / "cles",
        horloge=horloge,
        identite=str(second),
    )
    fait = usurpe.lire()
    assert fait.coffre_present is False
    assert fait.motif is not None
    assert "isolé" in fait.motif


def test_cles_dans_le_coffre_refusees(worktree: Path, horloge: HorlogeFixe) -> None:
    partage = worktree / "donnees" / "coffre"
    coffre = CoffreTest(
        coffre=partage,
        cles=partage,
        horloge=horloge,
        identite=str(worktree),
    )
    fait = coffre.initialiser()
    assert fait.coffre_present is False
    assert fait.motif is not None
    assert "clés" in fait.motif
