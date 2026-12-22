import { operations } from "./operations.gen";
import { MagasinFige, estErreur } from "./fige/magasin";
import { normaliserAccueil, normaliserBandeauObjet, normaliserSession } from "./normaliser";
import type {
  CompteVisible,
  EntreeJournal,
  ErreurLisible,
  ReponseAccueil,
  ReponseComptes,
  ReponseJournal,
  ReponsePremiersPas,
  ReponseSession,
} from "./types";

export type ResultatEchange<T> = { ok: true; valeur: T } | { ok: false; erreur: ErreurLisible };

const jeu = (import.meta.env.VITE_JEU ?? "neuve") as "neuve" | "demo";
const magasin = new MagasinFige(jeu);
let jetonCsrf = "";

const operationsLive: Record<string, { methode: string; chemin: string }> = {
  lire_accueil: { methode: "GET", chemin: "/api/accueil" },
  creer_premier_compte: { methode: "POST", chemin: "/api/amorcage" },
  se_connecter: { methode: "POST", chemin: "/api/connexion" },
  se_deconnecter: { methode: "POST", chemin: "/api/deconnexion" },
  lire_session: { methode: "GET", chemin: "/api/session" },
  lire_sans_role: { methode: "GET", chemin: "/api/sans-role" },
  lire_premiers_pas: { methode: "GET", chemin: "/api/premiers-pas" },
  lister_comptes: { methode: "GET", chemin: "/api/comptes" },
  lire_compte: { methode: "GET", chemin: "/api/comptes/{reference}" },
  creer_compte: { methode: "POST", chemin: "/api/comptes" },
  retirer_compte: { methode: "POST", chemin: "/api/comptes/{reference}/retrait" },
  attribuer_role: { methode: "POST", chemin: "/api/comptes/{reference}/roles" },
  retirer_role: { methode: "POST", chemin: "/api/comptes/{reference}/roles/retrait" },
  lire_journal: { methode: "GET", chemin: "/api/journal" },
  lire_entree_journal: { methode: "GET", chemin: "/api/journal/{reference}" },
  lire_demonstration: { methode: "GET", chemin: "/api/demonstration" },
  activer_demonstration: { methode: "POST", chemin: "/api/demonstration/activation" },
  desactiver_demonstration: { methode: "POST", chemin: "/api/demonstration/desactivation" },
  lire_catalogue: { methode: "GET", chemin: "/api/catalogue" },
};

function transport(): "fige" | "serveur" {
  if (import.meta.env.VITE_TRANSPORT === "serveur") return "serveur";
  if (import.meta.env.VITE_TRANSPORT === "fige") return "fige";
  return Object.keys(operations).length > 0 ? "serveur" : "fige";
}

function lireCookie(nom: string): string | undefined {
  const prefixe = `${nom}=`;
  const trouve = document.cookie
    .split(";")
    .map((p) => p.trim())
    .find((p) => p.startsWith(prefixe));
  return trouve ? decodeURIComponent(trouve.slice(prefixe.length)) : undefined;
}

function memoriserCsrf(valeur: unknown): void {
  if (valeur && typeof valeur === "object" && "jeton_csrf" in valeur) {
    const jeton = (valeur as { jeton_csrf?: unknown }).jeton_csrf;
    if (typeof jeton === "string") jetonCsrf = jeton;
  }
}

async function appelServeur<T>(
  operationId: string,
  options: {
    corps?: unknown;
    params?: Record<string, string>;
    query?: Record<string, string | undefined>;
  } = {},
): Promise<ResultatEchange<T>> {
  const operation =
    operations[operationId] ??
    Object.values(operations).find((op) => op.chemin === operationsLive[operationId]?.chemin && op.methode === operationsLive[operationId]?.methode) ??
    operationsLive[operationId];
  if (!operation) {
    return { ok: false, erreur: { motif: "", qui_doit_agir: "", action_suivante: "" } };
  }
  let chemin = operation.chemin;
  if (options.params) {
    for (const [cle, valeur] of Object.entries(options.params)) {
      chemin = chemin.replace(`{${cle}}`, encodeURIComponent(valeur));
    }
  }
  if (options.query) {
    const q = new URLSearchParams();
    for (const [cle, valeur] of Object.entries(options.query)) {
      if (valeur) q.set(cle, valeur);
    }
    const texte = q.toString();
    if (texte) chemin = `${chemin}?${texte}`;
  }
  const entetes: Record<string, string> = { Accept: "application/json" };
  if (options.corps !== undefined) entetes["Content-Type"] = "application/json";
  const csrf = lireCookie("rackloom_csrf") || jetonCsrf || "";
  if (csrf && operation.methode !== "GET") entetes["x-jeton-csrf"] = csrf;
  const reponse = await fetch(chemin, {
    method: operation.methode,
    credentials: "include",
    headers: entetes,
    body: options.corps !== undefined ? JSON.stringify(options.corps) : null,
    keepalive: operation.methode !== "GET",
  });
  const texte = await reponse.text();
  const json = texte ? (JSON.parse(texte) as unknown) : {};
  memoriserCsrf(json);
  if (!reponse.ok) {
    const err = json as Partial<ErreurLisible>;
    return {
      ok: false,
      erreur: {
        motif: err.motif ?? "",
        qui_doit_agir: err.qui_doit_agir ?? "",
        action_suivante: err.action_suivante ?? "",
      },
    };
  }
  return { ok: true, valeur: json as T };
}

function depuisFige<T>(valeur: T): ResultatEchange<Exclude<T, ErreurLisible>> {
  if (estErreur(valeur)) return { ok: false, erreur: valeur };
  return { ok: true, valeur: valeur as Exclude<T, ErreurLisible> };
}

export const client = {
  transport,
  magasin,
  async lireAccueil(): Promise<ResultatEchange<ReponseAccueil>> {
    if (transport() === "fige") return depuisFige(magasin.lireAccueil());
    const resultat = await appelServeur<Record<string, unknown>>("lire_accueil");
    if (!resultat.ok) return resultat;
    return { ok: true, valeur: normaliserAccueil(resultat.valeur) };
  },
  async creerPremierCompte(corps: {
    nom_affiche: string;
    identifiant: string;
    secret: string;
    confirmation: string;
  }): Promise<ResultatEchange<ReponseSession>> {
    if (transport() === "fige") return depuisFige(magasin.creerPremierCompte(corps));
    const resultat = await appelServeur<Record<string, unknown>>("creer_premier_compte", {
      corps: {
        nom_affiche: corps.nom_affiche,
        identifiant: corps.identifiant,
        secret_connexion: corps.secret,
        confirmation_secret: corps.confirmation,
      },
    });
    if (!resultat.ok) return resultat;
    return { ok: true, valeur: normaliserSession({ ...resultat.valeur, destination: "Connexion" }) };
  },
  async seConnecter(corps: { identifiant: string; secret: string }): Promise<ResultatEchange<ReponseSession>> {
    if (transport() === "fige") return depuisFige(magasin.seConnecter(corps));
    const resultat = await appelServeur<Record<string, unknown>>("se_connecter", {
      corps: { identifiant: corps.identifiant, secret_connexion: corps.secret },
    });
    if (!resultat.ok) return resultat;
    return { ok: true, valeur: normaliserSession(resultat.valeur) };
  },
  async seDeconnecter(): Promise<ResultatEchange<ReponseAccueil>> {
    if (transport() === "fige") return depuisFige(magasin.seDeconnecter());
    const resultat = await appelServeur<Record<string, unknown>>("se_deconnecter", { corps: {} });
    if (!resultat.ok) return resultat;
    return { ok: true, valeur: normaliserAccueil(resultat.valeur) };
  },
  async lireSession(): Promise<ResultatEchange<ReponseSession>> {
    if (transport() === "fige") return depuisFige(magasin.lireSession());
    const resultat = await appelServeur<Record<string, unknown>>("lire_session");
    if (!resultat.ok) return resultat;
    return { ok: true, valeur: normaliserSession(resultat.valeur) };
  },
  async lireSansRole(): Promise<ResultatEchange<ReponseSession>> {
    if (transport() === "fige") return depuisFige(magasin.lireSession());
    const resultat = await appelServeur<Record<string, unknown>>("lire_sans_role");
    if (!resultat.ok) return resultat;
    return { ok: true, valeur: normaliserSession(resultat.valeur) };
  },
  async lirePremiersPas(): Promise<ResultatEchange<ReponsePremiersPas>> {
    if (transport() === "fige") return depuisFige(magasin.lirePremiersPas());
    const resultat = await appelServeur<Record<string, unknown>>("lire_premiers_pas");
    if (!resultat.ok) return resultat;
    return {
      ok: true,
      valeur: normaliserBandeauObjet(resultat.valeur) as unknown as ReponsePremiersPas,
    };
  },
  async listerComptes(): Promise<ResultatEchange<ReponseComptes>> {
    if (transport() === "fige") return depuisFige(magasin.listerComptes());
    const resultat = await appelServeur<Record<string, unknown>>("lister_comptes");
    if (!resultat.ok) return resultat;
    return {
      ok: true,
      valeur: normaliserBandeauObjet(resultat.valeur) as unknown as ReponseComptes,
    };
  },
  async lireCompte(reference: string): Promise<ResultatEchange<CompteVisible>> {
    if (transport() === "fige") return depuisFige(magasin.lireCompte(reference));
    const resultat = await appelServeur<Record<string, unknown>>("lire_compte", {
      params: { reference },
    });
    if (!resultat.ok) return resultat;
    return {
      ok: true,
      valeur: normaliserBandeauObjet(resultat.valeur) as unknown as CompteVisible,
    };
  },
  async creerCompte(corps: {
    nom_affiche: string;
    identifiant: string;
    secret: string;
    confirmation: string;
  }): Promise<ResultatEchange<CompteVisible>> {
    if (transport() === "fige") return depuisFige(magasin.creerCompte(corps));
    return appelServeur<CompteVisible>("creer_compte", {
      corps: {
        nom_affiche: corps.nom_affiche,
        identifiant: corps.identifiant,
        secret_connexion: corps.secret,
        confirmation_secret: corps.confirmation,
      },
    });
  },
  async retirerCompte(reference: string, secret: string): Promise<ResultatEchange<CompteVisible>> {
    if (transport() === "fige") return depuisFige(magasin.retirerCompte(reference, secret));
    return appelServeur<CompteVisible>("retirer_compte", {
      corps: { secret_connexion: secret },
      params: { reference },
    });
  },
  async attribuerRole(reference: string, role: string, secret: string): Promise<ResultatEchange<CompteVisible>> {
    if (transport() === "fige") return depuisFige(magasin.attribuerRole(reference, role, secret));
    return appelServeur<CompteVisible>("attribuer_role", {
      corps: { role, portee: "globale", secret_connexion: secret },
      params: { reference },
    });
  },
  async retirerRole(reference: string, role: string, secret: string): Promise<ResultatEchange<CompteVisible>> {
    if (transport() === "fige") return depuisFige(magasin.retirerRole(reference, role, secret));
    return appelServeur<CompteVisible>("retirer_role", {
      corps: { role, portee: "globale", secret_connexion: secret },
      params: { reference },
    });
  },
  async lireJournal(filtres: {
    personne?: string;
    action?: string;
    projet?: string;
    depuis?: string;
    jusqu_a?: string;
    periode?: string;
  }): Promise<ResultatEchange<ReponseJournal>> {
    if (transport() === "fige") return depuisFige(magasin.lireJournal(filtres));
    const resultat = await appelServeur<Record<string, unknown>>("lire_journal", { query: filtres });
    if (!resultat.ok) return resultat;
    const valeur = normaliserBandeauObjet(resultat.valeur) as unknown as ReponseJournal;
    if (!valeur.entrees) valeur.entrees = [];
    return { ok: true, valeur };
  },
  async lireEntree(reference: string): Promise<ResultatEchange<EntreeJournal>> {
    if (transport() === "fige") return depuisFige(magasin.lireEntree(reference));
    const resultat = await appelServeur<Record<string, unknown>>("lire_entree_journal", {
      params: { reference },
    });
    if (!resultat.ok) return resultat;
    return {
      ok: true,
      valeur: normaliserBandeauObjet(resultat.valeur) as unknown as EntreeJournal,
    };
  },
  async activerDemo(secret: string): Promise<ResultatEchange<ReponseSession>> {
    if (transport() === "fige") return depuisFige(magasin.activerDemo(secret));
    const resultat = await appelServeur<Record<string, unknown>>("activer_demonstration", {
      corps: { secret_connexion: secret },
    });
    if (!resultat.ok) return resultat;
    return this.lireSession();
  },
  async desactiverDemo(secret: string): Promise<ResultatEchange<ReponseSession>> {
    if (transport() === "fige") return depuisFige(magasin.desactiverDemo(secret));
    const resultat = await appelServeur<Record<string, unknown>>("desactiver_demonstration", {
      corps: { secret_connexion: secret },
    });
    if (!resultat.ok) return resultat;
    return this.lireSession();
  },
  async lireProjets() {
    if (transport() === "fige") return depuisFige(magasin.lireProjets());
    return this.lirePremiersPas();
  },
  async lireCatalogue() {
    if (transport() === "fige") return { ok: true as const, valeur: {} };
    return appelServeur<Record<string, unknown>>("lire_catalogue");
  },
};
