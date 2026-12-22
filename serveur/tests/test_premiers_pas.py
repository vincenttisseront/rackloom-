from datetime import UTC, datetime

from fastapi.testclient import TestClient

from rackloom.horloge import HorlogeFigee
from rackloom.integrations import IntegrationsMemoire
from rackloom.premiers_pas import appliance_dite_prete, construire
from tests.conftest import SECRET_ADMIN, amorcer, connecter


def _affirmer_etape_honnete(etape: dict) -> None:
    assert etape["source"]
    assert etape["date"]
    assert etape["date_verification"]
    assert etape["libelle_affichage"]
    assert etape["niveau_preuve"]
    assert etape["faite"] is False
    assert etape["niveau"] not in {"fait", "faite", "prête", "opérationnelle"}
    assert "fait" != etape["niveau"]
    texte_niveau = f"{etape['niveau']} {etape['libelle_affichage']}"
    assert "prête" not in texte_niveau
    assert "faite" not in texte_niveau
    assert (
        etape["source"] in etape["libelle_affichage"]
        or etape["niveau"] in etape["libelle_affichage"]
    )
    assert etape["date_verification"] in etape["libelle_affichage"]
    for interdit in ("prête", "opérationnelle"):
        assert interdit not in etape["libelle_affichage"]


def test_sans_projet_appliance_jamais_prete() -> None:
    assert appliance_dite_prete(projets_existants=0, etapes_obligatoires_faites=True) is False
    assert appliance_dite_prete(projets_existants=0, etapes_obligatoires_faites=False) is False


def test_premiers_pas_liste_les_manques_reels() -> None:
    horloge = HorlogeFigee(datetime(2026, 12, 22, 15, 20, tzinfo=UTC))
    corps = construire(
        IntegrationsMemoire(horloge=horloge),
        demonstration_active=False,
        projets_existants=0,
        horloge=horloge,
    )
    libelles = [etape["libelle"] for etape in corps["etapes"]]
    assert libelles == [
        "Connecter vCenter",
        "Connecter GitHub",
        "Connecter l'IA (facultatif)",
        "Créer un premier projet",
    ]
    assert all(etape["faite"] is False for etape in corps["etapes"])
    assert all(etape["capacite"] == "non disponible" for etape in corps["etapes"])
    assert corps["aucun_ecran_ne_dit_prete"] is True
    texte = str(corps)
    assert "prête" not in texte
    assert corps["etapes"][0]["niveau"] == "non configuré"
    assert corps["source"]
    assert corps["date"]
    for etape in corps["etapes"]:
        _affirmer_etape_honnete(etape)
    projet = corps["etapes"][3]
    assert projet["niveau"] == "Aucun projet n'existe"
    assert projet["niveau_preuve"] == "réel non vérifié"
    assert projet["date_verification"] == "Relevé le 22/12 à 15:20 (non vérifié)"
    assert projet["libelle_affichage"] == (
        "Aucun projet n'existe, Relevé le 22/12 à 15:20 (non vérifié)"
    )
    assert "Vérifié le" not in projet["libelle_affichage"]
    assert "vérifié le" not in projet["libelle_affichage"]
    assert projet["source"] == "Registre des projets de l'appliance"
    assert projet["date"] == "22/12/2026 15:20"


def test_lecture_impossible_reste_observation_indisponible() -> None:
    horloge = HorlogeFigee(datetime(2026, 12, 22, 15, 20, tzinfo=UTC))
    integrations = IntegrationsMemoire(horloge=horloge)
    integrations.lecture_branchements_reussie = False
    corps = construire(
        integrations,
        demonstration_active=False,
        projets_existants=0,
        horloge=horloge,
    )
    for etape in corps["etapes"][:3]:
        assert etape["niveau"] == "Observation indisponible"
        assert etape["faite"] is False
        assert etape["source"]
        assert etape["date"]
        assert "non configuré" not in etape["niveau"]
        _affirmer_etape_honnete(etape)
    assert corps["etapes"][3]["faite"] is False
    assert "prête" not in str(corps)


def test_api_premiers_pas_source_date_jamais_fait(
    client: TestClient,
) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    reponse = client.get("/api/premiers-pas")
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["source"]
    assert corps["date"]
    assert corps["aucun_ecran_ne_dit_prete"] is True
    assert "prête" not in reponse.text
    assert len(corps["etapes"]) == 4
    for etape in corps["etapes"]:
        _affirmer_etape_honnete(etape)
        assert etape["faite"] is False
        assert etape["niveau"] != "fait"
        assert "fait" not in etape["niveau"]
        assert etape["niveau_preuve"] == "réel non vérifié"
        assert etape["date_verification"].startswith("Relevé le ")
        assert etape["date_verification"].endswith(" (non vérifié)")
        assert "Vérifié le" not in etape["date_verification"]
        assert "vérifié le" not in etape["libelle_affichage"]
        assert "Vérifié le" not in etape["libelle_affichage"]
    assert corps["etapes"][0]["niveau"] == "non configuré"
    assert corps["etapes"][3]["niveau"] == "Aucun projet n'existe"
    assert "Relevé le" in corps["etapes"][3]["libelle_affichage"]
    assert "(non vérifié)" in corps["etapes"][3]["libelle_affichage"]


def test_api_lecture_impossible_sans_niveau_invente(
    client: TestClient,
    integrations: IntegrationsMemoire,
) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    integrations.lecture_branchements_reussie = False
    reponse = client.get("/api/premiers-pas")
    assert reponse.status_code == 200
    corps = reponse.json()
    for etape in corps["etapes"][:3]:
        assert etape["niveau"] in {"non vérifié", "Observation indisponible"}
        assert etape["source"]
        assert etape["date"]
        assert etape["faite"] is False
        assert etape["niveau"] != "non configuré"
    assert "prête" not in reponse.text
