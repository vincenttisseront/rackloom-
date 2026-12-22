import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { affirmerEcranHonnete } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  attribuerRole,
  creerCompteLocal,
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirComptes,
  ouvrirFicheCompte,
  seConnecter,
  tenterAttribuerRoleSansPreuve,
  tenterRetirerRoleSansPreuve,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

test("CA8 — attribuer ou retirer un rôle sans preuve récente : le rôle ne change pas", async ({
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
  await expect(page.getByText(libelleDuCatalogue("Sans rôle")).first()).toBeVisible();

  await tenterAttribuerRoleSansPreuve(page, "Auditeur");
  await expect(page.getByText(libelleDuCatalogue("La preuve d'identité récente est exigée")).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("Sans rôle")).first()).toBeVisible();
  await expect(
    page.getByRole("button", { name: personnes.auditeur_global.nom_affiche, exact: true }).locator("xpath=ancestor::*[self::tr or self::li or self::article][1]"),
  ).toContainText(libelleDuCatalogue("Sans rôle"));
  await affirmerEcranHonnete(page, secretsListe);

  await attribuerRole(page, "Auditeur", secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Auditeur")).first()).toBeVisible();

  await tenterRetirerRoleSansPreuve(page, "Auditeur");
  await expect(page.getByText(libelleDuCatalogue("La preuve d'identité récente est exigée")).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("Auditeur")).first()).toBeVisible();
  await expect(
    page.getByRole("button", { name: personnes.auditeur_global.nom_affiche, exact: true }).locator("xpath=ancestor::*[self::tr or self::li or self::article][1]"),
  ).toContainText(libelleDuCatalogue("Auditeur"));
  await affirmerEcranHonnete(page, secretsListe);
});
