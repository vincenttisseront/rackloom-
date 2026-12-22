import { test } from "@playwright/test";
import { executerCa2JournalChaqueAction } from "./outils/ca2-parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";

enregistrerGardesI01();

test("CA2 — chaque action de l'incrément produit une entrée de journal lisible", async ({
  page,
}) => {
  await executerCa2JournalChaqueAction(page);
});
