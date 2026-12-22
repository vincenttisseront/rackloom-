import type { Bandeau, CapaciteIndisponible, ReponseAccueil, ReponseSession } from "./types";
import { ecranDepuisDestination } from "./navigation";

type Brut = Record<string, unknown>;

function bandeauDepuis(brut: Brut): Bandeau | null {
  const source = (
    "bandeau_demonstration" in brut ? brut.bandeau_demonstration : brut.bandeau
  ) as Bandeau | null | undefined;
  if (!source || !source.visible) return null;
  return { visible: true, libelle: source.libelle };
}

function capaciteDepuis(brut: unknown): CapaciteIndisponible {
  const source = (brut ?? {}) as {
    identifiant?: string | null;
    nom?: string | null;
    libelle?: string;
    niveau?: string | null;
    niveau_libelle?: string | null;
    actions_offertes?: CapaciteIndisponible["actions_offertes"];
  };
  return {
    identifiant: source.identifiant ?? undefined,
    nom: source.nom ?? undefined,
    libelle: source.libelle ?? source.nom ?? "",
    niveau: source.niveau ?? undefined,
    niveau_libelle: source.niveau_libelle ?? undefined,
    actions_offertes: source.actions_offertes,
  };
}

export function normaliserAccueil(brut: Brut): ReponseAccueil {
  const etat = String(brut.etat ?? "");
  return {
    identite_lisible: String(brut.identite_lisible ?? ""),
    etat,
    libelle: String(brut.libelle ?? ""),
    qui_doit_agir: String(brut.qui_doit_agir ?? ""),
    action_suivante: String(brut.action_suivante ?? ""),
    actions_offertes: (brut.actions_offertes as ReponseAccueil["actions_offertes"]) ?? [],
    destination: ecranDepuisDestination(
      typeof brut.destination === "string" ? brut.destination : undefined,
      etat,
    ),
    bandeau: bandeauDepuis(brut),
    bandeau_demonstration: bandeauDepuis(brut),
    sso: capaciteDepuis(brut.sso),
    annuaire: capaciteDepuis(brut.annuaire),
    champs: brut.champs as ReponseAccueil["champs"],
    navigation: (brut.navigation as ReponseAccueil["navigation"]) ?? [],
    niveau_preuve: typeof brut.niveau_preuve === "string" ? brut.niveau_preuve : undefined,
    jeton_csrf: typeof brut.jeton_csrf === "string" ? brut.jeton_csrf : undefined,
  } as ReponseAccueil & { jeton_csrf?: string };
}

export function normaliserSession(brut: Brut): ReponseSession {
  const personne = (brut.personne ?? {}) as {
    nom_affiche?: string;
    roles?: { libelle: string }[];
    roles_libelles?: string[];
  };
  const destination = ecranDepuisDestination(
    typeof brut.destination === "string" ? brut.destination : undefined,
    String(brut.etat ?? ""),
  );
  const roles =
    personne.roles_libelles ??
    (personne.roles ?? []).map((r) => r.libelle);
  return {
    identite_lisible: String(brut.identite_lisible ?? personne.nom_affiche ?? ""),
    etat: String(brut.etat ?? ""),
    libelle: String(brut.libelle ?? brut.message_sans_role ?? brut.message ?? ""),
    qui_doit_agir: String(brut.qui_doit_agir ?? ""),
    action_suivante: String(brut.action_suivante ?? ""),
    actions_offertes: (brut.actions_offertes as ReponseSession["actions_offertes"]) ?? [],
    destination,
    bandeau: bandeauDepuis(brut),
    bandeau_demonstration: bandeauDepuis(brut),
    navigation: (brut.actions_offertes as ReponseSession["navigation"]) ?? [],
    personne: personne.nom_affiche
      ? { nom_affiche: personne.nom_affiche, roles_libelles: roles }
      : undefined,
    niveau_preuve: typeof brut.niveau_preuve === "string" ? brut.niveau_preuve : undefined,
    champ_preuve: brut.champ_preuve as ReponseSession["champ_preuve"],
    message_sans_role:
      typeof brut.message_sans_role === "string"
        ? brut.message_sans_role
        : typeof brut.message === "string"
          ? brut.message
          : undefined,
    texte_attente:
      typeof brut.texte_attente === "string"
        ? brut.texte_attente
        : brut.texte_attente === null
          ? null
          : undefined,
  } as ReponseSession;
}

export function normaliserBandeauObjet<T extends Brut>(
  brut: T,
): T & { bandeau: Bandeau | null; bandeau_demonstration: Bandeau | null } {
  const bandeau = bandeauDepuis(brut);
  return { ...brut, bandeau, bandeau_demonstration: bandeau };
}
