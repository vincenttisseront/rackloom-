/**
 * Réponses figées conformes au contrat I01, utilisées tant que le serveur
 * n'est pas joignable. Les libellés viennent de ces réponses, jamais de l'écran.
 */
import type {
  ActionOfferte,
  Bandeau,
  CapaciteIndisponible,
  ChampSaisie,
  CompteVisible,
  EntreeJournal,
  ErreurLisible,
  ReponseAccueil,
  ReponseComptes,
  ReponseJournal,
  ReponsePremiersPas,
  ReponseProjets,
  ReponseSession,
} from "../types";

type RoleGlobal = "administrateur" | "auditeur";

export type SecretsJeuFige = {
  admin: string;
  auditeur: string;
  sansRole: string;
};

type CompteInterne = {
  reference: string;
  nom_affiche: string;
  identifiant: string;
  secret: string;
  retire: boolean;
  roles: RoleGlobal[];
};

type SessionInterne = {
  referenceCompte: string;
};

type JournalInterne = {
  reference: string;
  date_heure: string;
  personne: string;
  action_libelle: string;
  objet_libelle: string;
  detail: string;
};

const SSO: CapaciteIndisponible = {
  identifiant: "sso",
  libelle: "SSO",
  niveau_libelle: "non disponible",
};

const ANNUAIRE: CapaciteIndisponible = {
  identifiant: "annuaire",
  libelle: "Annuaire",
  niveau_libelle: "non disponible",
};

function maintenant(): string {
  return new Date().toISOString();
}

function bandeau(actif: boolean): Bandeau | null {
  if (!actif) return null;
  return {
    visible: true,
    libelle: "Mode démonstration actif",
  };
}

function action(
  identifiant: string,
  libelle: string,
  extra: Partial<ActionOfferte> = {},
): ActionOfferte {
  return { cle: identifiant, identifiant, libelle, ...extra };
}

export class MagasinFige {
  private comptes: CompteInterne[] = [];
  private session: SessionInterne | null = null;
  private demo = false;
  private journal: JournalInterne[] = [];
  private seq = 1;
  private expiree = false;
  private secretsJeu: SecretsJeuFige | null = null;

  constructor(jeu: "neuve" | "demo", secretsJeu?: SecretsJeuFige) {
    this.secretsJeu = secretsJeu ?? null;
    if (jeu === "demo") this.chargerDemo();
  }

  reinitialiser(jeu: "neuve" | "demo", secretsJeu?: SecretsJeuFige): void {
    this.comptes = [];
    this.session = null;
    this.demo = false;
    this.journal = [];
    this.seq = 1;
    this.expiree = false;
    if (secretsJeu) this.secretsJeu = secretsJeu;
    if (jeu === "demo") this.chargerDemo();
  }

  lireAccueil(): ReponseAccueil {
    if (this.session && !this.expiree) {
      const session = this.lireSession();
      if ("motif" in session) {
        this.session = null;
      } else {
      return {
        identite_lisible: "Rackloom",
        etat: "session",
        libelle: session.libelle,
        qui_doit_agir: session.qui_doit_agir,
        action_suivante: session.action_suivante,
        actions_offertes: session.actions_offertes,
        destination: session.destination,
        bandeau: bandeau(this.demo),
        sso: SSO,
        annuaire: ANNUAIRE,
        navigation: session.navigation ?? [],
      };
      }
    }
    if (this.comptes.length === 0) {
      return {
        identite_lisible: "Rackloom",
        etat: "non_amorcee",
        libelle: "Créer le premier compte",
        qui_doit_agir: "La première personne",
        action_suivante: "Créer le compte administrateur de plateforme",
        actions_offertes: [
          action("creer_premier_compte", "Créer le compte administrateur", {
            destination: "amorcage",
          }),
        ],
        destination: "amorcage",
        bandeau: bandeau(this.demo),
        sso: SSO,
        annuaire: ANNUAIRE,
        champs: this.champsAmorcage(),
        navigation: [],
      };
    }
    return {
      identite_lisible: "Rackloom",
      etat: "session_absente",
      libelle: this.expiree ? "La session a expiré" : "Connexion",
      qui_doit_agir: "La personne",
      action_suivante: this.expiree ? "Se reconnecter" : "Se connecter",
      actions_offertes: [action("se_connecter", "Se connecter", { destination: "connexion" })],
      destination: "connexion",
      bandeau: bandeau(this.demo),
      sso: SSO,
      annuaire: ANNUAIRE,
      champs: this.champsConnexion(),
      navigation: [],
    };
  }

  creerPremierCompte(saisie: {
    nom_affiche: string;
    identifiant: string;
    secret: string;
    confirmation: string;
  }): ReponseSession | ErreurLisible {
    if (this.comptes.length > 0) {
      return this.erreur(
        "Le premier compte existe déjà. L’amorçage n’est plus proposé.",
        "La personne",
        "Se connecter, ou s’adresser à un administrateur de plateforme.",
      );
    }
    const manque = this.champManquant(saisie, [
      ["nom_affiche", "Nom affiché"],
      ["identifiant", "Identifiant de connexion"],
      ["secret", "Secret de connexion"],
      ["confirmation", "Confirmation du secret"],
    ]);
    if (manque) return manque;
    if (saisie.secret !== saisie.confirmation) {
      return this.erreur(
        "Les deux saisies du secret ne correspondent pas.",
        "La première personne",
        "Saisir à nouveau le secret et sa confirmation.",
      );
    }
    if (saisie.secret.length < 8) {
      return this.erreur(
        "Le secret de connexion est trop faible.",
        "La première personne",
        "Saisir un autre secret.",
      );
    }
    const compte = this.ajouterCompte(saisie.nom_affiche, saisie.identifiant, saisie.secret, [
      "administrateur",
    ]);
    this.journaliser(compte.nom_affiche, "création du premier compte", compte.nom_affiche);
    return {
      identite_lisible: compte.nom_affiche,
      etat: "amorcee",
      libelle: "Connexion",
      qui_doit_agir: "La personne qui vient de créer le compte",
      action_suivante: "Se connecter",
      actions_offertes: [action("se_connecter", "Se connecter", { destination: "connexion" })],
      destination: "connexion",
      bandeau: bandeau(this.demo),
    };
  }

  seConnecter(saisie: { identifiant: string; secret: string }): ReponseSession | ErreurLisible {
    const compte = this.comptes.find((c) => c.identifiant === saisie.identifiant);
    if (!compte || compte.secret !== saisie.secret) {
      this.journaliser("Personne non identifiée", "échec de connexion", "Connexion");
      return this.erreur(
        "La connexion a échoué.",
        "La personne",
        "Vérifier la saisie, ou s’adresser à un administrateur de plateforme.",
      );
    }
    if (compte.retire) {
      this.journaliser(compte.nom_affiche, "échec de connexion", compte.nom_affiche);
      return this.erreur(
        "Ce compte ne peut plus se connecter.",
        "Un administrateur de plateforme",
        "S’adresser à un administrateur.",
      );
    }
    this.session = { referenceCompte: compte.reference };
    this.expiree = false;
    this.journaliser(compte.nom_affiche, "connexion", compte.nom_affiche);
    return this.lireSession();
  }

  seDeconnecter(): ReponseAccueil {
    const compte = this.compteSession();
    if (compte) this.journaliser(compte.nom_affiche, "déconnexion", compte.nom_affiche);
    this.session = null;
    return this.lireAccueil();
  }

  lireSession(): ReponseSession | ErreurLisible {
    const compte = this.exigerSession();
    if ("motif" in compte) {
      return compte;
    }
    const dest = this.destinationPour(compte);
    const sansRole = compte.roles.length === 0;
    return {
      identite_lisible: compte.nom_affiche,
      etat: "ouverte",
      libelle: sansRole
        ? "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme."
        : "Connecté",
      qui_doit_agir: this.quiPour(compte),
      action_suivante: this.suivantePour(compte),
      actions_offertes: this.actionsSession(compte),
      destination: dest,
      bandeau: bandeau(this.demo),
      navigation: this.navigationPour(compte),
      personne: {
        nom_affiche: compte.nom_affiche,
        roles_libelles: this.libellesRoles(compte),
      },
      champ_preuve: {
        nom: "secret",
        libelle: "Secret de connexion",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        secret: true,
        obligatoire: true,
      },
    };
  }

  confirmerIdentite(secret: string): { acceptee: true } | ErreurLisible {
    const compte = this.exigerSession();
    if ("motif" in compte) return compte;
    if (compte.secret !== secret) {
      this.journaliser(compte.nom_affiche, "preuve d’identité refusée", compte.nom_affiche);
      return this.erreur(
        "La preuve a été refusée. L’état n’est pas modifié.",
        "La personne",
        "Fournir à nouveau la preuve, ou abandonner.",
      );
    }
    return { acceptee: true };
  }

  lirePremiersPas(): ReponsePremiersPas | ErreurLisible {
    const compte = this.exigerAdmin();
    if ("motif" in compte) return compte;
    return {
      identite_lisible: "Premiers pas",
      etat: "incomplet",
      libelle: "Premiers pas",
      qui_doit_agir: "L’administrateur",
      action_suivante: "Lire le premier manque affiché",
      actions_offertes: this.actionsAdmin(compte),
      navigation: this.navigationPour(compte),
      bandeau: bandeau(this.demo),
      niveau_preuve: "réel non vérifié",
      aucun_ecran_ne_dit_prete: true,
      etapes: [
        {
          libelle: "Connecter vCenter",
          niveau: "non configuré",
          obligatoire: true,
          capacite: "non disponible",
          faite: false,
        },
        {
          libelle: "Connecter GitHub",
          niveau: "non configuré",
          obligatoire: true,
          capacite: "non disponible",
          faite: false,
        },
        {
          libelle: "Connecter l'IA (facultatif)",
          niveau: "non configuré",
          obligatoire: false,
          capacite: "non disponible",
          mention: "L'appliance fonctionne sans IA",
          faite: false,
        },
        {
          libelle: "Créer un premier projet",
          niveau: "Aucun projet n'existe",
          obligatoire: true,
          capacite: "non disponible",
          faite: false,
        },
      ],
    };
  }

  listerComptes(): ReponseComptes | ErreurLisible {
    const compte = this.exigerAdmin();
    if ("motif" in compte) return compte;
    return {
      identite_lisible: "Comptes",
      etat: "liste",
      libelle: "Comptes",
      qui_doit_agir: "L’administrateur",
      action_suivante: "Attribuer un rôle, ou ouvrir Premiers pas",
      actions_offertes: [
        action("creer_compte", "Créer un compte", { destination: "comptes" }),
        ...this.actionsAdmin(compte),
      ],
      navigation: this.navigationPour(compte),
      bandeau: bandeau(this.demo),
      comptes: this.comptes.map((c) => this.compteVisible(c, compte)),
      roles_projet: {
        libelle: "Rôles par projet",
        mention: "Aucun projet n’existe encore. La création d’un projet est « non disponible ».",
        capacites: [
          {
            identifiant: "projet",
            libelle: "Créer un premier projet",
            niveau_libelle: "non disponible",
          },
        ],
      },
      champs_creation: this.champsCreation(),
      champ_preuve: {
        nom: "secret",
        libelle: "Secret de connexion",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        secret: true,
        obligatoire: true,
      },
      roles_attribuables: [
        { identifiant: "administrateur", libelle: "Administrateur de plateforme" },
        { identifiant: "auditeur", libelle: "Auditeur" },
      ],
    };
  }

  lireCompte(reference: string): CompteVisible | ErreurLisible {
    const admin = this.exigerAdmin();
    if ("motif" in admin) return admin;
    const cible = this.comptes.find((c) => c.reference === reference);
    if (!cible) {
      return this.erreur("L’objet n’existe pas.", "La personne", "Revenir à un écran de son périmètre.");
    }
    return this.compteVisible(cible, admin);
  }

  creerCompte(saisie: {
    nom_affiche: string;
    identifiant: string;
    secret: string;
    confirmation: string;
  }): CompteVisible | ErreurLisible {
    const admin = this.exigerAdmin();
    if ("motif" in admin) return admin;
    const manque = this.champManquant(saisie, [
      ["nom_affiche", "Nom affiché"],
      ["identifiant", "Identifiant de connexion"],
      ["secret", "Secret initial"],
      ["confirmation", "Confirmation du secret"],
    ]);
    if (manque) return manque;
    if (saisie.secret !== saisie.confirmation) {
      return this.erreur(
        "Les deux saisies du secret ne correspondent pas.",
        "L’administrateur",
        "Saisir un autre secret.",
      );
    }
    if (this.comptes.some((c) => c.identifiant === saisie.identifiant)) {
      return this.erreur(
        "Cet identifiant est déjà utilisé.",
        "L’administrateur",
        "Choisir un autre identifiant, ou ouvrir le compte existant.",
      );
    }
    const cree = this.ajouterCompte(saisie.nom_affiche, saisie.identifiant, saisie.secret, []);
    this.journaliser(admin.nom_affiche, "création de compte", cree.nom_affiche);
    return this.compteVisible(cree, admin);
  }

  retirerCompte(reference: string, secret: string): CompteVisible | ErreurLisible {
    const admin = this.exigerAdmin();
    if ("motif" in admin) return admin;
    const preuve = this.confirmerIdentite(secret);
    if ("motif" in preuve) return preuve;
    const cible = this.comptes.find((c) => c.reference === reference);
    if (!cible) {
      return this.erreur("L’objet n’existe pas.", "La personne", "Revenir à un écran de son périmètre.");
    }
    if (this.estDernierAdmin(cible)) {
      this.journaliser(admin.nom_affiche, "action refusée", cible.nom_affiche);
      return this.erreur(
        "Il doit rester au moins un administrateur de plateforme capable de se connecter.",
        "L’administrateur",
        "Attribuer d’abord le rôle à une autre personne, puis retirer.",
      );
    }
    cible.retire = true;
    this.journaliser(admin.nom_affiche, "retrait de compte", cible.nom_affiche);
    return this.compteVisible(cible, admin);
  }

  attribuerRole(
    reference: string,
    role: string,
    secret: string,
  ): CompteVisible | ErreurLisible {
    const admin = this.exigerAdmin();
    if ("motif" in admin) return admin;
    if (!secret) {
      return this.erreur(
        "La preuve d’identité récente est exigée pour attribuer ou retirer un rôle.",
        "L’administrateur",
        "Fournir la preuve, puis confirmer.",
      );
    }
    const preuve = this.confirmerIdentite(secret);
    if ("motif" in preuve) return preuve;
    if (role === "operateur" || role === "approbateur") {
      this.journaliser(admin.nom_affiche, "action refusée", "Rôle de projet");
      return this.erreur(
        "Ces rôles sont attribués par le référent du projet. Aucun projet n’existe ; la création de projet est « non disponible ».",
        "Le référent, lorsque les projets auront été livrés",
        "Lire le motif.",
      );
    }
    if (role !== "administrateur" && role !== "auditeur") {
      return this.erreur(
        "Aucun projet n’existe encore. La création d’un projet est « non disponible ».",
        "L’administrateur",
        "Revenir aux rôles globaux, ou lire Premiers pas.",
      );
    }
    const cible = this.comptes.find((c) => c.reference === reference);
    if (!cible) {
      return this.erreur("L’objet n’existe pas.", "La personne", "Revenir à un écran de son périmètre.");
    }
    if (cible.roles.includes(role)) {
      return this.erreur(
        "Le rôle est déjà attribué.",
        "L’administrateur",
        "Revenir à la liste des comptes.",
      );
    }
    cible.roles.push(role);
    this.journaliser(admin.nom_affiche, "attribution de rôle", cible.nom_affiche);
    return this.compteVisible(cible, admin);
  }

  retirerRole(reference: string, role: string, secret: string): CompteVisible | ErreurLisible {
    const admin = this.exigerAdmin();
    if ("motif" in admin) return admin;
    if (!secret) {
      return this.erreur(
        "La preuve d’identité récente est exigée pour attribuer ou retirer un rôle.",
        "L’administrateur",
        "Fournir la preuve, puis confirmer.",
      );
    }
    const preuve = this.confirmerIdentite(secret);
    if ("motif" in preuve) return preuve;
    const cible = this.comptes.find((c) => c.reference === reference);
    if (!cible) {
      return this.erreur("L’objet n’existe pas.", "La personne", "Revenir à un écran de son périmètre.");
    }
    if (role !== "administrateur" && role !== "auditeur") {
      return this.erreur(
        "Ce rôle n’est pas attribué à cette personne.",
        "L’administrateur",
        "Revenir à la liste des comptes.",
      );
    }
    if (!cible.roles.includes(role)) {
      return this.erreur(
        "Ce rôle n’est pas attribué à cette personne.",
        "L’administrateur",
        "Revenir à la liste des comptes.",
      );
    }
    if (role === "administrateur" && this.estDernierAdmin(cible)) {
      this.journaliser(admin.nom_affiche, "action refusée", cible.nom_affiche);
      return this.erreur(
        "Il doit rester au moins un administrateur de plateforme capable de se connecter.",
        "L’administrateur",
        "Attribuer d’abord le rôle à une autre personne.",
      );
    }
    cible.roles = cible.roles.filter((r) => r !== role);
    this.journaliser(admin.nom_affiche, "retrait de rôle", cible.nom_affiche);
    return this.compteVisible(cible, admin);
  }

  lireJournal(filtres: {
    personne?: string;
    action?: string;
    projet?: string;
  }): ReponseJournal | ErreurLisible {
    const lecteur = this.exigerAudit();
    if ("motif" in lecteur) return lecteur;
    let entrees = this.journal.map((e) => this.entreeVisible(e, lecteur));
    if (filtres.projet) {
      return {
        identite_lisible: "Journal d'audit",
        etat: "filtre",
        libelle: "Journal d'audit",
        qui_doit_agir: this.quiPour(lecteur),
        action_suivante: "Filtrer par personne, action ou période",
        actions_offertes: this.actionsSession(lecteur),
        navigation: this.navigationPour(lecteur),
        bandeau: bandeau(this.demo),
        perimetre: "plateforme seule",
        perimetre_libelle: "plateforme seule",
        entrees: [],
        message: "Aucun projet n'existe",
        message_liste_vide: "Aucun projet n'existe",
        filtres: this.champsFiltres(),
        projets_disponibles: [],
        mention_filtre_projet: "Aucun projet n'existe",
        ajout_seul: "Aucune action de modification ni d'effacement n'est offerte",
        aucun_projet: true,
      };
    }
    if (filtres.personne) {
      entrees = entrees.filter((e) => e.personne === filtres.personne);
    }
    if (filtres.action) {
      entrees = entrees.filter((e) => e.action_libelle === filtres.action);
    }
    return {
      identite_lisible: "Journal d'audit",
      etat: "liste",
      libelle: "Journal d’audit",
      qui_doit_agir: lecteur.roles.includes("auditeur") ? "L’auditeur" : "L’administrateur",
      action_suivante: "Filtrer, ou ouvrir le détail d’une entrée",
      actions_offertes: this.actionsSession(lecteur),
      navigation: this.navigationPour(lecteur),
      bandeau: bandeau(this.demo),
      perimetre: "plateforme seule",
      perimetre_libelle: "plateforme seule",
      entrees,
      message:
        entrees.length === 0
          ? this.journal.length === 0
            ? "Le journal ne contient encore aucune entrée."
            : "Aucune entrée ne correspond à ces filtres."
          : null,
      message_liste_vide:
        this.journal.length === 0
          ? "Le journal ne contient encore aucune entrée."
          : "Aucune entrée ne correspond à ces filtres.",
      filtres: this.champsFiltres(),
      projets_disponibles: [],
      mention_filtre_projet: "Aucun projet n'existe",
      ajout_seul: "Aucune action de modification ni d'effacement n'est offerte",
      aucun_projet: true,
    };
  }

  lireEntree(reference: string): EntreeJournal | ErreurLisible {
    const lecteur = this.exigerAudit();
    if ("motif" in lecteur) return lecteur;
    const entree = this.journal.find((e) => e.reference === reference);
    if (!entree) {
      return this.erreur("L’objet n’existe pas.", "La personne", "Revenir à un écran de son périmètre.");
    }
    return this.entreeVisible(entree, lecteur);
  }

  activerDemo(secret: string): ReponseSession | ErreurLisible {
    return this.changerDemo(true, secret);
  }

  desactiverDemo(secret: string): ReponseSession | ErreurLisible {
    return this.changerDemo(false, secret);
  }

  lireSansRole(): ReponseSession | ErreurLisible {
    const session = this.lireSession();
    if ("motif" in session) return session;
    const compte = this.compteSession();
    if (!compte || compte.roles.length > 0) {
      return this.erreur("L'objet n'existe pas.", "La personne", "Revenir à un écran de votre périmètre.");
    }
    return {
      ...session,
      etat: "sans_role",
      libelle: "Sans rôle",
      message_sans_role:
        "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme.",
    };
  }

  lireProjets(): ReponseProjets | ErreurLisible {
    const compte = this.exigerSession();
    if ("motif" in compte) return compte;
    if (!compte.roles.includes("administrateur")) {
      return this.erreur("L'objet n'existe pas.", "La personne", "Revenir à un écran de votre périmètre.");
    }
    return {
      identite_lisible: "Projets",
      etat: "vide",
      libelle: "Aucun projet n'existe",
      message: "Aucun projet n'existe",
      qui_doit_agir: "Administrateur de plateforme",
      action_suivante: "Lire que la création de projet est non disponible",
      actions_offertes: this.actionsAdmin(compte),
      navigation: this.navigationPour(compte),
      bandeau: bandeau(this.demo),
      aucun_ecran_ne_dit_prete: true,
      projets: [],
      creation: {
        libelle: "Créer un premier projet",
        capacite: "non disponible",
        niveau: "non disponible",
        niveau_libelle: "non disponible",
        actions_offertes: [],
      },
    };
  }

  marquerExpiree(): void {
    this.expiree = true;
    this.session = null;
  }

  private changerDemo(actif: boolean, secret: string): ReponseSession | ErreurLisible {
    const admin = this.exigerAdmin();
    if ("motif" in admin) return admin;
    if (!secret) {
      return this.erreur(
        "La preuve d’identité récente est exigée.",
        "L’administrateur",
        "Fournir la preuve, puis confirmer.",
      );
    }
    const preuve = this.confirmerIdentite(secret);
    if ("motif" in preuve) return preuve;
    this.demo = actif;
    this.journaliser(
      admin.nom_affiche,
      actif ? "activation du mode démonstration" : "désactivation du mode démonstration",
      "Mode démonstration",
    );
    return this.lireSession();
  }

  private chargerDemo(): void {
    const secrets = this.secretsJeu;
    if (!secrets) {
      throw new Error("Le jeu figé de démonstration exige des secrets générés à l'exécution des tests.");
    }
    this.ajouterCompte("Admin Démo", "admin@rackloom.demo.invalid", secrets.admin, [
      "administrateur",
    ]);
    this.ajouterCompte("Auditeur Global", "auditeur@rackloom.demo.invalid", secrets.auditeur, [
      "auditeur",
    ]);
    this.ajouterCompte("Sans Rôle", "sans-role@rackloom.demo.invalid", secrets.sansRole, []);
    this.journaliser("Admin Démo", "création du premier compte", "Admin Démo");
  }

  private ajouterCompte(
    nom: string,
    identifiant: string,
    secret: string,
    roles: RoleGlobal[],
  ): CompteInterne {
    const compte: CompteInterne = {
      reference: `c${this.seq++}`,
      nom_affiche: nom,
      identifiant,
      secret,
      retire: false,
      roles: [...roles],
    };
    this.comptes.push(compte);
    return compte;
  }

  private journaliser(personne: string, actionLibelle: string, objet: string): void {
    this.journal.unshift({
      reference: `j${this.seq++}`,
      date_heure: maintenant(),
      personne,
      action_libelle: actionLibelle,
      objet_libelle: objet,
      detail: `${actionLibelle} — ${objet}`,
    });
  }

  private compteSession(): CompteInterne | null {
    if (!this.session || this.expiree) return null;
    return this.comptes.find((c) => c.reference === this.session?.referenceCompte) ?? null;
  }

  private exigerSession(): CompteInterne | ErreurLisible {
    if (this.expiree) {
      return this.erreur("La session a expiré", "La personne", "Se reconnecter");
    }
    const compte = this.compteSession();
    if (!compte) {
      return this.erreur("La connexion est exigée.", "La personne", "Se connecter.");
    }
    return compte;
  }

  private exigerAdmin(): CompteInterne | ErreurLisible {
    const compte = this.exigerSession();
    if ("motif" in compte) return compte;
    if (!compte.roles.includes("administrateur")) {
      return this.erreur("L’objet n’existe pas.", "La personne", "Revenir à un écran de son périmètre.");
    }
    return compte;
  }

  private exigerAudit(): CompteInterne | ErreurLisible {
    const compte = this.exigerSession();
    if ("motif" in compte) return compte;
    if (!compte.roles.includes("administrateur") && !compte.roles.includes("auditeur")) {
      return this.erreur("L’objet n’existe pas.", "La personne", "Revenir à un écran de son périmètre.");
    }
    return compte;
  }

  private destinationPour(compte: CompteInterne): string {
    if (compte.roles.includes("administrateur")) return "premiers-pas";
    if (compte.roles.includes("auditeur")) return "journal";
    return "sans-role";
  }

  private quiPour(compte: CompteInterne): string {
    if (compte.roles.includes("administrateur")) return "L’administrateur";
    if (compte.roles.includes("auditeur")) return "L’auditeur";
    return "Un administrateur de plateforme";
  }

  private suivantePour(compte: CompteInterne): string {
    if (compte.roles.includes("administrateur")) return "Lire le premier manque affiché";
    if (compte.roles.includes("auditeur")) return "Filtrer, ou ouvrir le détail d’une entrée";
    return "S’adresser à un administrateur de plateforme";
  }

  private libellesRoles(compte: CompteInterne): string[] {
    if (compte.roles.length === 0) return ["Sans rôle"];
    return compte.roles.map((r) =>
      r === "administrateur" ? "Administrateur de plateforme" : "Auditeur",
    );
  }

  private navigationPour(compte: CompteInterne): ActionOfferte[] {
    const nav: ActionOfferte[] = [];
    if (compte.roles.includes("administrateur")) {
      nav.push(action("ouvrir_premiers_pas", "Premiers pas", { destination: "premiers-pas" }));
      nav.push(action("creer_compte", "Créer un compte", { destination: "comptes" }));
    }
    if (compte.roles.includes("administrateur") || compte.roles.includes("auditeur")) {
      nav.push(action("consulter_journal", "Journal d'audit", { destination: "journal" }));
    }
    nav.push(action("se_deconnecter", "Se déconnecter"));
    return nav;
  }

  private actionsSession(compte: CompteInterne): ActionOfferte[] {
    return this.navigationPour(compte);
  }

  private actionsAdmin(compte: CompteInterne): ActionOfferte[] {
    const actions = this.navigationPour(compte);
    if (this.demo) {
      actions.unshift(
        action("desactiver_demonstration", "Désactiver le mode démonstration", {
          exige_preuve_identite: true,
        }),
      );
    } else {
      actions.unshift(
        action("activer_demonstration", "Activer le mode démonstration", { exige_preuve_identite: true }),
      );
    }
    return actions;
  }

  private compteVisible(cible: CompteInterne, admin: CompteInterne): CompteVisible {
    const actions: ActionOfferte[] = [];
    if (!cible.retire) {
      actions.push(
        action("attribuer_role", "Attribuer un rôle", { exige_preuve_identite: true }),
        action("retirer_role", "Retirer un rôle", { exige_preuve_identite: true }),
      );
      if (!this.estDernierAdmin(cible)) {
        actions.push(
          action("retirer_compte", "Retirer le compte", { exige_preuve_identite: true }),
        );
      }
    }
    return {
      identite_lisible: cible.nom_affiche,
      etat: cible.retire ? "retire" : "actif",
      libelle: cible.retire ? "Retiré" : "Actif",
      qui_doit_agir: cible.roles.length === 0 ? "Un administrateur de plateforme" : "L’administrateur",
      action_suivante:
        cible.roles.length === 0 ? "Attribuer un rôle" : "Attribuer un rôle, ou ouvrir Premiers pas",
      actions_offertes: actions,
      navigation: this.navigationPour(admin),
      bandeau: bandeau(this.demo),
      nom_affiche: cible.nom_affiche,
      identifiant: cible.identifiant,
      identifiant_connexion: cible.identifiant,
      roles: this.libellesRoles(cible).map((libelle) => ({ libelle, portee: "Globale" })),
      roles_libelles: this.libellesRoles(cible),
      reference: cible.reference,
      niveau_preuve: "réel non vérifié",
      badge_simule: null,
      champ_preuve: {
        nom: "secret",
        libelle: "Secret de connexion",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        secret: true,
        obligatoire: true,
      },
    };
  }

  private entreeVisible(entree: JournalInterne, lecteur: CompteInterne): EntreeJournal {
    return {
      identite_lisible: entree.objet_libelle,
      etat: "immuable",
      libelle: entree.action_libelle,
      qui_doit_agir: this.quiPour(lecteur),
      action_suivante: "Lire l’entrée",
      actions_offertes: [
        action("voir_detail", "Voir le détail", { destination: `journal/${entree.reference}` }),
      ],
      navigation: this.navigationPour(lecteur),
      bandeau: bandeau(this.demo),
      date_heure: entree.date_heure,
      personne: entree.personne,
      action: entree.action_libelle,
      objet: entree.objet_libelle,
      action_libelle: entree.action_libelle,
      objet_libelle: entree.objet_libelle,
      perimetre: "plateforme seule",
      perimetre_libelle: "plateforme seule",
      detail: entree.detail,
      reference: entree.reference,
      niveau_preuve: "réel non vérifié",
    };
  }

  private estDernierAdmin(cible: CompteInterne): boolean {
    if (!cible.roles.includes("administrateur") || cible.retire) return false;
    return (
      this.comptes.filter((c) => c.roles.includes("administrateur") && !c.retire).length <= 1
    );
  }

  private champsAmorcage(): ChampSaisie[] {
    return [
      {
        nom: "nom_affiche",
        libelle: "Nom affiché",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        obligatoire: true,
      },
      {
        nom: "identifiant",
        libelle: "Identifiant de connexion",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        obligatoire: true,
      },
      {
        nom: "secret",
        libelle: "Secret de connexion",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        secret: true,
        obligatoire: true,
      },
      {
        nom: "confirmation",
        libelle: "Confirmation du secret",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        secret: true,
        obligatoire: true,
      },
    ];
  }

  private champsConnexion(): ChampSaisie[] {
    return [
      {
        nom: "identifiant",
        libelle: "Identifiant de connexion",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        obligatoire: true,
      },
      {
        nom: "secret",
        libelle: "Secret de connexion",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        secret: true,
        obligatoire: true,
      },
    ];
  }

  private champsCreation(): ChampSaisie[] {
    return [
      {
        nom: "nom_affiche",
        libelle: "Nom affiché",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        obligatoire: true,
      },
      {
        nom: "identifiant",
        libelle: "Identifiant de connexion",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        obligatoire: true,
      },
      {
        nom: "secret",
        libelle: "Secret initial",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        secret: true,
        obligatoire: true,
      },
      {
        nom: "confirmation",
        libelle: "Confirmation du secret",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
        secret: true,
        obligatoire: true,
      },
    ];
  }

  private champsFiltres(): ChampSaisie[] {
    return [
      {
        nom: "personne",
        libelle: "Personne",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
      },
      {
        nom: "action",
        libelle: "Action",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
      },
      {
        nom: "projet",
        libelle: "Projet",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
      },
      {
        nom: "periode",
        libelle: "Période",
        origine_libelle: "manquante",
        origine_si_saisie_libelle: "saisie par vous",
      },
    ];
  }

  private champManquant(
    saisie: Record<string, string>,
    champs: [string, string][],
  ): ErreurLisible | null {
    for (const [nom, libelle] of champs) {
      if (!saisie[nom] || saisie[nom].trim() === "") {
        return this.erreur(`${libelle} est manquant.`, "La personne", "Compléter le champ.");
      }
    }
    return null;
  }

  private erreur(motif: string, qui: string, suivante: string): ErreurLisible {
    return { motif, qui_doit_agir: qui, action_suivante: suivante };
  }
}

export function estErreur(valeur: unknown): valeur is ErreurLisible {
  return Boolean(valeur && typeof valeur === "object" && "motif" in valeur);
}
