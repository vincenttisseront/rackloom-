import fs from "node:fs";
import path from "node:path";
import { dossierJeux } from "./racine.ts";

export type PersonneJeu = {
  nom_affiche: string;
  identifiant: string;
  role_i01?: string;
};

export type JeuApplianceNeuve = {
  identifiant_jeu: string;
  appliance: { comptes: unknown[]; mode_demonstration: string; projets: unknown[] };
  interdits: { projets: string[]; secrets_reels: boolean };
  personnes_a_creer_pendant_le_parcours: {
    premier_administrateur: PersonneJeu;
    auditeur_global: PersonneJeu;
    personne_sans_role: PersonneJeu;
    compte_retirable: PersonneJeu;
    membre_projet: PersonneJeu;
  };
  secrets: { origine: string; fichier_local: string };
};

export type JeuMembreProjetFixture = {
  identifiant_jeu: string;
  appliance: { projets_visibles: unknown[] };
  interdits: { projets: string[]; secrets_reels: boolean };
  personne: PersonneJeu;
  role_projet: {
    role: string;
    role_libelle: string;
    projet_nom: string;
    portee: string;
  };
  situations: {
    rien: SituationMembreJeu;
    membre_agit: SituationMembreJeu;
    autre_agit: SituationMembreJeu;
  };
  secrets: { origine: string; fichier_local: string };
};

export type SituationMembreJeu = {
  cas: "rien" | "membre_agit" | "autre_agit";
  aucune_ligne: boolean;
  action_suivante: string | null;
  autre_nom: string | null;
  autre_role_libelle: string | null;
};

export type JeuDemonstration = {
  identifiant_jeu: string;
  appliance: { mode_demonstration: string; projets: unknown[] };
  interdits: { projets: string[]; secrets_reels: boolean };
  personnes: PersonneJeu[];
  compte_connexion_ca5: PersonneJeu;
  secrets: { origine: string; fichier_local: string };
};

function lireJson<T>(nom: string): T {
  const chemin = path.join(dossierJeux, nom);
  if (!fs.existsSync(chemin)) {
    throw new Error(`Jeu de données absent : ${chemin}`);
  }
  return JSON.parse(fs.readFileSync(chemin, "utf8")) as T;
}

export function chargerJeuNeuve(): JeuApplianceNeuve {
  const jeu = lireJson<JeuApplianceNeuve>("appliance-neuve.json");
  if (jeu.appliance.comptes.length !== 0) {
    throw new Error("Le jeu appliance neuve doit partir sans aucun compte.");
  }
  if (jeu.appliance.projets.length !== 0) {
    throw new Error("Le jeu appliance neuve ne charge aucun projet.");
  }
  for (const projet of jeu.interdits.projets) {
    if (["Finance", "Paie"].includes(projet) === false) {
      throw new Error("Les projets Finance et Paie doivent rester hors I01.");
    }
  }
  for (const personne of Object.values(jeu.personnes_a_creer_pendant_le_parcours)) {
    if (!personne.identifiant.endsWith(".demo.invalid")) {
      throw new Error(`Identité hors *.demo.invalid : ${personne.identifiant}`);
    }
  }
  if (!jeu.personnes_a_creer_pendant_le_parcours.membre_projet) {
    throw new Error("Le jeu appliance neuve doit déclarer la personne membre de projet de CA11.");
  }
  return jeu;
}

export function chargerJeuMembreProjetFixture(): JeuMembreProjetFixture {
  const jeu = lireJson<JeuMembreProjetFixture>("membre-projet-fixture.json");
  if (jeu.appliance.projets_visibles.length !== 0) {
    throw new Error("La fixture de rôle de projet ne crée aucun projet visible.");
  }
  for (const projet of jeu.interdits.projets) {
    if (["Finance", "Paie"].includes(projet) === false) {
      throw new Error("Les projets Finance et Paie doivent rester hors I01.");
    }
  }
  if (["Finance", "Paie"].includes(jeu.role_projet.projet_nom)) {
    throw new Error("La fixture n'attribue aucun rôle sur Finance ni Paie.");
  }
  if (!jeu.personne.identifiant.endsWith(".demo.invalid")) {
    throw new Error(`Identité hors *.demo.invalid : ${jeu.personne.identifiant}`);
  }
  if (jeu.personne.identifiant !== "membre.projet.socle@rackloom.demo.invalid") {
    throw new Error("La fixture de membre de projet utilise l'identité d'exemple I01.");
  }
  const membreAgit = jeu.situations?.membre_agit;
  const autreAgit = jeu.situations?.autre_agit;
  const rien = jeu.situations?.rien;
  if (!rien || !membreAgit || !autreAgit) {
    throw new Error("La fixture de membre de projet déclare les trois cas d'arrivée.");
  }
  if (membreAgit.action_suivante !== "Compléter le brouillon") {
    throw new Error("Le cas membre_agit pose l'action « Compléter le brouillon ».");
  }
  if (
    autreAgit.action_suivante !== "attribuer les ressources" ||
    autreAgit.autre_nom !== "Marie Durand" ||
    autreAgit.autre_role_libelle !== "référente"
  ) {
    throw new Error("Le cas autre_agit pose Marie Durand, référente, et l'attribution des ressources.");
  }
  return jeu;
}

export function chargerJeuDemonstration(): JeuDemonstration {
  const jeu = lireJson<JeuDemonstration>("demonstration-socle.json");
  if (jeu.appliance.projets.length !== 0) {
    throw new Error("Le jeu de démonstration I01 ne charge aucun projet Finance ni Paie.");
  }
  if (jeu.compte_connexion_ca5.identifiant !== "admin@rackloom.demo.invalid") {
    throw new Error("CA5 se connecte avec admin@rackloom.demo.invalid.");
  }
  for (const personne of jeu.personnes) {
    if (!personne.identifiant.endsWith(".demo.invalid") && !personne.identifiant.endsWith("@rackloom.demo.invalid")) {
      throw new Error(`Identité hors *.demo.invalid : ${personne.identifiant}`);
    }
  }
  return jeu;
}
