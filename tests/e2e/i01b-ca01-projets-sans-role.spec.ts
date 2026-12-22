import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { lireEchange, motifLisibleDuCatalogue } from "./outils/echange.ts";
import { affirmerEcranHonneteI01b } from "./outils/i01b.ts";
import { texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  affirmerUnSeulSeDeconnecter,
  creerCompteLocal,
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirComptes,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

test("CA-I01b-1 — /projets d'une personne sans rôle montre que l'objet n'existe pas", async ({
  page,
}) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
    personnes.personne_sans_role.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const secretSansRole = secretDe(secrets, personnes.personne_sans_role.identifiant);
  const messageSansRole = libelleDuCatalogue(
    "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme.",
  );
  const objetInexistant = libelleDuCatalogue("L'objet n'existe pas.");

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
    personnes.personne_sans_role.nom_affiche,
    personnes.personne_sans_role.identifiant,
    secretSansRole,
  );
  await seDeconnecter(page);

  await seConnecter(page, personnes.personne_sans_role.identifiant, secretSansRole);
  await expect(page.getByText(messageSansRole).first()).toBeVisible();
  await affirmerUnSeulSeDeconnecter(page);
  await affirmerEcranHonneteI01b(page, secretsListe);

  await page.goto(new URL("/projets", page.url()).toString(), { waitUntil: "domcontentloaded" });
  expect(page.url(), "l'adresse reste Projets").toContain("/projets");
  const lecture = await lireEchange(page, "/api/projets");
  expect(lecture.statut).toBe(404);
  expect(motifLisibleDuCatalogue(String(lecture.corps.motif))).toBe(objetInexistant);
  await expect(page.getByText(objetInexistant).first()).toBeVisible();
  await expect(page.getByText(messageSansRole)).toHaveCount(0);
  const texteProjets = await texteVisible(page);
  expect(texteProjets).toContain(objetInexistant);
  expect(texteProjets).not.toContain(messageSansRole);
  expect(texteProjets).not.toContain(libelleDuCatalogue("Aucun projet n'existe"));
  expect(texteProjets).not.toContain(libelleDuCatalogue("Premiers pas"));
  expect(texteProjets).not.toContain("Finance");
  expect(texteProjets).not.toContain("Paie");
  expect(typeof lecture.corps.qui_doit_agir).toBe("string");
  expect(typeof lecture.corps.action_suivante).toBe("string");
  expect(texteProjets).toContain(String(lecture.corps.qui_doit_agir));
  expect(texteProjets).toContain(String(lecture.corps.action_suivante));
  await affirmerEcranHonneteI01b(page, secretsListe);

  await page.goto(new URL("/sans-role", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(messageSansRole).first()).toBeVisible();
  const texteSansRole = await texteVisible(page);
  expect(texteSansRole).toContain(messageSansRole);
  expect(texteSansRole).not.toContain(libelleDuCatalogue("Journal d'audit"));
  expect(texteSansRole).not.toContain(libelleDuCatalogue("Comptes"));
  await affirmerEcranHonneteI01b(page, secretsListe);
});
