import { expect, test } from "@playwright/test";
import { chargerSchemaEchange } from "./outils/schema.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { ouvrirInterface } from "./outils/parcours.ts";
import { libelleDuCatalogue } from "./outils/catalogue.ts";

enregistrerGardesI01();

test("CA-I01b-11 — chaque interdiction d'écriture du journal a un identifiant distinct", async ({
  page,
}) => {
  await ouvrirInterface(page);
  await expect(page.getByText(libelleDuCatalogue("Connexion")).or(page.getByText(libelleDuCatalogue("Créer le premier compte"))).first()).toBeVisible();

  const schema = chargerSchemaEchange();
  const paths = schema.document.paths;
  expect(paths && typeof paths === "object").toBeTruthy();
  const chemins = paths as Record<string, Record<string, Record<string, unknown>>>;
  const interdictions: Array<{ chemin: string; methode: string; operationId: string }> = [];
  for (const chemin of ["/api/journal", "/api/journal/{reference}"]) {
    const operations = chemins[chemin];
    expect(operations, `le schéma publie ${chemin}`).toBeTruthy();
    for (const methode of ["put", "patch", "delete"]) {
      const operation = operations[methode];
      expect(operation, `${methode.toUpperCase()} ${chemin} est publié`).toBeTruthy();
      expect(typeof operation.operationId, `${methode} ${chemin} a un identifiant`).toBe("string");
      interdictions.push({
        chemin,
        methode,
        operationId: String(operation.operationId),
      });
    }
  }
  expect(interdictions.length).toBe(6);
  const identifiants = interdictions.map((element) => element.operationId);
  const uniques = new Set(identifiants);
  expect(
    uniques.size,
    `deux interdictions distinctes partagent un identifiant : ${identifiants.join(", ")}`,
  ).toBe(identifiants.length);
});
