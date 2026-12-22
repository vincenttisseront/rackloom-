from rackloom.catalogue import LIBELLES, TEXTE_GENERIQUE, catalogue_export, libelle


def test_libelle_manquant_utilise_le_texte_generique() -> None:
    assert libelle("etat.inconnu") == TEXTE_GENERIQUE
    assert "inconnu" not in libelle("etat.inconnu")


def test_catalogue_contient_les_libelles_i01_et_d_honnetete() -> None:
    export = catalogue_export()
    assert export["libelles"]["premiers_pas.ecran"] == "Premiers pas"
    assert export["libelles"]["demonstration.actif"] == "Mode démonstration actif"
    assert export["libelles"]["honnetete.succes"] == "Succès"
    assert export["libelles"]["honnetete.termine_simule"] == "Terminé (simulé)"
    assert export["libelles"]["badge.simule"] == "Simulé"
    assert "prête" not in export["libelles"]["premiers_pas.incomplet"]
    assert LIBELLES["journal.action.amorcage"] == "création du premier compte"
    assert export["libelles"]["ecran.projets"] == "Projets"
    assert export["libelles"]["projets.aucun"] == "Aucun projet n'existe"
    assert export["libelles"]["projets.creation"] == "Créer un premier projet"
    assert export["libelles"]["action.ouvrir_projets"] == "Projets"
    assert export["libelles"]["action.filtrer"] == "Filtrer"
    assert "prête" not in export["libelles"]["projets.aucun"]
    assert export["libelles"]["motif.objet_inexistant"] == "L'objet n'existe pas."
    assert export["libelles"]["acteur.personne"] == "La personne"
    assert export["libelles"]["suite.revenir_perimetre"] == "Revenir à un écran de son périmètre."
    assert export["periodes_journal"] == [
        "Aujourd'hui",
        "Hier",
        "7 derniers jours",
        "30 derniers jours",
    ]
    assert export["libelles"]["source.faits_integration"] == "Faits d'intégration de l'appliance"
    assert export["libelles"]["source.projets_appliance"] == "Registre des projets de l'appliance"
    assert export["libelles"]["date.verifie_le"] == "Vérifié le"
    assert export["libelles"]["date.releve_le"] == "Relevé le"
    assert export["libelles"]["date.non_verifie"] == "(non vérifié)"
    assert export["libelles"]["date.simule_le"] == "Simulé le"
    assert export["libelles"]["suite.aucune_action"] == "Aucune action attendue de votre part"
    assert "premiers_pas.verifie_le" not in export["libelles"]


def test_catalogue_contient_les_libelles_de_champs_et_filtres() -> None:
    export = catalogue_export()
    valeurs = set(export["libelles"].values())
    for attendu in [
        "Nom affiché",
        "Identifiant de connexion",
        "Secret de connexion",
        "Confirmation du secret",
        "Secret initial",
        "Personne",
        "Action",
        "Projet",
        "Période",
        "Depuis",
        "Jusqu'à",
        "Aujourd'hui",
        "Hier",
        "7 derniers jours",
        "30 derniers jours",
        "saisie par vous",
        "manquante",
        "SSO",
        "Annuaire",
        "La connexion a échoué",
        "Libellé indisponible",
    ]:
        if attendu == "Libellé indisponible":
            assert export["texte_generique"] == attendu
        else:
            assert attendu in valeurs
    assert export["texte_generique"] == TEXTE_GENERIQUE


def test_aucun_libelle_n_est_un_code_interne() -> None:
    for valeur in LIBELLES.values():
        assert valeur
        assert not valeur.startswith("I0")
        assert "ADR" not in valeur
