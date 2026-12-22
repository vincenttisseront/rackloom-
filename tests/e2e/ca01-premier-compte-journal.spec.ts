import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  affirmerEcranConnexion,
  affirmerEntreeJournal,
  affirmerPremiersPas,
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
import { affirmerEcranHonnete, affirmerSsoAnnuaireNonDisponible } from "./outils/honnetete.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

test("CA1 — premier compte, connexion, compte, rôle, journal lu par un auditeur", async ({
  page,
}) => {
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
  await expect(page.getByText(libelleDuCatalogue("Créer le premier compte")).first()).toBeVisible();
  await affirmerSsoAnnuaireNonDisponible(page);
  await affirmerEcranHonnete(page, secretsListe);

  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await affirmerEcranConnexion(page, secretsListe);
  await expect(page.getByText(secretAdmin)).toHaveCount(0);

  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await affirmerPremiersPas(page, secretsListe);

  await ouvrirComptes(page);
  await creerCompteLocal(
    page,
    personnes.auditeur_global.nom_affiche,
    personnes.auditeur_global.identifiant,
    secretAuditeur,
  );
  await expect(page.getByText(personnes.auditeur_global.nom_affiche).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("Sans rôle")).first()).toBeVisible();
  await expect(page.getByText(secretAuditeur)).toHaveCount(0);
  await affirmerEcranHonnete(page, secretsListe);

  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await attribuerRole(page, "Auditeur", secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Auditeur")).first()).toBeVisible();
  await expect(page.getByText(personnes.auditeur_global.nom_affiche).first()).toBeVisible();
  await expect(
    page.getByRole("button", { name: personnes.auditeur_global.nom_affiche, exact: true }).locator("xpath=ancestor::*[self::tr or self::li or self::article][1]"),
  ).toContainText(libelleDuCatalogue("Auditeur"));
  await affirmerEcranHonnete(page, secretsListe);

  await seDeconnecter(page);
  await seConnecter(page, personnes.auditeur_global.identifiant, secretAuditeur);
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") })).toHaveCount(1);
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") })).toBeVisible();
  await ouvrirJournal(page);
  await expect(page.getByText(libelleDuCatalogue("plateforme seule")).first()).toBeVisible();

  const entrees: Array<[string, string]> = [
    ["création du premier compte", personnes.premier_administrateur.nom_affiche],
    ["connexion", personnes.premier_administrateur.nom_affiche],
    ["création de compte", personnes.premier_administrateur.nom_affiche],
    ["attribution de rôle", personnes.premier_administrateur.nom_affiche],
  ];
  for (const [action, nom] of entrees) {
    await expect(page.getByText(libelleDuCatalogue(action)).first()).toBeVisible();
    await expect(page.getByText(nom).first()).toBeVisible();
  }
  await ouvrirDetailEntree(page, "attribution de rôle");
  await affirmerEntreeJournal(
    page,
    "attribution de rôle",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
    personnes.auditeur_global.nom_affiche,
  );
  await expect(page.getByText(personnes.auditeur_global.nom_affiche).first()).toBeVisible();
});
