from rackloom.actions import actions_accueil, actions_journal, actions_session
from rackloom.droits import ROLE_ADMIN, ROLE_AUDITEUR
from rackloom.modeles import Personne, RoleGlobal
import uuid
from datetime import UTC, datetime


def _personne(*roles: str) -> Personne:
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
        for role in roles
    ]
    personne.roles_projet = []
    return personne


def test_accueil_non_amorce_n_offre_que_le_premier_compte() -> None:
    actions = actions_accueil(amorcee=False)
    assert [a["libelle"] for a in actions] == ["Créer le compte administrateur"]


def test_accueil_amorce_offre_la_connexion() -> None:
    actions = actions_accueil(amorcee=True)
    assert [a["libelle"] for a in actions] == ["Se connecter"]


def test_auditeur_n_offre_aucune_ecriture() -> None:
    actions = actions_session(_personne(ROLE_AUDITEUR), demonstration_active=False)
    libelles = [a["libelle"] for a in actions]
    assert "Journal d'audit" in libelles
    assert "Créer un compte" not in libelles
    assert "Attribuer un rôle" not in libelles
    assert "Activer le mode démonstration" not in libelles


def test_journal_n_offre_que_filtrer_et_voir_le_detail() -> None:
    actions = actions_journal()
    assert [a["libelle"] for a in actions] == ["Filtrer", "Voir le détail"]
    libelles = [a["libelle"] for a in actions]
    assert "Se déconnecter" not in libelles
    assert "Créer un compte" not in libelles
    assert "Attribuer un rôle" not in libelles
    assert "Retirer un rôle" not in libelles


def test_administrateur_offre_comptes_journal_et_demonstration() -> None:
    actions = actions_session(_personne(ROLE_ADMIN), demonstration_active=False)
    libelles = [a["libelle"] for a in actions]
    assert "Créer un compte" in libelles
    assert "Premiers pas" in libelles
    assert "Projets" in libelles
    assert "Activer le mode démonstration" in libelles
    assert "Créer un premier projet" not in libelles
