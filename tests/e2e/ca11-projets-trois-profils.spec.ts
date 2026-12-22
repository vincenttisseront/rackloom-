import { expect, test, type Page } from "@playwright/test";
import { libelleDuCatalogue, libelleDepuisReponse } from "./outils/catalogue.ts";
import { lireEchange, motifLisibleDuCatalogue } from "./outils/echange.ts";
import { attribuerRoleProjetFixture } from "./outils/fixture-role-projet.ts";
import { affirmerEcranHonnete, texteVisible } from "./outils/honnetete.ts";
import { chargerJeuMembreProjetFixture, chargerJeuNeuve } from "./outils/jeux.ts";
import {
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
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") }).first()).toBeVisible();
}

async function affirmerPasPremiersPas(page: Page): Promise<void> {
  await expect(page.getByRole("heading", { name: libelleDuCatalogue("Premiers pas") })).toHaveCount(0);
  const texte = await texteVisible(page);
  expect(texte).not.toContain(libelleDuCatalogue("Connecter vCenter"));
  expect(texte).not.toContain(libelleDuCatalogue("Connecter GitHub"));
  expect(texte).not.toContain(libelleDuCatalogue("Connecter l'IA (facultatif)"));
}

async function affirmerAucuneDonneeProjetInventee(
  page: Page,
  nomsServeur: string[],
): Promise<void> {
  const texte = await texteVisible(page);
  expect(texte).not.toContain("Finance");
  expect(texte).not.toContain("Paie");
  for (const nom of nomsServeur) {
    expect(texte, `le projet serveur « ${nom} » doit être lisible s'il est renvoyé`).toContain(nom);
  }
  if (nomsServeur.length === 0) {
    const lecture = await lireEchange(page, "/api/projets");
    if (lecture.statut === 200 && Array.isArray(lecture.corps.projets)) {
      expect(lecture.corps.projets, "I01 ne crée aucun projet visible").toEqual([]);
    }
  }
}

function nomsProjetsServeur(corps: Record<string, unknown>): string[] {
  if (!Array.isArray(corps.projets)) {
    return [];
  }
  return corps.projets.flatMap((projet) => {
    if (!projet || typeof projet !== "object") {
      return [];
    }
    const objet = projet as Record<string, unknown>;
    const nom =
      (typeof objet.identite_lisible === "string" && objet.identite_lisible) ||
      (typeof objet.libelle === "string" && objet.libelle) ||
      "";
    return nom ? [nom] : [];
  });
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
  await ouvrirEcranProjets(page);
  await expect(
    page.getByText(messageSansRole).first(),
    "la personne sans rôle voit le message catalogue sur /projets",
  ).toBeVisible();
  const texteSansRole = await texteVisible(page);
  expect(texteSansRole).toContain(messageSansRole);
  expect(texteSansRole).not.toContain(aucunProjet);
  expect(texteSansRole).not.toContain(libelleDuCatalogue("Premiers pas"));
  await affirmerPasPremiersPas(page);
  await affirmerAucuneDonneeProjetInventee(page, []);
  const lectureSansRole = await lireEchange(page, "/api/projets");
  if (lectureSansRole.statut === 200) {
    expect(nomsProjetsServeur(lectureSansRole.corps)).toEqual([]);
    if (typeof lectureSansRole.corps.message === "string" && lectureSansRole.corps.message.trim()) {
      expect(lectureSansRole.corps.message).toBe(messageSansRole);
    }
  } else {
    expect([403, 404]).toContain(lectureSansRole.statut);
    if (typeof lectureSansRole.corps.motif === "string") {
      motifLisibleDuCatalogue(lectureSansRole.corps.motif);
    }
  }
  await affirmerEcranHonnete(page, secretsListe);
  await seDeconnecter(page);

  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await ouvrirEcranProjets(page);
  const lectureAdmin = await lireEchange(page, "/api/projets");
  expect(lectureAdmin.statut, "l'administrateur lit l'objet Projets").toBe(200);
  expect(nomsProjetsServeur(lectureAdmin.corps)).toEqual([]);
  const messageAdmin =
    typeof lectureAdmin.corps.message === "string" && lectureAdmin.corps.message.trim()
      ? lectureAdmin.corps.message.trim()
      : libelleDepuisReponse(lectureAdmin.corps, "libelle");
  expect(
    [aucunProjet, libelleDuCatalogue("Projets")].includes(messageAdmin) || messageAdmin === aucunProjet,
  ).toBeTruthy();
  await expect(page.getByText(aucunProjet).first()).toBeVisible();
  const texteAdmin = await texteVisible(page);
  expect(texteAdmin).toContain(aucunProjet);
  expect(texteAdmin).toContain(nonDisponible);
  expect(texteAdmin).not.toContain(messageSansRole);
  await affirmerPasPremiersPas(page);
  const creation = lectureAdmin.corps.creation;
  expect(creation && typeof creation === "object", "le serveur renvoie la création de projet").toBeTruthy();
  const creationObjet = creation as Record<string, unknown>;
  const niveauCreation =
    (typeof creationObjet.niveau_libelle === "string" && creationObjet.niveau_libelle) ||
    (typeof creationObjet.capacite === "string" && creationObjet.capacite) ||
    (typeof creationObjet.niveau === "string" && creationObjet.niveau) ||
    "";
  expect(niveauCreation, "la création de projet est non disponible").toContain(nonDisponible);
  expect(texteAdmin).toContain(libelleDuCatalogue("Créer un premier projet"));
  await affirmerAucuneDonneeProjetInventee(page, []);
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
  const texteMembre = await texteVisible(page);
  expect(texteMembre).not.toContain(messageSansRole);
  await expect(page.getByText(messageSansRole)).toHaveCount(0);
  await affirmerPasPremiersPas(page);
  expect(texteMembre).not.toContain(libelleDuCatalogue("Premiers pas"));

  if (lectureMembre.statut === 200) {
    const noms = nomsProjetsServeur(lectureMembre.corps);
    expect(noms).not.toContain("Finance");
    expect(noms).not.toContain("Paie");
    await affirmerAucuneDonneeProjetInventee(page, noms);
    const messageMembre =
      typeof lectureMembre.corps.message === "string" ? lectureMembre.corps.message.trim() : "";
    const libelleMembre =
      typeof lectureMembre.corps.libelle === "string" ? lectureMembre.corps.libelle.trim() : "";
    if (messageMembre) {
      await expect(page.getByText(messageMembre).first()).toBeVisible();
      expect(texteMembre).toContain(messageMembre);
    } else if (libelleMembre) {
      await expect(page.getByText(libelleMembre).first()).toBeVisible();
    } else {
      throw new Error("La réponse Projets du membre n'a ni message ni libellé affichable.");
    }
    if (noms.length === 0) {
      expect(texteMembre.includes("Finance") || texteMembre.includes("Paie")).toBeFalsy();
    }
  } else {
    expect([403, 404]).toContain(lectureMembre.statut);
    expect(typeof lectureMembre.corps.motif).toBe("string");
    const motif = motifLisibleDuCatalogue(lectureMembre.corps.motif as string);
    await expect(page.getByText(motif).first()).toBeVisible();
    expect(texteMembre).toContain(motif);
    await affirmerAucuneDonneeProjetInventee(page, []);
  }
  expect(texteMembre).not.toContain("Finance");
  expect(texteMembre).not.toContain("Paie");
  await affirmerEcranHonnete(page, secretsListe);
});
