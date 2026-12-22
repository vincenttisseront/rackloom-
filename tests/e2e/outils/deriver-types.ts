import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { chargerSchemaEchange } from "./schema.ts";
import { dossierE2e, dossierTypesDerives } from "./racine.ts";

function ecrireEchec(motif: string): never {
  fs.mkdirSync(dossierTypesDerives, { recursive: true });
  fs.writeFileSync(
    path.join(dossierTypesDerives, "echange.ts"),
    `// TYPES_NON_DERIVES\nthrow new Error(${JSON.stringify(motif)});\nexport {};\n`,
  );
  throw new Error(motif);
}

export function deriverTypes(): void {
  fs.mkdirSync(dossierTypesDerives, { recursive: true });
  let schemaChemin: string;
  try {
    schemaChemin = chargerSchemaEchange().chemin;
  } catch (erreur) {
    ecrireEchec(erreur instanceof Error ? erreur.message : String(erreur));
  }
  const sortie = path.join(dossierTypesDerives, "echange.ts");
  const resultat = spawnSync(
    "npx",
    ["openapi-typescript", schemaChemin, "-o", sortie],
    {
      cwd: dossierE2e,
      encoding: "utf8",
    },
  );
  if (resultat.status !== 0) {
    ecrireEchec(
      `Dérivation des types impossible depuis ${schemaChemin}: ${resultat.stderr || resultat.stdout}`,
    );
  }
  const banniere = `// Types dérivés de ${schemaChemin}. Aucune seconde définition manuelle.\n`;
  fs.writeFileSync(sortie, banniere + fs.readFileSync(sortie, "utf8"));
}

if (import.meta.url === `file://${process.argv[1]}`) {
  deriverTypes();
}
