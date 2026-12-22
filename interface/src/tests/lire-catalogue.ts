import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";

export type CatalogueLibelles = Record<string, string>;

function dossierLibelles(): string {
  return resolve(process.cwd(), "..", "contrat", "libelles");
}

export function catalogueDisponible(): boolean {
  const dossier = dossierLibelles();
  return existsSync(dossier) && readdirSync(dossier).some((n) => n.endsWith(".json"));
}

export function lireCatalogue(): CatalogueLibelles {
  const dossier = dossierLibelles();
  if (!existsSync(dossier)) return {};
  const fusion: CatalogueLibelles = {};
  for (const nom of readdirSync(dossier)) {
    if (!nom.endsWith(".json")) continue;
    const brut = JSON.parse(readFileSync(join(dossier, nom), "utf8")) as unknown;
    collecter(brut, fusion);
  }
  return fusion;
}

function collecter(valeur: unknown, cible: CatalogueLibelles, prefixe = ""): void {
  if (typeof valeur === "string") {
    if (prefixe) cible[prefixe] = valeur;
    return;
  }
  if (Array.isArray(valeur)) {
    valeur.forEach((item, i) => collecter(item, cible, `${prefixe}[${i}]`));
    return;
  }
  if (valeur && typeof valeur === "object") {
    for (const [cle, v] of Object.entries(valeur as Record<string, unknown>)) {
      const suivant = prefixe ? `${prefixe}.${cle}` : cle;
      if (typeof v === "string") cible[suivant] = v;
      else collecter(v, cible, suivant);
    }
  }
}

export function valeursCatalogue(catalogue: CatalogueLibelles): Set<string> {
  return new Set(Object.values(catalogue));
}
