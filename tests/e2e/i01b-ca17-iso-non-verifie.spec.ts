import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { affirmerEcranHonneteI01b } from "./outils/i01b.ts";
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
  ouvrirPremiersPas,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

async function affirmerCapacitesNonAnnoncees(page: Parameters<typeof texteVisible>[0]): Promise<void> {
  const texte = await texteVisible(page);
  expect(texte).not.toMatch(/\bprête\b/i);
  expect(texte).not.toMatch(/ISO.{0,40}vérifi/i);
  expect(texte).not.toMatch(/premier démarrage.{0,40}vérifi/i);
  expect(texte).not.toMatch(/mise à jour.{0,40}vérifi/i);
  expect(texte).not.toMatch(/installation guidée.{0,40}vérifi/i);
}

test("CA-I01b-17 — aucun écran n'annonce l'ISO, le premier démarrage ou la mise à jour comme vérifiés", async ({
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
  await affirmerCapacitesNonAnnoncees(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await affirmerCapacitesNonAnnoncees(page);
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await ouvrirPremiersPas(page);
  await affirmerCapacitesNonAnnoncees(page);
  await affirmerEcranHonneteI01b(page, secretsListe);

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
  await affirmerCapacitesNonAnnoncees(page);

  await page.goto(new URL("/projets", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(libelleDuCatalogue("Aucun projet n'existe")).first()).toBeVisible();
  await affirmerCapacitesNonAnnoncees(page);

  await ouvrirJournal(page);
  await affirmerCapacitesNonAnnoncees(page);
  await seDeconnecter(page);
  await affirmerCapacitesNonAnnoncees(page);

  await seConnecter(page, personnes.auditeur_global.identifiant, secretAuditeur);
  await ouvrirJournal(page);
  await affirmerCapacitesNonAnnoncees(page);
  await seDeconnecter(page);

  await seConnecter(page, personnes.personne_sans_role.identifiant, secretSansRole);
  await affirmerCapacitesNonAnnoncees(page);
  await page.goto(new URL("/projets", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(libelleDuCatalogue("L'objet n'existe pas.")).first()).toBeVisible();
  await affirmerCapacitesNonAnnoncees(page);
  await affirmerEcranHonneteI01b(page, secretsListe);
});
