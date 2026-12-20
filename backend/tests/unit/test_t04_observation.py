"""T04 : seule une lecture réelle et récente produit « Conforme » ou « Écart ». Niveau de preuve : testé localement."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from rackloom import clock, observation

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _frozen():
    with clock.frozen_at(NOW):
        yield


@pytest.mark.parametrize("compared", ["conform", "drift"])
def test_lecture_simulee_jamais_conforme_ni_ecart(compared):
    v = observation.verdict(compared, read_at=NOW, simulated=True, source="simulated")
    assert v["status"] == "simulated" and v["status_label"] == "Simulé"
    assert v["proof"] == "simulated" and v["real_drift"] is False


@pytest.mark.parametrize("age", [timedelta(hours=26, seconds=1), timedelta(days=3)])
def test_lecture_reelle_trop_ancienne_perimee(age):
    v = observation.verdict("drift", read_at=NOW - age, simulated=False, source="ssh-discovery")
    assert v["status"] == "stale_read" and v["status_label"] == "Lecture périmée"
    assert v["freshness"] == "stale" and v["stale_since"] and v["real_drift"] is False
    assert v["source_label"] == "Découverte SSH" and v["proof"] == "real"


@pytest.mark.parametrize(("compared", "status"), [("conform", "conform"), ("drift", "drift")])
def test_lecture_reelle_recente(compared, status):
    v = observation.verdict(compared, read_at=NOW - timedelta(hours=25, minutes=59), simulated=False,
                            source="ssh-discovery")
    assert v["status"] == status and v["freshness"] == "recent"
    assert v["real_drift"] is (status == "drift")


def test_lecture_impossible_et_absente():
    v = observation.verdict("drift", read_at=NOW, simulated=False, source="ssh-discovery",
                            unavailable="machine injoignable")
    assert v["status"] == "unavailable" and v["reason"] == "machine injoignable" and v["real_drift"] is False
    assert v["status_label"] == "Observation indisponible"
    none = observation.verdict(None, read_at=None, simulated=False, source="none")
    assert none["status"] == "not_observed" and none["status_label"] == "Non observé" and none["proof"] == "none"


def test_six_etats_fonctionnels():
    assert set(observation.LABELS.values()) == {"Conforme", "Écart", "Non observé", "Lecture périmée", "Simulé",
                                                 "Observation indisponible"}
