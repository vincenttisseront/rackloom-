import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import {
  affirmerAbsenceCodeInterne,
  affirmerEcranHonnete,
  affirmerLibellesEcranDansCatalogue,
} from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  activerDemonstration,
  attribuerRole,
  creerCompteLocal,
  creerPremierCompte,
  exigerApplianceNeuve,
  filtrerJournalSansResultat,
  ouvrirComptes,
  ouvrirDetailEntree,
  ouvrirFicheCompte,
  ouvrirJournal,
  ouvrirPremiersPas,
  retirerRole,
  seConnecter,
  seDeconnecter,
  tenterAttribuerRoleSansPreuve,
  affirmerEntreeJournal,
} from "./outils/parcours.ts";
import {
  affirmerEcritureAuditeurRefusee,
  affirmerPageProjetsSansRecyclerPremiersPas,
  affirmerRefusAuditeurComptes,
  affirmerSansRoleSelonPersonne,
} from "./outils/echange.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

async function controlerEcran(page: Parameters<typeof affirmerEcranHonnete>[0], secrets: string[]) {
  await affirmerEcranHonnete(page, secrets);
  await affirmerAbsenceCodeInterne(page);
  await affirmerLibellesEcranDansCatalogue(page);
}

test("CA3 — aucun code interne n'est visible à l'écran", async ({ page }) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
    personnes.auditeur_global.identifiant,
    personnes.personne_sans_role.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const secretAuditeur = secretDe(secrets, personnes.auditeur_global.identifiant);
  const secretSansRole = secretDe(secrets, personnes.personne_sans_role.identifiant);

  await exigerApplianceNeuve(page);
  await controlerEcran(page, secretsListe);

  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await controlerEcran(page, secretsListe);

  await seConnecter(page, "inconnu.socle@rackloom.demo.invalid", "mauvais-secret-essai");
  await expect(page.getByText(libelleDuCatalogue("La connexion a échoué")).first()).toBeVisible();
  await controlerEcran(page, secretsListe);

  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Connecter vCenter")).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("Premiers pas")).first()).toBeVisible();
  await controlerEcran(page, secretsListe);
  await affirmerSansRoleSelonPersonne(page, false);
  await controlerEcran(page, secretsListe);
  await ouvrirPremiersPas(page);
  await affirmerPageProjetsSansRecyclerPremiersPas(page);
  await controlerEcran(page, secretsListe);
  await ouvrirPremiersPas(page);

  await ouvrirComptes(page);
  await controlerEcran(page, secretsListe);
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
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await controlerEcran(page, secretsListe);

  await tenterAttribuerRoleSansPreuve(page, "Auditeur");
  await expect(page.getByText(libelleDuCatalogue("La preuve d'identité récente est exigée")).first()).toBeVisible();
  await controlerEcran(page, secretsListe);

  await attribuerRole(page, "Auditeur", secretAdmin);
  await retirerRole(page, "Auditeur", secretAdmin);
  await controlerEcran(page, secretsListe);
  await attribuerRole(page, "Auditeur", secretAdmin);

  await ouvrirJournal(page);
  await controlerEcran(page, secretsListe);
  await ouvrirDetailEntree(page, "création du premier compte");
  await controlerEcran(page, secretsListe);
  await ouvrirJournal(page);
  await filtrerJournalSansResultat(page);
  await controlerEcran(page, secretsListe);

  await activerDemonstration(page, secretAdmin);
  await controlerEcran(page, secretsListe);

  await seDeconnecter(page);
  await seConnecter(page, personnes.auditeur_global.identifiant, secretAuditeur);
  await affirmerRefusAuditeurComptes(page);
  await controlerEcran(page, secretsListe);
  const secretTentative = secretDe(
    chargerOuGenererSecrets(jeu.secrets.fichier_local, [
      "tentative.auditeur.socle@rackloom.demo.invalid",
    ]),
    "tentative.auditeur.socle@rackloom.demo.invalid",
  );
  await affirmerEcritureAuditeurRefusee(page, secretTentative);
  await affirmerPageProjetsSansRecyclerPremiersPas(page);
  await controlerEcran(page, [...secretsListe, secretTentative]);

  await seDeconnecter(page);
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await ouvrirJournal(page);
  await ouvrirDetailEntree(page, "action refusée");
  await affirmerEntreeJournal(
    page,
    "action refusée",
    personnes.auditeur_global.nom_affiche,
    [...secretsListe, secretTentative],
    libelleDuCatalogue("Comptes"),
  );
  await controlerEcran(page, [...secretsListe, secretTentative]);

  await seDeconnecter(page);
  await seConnecter(page, personnes.personne_sans_role.identifiant, secretSansRole);
  await expect(
    page.getByText(libelleDuCatalogue("Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme.")).first(),
  ).toBeVisible();
  await affirmerSansRoleSelonPersonne(page, true);
  await controlerEcran(page, secretsListe);
  await affirmerPageProjetsSansRecyclerPremiersPas(page);
  await controlerEcran(page, secretsListe);
});
