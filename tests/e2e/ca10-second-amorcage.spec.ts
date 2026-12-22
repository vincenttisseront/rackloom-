import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { affirmerEcranConnexion } from "./outils/parcours.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirInterface,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

test("CA10 — un second amorçage n'est plus proposé", async ({ page }) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);

  await exigerApplianceNeuve(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await affirmerEcranConnexion(page, secretsListe);

  await ouvrirInterface(page);
  await expect(page.getByText(libelleDuCatalogue("Connexion")).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("Créer le premier compte"))).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: libelleDuCatalogue("Créer le compte administrateur") }),
  ).toHaveCount(0);
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se connecter") })).toBeVisible();

  await page.goto(new URL("/amorcage", page.url()).toString());
  await expect(page.getByText(libelleDuCatalogue("Connexion")).first()).toBeVisible();
  await expect(
    page.getByRole("button", { name: libelleDuCatalogue("Créer le compte administrateur") }),
  ).toHaveCount(0);
  await affirmerEcranConnexion(page, secretsListe);
});
