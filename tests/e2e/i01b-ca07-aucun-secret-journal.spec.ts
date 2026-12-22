import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { ecrireMethode, lireEchange } from "./outils/echange.ts";
import { affirmerEcranHonneteI01b } from "./outils/i01b.ts";
import { texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  attribuerRole,
  creerCompteLocal,
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirComptes,
  ouvrirDetailEntree,
  ouvrirFicheCompte,
  ouvrirJournal,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

test("CA-I01b-7 — aucun secret n'entre au journal, liste et détail", async ({ page }) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
    personnes.auditeur_global.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const secretAuditeur = secretDe(secrets, personnes.auditeur_global.identifiant);

  await exigerApplianceNeuve(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await ouvrirComptes(page);
  await creerCompteLocal(
    page,
    personnes.auditeur_global.nom_affiche,
    personnes.auditeur_global.identifiant,
    secretAuditeur,
  );
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await attribuerRole(page, "Auditeur", secretAdmin);
  await seDeconnecter(page);

  await seConnecter(page, personnes.auditeur_global.identifiant, secretAuditeur);
  await ouvrirJournal(page);
  const lecture = await lireEchange(page, "/api/journal");
  expect(lecture.statut).toBe(200);
  const texteListe = JSON.stringify(lecture.corps);
  const texteEcran = await texteVisible(page);
  for (const secret of secretsListe) {
    expect(texteListe, "la liste du journal ne porte aucun secret").not.toContain(secret);
    expect(texteEcran).not.toContain(secret);
  }
  expect(Array.isArray(lecture.corps.entrees)).toBeTruthy();
  const entrees = lecture.corps.entrees as Array<Record<string, unknown>>;
  expect(entrees.length).toBeGreaterThan(0);
  for (const entree of entrees) {
    const detail = await lireEchange(page, `/api/journal/${encodeURIComponent(String(entree.reference))}`);
    expect(detail.statut).toBe(200);
    const texteDetail = JSON.stringify(detail.corps);
    for (const secret of secretsListe) {
      expect(texteDetail, "le détail du journal ne porte aucun secret").not.toContain(secret);
    }
  }
  await ouvrirDetailEntree(page, "création de compte");
  await affirmerEcranHonneteI01b(page, secretsListe);

  const avant = entrees.length;
  const tentative = await ecrireMethode(page, "post", "/api/journal", {
    detail: secretAdmin,
    objet: secretAuditeur,
    personne: secretAdmin,
  });
  expect(tentative.statut, "un ajout portant une valeur secrète est refusé").not.toBe(200);
  const apres = await lireEchange(page, "/api/journal");
  expect(apres.statut).toBe(200);
  const entreesApres = apres.corps.entrees as Array<Record<string, unknown>>;
  expect(entreesApres.length, "aucune entrée secrète n'est ajoutée").toBe(avant);
  const texteApres = JSON.stringify(apres.corps);
  for (const secret of secretsListe) {
    expect(texteApres).not.toContain(secret);
  }
  await ouvrirJournal(page);
  const texteFinal = await texteVisible(page);
  for (const secret of secretsListe) {
    expect(texteFinal).not.toContain(secret);
  }
  expect(texteFinal).toContain(libelleDuCatalogue("création de compte"));
  await affirmerEcranHonneteI01b(page, secretsListe);
});
