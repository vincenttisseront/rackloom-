import { expect, test } from "@playwright/test";
import { chargerCatalogue, libelleDuCatalogue } from "./outils/catalogue.ts";
import { lireEchange } from "./outils/echange.ts";
import { affirmerEcranHonnete, texteVisible } from "./outils/honnetete.ts";
import {
  affirmerDetailRetireApresFiltre,
  affirmerFiltrerOffert,
  filtrerPeriode,
} from "./outils/i01b.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirDetailEntree,
  ouvrirJournal,
  seConnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

type EntreeListe = {
  identite: string;
  date_heure: string;
  personne: string;
  action: string;
  objet: string;
  detail: string;
  reference: string;
};

function entreesDepuisReponse(corps: Record<string, unknown>): EntreeListe[] {
  expect(Array.isArray(corps.entrees), "le journal renvoie sa liste").toBeTruthy();
  return (corps.entrees as Array<Record<string, unknown>>).map((entree) => ({
    identite: String(entree.identite_lisible ?? ""),
    date_heure: String(entree.date_heure ?? ""),
    personne: String(entree.personne ?? ""),
    action: String(entree.action_libelle ?? entree.action ?? ""),
    objet: String(entree.objet_libelle ?? entree.objet ?? ""),
    detail: String(entree.detail ?? ""),
    reference: String(entree.reference ?? ""),
  }));
}

test("CA13 — le filtre période du journal change la liste jusqu'au message vide", async ({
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
  const catalogue = chargerCatalogue();
  const periodes = ["Aujourd'hui", "Hier", "7 derniers jours", "30 derniers jours"].map((periode) =>
    libelleDuCatalogue(periode),
  );
  for (const periode of periodes) {
    expect(catalogue.valeurs.has(periode)).toBeTruthy();
  }
  const periodeAujourdhui = libelleDuCatalogue("Aujourd'hui");
  const periodeHier = libelleDuCatalogue("Hier");
  const messageVide = libelleDuCatalogue("Aucune entrée ne correspond à ces filtres.");

  await exigerApplianceNeuve(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await ouvrirJournal(page);
  await affirmerFiltrerOffert(page);

  const lectureInitiale = await lireEchange(page, "/api/journal");
  expect(lectureInitiale.statut).toBe(200);
  expect(Array.isArray(lectureInitiale.corps.periodes_acceptees)).toBeTruthy();
  for (const periode of periodes) {
    expect(lectureInitiale.corps.periodes_acceptees as string[]).toContain(periode);
  }
  const entreesAvant = entreesDepuisReponse(lectureInitiale.corps);
  expect(entreesAvant.length, "le journal a des entrées avant le filtre de période").toBeGreaterThan(0);
  await expect(page.getByLabel(libelleDuCatalogue("Période"), { exact: false }).first()).toBeVisible();

  await filtrerPeriode(page, periodeAujourdhui);
  const lectureAujourdhui = await lireEchange(
    page,
    `/api/journal?periode=${encodeURIComponent(periodeAujourdhui)}`,
  );
  expect(lectureAujourdhui.statut).toBe(200);
  const entreesAujourdhui = entreesDepuisReponse(lectureAujourdhui.corps);
  expect(entreesAujourdhui.length, "Aujourd'hui conserve les entrées du jour").toBeGreaterThan(0);

  await ouvrirJournal(page);
  await ouvrirDetailEntree(page, "création du premier compte");
  const entreeOuverte = entreesAujourdhui.find(
    (entree) => entree.action === libelleDuCatalogue("création du premier compte"),
  );
  expect(entreeOuverte, "l'entrée du jour ouverte est dans la liste").toBeTruthy();
  const lectureDetail = await lireEchange(
    page,
    `/api/journal/${encodeURIComponent((entreeOuverte as EntreeListe).reference)}`,
  );
  expect(lectureDetail.statut).toBe(200);
  const detailOuvert = String(lectureDetail.corps.detail ?? lectureDetail.corps.identite_lisible ?? "");
  expect(detailOuvert.trim().length, "le détail ouvert a un contenu lisible").toBeGreaterThan(0);
  const texteDetail = await texteVisible(page);
  expect(texteDetail).toContain(String(lectureDetail.corps.objet_libelle ?? lectureDetail.corps.objet));
  await expect(page.getByText(detailOuvert).first()).toBeVisible();

  await filtrerPeriode(page, periodeHier);
  const lectureHier = await lireEchange(page, `/api/journal?periode=${encodeURIComponent(periodeHier)}`);
  expect(lectureHier.statut).toBe(200);
  const entreesHier = entreesDepuisReponse(lectureHier.corps);
  expect(entreesHier.length, "la période Hier n'a aucune entrée sur une appliance du jour").toBe(0);
  await expect(page.getByText(messageVide).first()).toBeVisible();
  const texteApresHier = await texteVisible(page);
  expect(texteApresHier).toContain(messageVide);
  expect(texteApresHier).toContain(libelleDuCatalogue("Période"));
  await affirmerDetailRetireApresFiltre(page, detailOuvert);
  await affirmerEcranHonnete(page, secretsListe);
});
