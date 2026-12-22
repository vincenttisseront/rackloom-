import { test } from "@playwright/test";
import { executerCa2JournalChaqueAction } from "./outils/ca2-parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";

enregistrerGardesI01();

test("CA-I01b-9 — le détail de journal exige le nom d'objet", async ({ page }) => {
  await executerCa2JournalChaqueAction(page);
});
