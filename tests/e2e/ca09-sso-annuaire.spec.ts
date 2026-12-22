import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { affirmerSsoAnnuaireNonDisponible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  creerPremierCompte,
  exigerApplianceNeuve,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

test("CA9 — SSO et annuaire : « non disponible » à l'amorçage et à la connexion", async ({
  page,
}) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);

  await exigerApplianceNeuve(page);
  await expect(page.getByText(libelleDuCatalogue("Créer le premier compte")).first()).toBeVisible();
  await affirmerSsoAnnuaireNonDisponible(page);
  await expect(page.getByRole("button", { name: /SSO|annuaire/i })).toHaveCount(0);

  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await expect(page.getByText(libelleDuCatalogue("Connexion")).first()).toBeVisible();
  await affirmerSsoAnnuaireNonDisponible(page);
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se connecter") })).toBeVisible();
  await expect(page.getByText(secretAdmin)).toHaveCount(0);

  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await seDeconnecter(page);
  await affirmerSsoAnnuaireNonDisponible(page);
  await expect(page.getByText(libelleDuCatalogue("non disponible")).first()).toBeVisible();
});
