import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { lireEchange } from "./outils/echange.ts";
import { affirmerEcranHonneteI01b } from "./outils/i01b.ts";
import { texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirDetailEntree,
  ouvrirJournal,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

test("CA-I01b-10 — un échec de connexion entre au journal, sans saut", async ({ page }) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const secretFaux = "secret-incorrect-essai-i01b";

  await exigerApplianceNeuve(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretFaux);
  await expect(page.getByText(libelleDuCatalogue("La connexion a échoué")).first()).toBeVisible();
  const texteEchec = await texteVisible(page);
  expect(texteEchec).not.toContain(secretFaux);
  expect(texteEchec).not.toContain(secretAdmin);
  await affirmerEcranHonneteI01b(page, [...secretsListe, secretFaux]);

  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await ouvrirJournal(page);
  const lecture = await lireEchange(page, "/api/journal");
  expect(lecture.statut).toBe(200);
  expect(Array.isArray(lecture.corps.entrees)).toBeTruthy();
  const entrees = lecture.corps.entrees as Array<Record<string, unknown>>;
  const echecs = entrees.filter((entree) => {
    const action = String(entree.action_libelle ?? entree.action ?? "");
    return action === libelleDuCatalogue("échec de connexion");
  });
  expect(echecs.length, "l'entrée échec de connexion est présente, sans saut").toBeGreaterThan(0);
  const echec = echecs[0];
  expect(String(echec.objet_libelle ?? echec.objet)).toBe(libelleDuCatalogue("Connexion"));
  expect(String(echec.date_heure).length).toBeGreaterThan(0);
  expect(String(echec.personne).length).toBeGreaterThan(0);
  const texteJournal = JSON.stringify(lecture.corps);
  expect(texteJournal).not.toContain(secretFaux);
  expect(texteJournal).not.toContain(secretAdmin);

  await expect(page.getByText(libelleDuCatalogue("échec de connexion")).first()).toBeVisible();
  await ouvrirDetailEntree(page, "échec de connexion");
  const texteDetail = await texteVisible(page);
  expect(texteDetail).toContain(libelleDuCatalogue("échec de connexion"));
  expect(texteDetail).toContain(libelleDuCatalogue("Connexion"));
  expect(texteDetail).not.toContain(secretFaux);
  await affirmerEcranHonneteI01b(page, [...secretsListe, secretFaux]);
  await seDeconnecter(page);
  await expect(page.getByText(libelleDuCatalogue("Connexion")).first()).toBeVisible();
});
