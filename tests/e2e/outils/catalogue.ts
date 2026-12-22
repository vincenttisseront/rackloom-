import fs from "node:fs";
import path from "node:path";
import { dossierLibelles } from "./racine.ts";

export type CatalogueLibelles = {
  fichiers: string[];
  parCle: Map<string, string>;
  valeurs: Set<string>;
};

function collecterValeur(valeur: unknown, prefixe: string, catalogue: CatalogueLibelles): void {
  if (typeof valeur === "string") {
    const texte = valeur.trim();
    if (!texte) {
      return;
    }
    catalogue.valeurs.add(texte);
    if (prefixe) {
      catalogue.parCle.set(prefixe, texte);
    }
    return;
  }
  if (Array.isArray(valeur)) {
    valeur.forEach((element, index) => {
      collecterValeur(element, prefixe ? `${prefixe}.${index}` : String(index), catalogue);
    });
    return;
  }
  if (valeur && typeof valeur === "object") {
    const objet = valeur as Record<string, unknown>;
    if (typeof objet.libelle === "string") {
      collecterValeur(objet.libelle, prefixe, catalogue);
    }
    if (typeof objet.label === "string") {
      collecterValeur(objet.label, prefixe, catalogue);
    }
    for (const [cle, enfant] of Object.entries(objet)) {
      collecterValeur(enfant, prefixe ? `${prefixe}.${cle}` : cle, catalogue);
    }
  }
}

function lireFichierCatalogue(chemin: string, catalogue: CatalogueLibelles): void {
  const brut = fs.readFileSync(chemin, "utf8");
  const extension = path.extname(chemin).toLowerCase();
  if (extension === ".json") {
    collecterValeur(JSON.parse(brut) as unknown, "", catalogue);
    return;
  }
  for (const ligne of brut.split(/\r?\n/)) {
    const nette = ligne.trim();
    if (!nette || nette.startsWith("#") || nette.startsWith("//")) {
      continue;
    }
    const jsonPossible = nette.startsWith("{") || nette.startsWith("[");
    if (jsonPossible) {
      collecterValeur(JSON.parse(nette) as unknown, "", catalogue);
      continue;
    }
    const separateur = nette.includes("=") ? "=" : nette.includes(":") ? ":" : "";
    if (separateur) {
      const index = nette.indexOf(separateur);
      const cle = nette.slice(0, index).trim();
      const valeur = nette.slice(index + 1).trim().replace(/^['"]|['"]$/g, "");
      collecterValeur(valeur, cle, catalogue);
    } else {
      collecterValeur(nette, "", catalogue);
    }
  }
}

function listerFichiers(dossier: string): string[] {
  if (!fs.existsSync(dossier)) {
    return [];
  }
  const resultats: string[] = [];
  for (const entree of fs.readdirSync(dossier, { withFileTypes: true })) {
    const chemin = path.join(dossier, entree.name);
    if (entree.isDirectory()) {
      resultats.push(...listerFichiers(chemin));
    } else if (entree.isFile()) {
      resultats.push(chemin);
    }
  }
  return resultats.sort();
}

let cache: CatalogueLibelles | undefined;

export function chargerCatalogue(): CatalogueLibelles {
  if (cache) {
    return cache;
  }
  const fichiers = listerFichiers(dossierLibelles);
  if (fichiers.length === 0) {
    throw new Error(
      "Catalogue contrat/libelles/ absent ou vide. Les tests lisent les libellés dans le catalogue serveur, jamais un texte inventé par l'écran.",
    );
  }
  const catalogue: CatalogueLibelles = {
    fichiers,
    parCle: new Map(),
    valeurs: new Set(),
  };
  for (const fichier of fichiers) {
    lireFichierCatalogue(fichier, catalogue);
  }
  if (catalogue.valeurs.size === 0) {
    throw new Error("Catalogue contrat/libelles/ sans aucun libellé lisible.");
  }
  cache = catalogue;
  return catalogue;
}

function variantesPonctuation(texte: string): string[] {
  const sansPoint = texte.endsWith(".") ? texte.slice(0, -1) : texte;
  const avecPoint = `${sansPoint}.`;
  return [texte, avecPoint, sansPoint];
}

export function libelleDuCatalogue(texteSpec: string): string {
  const catalogue = chargerCatalogue();
  if (catalogue.parCle.has(texteSpec)) {
    return catalogue.parCle.get(texteSpec) as string;
  }
  const candidats = variantesPonctuation(texteSpec);
  const avecPoint = candidats.find((candidat) => candidat.endsWith(".") && catalogue.valeurs.has(candidat));
  if (avecPoint) {
    return avecPoint;
  }
  const exact = candidats.find((candidat) => catalogue.valeurs.has(candidat));
  if (exact) {
    return exact;
  }
  throw new Error(
    `Libellé absent du catalogue serveur : « ${texteSpec} ». Un libellé absent du catalogue fait échouer le test.`,
  );
}

export function libelleDepuisReponse(valeur: unknown, champ: string): string {
  if (!valeur || typeof valeur !== "object") {
    throw new Error(`Réponse serveur sans objet pour lire le champ ${champ}.`);
  }
  const objet = valeur as Record<string, unknown>;
  const direct = objet[champ];
  if (typeof direct === "string" && direct.trim()) {
    const catalogue = chargerCatalogue();
    if (!catalogue.valeurs.has(direct.trim()) && champ.endsWith("libelle")) {
      throw new Error(
        `Libellé de réponse serveur absent du catalogue : « ${direct} » (${champ}).`,
      );
    }
    return direct.trim();
  }
  throw new Error(`Réponse serveur sans libellé « ${champ} ».`);
}

export const LIBELLES_SPEC_I01 = [
  "Créer le premier compte",
  "Connexion",
  "non disponible",
  "Actif",
  "Sans rôle",
  "Retiré",
  "Administrateur de plateforme",
  "Auditeur",
  "Premiers pas",
  "non configuré",
  "Connecter vCenter",
  "Connecter GitHub",
  "Connecter l'IA (facultatif)",
  "Créer un premier projet",
  "Aucun projet n'existe",
  "L'appliance fonctionne sans IA",
  "Mode démonstration actif",
  "Journal d'audit",
  "plateforme seule",
  "Aucune entrée ne correspond à ces filtres",
  "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme.",
  "La session a expiré",
  "Créer le compte administrateur",
  "Se connecter",
  "Se déconnecter",
  "Confirmer votre identité",
  "Créer un compte",
  "Retirer le compte",
  "Attribuer un rôle",
  "Retirer un rôle",
  "Voir le détail",
  "Activer le mode démonstration",
  "Désactiver le mode démonstration",
  "création du premier compte",
  "connexion",
  "échec de connexion",
  "déconnexion",
  "création de compte",
  "retrait de compte",
  "attribution de rôle",
  "retrait de rôle",
  "preuve d'identité refusée",
  "activation du mode démonstration",
  "désactivation du mode démonstration",
  "action refusée",
  "Simulé",
  "Succès",
  "La connexion a échoué",
  "Nom affiché",
  "Identifiant de connexion",
  "Secret de connexion",
  "L'objet n'existe pas.",
  "L'auditeur ne fait que lire. Un administrateur de plateforme peut agir.",
  "Cette action n'est pas permise. Un administrateur de plateforme peut agir.",
  "Mode démonstration inactif",
  "Comptes",
  "Filtrer",
  "Personne non identifiée",
  "Appliance",
  "Connexion",
  "La demande n'a pas pu être acceptée. Recommencez depuis l'écran.",
  "Le journal est en ajout seul.",
  "réel non vérifié",
  "réel vérifié",
  "simulé",
] as const;

export function exigerLibellesSpecPresents(): void {
  for (const libelle of LIBELLES_SPEC_I01) {
    libelleDuCatalogue(libelle);
  }
}
