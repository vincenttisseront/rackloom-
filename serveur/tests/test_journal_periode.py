from datetime import timedelta

from fastapi.testclient import TestClient

from rackloom.horloge import HorlogeFigee
from tests.conftest import SECRET_ADMIN, amorcer, connecter


def _actions(corps: dict) -> list[str]:
    return [entree["action"] for entree in corps["entrees"]]


def test_filtre_periode_change_le_contenu_de_la_liste(
    client: TestClient,
    horloge: HorlogeFigee,
) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    avant = client.get("/api/journal")
    assert avant.status_code == 200
    actions_avant = _actions(avant.json())
    assert "création du premier compte" in actions_avant
    assert "connexion" in actions_avant
    assert avant.json()["periodes_acceptees"] == [
        "Aujourd'hui",
        "Hier",
        "7 derniers jours",
        "30 derniers jours",
    ]

    horloge.avancer(timedelta(days=1))
    reconnecte = connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    assert reconnecte.status_code == 200

    aujourdhui = client.get("/api/journal", params={"periode": "Aujourd'hui"})
    assert aujourdhui.status_code == 200
    actions_aujourdhui = _actions(aujourdhui.json())
    assert "création du premier compte" not in actions_aujourdhui
    assert "connexion" in actions_aujourdhui
    assert actions_aujourdhui != actions_avant

    hier = client.get("/api/journal", params={"periode": "Hier"})
    assert hier.status_code == 200
    actions_hier = _actions(hier.json())
    assert "création du premier compte" in actions_hier
    assert actions_hier != actions_aujourdhui

    horloge.avancer(timedelta(days=2))
    reconnecte_plus_tard = connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    assert reconnecte_plus_tard.status_code == 200
    vide = client.get("/api/journal", params={"periode": "Hier"})
    assert vide.status_code == 200
    assert vide.json()["entrees"] == []
    assert vide.json()["message"] == "Aucune entrée ne correspond à ces filtres."


def test_periode_inconnue_refusee_sans_code_interne(client: TestClient) -> None:
    amorcer(client)
    connecter(client, "camille@rackloom.demo.invalid", SECRET_ADMIN)
    reponse = client.get("/api/journal", params={"periode": "semaine prochaine"})
    assert reponse.status_code == 422
    corps = reponse.json()
    assert corps["motif"] == "Cette période n'est pas reconnue. Choisissez une période proposée."
    assert "periode" not in corps["motif"].lower()
    assert "422" not in corps["motif"]
    assert "semaine prochaine" not in corps["motif"]
