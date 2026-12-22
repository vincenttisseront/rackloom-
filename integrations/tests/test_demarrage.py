from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


RACINE = Path(__file__).resolve().parents[2]
SCRIPT = RACINE / "appliance" / "demarrage-integrations.py"


def test_demarrage_initialise_coffre_et_renvoie_des_faits(tmp_path: Path) -> None:
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / "AGENTS.md").write_text("test\n", encoding="utf-8")
    donnees = worktree / "donnees"
    env = os.environ.copy()
    env["RACKLOOM_WORKTREE"] = str(worktree)
    env["RACKLOOM_DONNEES"] = str(donnees)
    env["RACKLOOM_COFFRE"] = str(donnees / "coffre")
    env["RACKLOOM_CLES"] = str(donnees / "cles")
    env["RACKLOOM_ETAT_DEMONSTRATION"] = str(donnees / "demonstration.json")
    env["PYTHONPATH"] = str(RACINE / "integrations" / "src")
    resultat = subprocess.run(
        [sys.executable, str(SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert resultat.returncode == 0, resultat.stderr
    faits = json.loads(resultat.stdout)
    assert faits["coffre"]["coffre_present"] is True
    assert faits["mode_demonstration"]["sources_demonstration_actives"] is False
    assert faits["integrations"]["vcenter"]["branche"] is False
    assert faits["integrations"]["github"]["branche"] is False
    assert faits["integrations"]["ia"]["branche"] is False
    sortie = resultat.stdout + resultat.stderr
    cle = (worktree / "donnees" / "cles" / "protection").read_bytes()
    assert cle.hex() not in sortie
    for interdit in ("Simulé", "opérationnelle", "prête", "Succès"):
        assert interdit not in sortie


def test_demarrage_echoue_si_coffre_non_isole(tmp_path: Path) -> None:
    worktree = tmp_path / "wt"
    worktree.mkdir()
    partage = worktree / "partage"
    env = os.environ.copy()
    env["RACKLOOM_WORKTREE"] = str(worktree)
    env["RACKLOOM_DONNEES"] = str(worktree / "donnees")
    env["RACKLOOM_COFFRE"] = str(partage)
    env["RACKLOOM_CLES"] = str(partage)
    env["PYTHONPATH"] = str(RACINE / "integrations" / "src")
    resultat = subprocess.run(
        [sys.executable, str(SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert resultat.returncode == 1
    assert "clés" in (resultat.stderr + resultat.stdout)
    assert "prête" not in (resultat.stderr + resultat.stdout)
