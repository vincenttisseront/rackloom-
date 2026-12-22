import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import {
  actionsOffertesDe,
  affirmerBandeauPresentSelonServeur,
  lireEchange,
} from "./outils/echange.ts";
import { affirmerEcranHonneteI01b } from "./outils/i01b.ts";
import { affirmerSsoAnnuaireNonDisponible, texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  activerDemonstration,
  affirmerEcranConnexion,
  creerPremierCompte,
  exigerApplianceNeuve,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

async function affirmerAucuneActionAdministration(page: Parameters<typeof lireEchange>[0]): Promise<void> {
  const demonstration = await lireEchange(page, "/api/demonstration");
  expect(demonstration.statut).toBe(200);
  const actions = Array.isArray(demonstration.corps.actions_offertes)
    ? actionsOffertesDe(demonstration.corps)
    : [];
  expect(actions, "sans session, aucune action d'administration").toEqual([]);
  const texte = await texteVisible(page);
  expect(texte).not.toContain(libelleDuCatalogue("Activer le mode démonstration"));
  expect(texte).not.toContain(libelleDuCatalogue("Désactiver le mode démonstration"));
  await expect(
    page.getByRole("button", { name: libelleDuCatalogue("Activer le mode démonstration") }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: libelleDuCatalogue("Désactiver le mode démonstration") }),
  ).toHaveCount(0);
}

test("CA-I01b-4 — sans session, le mode démonstration n'offre aucune action d'administration", async ({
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
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await affirmerEcranConnexion(page, secretsListe);
  await affirmerSsoAnnuaireNonDisponible(page);
  await affirmerAucuneActionAdministration(page);
  const lectureInactive = await lireEchange(page, "/api/demonstration");
  expect(lectureInactive.corps.libelle).toBe(libelleDuCatalogue("Mode démonstration inactif"));
  await affirmerEcranHonneteI01b(page, secretsListe);

  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await activerDemonstration(page, secretAdmin);
  await affirmerBandeauPresentSelonServeur(page);
  await seDeconnecter(page);

  await expect(page.getByText(libelleDuCatalogue("Mode démonstration actif")).first()).toBeVisible();
  await affirmerSsoAnnuaireNonDisponible(page);
  await affirmerAucuneActionAdministration(page);
  const lectureActive = await lireEchange(page, "/api/demonstration");
  expect(lectureActive.corps.libelle).toBe(libelleDuCatalogue("Mode démonstration actif"));
  await affirmerEcranHonneteI01b(page, secretsListe);

  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await expect(
    page.getByRole("button", { name: libelleDuCatalogue("Désactiver le mode démonstration") }),
  ).toHaveCount(1);
  await expect(
    page.getByRole("button", { name: libelleDuCatalogue("Désactiver le mode démonstration") }),
  ).toBeVisible();
  const lectureAdmin = await lireEchange(page, "/api/demonstration");
  const actionsAdmin = actionsOffertesDe(lectureAdmin.corps);
  expect(
    actionsAdmin.some(
      (action) => action.libelle === libelleDuCatalogue("Désactiver le mode démonstration"),
    ),
  ).toBeTruthy();
  await affirmerEcranHonneteI01b(page, secretsListe);
});
