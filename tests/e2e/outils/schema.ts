import fs from "node:fs";
import path from "node:path";
import { dossierEchange, dossierTypesDerives } from "./racine.ts";

export type SchemaEchange = {
  chemin: string;
  document: Record<string, unknown>;
};

function listerJson(dossier: string): string[] {
  if (!fs.existsSync(dossier)) {
    return [];
  }
  const resultats: string[] = [];
  for (const entree of fs.readdirSync(dossier, { withFileTypes: true })) {
    const chemin = path.join(dossier, entree.name);
    if (entree.isDirectory()) {
      resultats.push(...listerJson(chemin));
    } else if (entree.isFile() && entree.name.endsWith(".json")) {
      resultats.push(chemin);
    }
  }
  return resultats.sort();
}

export function chargerSchemaEchange(): SchemaEchange {
  const fichiers = listerJson(dossierEchange);
  if (fichiers.length === 0) {
    throw new Error(
      "Schéma contrat/echange/ absent. Les types des tests sont dérivés de ce schéma, sans seconde définition manuelle.",
    );
  }
  const prefere =
    fichiers.find((fichier) => fichier.endsWith("openapi.json")) ?? fichiers[0];
  const document = JSON.parse(fs.readFileSync(prefere, "utf8")) as Record<string, unknown>;
  if (!document.openapi && !document.swagger && !document.paths && !document.components) {
    throw new Error(`Le fichier ${prefere} n'est pas un schéma d'échange reconnaissable.`);
  }
  return { chemin: prefere, document };
}

export function cheminsPublies(schema: SchemaEchange): string[] {
  const paths = schema.document.paths;
  if (!paths || typeof paths !== "object") {
    throw new Error("Le schéma d'échange ne publie aucun chemin.");
  }
  return Object.keys(paths as Record<string, unknown>);
}

export function exigerTypesDerives(): void {
  const fichier = path.join(dossierTypesDerives, "echange.ts");
  if (!fs.existsSync(fichier)) {
    throw new Error(
      "Types dérivés absents. Lancer la dérivation depuis contrat/echange/ avant les tests.",
    );
  }
  const contenu = fs.readFileSync(fichier, "utf8");
  if (contenu.includes("TYPES_NON_DERIVES")) {
    throw new Error("Les types n'ont pas été dérivés du schéma serveur.");
  }
}
