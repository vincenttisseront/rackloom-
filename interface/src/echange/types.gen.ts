/* Généré depuis contrat/echange/. Ne pas éditer. */

export type AccueilEchange = {
  "identite_lisible": string;
  "etat": string;
  "libelle": string;
  "qui_doit_agir": string;
  "action_suivante": string;
  "actions_offertes": Array<ActionOfferte>;
  "sso": CapaciteIndisponible;
  "annuaire": CapaciteIndisponible;
  "champs": Array<ChampSaisie>;
  "bandeau_demonstration": BandeauDemonstration | null;
  "niveau_preuve": string;
  "jeton_csrf": string;
  "aucun_ecran_ne_dit_prete": boolean;
};

export type ActionOfferte = {
  "cle": string;
  "libelle": string;
};

export type AmorcageDemande = {
  "nom_affiche": string;
  "identifiant": string;
  "secret_connexion": string;
  "confirmation_secret": string;
};

export type BadgeSimule = {
  "visible": boolean;
  "libelle": string;
};

export type BandeauDemonstration = {
  "visible": boolean;
  "libelle": string;
};

export type CapaciteIndisponible = {
  "identifiant"?: string | null;
  "nom"?: string | null;
  "libelle": string;
  "niveau"?: string | null;
  "niveau_libelle"?: string | null;
  "actions_offertes"?: Array<ActionOfferte>;
};

export type ChampSaisie = {
  "nom": string;
  "libelle": string;
  "origine": string;
  "origine_libelle": string;
  "origine_si_saisie_libelle": string;
  "secret": boolean;
  "obligatoire": boolean;
  "valeurs"?: Array<string> | null;
};

export type CompteCreationDemande = {
  "nom_affiche": string;
  "identifiant": string;
  "secret_connexion": string;
  "confirmation_secret": string;
};

export type CompteFicheEchange = {
  "reference": string;
  "identite_lisible": string;
  "nom_affiche": string;
  "identifiant": string;
  "etat": string;
  "libelle": string;
  "roles": Array<RoleVisible>;
  "qui_doit_agir": string;
  "action_suivante": string;
  "niveau_preuve": string;
  "badge_simule"?: BadgeSimule | null;
  "actions_offertes"?: Array<ActionOfferte> | null;
  "roles_projet"?: RolesProjetMention | null;
  "bandeau_demonstration"?: BandeauDemonstration | null;
  "champ_preuve"?: ChampSaisie | null;
  "roles_attribuables"?: Array<RoleAttribuable> | null;
};

export type ComptesListeEchange = {
  "identite_lisible": string;
  "etat": string;
  "libelle": string;
  "qui_doit_agir": string;
  "action_suivante": string;
  "actions_offertes": Array<ActionOfferte>;
  "comptes": Array<PersonneVisible>;
  "roles_projet": RolesProjetMention;
  "bandeau_demonstration": BandeauDemonstration | null;
  "niveau_preuve": string;
  "aucun_ecran_ne_dit_prete": boolean;
  "champs_creation": Array<ChampSaisie>;
  "champ_preuve": ChampSaisie;
  "roles_attribuables": Array<RoleAttribuable>;
};

export type ConnexionDemande = {
  "identifiant": string;
  "secret_connexion": string;
};

export type CreationProjetIndisponible = {
  "libelle": string;
  "capacite": string;
  "niveau": string;
  "niveau_libelle": string;
  "actions_offertes"?: Array<ActionOfferte>;
};

export type DemonstrationDemande = {
  "secret_connexion"?: string | null;
};

export type EntreeJournal = {
  "reference": string;
  "identite_lisible": string;
  "date_heure": string;
  "personne": string;
  "action": string;
  "objet": string;
  "action_libelle"?: string | null;
  "objet_libelle"?: string | null;
  "perimetre": string;
  "perimetre_libelle"?: string | null;
  "niveau_preuve": string;
  "etat": string;
  "libelle": string;
  "qui_doit_agir": string;
  "action_suivante": string;
  "actions_offertes"?: Array<ActionOfferte> | null;
  "detail"?: string | null;
};

export type ErreurEchange = {
  "motif": string;
  "qui_doit_agir": string;
  "action_suivante": string;
};

export type EtapePremiersPas = {
  "libelle": string;
  "obligatoire": boolean;
  "niveau": string;
  "capacite": string;
  "faite": boolean;
  "mention"?: string | null;
  "source": string;
  "date": string;
  "date_verification": string;
  "libelle_affichage": string;
  "niveau_preuve": string;
  "fraicheur": string;
};

export type IdentiteDemande = {
  "secret_connexion": string;
};

export type JournalEchange = {
  "identite_lisible": string;
  "etat": string;
  "libelle": string;
  "perimetre": string;
  "perimetre_libelle": string;
  "qui_doit_agir": string;
  "action_suivante": string;
  "niveau_preuve": string;
  "message": string | null;
  "aucun_projet": boolean;
  "mention_filtre_projet": string;
  "filtres": Array<ChampSaisie>;
  "periodes_acceptees": Array<string>;
  "ajout_seul": string;
  "entrees": Array<EntreeJournal>;
  "actions_offertes": Array<ActionOfferte>;
  "bandeau_demonstration": BandeauDemonstration | null;
  "aucun_ecran_ne_dit_prete": boolean;
};

export type PersonneVisible = {
  "reference": string;
  "identite_lisible": string;
  "nom_affiche": string;
  "identifiant": string;
  "etat": string;
  "libelle": string;
  "roles": Array<RoleVisible>;
  "qui_doit_agir": string;
  "action_suivante": string;
  "niveau_preuve": string;
  "badge_simule"?: BadgeSimule | null;
  "actions_offertes"?: Array<ActionOfferte> | null;
};

export type PremiersPasEchange = {
  "identite_lisible": string;
  "etat": string;
  "libelle": string;
  "qui_doit_agir": string;
  "action_suivante": string;
  "niveau_preuve": string;
  "etapes": Array<EtapePremiersPas>;
  "aucun_ecran_ne_dit_prete": boolean;
  "demonstration_active": boolean;
  "badge_simule": BadgeSimule | null;
  "actions_offertes": Array<ActionOfferte>;
  "bandeau_demonstration": BandeauDemonstration | null;
  "source": string;
  "date": string;
  "fraicheur": string;
};

export type PreuveDemande = {
  "secret_connexion"?: string | null;
};

export type ProjetVisible = {
  "identite_lisible": string;
  "libelle": string;
};

export type ProjetsListeEchange = {
  "identite_lisible": string;
  "etat": string;
  "libelle": string;
  "message": string | null;
  "qui_doit_agir": string;
  "action_suivante": string;
  "actions_offertes": Array<ActionOfferte>;
  "projets": Array<ProjetVisible>;
  "creation": CreationProjetIndisponible;
  "bandeau_demonstration": BandeauDemonstration | null;
  "niveau_preuve": string;
  "aucun_ecran_ne_dit_prete": boolean;
  "demonstration_active": boolean;
  "badge_simule"?: BadgeSimule | null;
};

export type RoleAttribuable = {
  "identifiant": string;
  "libelle": string;
  "portee": string;
};

export type RoleDemande = {
  "role": string;
  "portee"?: string;
  "secret_connexion"?: string | null;
};

export type RoleVisible = {
  "libelle": string;
  "portee": string;
};

export type RolesProjetMention = {
  "libelle": string;
  "capacite": string;
};

export type SessionEchange = {
  "identite_lisible": string;
  "personne": PersonneVisible;
  "etat": string;
  "libelle": string;
  "qui_doit_agir": string;
  "action_suivante": string;
  "destination": string;
  "texte_attente"?: string | null;
  "actions_offertes": Array<ActionOfferte>;
  "message_sans_role": string | null;
  "bandeau_demonstration": BandeauDemonstration | null;
  "niveau_preuve": string;
  "aucun_ecran_ne_dit_prete": boolean;
  "jeton_csrf"?: string | null;
  "sso"?: CapaciteIndisponible | null;
  "annuaire"?: CapaciteIndisponible | null;
  "champ_preuve"?: ChampSaisie | null;
};
