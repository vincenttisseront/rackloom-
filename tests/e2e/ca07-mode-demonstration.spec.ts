import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { affirmerJamaisPrete, texteVisible } from "./outils/honnetete.ts";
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
import { affirmerBandeauPresentSelonServeur } from "./outils/echange.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

async function exigerBandeau(page: Parameters<typeof affirmerJamaisPrete>[0]): Promise<void> {
  await expect(page.getByText(libelleDuCatalogue("Mode démonstration actif")).first()).toBeVisible();
}

test("CA7 — mode démonstration actif : marquage permanent, jamais « prête »", async ({ page }) => {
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
  await attribuerRole(page, "Auditeur", secretAdmin);

  await activerDemonstration(page, secretAdmin);
  await affirmerBandeauPresentSelonServeur(page);
  await exigerBandeau(page);
  await ouvrirPremiersPas(page);
  await exigerBandeau(page);
  await affirmerPremiersPas(page, secretsListe);
  await affirmerJamaisPrete(page);

  const textePremiersPas = await texteVisible(page);
  expect(textePremiersPas).toContain(libelleDuCatalogue("non configuré"));
  expect(textePremiersPas).not.toMatch(/opérationnelle/);

  await ouvrirComptes(page);
  await exigerBandeau(page);
  const texteComptes = await texteVisible(page);
  expect(texteComptes).toContain(personnes.premier_administrateur.nom_affiche);
  expect(texteComptes).toContain(libelleDuCatalogue("Actif"));
  await ouvrirFicheCompte(page, personnes.premier_administrateur.nom_affiche);
  await expect(page.getByText(personnes.premier_administrateur.nom_affiche).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("Actif")).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("Simulé"))).toHaveCount(0);

  await ouvrirJournal(page);
  await exigerBandeau(page);
  await affirmerJamaisPrete(page);

  await seDeconnecter(page);
  await exigerBandeau(page);
  await expect(page.getByText(libelleDuCatalogue("Connexion")).first()).toBeVisible();

  await seConnecter(page, personnes.auditeur_global.identifiant, secretAuditeur);
  await ouvrirJournal(page);
  await exigerBandeau(page);
  await affirmerJamaisPrete(page);
});
