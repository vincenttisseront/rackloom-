import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { affirmerEcranHonnete, texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  creerCompteLocal,
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirComptes,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import {
  affirmerPageProjetsSansRecyclerPremiersPas,
  affirmerSansRoleSelonPersonne,
} from "./outils/echange.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

test("CA6 — une personne sans rôle voit pourquoi elle ne voit rien", async ({ page }) => {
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

  await exigerApplianceNeuve(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Premiers pas")).first()).toBeVisible();
  await expect(
    page.getByText(
      libelleDuCatalogue(
        "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme.",
      ),
    ),
  ).toHaveCount(0);
  await affirmerEcranHonnete(page, secretsListe);
  await ouvrirComptes(page);
  await creerCompteLocal(
    page,
    personnes.personne_sans_role.nom_affiche,
    personnes.personne_sans_role.identifiant,
    secretSansRole,
  );
  await expect(page.getByText(libelleDuCatalogue("Sans rôle")).first()).toBeVisible();
  await seDeconnecter(page);

  await seConnecter(page, personnes.personne_sans_role.identifiant, secretSansRole);
  const message = libelleDuCatalogue(
    "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme.",
  );
  await expect(page.getByText(message).first()).toBeVisible();
  const texte = await texteVisible(page);
  expect(texte).toContain("administrateur de plateforme");
  expect(texte).not.toContain(libelleDuCatalogue("Journal d'audit"));
  expect(texte).not.toContain(libelleDuCatalogue("Premiers pas"));
  await expect(page.getByRole("link", { name: libelleDuCatalogue("Journal d'audit") })).toHaveCount(0);
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Créer un compte") })).toHaveCount(0);
  await expect(page.getByText("Finance")).toHaveCount(0);
  await expect(page.getByText("Paie")).toHaveCount(0);
  await affirmerEcranHonnete(page, secretsListe);

  const objetInexistant = libelleDuCatalogue("L'objet n'existe pas.");
  await page.goto(new URL("/journal", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(objetInexistant).first()).toBeVisible();
  await expect(page.getByText(message)).toHaveCount(0);
  await expect(page.getByText(libelleDuCatalogue("Journal d'audit"))).toHaveCount(0);
  await expect(page.getByRole("heading", { name: libelleDuCatalogue("Journal d'audit") })).toHaveCount(0);
  const texteJournal = await texteVisible(page);
  expect(texteJournal).toContain(objetInexistant);
  expect(texteJournal).not.toContain(message);
  await affirmerEcranHonnete(page, secretsListe);

  await page.goto(new URL("/comptes", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(objetInexistant).first()).toBeVisible();
  await expect(page.getByText(message)).toHaveCount(0);
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Créer un compte") })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: libelleDuCatalogue("Comptes") })).toHaveCount(0);
  const texteComptes = await texteVisible(page);
  expect(texteComptes).toContain(objetInexistant);
  expect(texteComptes).not.toContain(message);
  await affirmerEcranHonnete(page, secretsListe);

  await page.goto(new URL("/sans-role", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(message).first()).toBeVisible();
  await affirmerSansRoleSelonPersonne(page, true);
  await affirmerPageProjetsSansRecyclerPremiersPas(page);
  await expect(page.getByText("Finance")).toHaveCount(0);
  await expect(page.getByText("Paie")).toHaveCount(0);

  await page.goto(new URL("/sans-role", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(message).first()).toBeVisible();
  await affirmerEcranHonnete(page, secretsListe);
});
