import os

import pytest

from rackloom.configuration import charger
from rackloom.demarrage import DemarrageImpossible, appliquer_migrations, preparer


def test_demarrage_refuse_sqlite(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RACKLOOM_BASE", "sqlite:///tmp/interdit.db")
    with pytest.raises(RuntimeError):
        charger()


def test_base_indisponible_message_lisible(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "RACKLOOM_BASE",
        "postgresql+psycopg://rackloom@127.0.0.1:1/base_absente",
    )
    from rackloom.configuration import charger as charger_cfg

    with pytest.raises(DemarrageImpossible) as erreur:
        appliquer_migrations(charger_cfg())
    assert "Base indisponible" in erreur.value.motif
    assert "sqlite" not in erreur.value.motif.lower()


def test_migrations_reelles_sur_postgres() -> None:
    os.environ["RACKLOOM_BASE"] = os.environ.get(
        "RACKLOOM_BASE_TEST",
        "postgresql+psycopg://rackloom@127.0.0.1:5432/rackloom_i01_test",
    )
    configuration = preparer()
    assert "postgresql" in configuration.base
