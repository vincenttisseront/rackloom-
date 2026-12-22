export type {
  AccueilEchange,
  AmorcageDemande,
  BadgeSimule,
  BandeauDemonstration,
  ConnexionDemande,
  CreationProjetIndisponible,
  ErreurEchange,
  JournalEchange,
  PersonneVisible,
  PremiersPasEchange,
  ProjetVisible,
  ProjetsListeEchange,
  RoleDemande,
  SessionEchange,
} from "./types.gen";

export type ActionOfferte = {
  cle?: string;
  identifiant?: string;
  libelle: string;
  exige_preuve_identite?: boolean;
  destination?: string;
};

export type Bandeau = {
  visible: boolean;
  libelle: string;
};

export type ChampSaisie = {
  nom: string;
  libelle: string;
  origine_libelle?: string;
  origine_si_saisie_libelle?: string;
  secret?: boolean;
  obligatoire?: boolean;
  valeurs?: string[] | null;
};

export type CapaciteIndisponible = {
  identifiant?: string;
  nom?: string;
  libelle: string;
  niveau?: string;
  niveau_libelle?: string;
  actions_offertes?: ActionOfferte[];
};

export type ObjetVisible = {
  identite_lisible: string;
  etat: string;
  libelle: string;
  qui_doit_agir: string;
  action_suivante: string;
  actions_offertes: ActionOfferte[];
  niveau_preuve?: string;
  badge_simule?: { visible: boolean; libelle: string } | null;
  bandeau?: Bandeau | null;
  bandeau_demonstration?: Bandeau | null;
  navigation?: ActionOfferte[];
};

export type ErreurLisible = {
  motif: string;
  qui_doit_agir: string;
  action_suivante: string;
};

export type EtapePremiersPas = {
  identite_lisible?: string;
  libelle: string;
  obligatoire: boolean;
  niveau?: string;
  niveau_libelle?: string;
  mention?: string | null;
  capacite?: string;
  faite?: boolean;
  source?: string;
  date?: string;
  date_verification?: string;
  libelle_affichage?: string;
  niveau_preuve?: string;
  fraicheur?: string;
  actions_offertes?: ActionOfferte[];
  capacites?: CapaciteIndisponible[];
};

export type RoleVisible = {
  libelle: string;
  portee?: string;
};

export type CompteVisible = ObjetVisible & {
  nom_affiche: string;
  identifiant?: string;
  identifiant_connexion?: string;
  roles?: RoleVisible[];
  roles_libelles?: string[];
  reference: string;
  champ_preuve?: ChampSaisie | null;
  roles_attribuables?: { identifiant: string; libelle: string }[];
};

export type EntreeJournal = ObjetVisible & {
  date_heure: string;
  personne: string;
  action?: string;
  objet?: string;
  action_libelle?: string;
  objet_libelle?: string;
  perimetre?: string;
  perimetre_libelle?: string;
  detail?: string | null;
  reference: string;
};

export type ReponseAccueil = ObjetVisible & {
  destination?: string;
  sso: CapaciteIndisponible;
  annuaire: CapaciteIndisponible;
  champs?: ChampSaisie[];
  jeton_csrf?: string;
  aucun_ecran_ne_dit_prete?: boolean;
  bandeau_demonstration?: Bandeau | null;
};

export type ReponseSession = ObjetVisible & {
  destination: string;
  personne?: {
    nom_affiche: string;
    roles_libelles: string[];
  };
  champ_preuve?: ChampSaisie;
  message_sans_role?: string | null;
  texte_attente?: string | null;
  jeton_csrf?: string;
};

export type ReponsePremiersPas = ObjetVisible & {
  etapes: EtapePremiersPas[];
  aucun_ecran_ne_dit_prete?: boolean;
  source?: string;
  date?: string;
  fraicheur?: string;
};

export type ReponseProjets = ObjetVisible & {
  message?: string | null;
  projets: { identite_lisible: string; libelle: string }[];
  creation: {
    libelle: string;
    capacite: string;
    niveau: string;
    niveau_libelle: string;
    actions_offertes?: ActionOfferte[];
  };
  aucun_ecran_ne_dit_prete?: boolean;
};

export type ReponseComptes = ObjetVisible & {
  comptes: CompteVisible[];
  roles_projet?: {
    libelle: string;
    mention?: string;
    capacite?: string;
    capacites?: CapaciteIndisponible[];
  };
  champs_creation?: ChampSaisie[];
  champ_preuve?: ChampSaisie;
  roles_attribuables?: { identifiant: string; libelle: string }[];
};

export type ReponseJournal = ObjetVisible & {
  perimetre?: string;
  perimetre_libelle?: string;
  entrees: EntreeJournal[];
  message?: string | null;
  message_liste_vide?: string;
  filtres?: ChampSaisie[];
  projets_disponibles?: { identite_lisible: string }[];
  mention_filtre_projet?: string;
  ajout_seul?: string;
  aucun_projet?: boolean;
  periodes_acceptees?: string[];
};

export type ReponseEcriture = ObjetVisible & {
  destination?: string;
};
