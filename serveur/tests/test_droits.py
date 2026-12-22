import uuid
from datetime import UTC, datetime

from rackloom.actions import destination_libelle, enveloppe_personne, message_sans_role
from rackloom.droits import (
    ROLE_ADMIN,
    ROLE_AUDITEUR,
    a_un_role_global,
    a_un_role_projet,
    destination_apres_connexion,
    peut_voir_ecran_sans_role,
    peut_voir_liste_projets,
    sans_role,
)
from rackloom.modeles import Personne, RoleGlobal, RoleProjet


def _personne(
    *,
    globaux: tuple[str, ...] = (),
    projet: tuple[str, ...] = (),
) -> Personne:
    personne = Personne(
        id=uuid.uuid4(),
        identifiant="x@rackloom.demo.invalid",
        nom_affiche="Alex Martin",
        secret_hash="x",
        etat="actif",
        cree_le=datetime.now(UTC),
    )
    personne.roles = [
        RoleGlobal(
            id=uuid.uuid4(),
            personne_id=personne.id,
            role=role,
            attribue_le=datetime.now(UTC),
        )
        for role in globaux
    ]
    personne.roles_projet = [
        RoleProjet(
            id=uuid.uuid4(),
            personne_id=personne.id,
            projet_nom="Atelier",
            role=role,
            attribue_le=datetime.now(UTC),
        )
        for role in projet
    ]
    return personne


def test_administrateur_a_un_role_global_et_n_est_pas_sans_role() -> None:
    admin = _personne(globaux=(ROLE_ADMIN,))
    assert a_un_role_global(admin) is True
    assert a_un_role_projet(admin) is False
    assert sans_role(admin) is False
    assert peut_voir_ecran_sans_role(admin) is False
    assert message_sans_role(admin) is None
    assert destination_apres_connexion(admin) == "premiers_pas"
    assert destination_libelle(admin) == "Premiers pas"
    assert peut_voir_liste_projets(admin) is True


def test_auditeur_global_n_est_pas_sans_role() -> None:
    auditeur = _personne(globaux=(ROLE_AUDITEUR,))
    assert a_un_role_global(auditeur) is True
    assert sans_role(auditeur) is False
    assert peut_voir_ecran_sans_role(auditeur) is False
    assert message_sans_role(auditeur) is None
    assert destination_libelle(auditeur) == "Journal d'audit"
    assert peut_voir_liste_projets(auditeur) is False


def test_utilisateur_projet_n_est_pas_sans_role() -> None:
    referent = _personne(projet=("referent",))
    assert a_un_role_global(referent) is False
    assert a_un_role_projet(referent) is True
    assert sans_role(referent) is False
    assert peut_voir_ecran_sans_role(referent) is False
    assert message_sans_role(referent) is None
    assert destination_apres_connexion(referent) == "role_projet"
    assert destination_libelle(referent) == "role_projet"
    assert peut_voir_liste_projets(referent) is False
    fiche = enveloppe_personne(referent)
    assert fiche["libelle"] == "Actif"
    assert fiche["roles"] == [{"libelle": "Référent", "portee": "Un projet"}]


def test_personne_sans_role_recoit_le_message_du_catalogue() -> None:
    personne = _personne()
    assert sans_role(personne) is True
    assert peut_voir_ecran_sans_role(personne) is True
    message = message_sans_role(personne)
    assert message is not None
    assert "aucun rôle" in message
    assert destination_libelle(personne) == "Sans rôle"
    assert peut_voir_liste_projets(personne) is False
