import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { ecrireAnonyme, lireJetonDeLaVisite } from "./outils/echange.ts";
import { affirmerEcranHonneteI01b } from "./outils/i01b.ts";
import { texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  affirmerEcranConnexion,
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirInterface,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

test("CA-I01b-2 — un jeton anonyme déjà utilisé ou trop ancien ne permet plus d'écrire", async ({
  page,
}) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const refusJeton = libelleDuCatalogue(
    "La demande n'a pas pu être acceptée. Recommencez depuis l'écran.",
  );

  await exigerApplianceNeuve(page);
  await affirmerEcranHonneteI01b(page, secretsListe);
  const jetonAmorcage = await lireJetonDeLaVisite(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await affirmerEcranConnexion(page, secretsListe);
  expect(await texteVisible(page)).not.toContain(jetonAmorcage);

  const rejeuAmorcage = await ecrireAnonyme(
    page,
    "/api/amorcage",
    {
      nom_affiche: "Second Admin Interdit",
      identifiant: "second.admin.socle@rackloom.demo.invalid",
      secret_connexion: secretAdmin,
      confirmation_secret: secretAdmin,
    },
    jetonAmorcage,
  );
  expect(rejeuAmorcage.statut, "un jeton d'amorçage déjà utilisé est refusé").not.toBe(200);
  expect(String(rejeuAmorcage.corps.motif ?? "")).toBe(refusJeton);
  expect(JSON.stringify(rejeuAmorcage.corps)).not.toContain(secretAdmin);
  expect(JSON.stringify(rejeuAmorcage.corps)).not.toContain(jetonAmorcage);

  await ouvrirInterface(page);
  await affirmerEcranConnexion(page, [...secretsListe, jetonAmorcage]);
  const jetonConnexion = await lireJetonDeLaVisite(page);
  expect(jetonConnexion).not.toBe(jetonAmorcage);
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Premiers pas")).first()).toBeVisible();
  await seDeconnecter(page);

  const rejeuConnexion = await ecrireAnonyme(
    page,
    "/api/connexion",
    {
      identifiant: personnes.premier_administrateur.identifiant,
      secret_connexion: secretAdmin,
    },
    jetonConnexion,
  );
  expect(rejeuConnexion.statut, "un jeton de connexion déjà utilisé est refusé").not.toBe(200);
  expect(String(rejeuConnexion.corps.motif ?? "")).toBe(refusJeton);
  expect(JSON.stringify(rejeuConnexion.corps)).not.toContain(secretAdmin);
  expect(JSON.stringify(rejeuConnexion.corps)).not.toContain(jetonConnexion);

  await ouvrirInterface(page);
  await affirmerEcranConnexion(page, [...secretsListe, jetonConnexion, jetonAmorcage]);
  const jetonNouveau = await lireJetonDeLaVisite(page);
  expect(jetonNouveau).not.toBe(jetonConnexion);
  expect(jetonNouveau).not.toBe(jetonAmorcage);
  const texte = await texteVisible(page);
  expect(texte).not.toContain(jetonConnexion);
  expect(texte).not.toContain(jetonAmorcage);
  expect(texte).not.toContain(jetonNouveau);
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Premiers pas")).first()).toBeVisible();
  await affirmerEcranHonneteI01b(page, [...secretsListe, jetonConnexion, jetonAmorcage, jetonNouveau]);
});
