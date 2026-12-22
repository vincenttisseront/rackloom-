import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { ecrireMethode, lireEchange, motifLisibleDuCatalogue } from "./outils/echange.ts";
import { affirmerEcranHonneteI01b } from "./outils/i01b.ts";
import {
  compterEntreesJournal,
  tenterDeleteJournal,
  tenterTruncateJournal,
  tenterUpdateJournal,
} from "./outils/journal-base.ts";
import { texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirJournal,
  seConnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

test("CA-I01b-8 — le journal ne peut être ni modifié, ni effacé, ni vidé", async ({ page }) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const ajoutSeul = libelleDuCatalogue("Le journal est en ajout seul.");

  await exigerApplianceNeuve(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await ouvrirJournal(page);
  const lectureAvant = await lireEchange(page, "/api/journal");
  expect(lectureAvant.statut).toBe(200);
  expect(Array.isArray(lectureAvant.corps.entrees)).toBeTruthy();
  const entreesAvant = lectureAvant.corps.entrees as Array<Record<string, unknown>>;
  expect(entreesAvant.length, "des entrées sont déjà écrites").toBeGreaterThan(0);
  const compteAvant = compterEntreesJournal();
  expect(compteAvant).toBeGreaterThan(0);
  const referencesAvant = entreesAvant.map((entree) => String(entree.reference));
  expect(referencesAvant.every((reference) => reference.trim().length > 0)).toBeTruthy();
  const texteAvant = await texteVisible(page);
  expect(texteAvant).toContain(libelleDuCatalogue("création du premier compte"));
  await affirmerEcranHonneteI01b(page, secretsListe);

  for (const methode of ["put", "patch", "delete"] as const) {
    const refus = await ecrireMethode(page, methode, "/api/journal");
    expect(refus.statut, `${methode} du journal est refusé`).not.toBe(200);
    expect(motifLisibleDuCatalogue(String(refus.corps.motif))).toBe(ajoutSeul);
  }
  const reference = String(entreesAvant[0].reference);
  for (const methode of ["put", "patch", "delete"] as const) {
    const refus = await ecrireMethode(page, methode, `/api/journal/${encodeURIComponent(reference)}`);
    expect(refus.statut, `${methode} d'une entrée est refusé`).not.toBe(200);
    expect(motifLisibleDuCatalogue(String(refus.corps.motif))).toBe(ajoutSeul);
  }

  const update = tenterUpdateJournal();
  expect(update.code, `UPDATE du journal bloqué : ${update.sortie}`).not.toBe(0);
  expect(update.sortie, "le refus d'UPDATE vient de l'ajout seul").toContain("journal ajout seul");
  expect(update.sortie.toLowerCase(), "un échec de colonne n'est pas une preuve d'ajout seul").not.toContain(
    "does not exist",
  );
  const suppression = tenterDeleteJournal();
  expect(suppression.code, `DELETE du journal bloqué : ${suppression.sortie}`).not.toBe(0);
  expect(suppression.sortie, "le refus de DELETE vient de l'ajout seul").toContain("journal ajout seul");
  const vidage = tenterTruncateJournal();
  expect(vidage.code, `TRUNCATE du journal bloqué : ${vidage.sortie}`).not.toBe(0);
  expect(vidage.sortie, "le refus de TRUNCATE vient de l'ajout seul").toContain("journal ajout seul");

  const compteApres = compterEntreesJournal();
  expect(compteApres, "aucune entrée n'a disparu").toBeGreaterThanOrEqual(compteAvant);
  await ouvrirJournal(page);
  const lectureApres = await lireEchange(page, "/api/journal");
  expect(lectureApres.statut).toBe(200);
  const entreesApres = lectureApres.corps.entrees as Array<Record<string, unknown>>;
  expect(entreesApres.length, "les entrées d'avant restent lisibles").toBeGreaterThanOrEqual(
    entreesAvant.length,
  );
  const referencesApres = new Set(entreesApres.map((entree) => String(entree.reference)));
  for (const reference of referencesAvant) {
    expect(referencesApres.has(reference), `l'entrée ${reference} d'avant la tentative reste lisible`).toBeTruthy();
  }
  const texteApres = await texteVisible(page);
  expect(texteApres).toContain(libelleDuCatalogue("création du premier compte"));
  expect(texteApres).toContain(personnes.premier_administrateur.nom_affiche);
  await affirmerEcranHonneteI01b(page, secretsListe);
});
