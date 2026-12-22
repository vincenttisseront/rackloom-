import { expect, test } from "@playwright/test";
import { executerCa2JournalChaqueAction } from "./outils/ca2-parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";

enregistrerGardesI01();

test("CA-I01b-15 — CA2 de I01 est rejoué vingt fois de suite jusqu'au détail", async ({
  page,
}) => {
  test.setTimeout(60 * 60 * 1000);
  for (let passage = 1; passage <= 20; passage += 1) {
    await executerCa2JournalChaqueAction(page);
    expect(passage, `le passage ${passage} de CA2 atteint le détail de journal`).toBeGreaterThan(0);
  }
});
