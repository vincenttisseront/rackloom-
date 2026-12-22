import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  activerDemonstration,
  affirmerEntreeJournal,
  attribuerRole,
  creerCompteLocal,
  creerPremierCompte,
  desactiverDemonstration,
  exigerApplianceNeuve,
  ouvrirComptes,
  ouvrirDetailEntree,
  ouvrirFicheCompte,
  ouvrirJournal,
  retirerCompte,
  retirerRole,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

async function verifierEntree(
  page: Parameters<typeof ouvrirJournal>[0],
  action: string,
  nom: string,
  secrets: string[],
): Promise<void> {
  await ouvrirJournal(page);
  await ouvrirDetailEntree(page, action);
  await affirmerEntreeJournal(page, action, nom, secrets);
}

test("CA2 — chaque action de l'incrément produit une entrée de journal lisible", async ({
  page,
}) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
    personnes.auditeur_global.identifiant,
    personnes.compte_retirable.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const secretAuditeur = secretDe(secrets, personnes.auditeur_global.identifiant);
  const secretRetirable = secretDe(secrets, personnes.compte_retirable.identifiant);

  await exigerApplianceNeuve(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await verifierEntree(
    page,
    "création du premier compte",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
  );
  await verifierEntree(
    page,
    "connexion",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
  );

  await seDeconnecter(page);
  await seConnecter(page, personnes.premier_administrateur.identifiant, "secret-incorrect-essai");
  await expect(page.getByText(libelleDuCatalogue("La connexion a échoué")).first()).toBeVisible();
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await verifierEntree(
    page,
    "échec de connexion",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
  );

  await seDeconnecter(page);
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await verifierEntree(
    page,
    "déconnexion",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
  );

  await ouvrirComptes(page);
  await creerCompteLocal(
    page,
    personnes.auditeur_global.nom_affiche,
    personnes.auditeur_global.identifiant,
    secretAuditeur,
  );
  await verifierEntree(
    page,
    "création de compte",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
  );

  await ouvrirComptes(page);
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await attribuerRole(page, "Auditeur", secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Auditeur")).first()).toBeVisible();
  await verifierEntree(
    page,
    "attribution de rôle",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
  );

  await ouvrirComptes(page);
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await retirerRole(page, "Auditeur", secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Sans rôle")).first()).toBeVisible();
  await verifierEntree(
    page,
    "retrait de rôle",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
  );

  await ouvrirComptes(page);
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await page.getByRole("button", { name: libelleDuCatalogue("Attribuer un rôle") }).click();
  await page.getByText(libelleDuCatalogue("Auditeur"), { exact: true }).first().click();
  await page.getByLabel(/secret/i).first().fill("preuve-refusee-essai");
  await page.getByRole("button", { name: libelleDuCatalogue("Confirmer votre identité") }).click();
  await expect(page.getByText(libelleDuCatalogue("Sans rôle")).first()).toBeVisible();
  await expect(page.getByText(/preuve/i).first()).toBeVisible();
  await verifierEntree(
    page,
    "preuve d'identité refusée",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
  );

  await ouvrirComptes(page);
  await creerCompteLocal(
    page,
    personnes.compte_retirable.nom_affiche,
    personnes.compte_retirable.identifiant,
    secretRetirable,
  );
  await ouvrirFicheCompte(page, personnes.compte_retirable.nom_affiche);
  await retirerCompte(page, secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Retiré")).first()).toBeVisible();
  await verifierEntree(
    page,
    "retrait de compte",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
  );

  await activerDemonstration(page, secretAdmin);
  await verifierEntree(
    page,
    "activation du mode démonstration",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
  );
  await desactiverDemonstration(page, secretAdmin);
  await verifierEntree(
    page,
    "désactivation du mode démonstration",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
  );

  await ouvrirComptes(page);
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await attribuerRole(page, "Auditeur", secretAdmin);
  await seDeconnecter(page);
  await seConnecter(page, personnes.auditeur_global.identifiant, secretAuditeur);
  await page.goto(new URL("/comptes", page.url()).toString());
  await expect(page.getByText(libelleDuCatalogue("action refusée")).or(page.getByText(/administrateur de plateforme|n'existe pas/i)).first()).toBeVisible();
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Créer un compte") })).toHaveCount(0);

  await seDeconnecter(page);
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await verifierEntree(
    page,
    "action refusée",
    personnes.auditeur_global.nom_affiche,
    secretsListe,
  );
});
