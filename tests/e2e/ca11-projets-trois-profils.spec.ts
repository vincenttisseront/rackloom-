import { expect, test, type Page } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { lireEchange, motifLisibleDuCatalogue } from "./outils/echange.ts";
import { attribuerRoleProjetFixture } from "./outils/fixture-role-projet.ts";
import { affirmerEcranHonnete, texteVisible } from "./outils/honnetete.ts";
import { chargerJeuMembreProjetFixture, chargerJeuNeuve } from "./outils/jeux.ts";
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

const MESSAGE_SANS_ROLE =
  "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme.";

async function ouvrirEcranProjets(page: Page): Promise<void> {
  const reponse = await page.goto(new URL("/projets", page.url()).toString(), {
    waitUntil: "domcontentloaded",
  });
  expect(reponse, "l'écran /projets doit répondre").not.toBeNull();
  expect(reponse?.ok() || (reponse?.status() ?? 0) < 500).toBeTruthy();
  expect(page.url(), "l'adresse reste Projets").toContain("/projets");
  await affirmerUnSeulSeDeconnecter(page);
}

async function affirmerPasPremiersPas(page: Page): Promise<void> {
  await expect(page.getByRole("heading", { name: libelleDuCatalogue("Premiers pas") })).toHaveCount(0);
  const texte = await texteVisible(page);
  expect(texte).not.toContain(libelleDuCatalogue("Connecter vCenter"));
  expect(texte).not.toContain(libelleDuCatalogue("Connecter GitHub"));
  expect(texte).not.toContain(libelleDuCatalogue("Connecter l'IA (facultatif)"));
}

async function affirmerAucuneDonneeProjet(page: Page): Promise<void> {
  const texte = await texteVisible(page);
  expect(texte).not.toContain("Finance");
  expect(texte).not.toContain("Paie");
}

test("CA11 — /projets pour une personne sans rôle, un administrateur et un membre de projet", async ({
  page,
}) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const fixture = chargerJeuMembreProjetFixture();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
    personnes.personne_sans_role.identifiant,
    personnes.membre_projet.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const secretSansRole = secretDe(secrets, personnes.personne_sans_role.identifiant);
  const secretMembre = secretDe(secrets, personnes.membre_projet.identifiant);
  const messageSansRole = libelleDuCatalogue(MESSAGE_SANS_ROLE);
  const aucunProjet = libelleDuCatalogue("Aucun projet n'existe");
  const nonDisponible = libelleDuCatalogue("non disponible");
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
  await creerCompteLocal(
    page,
    personnes.membre_projet.nom_affiche,
    personnes.membre_projet.identifiant,
    secretMembre,
  );
  await seDeconnecter(page);

  await seConnecter(page, personnes.personne_sans_role.identifiant, secretSansRole);
  await expect(page.getByText(messageSansRole).first()).toBeVisible();
  await ouvrirEcranProjets(page);
  const lectureSansRole = await lireEchange(page, "/api/projets");
  expect(lectureSansRole.statut, "hors périmètre, l'objet Projets n'existe pas").toBe(404);
  expect(motifLisibleDuCatalogue(String(lectureSansRole.corps.motif))).toBe(objetInexistant);
  await expect(
    page.getByText(objetInexistant).first(),
    "CA11 I01b : /projets d'une personne sans rôle montre l'absence de l'objet",
  ).toBeVisible();
  await expect(page.getByText(messageSansRole)).toHaveCount(0);
  const texteSansRole = await texteVisible(page);
  expect(texteSansRole).toContain(objetInexistant);
  expect(texteSansRole).not.toContain(messageSansRole);
  expect(texteSansRole).not.toContain(aucunProjet);
  expect(texteSansRole).not.toContain(libelleDuCatalogue("Premiers pas"));
  expect(typeof lectureSansRole.corps.qui_doit_agir).toBe("string");
  expect(typeof lectureSansRole.corps.action_suivante).toBe("string");
  expect(texteSansRole).toContain(String(lectureSansRole.corps.qui_doit_agir));
  expect(texteSansRole).toContain(String(lectureSansRole.corps.action_suivante));
  await affirmerPasPremiersPas(page);
  await affirmerAucuneDonneeProjet(page);
  await affirmerEcranHonnete(page, secretsListe);

  await page.goto(new URL("/sans-role", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(messageSansRole).first()).toBeVisible();
  await affirmerEcranHonnete(page, secretsListe);
  await seDeconnecter(page);

  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await ouvrirEcranProjets(page);
  const lectureAdmin = await lireEchange(page, "/api/projets");
  expect(lectureAdmin.statut, "l'administrateur lit l'objet Projets").toBe(200);
  expect(lectureAdmin.corps.projets).toEqual([]);
  await expect(page.getByText(aucunProjet).first()).toBeVisible();
  const texteAdmin = await texteVisible(page);
  expect(texteAdmin).toContain(aucunProjet);
  expect(texteAdmin).toContain(nonDisponible);
  expect(texteAdmin).not.toContain(messageSansRole);
  expect(texteAdmin).not.toContain(objetInexistant);
  await affirmerPasPremiersPas(page);
  const creation = lectureAdmin.corps.creation;
  expect(creation && typeof creation === "object", "le serveur renvoie la création de projet").toBeTruthy();
  const creationObjet = creation as Record<string, unknown>;
  const niveauCreation =
    (typeof creationObjet.niveau_libelle === "string" && creationObjet.niveau_libelle) ||
    (typeof creationObjet.capacite === "string" && creationObjet.capacite) ||
    "";
  expect(niveauCreation, "la création de projet est non disponible").toContain(nonDisponible);
  expect(texteAdmin).toContain(libelleDuCatalogue("Créer un premier projet"));
  await affirmerAucuneDonneeProjet(page);
  await affirmerEcranHonnete(page, secretsListe);
  await seDeconnecter(page);

  attribuerRoleProjetFixture(personnes.membre_projet.identifiant);
  await seConnecter(page, personnes.membre_projet.identifiant, secretMembre);
  const sessionMembre = await lireEchange(page, "/api/session");
  expect(sessionMembre.statut).toBe(200);
  const personneMembre = sessionMembre.corps.personne;
  expect(personneMembre && typeof personneMembre === "object").toBeTruthy();
  const rolesMembre = (personneMembre as Record<string, unknown>).roles;
  expect(Array.isArray(rolesMembre), "la session du membre porte ses rôles").toBeTruthy();
  const libellesRoles = (rolesMembre as Array<Record<string, unknown>>).map((role) =>
    String(role.libelle ?? ""),
  );
  expect(libellesRoles).toContain(libelleDuCatalogue(fixture.role_projet.role_libelle));
  expect(sessionMembre.corps.message_sans_role ?? null).not.toBe(messageSansRole);

  await ouvrirEcranProjets(page);
  const lectureMembre = await lireEchange(page, "/api/projets");
  expect(lectureMembre.statut, "hors périmètre, l'objet Projets n'existe pas pour le membre").toBe(404);
  expect(motifLisibleDuCatalogue(String(lectureMembre.corps.motif))).toBe(objetInexistant);
  const texteMembre = await texteVisible(page);
  expect(texteMembre).toContain(objetInexistant);
  expect(texteMembre).not.toContain(messageSansRole);
  await expect(page.getByText(messageSansRole)).toHaveCount(0);
  await expect(page.getByText(objetInexistant).first()).toBeVisible();
  await affirmerPasPremiersPas(page);
  expect(texteMembre).not.toContain(libelleDuCatalogue("Premiers pas"));
  expect(texteMembre).not.toContain(aucunProjet);
  await affirmerAucuneDonneeProjet(page);
  await affirmerEcranHonnete(page, secretsListe);
});
