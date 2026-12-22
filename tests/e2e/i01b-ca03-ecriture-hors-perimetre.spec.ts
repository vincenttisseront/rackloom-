import { expect, test, type Page } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import {
  ecrireEchange,
  ecrireMethode,
  lireEchange,
  motifLisibleDuCatalogue,
} from "./outils/echange.ts";
import { attribuerRoleProjetFixture } from "./outils/fixture-role-projet.ts";
import { affirmerEcranHonneteI01b, affirmerRefusHorsPerimetre } from "./outils/i01b.ts";
import { texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  attribuerRole,
  creerCompteLocal,
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirComptes,
  ouvrirFicheCompte,
  ouvrirJournal,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

async function tenterEcrituresHorsPerimetre(
  page: Page,
  secretTentative: string,
  secrets: string[],
): Promise<void> {
  const lecture = await lireEchange(page, "/api/comptes");
  await affirmerRefusHorsPerimetre(lecture.statut, lecture.corps, secrets);

  const creation = await ecrireEchange(page, "/api/comptes", {
    nom_affiche: "Tentative Hors Perimetre",
    identifiant: "tentative.hors.perimetre@rackloom.demo.invalid",
    secret_connexion: secretTentative,
    confirmation_secret: secretTentative,
  });
  await affirmerRefusHorsPerimetre(creation.statut, creation.corps, [...secrets, secretTentative]);

  const demonstration = await ecrireEchange(page, "/api/demonstration/activation", {
    secret_connexion: secretTentative,
  });
  await affirmerRefusHorsPerimetre(demonstration.statut, demonstration.corps, [
    ...secrets,
    secretTentative,
  ]);

  await page.goto(new URL("/comptes", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(libelleDuCatalogue("L'objet n'existe pas.")).first()).toBeVisible();
  const texte = await texteVisible(page);
  expect(texte).toContain(libelleDuCatalogue("L'objet n'existe pas."));
  expect(texte).not.toContain(libelleDuCatalogue("Créer un compte"));
  expect(texte).not.toContain(
    libelleDuCatalogue("Cette action n'est pas permise. Un administrateur de plateforme peut agir."),
  );
  await affirmerEcranHonneteI01b(page, [...secrets, secretTentative]);
}

test("CA-I01b-3 — une écriture hors périmètre répond que l'objet n'existe pas", async ({
  page,
}) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
    personnes.auditeur_global.identifiant,
    personnes.personne_sans_role.identifiant,
    personnes.membre_projet.identifiant,
    "tentative.hors.perimetre@rackloom.demo.invalid",
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const secretAuditeur = secretDe(secrets, personnes.auditeur_global.identifiant);
  const secretSansRole = secretDe(secrets, personnes.personne_sans_role.identifiant);
  const secretMembre = secretDe(secrets, personnes.membre_projet.identifiant);
  const secretTentative = secretDe(secrets, "tentative.hors.perimetre@rackloom.demo.invalid");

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
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await attribuerRole(page, "Auditeur", secretAdmin);
  await seDeconnecter(page);

  await seConnecter(page, personnes.personne_sans_role.identifiant, secretSansRole);
  await tenterEcrituresHorsPerimetre(page, secretTentative, secretsListe);
  await seDeconnecter(page);

  attribuerRoleProjetFixture(personnes.membre_projet.identifiant);
  await seConnecter(page, personnes.membre_projet.identifiant, secretMembre);
  await tenterEcrituresHorsPerimetre(page, secretTentative, secretsListe);
  await seDeconnecter(page);

  await seConnecter(page, personnes.auditeur_global.identifiant, secretAuditeur);
  await ouvrirJournal(page);
  await expect(page.getByText(libelleDuCatalogue("plateforme seule")).first()).toBeVisible();
  await affirmerEcranHonneteI01b(page, secretsListe);

  const modification = await ecrireMethode(page, "delete", "/api/journal");
  expect(modification.statut, "l'auditeur ne peut pas modifier le journal").not.toBe(200);
  expect(motifLisibleDuCatalogue(String(modification.corps.motif))).toBe(
    libelleDuCatalogue("Le journal est en ajout seul."),
  );

  const activation = await ecrireEchange(page, "/api/demonstration/activation", {
    secret_connexion: secretAuditeur,
  });
  expect(activation.statut, "l'auditeur ne peut pas administrer le mode démonstration").toBe(403);
  const motifDemo = motifLisibleDuCatalogue(String(activation.corps.motif));
  expect([
    libelleDuCatalogue("Cette action n'est pas permise. Un administrateur de plateforme peut agir."),
    libelleDuCatalogue("L'auditeur ne fait que lire. Un administrateur de plateforme peut agir."),
  ]).toContain(motifDemo);

  const creationAuditeur = await ecrireEchange(page, "/api/comptes", {
    nom_affiche: "Tentative Auditeur Socle",
    identifiant: "tentative.auditeur.socle@rackloom.demo.invalid",
    secret_connexion: secretTentative,
    confirmation_secret: secretTentative,
  });
  await affirmerRefusHorsPerimetre(creationAuditeur.statut, creationAuditeur.corps, [
    ...secretsListe,
    secretTentative,
  ]);
  await page.goto(new URL("/comptes", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(libelleDuCatalogue("L'objet n'existe pas.")).first()).toBeVisible();
  await affirmerEcranHonneteI01b(page, [...secretsListe, secretTentative]);
});
