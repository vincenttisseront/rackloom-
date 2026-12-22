"""Droits I01. Hors périmètre : l'objet n'existe pas. Dans le périmètre sans droit : refus."""

from __future__ import annotations

from rackloom.modeles import Personne, RoleGlobal

ROLE_ADMIN = "administrateur_plateforme"
ROLE_AUDITEUR = "auditeur"


def roles_actifs(personne: Personne) -> list[str]:
    return [role.role for role in personne.roles if role.retire_le is None]


def est_admin(personne: Personne) -> bool:
    return ROLE_ADMIN in roles_actifs(personne)


def est_auditeur_global(personne: Personne) -> bool:
    return ROLE_AUDITEUR in roles_actifs(personne)


def sans_role(personne: Personne) -> bool:
    return not roles_actifs(personne)


def peut_lire_journal(personne: Personne) -> bool:
    return est_admin(personne) or est_auditeur_global(personne)


def peut_voir_premiers_pas(personne: Personne) -> bool:
    return est_admin(personne)


def peut_gerer_comptes(personne: Personne) -> bool:
    return est_admin(personne)


def destination_apres_connexion(personne: Personne) -> str:
    if est_admin(personne):
        return "premiers_pas"
    if est_auditeur_global(personne):
        return "journal"
    return "sans_role"


def compter_admins_actifs(personnes: list[Personne]) -> int:
    total = 0
    for personne in personnes:
        if personne.etat != "actif":
            continue
        if any(role.role == ROLE_ADMIN and role.retire_le is None for role in personne.roles):
            total += 1
    return total


def role_global_actif(personne: Personne, role: str) -> RoleGlobal | None:
    for lien in personne.roles:
        if lien.role == role and lien.retire_le is None:
            return lien
    return None
