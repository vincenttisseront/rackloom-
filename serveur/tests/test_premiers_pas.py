from rackloom.integrations import IntegrationsMemoire
from rackloom.premiers_pas import appliance_dite_prete, construire


def test_sans_projet_appliance_jamais_prete() -> None:
    assert appliance_dite_prete(projets_existants=0, etapes_obligatoires_faites=True) is False
    assert appliance_dite_prete(projets_existants=0, etapes_obligatoires_faites=False) is False


def test_premiers_pas_liste_les_manques_reels() -> None:
    corps = construire(IntegrationsMemoire(), demonstration_active=False, projets_existants=0)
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
