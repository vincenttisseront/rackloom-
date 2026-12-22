import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, resolve } from "node:path";
import { describe, expect, it } from "vitest";

const RACINE = resolve(process.cwd());
const INTERDITS = [
  ["secret", "demo", "admin"].join("-"),
  ["secret", "demo", "auditeur"].join("-"),
  ["secret", "demo", "sans", "role"].join("-"),
  ["secret", "test"].join("-"),
];

function fichiersInterface(dossier: string, acc: string[] = []): string[] {
  for (const nom of readdirSync(dossier)) {
    if (nom === "node_modules" || nom === "dist" || nom === ".vite" || nom === "coverage") continue;
    const chemin = join(dossier, nom);
    const info = statSync(chemin);
    if (info.isDirectory()) fichiersInterface(chemin, acc);
    else acc.push(chemin);
  }
  return acc;
}

describe("secrets hors dépôt dans l'interface", () => {
  it("n'embarque aucun secret de démonstration versionné", () => {
    const fichiers = fichiersInterface(RACINE);
    expect(fichiers.length).toBeGreaterThan(0);
    for (const chemin of fichiers) {
      const relatif = relative(RACINE, chemin);
      if (relatif.endsWith(".png") || relatif.endsWith(".woff2")) continue;
      const texte = readFileSync(chemin, "utf8");
      for (const interdit of INTERDITS) {
        expect(texte, relatif).not.toContain(interdit);
      }
    }
  });

  it("n'importe pas le magasin figé depuis le client servi", () => {
    const client = readFileSync(join(RACINE, "src/echange/client.ts"), "utf8");
    expect(client).not.toContain("MagasinFige");
    expect(client).not.toContain("fige/magasin");
    expect(client).not.toContain("VITE_JEU");
    const main = readFileSync(join(RACINE, "src/main.ts"), "utf8");
    expect(main).not.toContain("MagasinFige");
  });
});
