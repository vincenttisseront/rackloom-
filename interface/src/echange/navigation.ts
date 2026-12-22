/** Correspondance d'écran à partir des libellés et clés déjà calculés par le serveur. */
export function ecranDepuisDestination(destination: string | undefined, etat?: string): string {
  if (!destination && etat === "non_amorcee") return "amorcage";
  if (!destination && (etat === "amorcee" || etat === "session_absente")) return "connexion";
  const valeur = destination ?? "";
  if (valeur === "amorcage" || valeur === "Créer le premier compte") return "amorcage";
  if (valeur === "connexion" || valeur === "Connexion") return "connexion";
  if (valeur === "premiers-pas" || valeur === "Premiers pas") return "premiers-pas";
  if (valeur === "journal" || valeur === "Journal d'audit") return "journal";
  if (valeur === "sans-role" || valeur === "Sans rôle") return "sans-role";
  if (valeur === "comptes" || valeur === "Comptes") return "comptes";
  if (valeur === "projets" || valeur === "Projets") return "projets";
  if (valeur === "role_projet" || valeur === "role-projet") return "role-projet";
  return valeur || "connexion";
}

export function ecranDepuisAction(cle: string): string | undefined {
  if (cle === "ouvrir_premiers_pas") return "premiers-pas";
  if (cle === "ouvrir_projets") return "projets";
  if (cle === "consulter_journal") return "journal";
  if (cle === "creer_compte" || cle === "attribuer_role" || cle === "retirer_role") return "comptes";
  if (cle === "voir_detail") return "journal";
  return undefined;
}

const ECRANS_CHEMIN: Record<string, string> = {
  "/premiers-pas": "premiers-pas",
  "/comptes": "comptes",
  "/journal": "journal",
  "/sans-role": "sans-role",
  "/projets": "projets",
  "/role-projet": "role-projet",
};

export function ecranDepuisChemin(chemin: string): string | undefined {
  const normalise = chemin.replace(/\/+$/, "") || "/";
  return ECRANS_CHEMIN[normalise];
}

export function cheminDepuisEcran(ecran: string): string {
  if (ecran === "premiers-pas") return "/premiers-pas";
  if (ecran === "comptes") return "/comptes";
  if (ecran === "journal") return "/journal";
  if (ecran === "sans-role") return "/sans-role";
  if (ecran === "projets") return "/projets";
  if (ecran === "role-projet") return "/role-projet";
  return "/";
}
