"""Fixtures : PostgreSQL de test uniquement. SQLite interdit."""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

os.environ["RACKLOOM_BASE"] = os.environ.get(
    "RACKLOOM_BASE_TEST",
    "postgresql+psycopg://rackloom@127.0.0.1:5432/rackloom_i01_test",
)
os.environ.setdefault("RACKLOOM_WORKTREE", str(__import__("pathlib").Path(__file__).resolve().parents[2]))

from rackloom.api import creer_application
from rackloom.base import moteur, reinitialiser_moteur, session_bd
from rackloom.configuration import charger
from rackloom.demarrage import preparer
from rackloom.horloge import HorlogeFigee
from rackloom.integrations import IntegrationsMemoire
from rackloom.modeles import Base


SECRET_ADMIN = "SecretAdmin-12"
SECRET_AUTRE = "SecretAutre-12"


@pytest.fixture(scope="session", autouse=True)
def _preparer_base() -> None:
    configuration = charger()
    assert "sqlite" not in configuration.base.lower()
    preparer(configuration)


@pytest.fixture
def horloge() -> HorlogeFigee:
    return HorlogeFigee(datetime(2026, 12, 22, 12, 0, tzinfo=UTC))


@pytest.fixture
def integrations(horloge: HorlogeFigee) -> IntegrationsMemoire:
    return IntegrationsMemoire(horloge=horloge)


@pytest.fixture
def client(horloge: HorlogeFigee, integrations: IntegrationsMemoire) -> Iterator[TestClient]:
    reinitialiser_moteur()
    moteur_local = moteur()
    with moteur_local.begin() as connexion:
        # Isolation des tests seulement. Les droits de production ne peuvent pas vider le journal.
        connexion.execute(text("ALTER TABLE journal_entree DISABLE TRIGGER USER"))
        connexion.execute(text("TRUNCATE situation_membre_fixture, journal_entree, session_auth, jeton_csrf_anonyme, role_projet, role_global, personne, reglage_appliance CASCADE"))
        connexion.execute(text("ALTER TABLE journal_entree ENABLE TRIGGER USER"))
        connexion.execute(
            text("INSERT INTO reglage_appliance (id, demonstration_active) VALUES (1, false)")
        )
    application = creer_application(
        configuration=charger(),
        horloge=horloge,
        integrations=integrations,
    )
    with TestClient(application) as client_test:
        yield client_test
    reinitialiser_moteur()


def csrf_accueil(client: TestClient) -> str:
    reponse = client.get("/api/accueil")
    assert reponse.status_code == 200
    return reponse.json()["jeton_csrf"]


def amorcer(client: TestClient, *, nom: str = "Camille Martin", identifiant: str = "camille@rackloom.demo.invalid") -> dict:
    jeton = csrf_accueil(client)
    reponse = client.post(
        "/api/amorcage",
        json={
            "nom_affiche": nom,
            "identifiant": identifiant,
            "secret_connexion": SECRET_ADMIN,
            "confirmation_secret": SECRET_ADMIN,
        },
        headers={"X-Jeton-CSRF": jeton},
    )
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


def connecter(client: TestClient, identifiant: str, secret: str) -> dict:
    jeton = csrf_accueil(client)
    reponse = client.post(
        "/api/connexion",
        json={"identifiant": identifiant, "secret_connexion": secret},
        headers={"X-Jeton-CSRF": jeton},
    )
    return reponse


def entete_csrf(client: TestClient) -> dict[str, str]:
    jeton = client.cookies.get("rackloom_csrf")
    assert jeton
    return {"X-Jeton-CSRF": jeton}
