import fs from "node:fs";
import path from "node:path";
import { racineDepot } from "./racine.ts";

export function chargerEnvironnementWorktree(racine = racineDepot): Record<string, string> {
  const valeurs: Record<string, string> = { ...process.env } as Record<string, string>;
  const candidats = [
    path.join(racine, ".env"),
    path.join(racine, "tests/jeux/.local/environnement-worktree.env"),
  ];
  for (const fichier of candidats) {
    if (!fs.existsSync(fichier)) {
      continue;
    }
    for (const ligne of fs.readFileSync(fichier, "utf8").split(/\r?\n/)) {
      const nette = ligne.trim();
      if (!nette || nette.startsWith("#") || !nette.includes("=")) {
        continue;
      }
      const index = nette.indexOf("=");
      const cle = nette.slice(0, index).trim();
      const valeur = nette.slice(index + 1).trim().replace(/^['"]|['"]$/g, "");
      if (!(cle in process.env) || !process.env[cle]) {
        valeurs[cle] = valeur;
      } else {
        valeurs[cle] = process.env[cle] as string;
      }
    }
  }
  return valeurs;
}

export function exigerValeurEnvironnement(
  env: Record<string, string>,
  cle: string,
): string {
  const valeur = env[cle];
  if (!valeur || !valeur.trim()) {
    throw new Error(`Variable d'environnement de test absente : ${cle}.`);
  }
  return valeur.trim();
}
