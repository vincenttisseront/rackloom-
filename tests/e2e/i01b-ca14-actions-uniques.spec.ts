import { test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { affirmerActionsUniques, affirmerEcranHonneteI01b } from "./outils/i01b.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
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
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";
import { expect } from "@playwright/test";

enregistrerGardesI01();

test("CA-I01b-14 — chaque action offerte, y compris Se déconnecter, apparaît une seule fois", async ({
  page,
}) => {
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

  await ouvrirPremiersPas(page);
  await affirmerActionsUniques(page);
  await affirmerEcranHonneteI01b(page, secretsListe);

  await page.goto(new URL("/projets", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(libelleDuCatalogue("Aucun projet n'existe")).first()).toBeVisible();
  await affirmerActionsUniques(page);
  await affirmerEcranHonneteI01b(page, secretsListe);

  await ouvrirComptes(page);
  await affirmerActionsUniques(page);
  await affirmerEcranHonneteI01b(page, secretsListe);

  await ouvrirJournal(page);
  await affirmerActionsUniques(page);
  await affirmerEcranHonneteI01b(page, secretsListe);
  await seDeconnecter(page);

  await seConnecter(page, personnes.auditeur_global.identifiant, secretAuditeur);
  await ouvrirJournal(page);
  await affirmerActionsUniques(page);
  await affirmerEcranHonneteI01b(page, secretsListe);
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
  await affirmerActionsUniques(page);
  await affirmerEcranHonneteI01b(page, secretsListe);
});
