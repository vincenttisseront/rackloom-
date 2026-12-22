"""Schémas d'échange. Toute entrée refuse les champs inconnus."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AmorcageDemande(Strict):
    nom_affiche: str = Field(min_length=1)
    identifiant: str = Field(min_length=1)
    secret_connexion: str = Field(min_length=1)
    confirmation_secret: str = Field(min_length=1)


class ConnexionDemande(Strict):
    identifiant: str = Field(min_length=1)
    secret_connexion: str = Field(min_length=1)


class IdentiteDemande(Strict):
    secret_connexion: str = Field(min_length=1)


class CompteCreationDemande(Strict):
    nom_affiche: str = Field(min_length=1)
    identifiant: str = Field(min_length=1)
    secret_connexion: str = Field(min_length=1)
    confirmation_secret: str = Field(min_length=1)


class PreuveDemande(Strict):
    secret_connexion: str | None = None


class RoleDemande(Strict):
    role: str = Field(min_length=1)
    portee: str = "globale"
    secret_connexion: str | None = None


class DemonstrationDemande(Strict):
    secret_connexion: str | None = None


class ActionOfferte(BaseModel):
    cle: str
    libelle: str


class ErreurEchange(BaseModel):
    motif: str
    qui_doit_agir: str
    action_suivante: str


class ChampSaisie(BaseModel):
    nom: str
    libelle: str
    origine: str
    origine_libelle: str
    origine_si_saisie_libelle: str
    secret: bool
    obligatoire: bool
    valeurs: list[str] | None = None


class RoleAttribuable(BaseModel):
    identifiant: str
    libelle: str
    portee: str


class CapaciteIndisponible(BaseModel):
    identifiant: str | None = None
    nom: str | None = None
    libelle: str
    niveau: str | None = None
    niveau_libelle: str | None = None
    actions_offertes: list[ActionOfferte] = []


class BandeauDemonstration(BaseModel):
    visible: bool
    libelle: str


class BadgeSimule(BaseModel):
    visible: bool
    libelle: str


class RoleVisible(BaseModel):
    libelle: str
    portee: str


class PersonneVisible(BaseModel):
    reference: str
    identite_lisible: str
    nom_affiche: str
    identifiant: str
    etat: str
    libelle: str
    roles: list[RoleVisible]
    qui_doit_agir: str
    action_suivante: str
    niveau_preuve: str
    badge_simule: BadgeSimule | None = None
    actions_offertes: list[ActionOfferte] | None = None


class RolesProjetMention(BaseModel):
    libelle: str
    capacite: str


class ComptesListeEchange(BaseModel):
    identite_lisible: str
    etat: str
    libelle: str
    qui_doit_agir: str
    action_suivante: str
    actions_offertes: list[ActionOfferte]
    comptes: list[PersonneVisible]
    roles_projet: RolesProjetMention
    bandeau_demonstration: BandeauDemonstration | None
    niveau_preuve: str
    aucun_ecran_ne_dit_prete: bool
    champs_creation: list[ChampSaisie]
    champ_preuve: ChampSaisie
    roles_attribuables: list[RoleAttribuable]


class CompteFicheEchange(PersonneVisible):
    roles_projet: RolesProjetMention | None = None
    bandeau_demonstration: BandeauDemonstration | None = None
    champ_preuve: ChampSaisie | None = None
    roles_attribuables: list[RoleAttribuable] | None = None


class AccueilEchange(BaseModel):
    identite_lisible: str
    etat: str
    libelle: str
    qui_doit_agir: str
    action_suivante: str
    actions_offertes: list[ActionOfferte]
    sso: CapaciteIndisponible
    annuaire: CapaciteIndisponible
    champs: list[ChampSaisie]
    bandeau_demonstration: BandeauDemonstration | None
    niveau_preuve: str
    jeton_csrf: str
    aucun_ecran_ne_dit_prete: bool


class SessionEchange(BaseModel):
    identite_lisible: str
    personne: PersonneVisible
    etat: str
    libelle: str
    qui_doit_agir: str
    action_suivante: str
    destination: str
    texte_attente: str | None = None
    actions_offertes: list[ActionOfferte]
    message_sans_role: str | None
    bandeau_demonstration: BandeauDemonstration | None
    niveau_preuve: str
    aucun_ecran_ne_dit_prete: bool
    jeton_csrf: str | None = None
    sso: CapaciteIndisponible | None = None
    annuaire: CapaciteIndisponible | None = None
    champ_preuve: ChampSaisie | None = None


class EtapePremiersPas(BaseModel):
    libelle: str
    obligatoire: bool
    niveau: str
    capacite: str
    faite: bool
    mention: str | None = None
    source: str
    date: str
    date_verification: str
    libelle_affichage: str
    niveau_preuve: str
    fraicheur: str


class CreationProjetIndisponible(BaseModel):
    libelle: str
    capacite: str
    niveau: str
    niveau_libelle: str
    actions_offertes: list[ActionOfferte] = []


class ProjetVisible(BaseModel):
    identite_lisible: str
    libelle: str


class ProjetsListeEchange(BaseModel):
    identite_lisible: str
    etat: str
    libelle: str
    message: str | None
    qui_doit_agir: str
    action_suivante: str
    actions_offertes: list[ActionOfferte]
    projets: list[ProjetVisible]
    creation: CreationProjetIndisponible
    bandeau_demonstration: BandeauDemonstration | None
    niveau_preuve: str
    aucun_ecran_ne_dit_prete: bool
    demonstration_active: bool
    badge_simule: BadgeSimule | None = None


class PremiersPasEchange(BaseModel):
    identite_lisible: str
    etat: str
    libelle: str
    qui_doit_agir: str
    action_suivante: str
    niveau_preuve: str
    etapes: list[EtapePremiersPas]
    aucun_ecran_ne_dit_prete: bool
    demonstration_active: bool
    badge_simule: BadgeSimule | None
    actions_offertes: list[ActionOfferte]
    bandeau_demonstration: BandeauDemonstration | None
    source: str
    date: str
    fraicheur: str


class EntreeJournal(BaseModel):
    reference: str
    identite_lisible: str
    date_heure: str
    personne: str
    action: str
    objet: str
    action_libelle: str | None = None
    objet_libelle: str | None = None
    perimetre: str
    perimetre_libelle: str | None = None
    niveau_preuve: str
    etat: str
    libelle: str
    qui_doit_agir: str
    action_suivante: str
    actions_offertes: list[ActionOfferte] | None = None
    detail: str | None = None


class JournalEchange(BaseModel):
    identite_lisible: str
    etat: str
    libelle: str
    perimetre: str
    perimetre_libelle: str
    qui_doit_agir: str
    action_suivante: str
    niveau_preuve: str
    message: str | None
    aucun_projet: bool
    mention_filtre_projet: str
    filtres: list[ChampSaisie]
    periodes_acceptees: list[str]
    ajout_seul: str
    entrees: list[EntreeJournal]
    actions_offertes: list[ActionOfferte]
    bandeau_demonstration: BandeauDemonstration | None
    aucun_ecran_ne_dit_prete: bool
