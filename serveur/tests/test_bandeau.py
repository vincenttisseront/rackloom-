from rackloom.bandeau import badge_simule, bandeau


def test_bandeau_seulement_si_mode_actif() -> None:
    assert bandeau(False) is None
    assert bandeau(True)["libelle"] == "Mode démonstration actif"


def test_badge_simule_seulement_si_produit_par_demonstration() -> None:
    assert badge_simule(produit_par_demonstration=False) is None
    assert badge_simule(produit_par_demonstration=True)["libelle"] == "Simulé"
