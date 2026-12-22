import fs from "node:fs";
import path from "node:path";
import { racineDepot } from "./racine.ts";

const CLES_URL = [
  "RACKLOOM_INTERFACE_URL",
  "RACKLOOM_ORIGINE_INTERFACE",
  "PLAYWRIGHT_BASE_URL",
  "INTERFACE_URL",
] as const;

function lireFichierEnvironnement(chemin: string): Record<string, string> {
  if (!fs.existsSync(chemin)) {
    return {};
  }
  const valeurs: Record<string, string> = {};
  for (const ligne of fs.readFileSync(chemin, "utf8").split(/\r?\n/)) {
    const nette = ligne.trim();
    if (!nette || nette.startsWith("#") || !nette.includes("=")) {
      continue;
    }
    const index = nette.indexOf("=");
    const cle = nette.slice(0, index).trim();
    const valeur = nette.slice(index + 1).trim().replace(/^['"]|['"]$/g, "");
    valeurs[cle] = valeur;
  }
  return valeurs;
}

export function urlInterfaceSiPresente(racine = racineDepot): string | undefined {
  for (const cle of CLES_URL) {
    const valeur = process.env[cle];
    if (valeur && valeur.trim()) {
      return valeur.trim();
    }
  }
  const candidats = [
    path.join(racine, ".env"),
    path.join(racine, "appliance/.env"),
    path.join(racine, "tests/jeux/.local/environnement-worktree.env"),
    path.join(racine, "appliance/environnement.exemple"),
  ];
  for (const fichier of candidats) {
    const valeurs = lireFichierEnvironnement(fichier);
    for (const cle of CLES_URL) {
      if (valeurs[cle]) {
        return valeurs[cle];
      }
    }
    if (valeurs.RACKLOOM_INTERFACE_PORT) {
      return `http://127.0.0.1:${valeurs.RACKLOOM_INTERFACE_PORT}`;
    }
  }
  return undefined;
}

export function exigerUrlInterface(racine = racineDepot): string {
  const url = urlInterfaceSiPresente(racine);
  if (!url) {
    throw new Error(
      "URL de l'interface absente. La préparation du worktree doit publier RACKLOOM_INTERFACE_URL. L'application n'est pas démarrable.",
    );
  }
  return url;
}
