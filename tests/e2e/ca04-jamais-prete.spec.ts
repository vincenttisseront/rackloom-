import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { affirmerJamaisPrete } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  activerDemonstration,
  affirmerPremiersPas,
  attribuerRole,
  creerCompteLocal,
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirComptes,
  ouvrirFicheCompte,
  ouvrirJournal,
  ouvrirPremiersPas,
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

async function parcourirEtInterdirePrete(
  page: Parameters<typeof affirmerJamaisPrete>[0],
  ecrans: Array<() => Promise<void>>,
): Promise<void> {
  for (const ouvrir of ecrans) {
    await ouvrir();
    await affirmerJamaisPrete(page);
  }
}

test("CA4 — sans projet, aucun écran ne dit « prête »", async ({ page }) => {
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
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await affirmerPremiersPas(page, secretsListe);
  await expect(page.getByText(libelleDuCatalogue("Créer un premier projet")).first()).toBeVisible();

  await parcourirEtInterdirePrete(page, [
    async () => {
      await expect(page.getByText(libelleDuCatalogue("Connecter vCenter")).first()).toBeVisible();
    },
    async () => {
      await ouvrirComptes(page);
    },
    async () => {
      await ouvrirJournal(page);
    },
    async () => {
      await affirmerSansRoleSelonPersonne(page, false);
    },
    async () => {
      await affirmerPageProjetsSansRecyclerPremiersPas(page);
    },
  ]);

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
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await attribuerRole(page, "Auditeur", secretAdmin);
  await affirmerJamaisPrete(page);

  await activerDemonstration(page, secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Mode démonstration actif")).first()).toBeVisible();
  await parcourirEtInterdirePrete(page, [
    async () => {
      await ouvrirPremiersPas(page);
    },
    async () => {
      await ouvrirComptes(page);
    },
    async () => {
      await ouvrirJournal(page);
    },
    async () => {
      await affirmerPageProjetsSansRecyclerPremiersPas(page);
    },
  ]);

  await seDeconnecter(page);
  await affirmerJamaisPrete(page);
  await seConnecter(page, personnes.auditeur_global.identifiant, secretAuditeur);
  await ouvrirJournal(page);
  await affirmerJamaisPrete(page);
  await affirmerPageProjetsSansRecyclerPremiersPas(page);
  await affirmerJamaisPrete(page);

  await seDeconnecter(page);
  await seConnecter(page, personnes.personne_sans_role.identifiant, secretSansRole);
  await expect(
    page
      .getByText(
        libelleDuCatalogue(
          "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme.",
        ),
      )
      .first(),
  ).toBeVisible();
  await affirmerSansRoleSelonPersonne(page, true);
  await affirmerJamaisPrete(page);
  await affirmerPageProjetsSansRecyclerPremiersPas(page);
  await affirmerJamaisPrete(page);
});
