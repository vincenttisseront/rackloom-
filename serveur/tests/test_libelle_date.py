from datetime import UTC, datetime

from fastapi.testclient import TestClient

from rackloom.catalogue import libelle
from rackloom.horloge import HorlogeFigee
from rackloom.integrations import IntegrationsMemoire
from rackloom.premiers_pas import construire
from rackloom.preuve import libelle_date
from tests.conftest import SECRET_ADMIN, amorcer, connecter

INSTANT = datetime(2026, 12, 22, 15, 20, tzinfo=UTC)


def test_libelle_date_reel_verifie() -> None:
    assert libelle_date(libelle("preuve.reel_verifie"), INSTANT) == "Vérifié le 22/12 à 15:20"
    assert libelle_date("reel_verifie", INSTANT) == "Vérifié le 22/12 à 15:20"


def test_libelle_date_reel_non_verifie() -> None:
    attendu = "Relevé le 22/12 à 15:20 (non vérifié)"
    assert libelle_date(libelle("preuve.reel_non_verifie"), INSTANT) == attendu
    assert libelle_date("reel_non_verifie", INSTANT) == attendu
    assert "Vérifié le" not in libelle_date(libelle("preuve.reel_non_verifie"), INSTANT)


def test_libelle_date_simule() -> None:
    assert libelle_date(libelle("preuve.simule"), INSTANT) == "Simulé le 22/12 à 15:20"
    assert libelle_date("simule", INSTANT) == "Simulé le 22/12 à 15:20"
    assert "Vérifié le" not in libelle_date(libelle("preuve.simule"), INSTANT)


def test_premiers_pas_date_reste_reel_non_verifie() -> None:
    horloge = HorlogeFigee(INSTANT)
    corps = construire(
        IntegrationsMemoire(horloge=horloge),
        demonstration_active=False,
        projets_existants=0,
        horloge=horloge,
    )
    assert corps["niveau_preuve"] == libelle("preuve.reel_non_verifie")
    for etape in corps["etapes"]:
        assert etape["niveau_preuve"] == libelle("preuve.reel_non_verifie")
        assert etape["date_verification"] == "Relevé le 22/12 à 15:20 (non vérifié)"
        assert etape["libelle_affichage"].endswith("Relevé le 22/12 à 15:20 (non vérifié)")
        assert "Vérifié le" not in etape["libelle_affichage"]
        assert "Simulé le" not in etape["libelle_affichage"]
        assert etape["faite"] is False


def test_api_premiers_pas_n_utilise_pas_verifie_le(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    reponse = client.get("/api/premiers-pas")
    assert reponse.status_code == 200
    corps = reponse.json()
    texte = reponse.text
    assert "vérifié le" not in texte
    assert "Vérifié le" not in texte
    for etape in corps["etapes"]:
        assert etape["niveau_preuve"] == "réel non vérifié"
        assert etape["date_verification"].startswith("Relevé le ")
        assert "(non vérifié)" in etape["date_verification"]
        assert etape["date_verification"] in etape["libelle_affichage"]
