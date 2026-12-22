import { expect, test, type Page } from "@playwright/test";
import { chargerCatalogue, libelleDuCatalogue } from "./outils/catalogue.ts";
import { lireEchange } from "./outils/echange.ts";
import { affirmerEcranHonnete, texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  creerPremierCompte,
  exigerApplianceNeuve,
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
};

function entreesDepuisReponse(corps: Record<string, unknown>): EntreeListe[] {
  expect(Array.isArray(corps.entrees), "le journal renvoie sa liste").toBeTruthy();
  return (corps.entrees as Array<Record<string, unknown>>).map((entree) => ({
    identite: String(entree.identite_lisible ?? ""),
    date_heure: String(entree.date_heure ?? ""),
    personne: String(entree.personne ?? ""),
    action: String(entree.action_libelle ?? entree.action ?? ""),
    objet: String(entree.objet_libelle ?? entree.objet ?? ""),
  }));
}

function empreinteListe(entrees: EntreeListe[]): string {
  return entrees
    .map((entree) => `${entree.date_heure}|${entree.personne}|${entree.action}|${entree.objet}`)
    .join("\n");
}

async function contenuListeVisible(page: Page, entrees: EntreeListe[]): Promise<string> {
  const texte = await texteVisible(page);
  for (const entree of entrees) {
    expect(texte, "chaque entrée serveur est lisible dans la liste").toContain(entree.action);
    expect(texte).toContain(entree.personne);
  }
  return empreinteListe(entrees);
}

async function choisirPeriode(page: Page, periode: string): Promise<void> {
  const libellePeriode = libelleDuCatalogue("Période");
  const champ = page.getByLabel(libellePeriode, { exact: false });
  await expect(champ.first(), "le filtre Période est offert").toBeVisible();

  const listes = page.locator("select");
  const totalListes = await listes.count();
  for (let index = 0; index < totalListes; index += 1) {
    const liste = listes.nth(index);
    if (!(await liste.isVisible())) {
      continue;
    }
    const options = (await liste.locator("option").allTextContents()).map((option) => option.trim());
    if (options.includes(periode)) {
      await liste.selectOption({ label: periode });
      return;
    }
  }

  const bouton = page.getByRole("button", { name: periode, exact: true });
  if ((await bouton.count()) > 0 && (await bouton.first().isVisible())) {
    await bouton.first().click();
    return;
  }
  const choix = page.getByLabel(periode, { exact: true });
  if ((await choix.count()) > 0 && (await choix.first().isVisible())) {
    await choix.first().check();
    return;
  }
  await champ.first().fill(periode);
}

async function appliquerFiltresJournal(page: Page): Promise<void> {
  const champPersonne = page.getByLabel(libelleDuCatalogue("Personne"), { exact: false });
  await expect(champPersonne.first()).toBeVisible();
  const formulaire = page.locator("form").filter({ has: champPersonne.first() });
  await expect(formulaire.first(), "le journal offre le formulaire de filtres").toBeVisible();
  await formulaire.getByRole("button").first().click();
}

async function lireJournalPeriode(page: Page, periode?: string): Promise<EntreeListe[]> {
  const chemin = periode ? `/api/journal?periode=${encodeURIComponent(periode)}` : "/api/journal";
  const lecture = await lireEchange(page, chemin);
  expect(lecture.statut).toBe(200);
  return entreesDepuisReponse(lecture.corps);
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

  const lectureInitiale = await lireEchange(page, "/api/journal");
  expect(lectureInitiale.statut).toBe(200);
  expect(Array.isArray(lectureInitiale.corps.periodes_acceptees)).toBeTruthy();
  for (const periode of periodes) {
    expect(lectureInitiale.corps.periodes_acceptees as string[]).toContain(periode);
  }
  const entreesAvant = entreesDepuisReponse(lectureInitiale.corps);
  expect(entreesAvant.length, "le journal a des entrées avant le filtre de période").toBeGreaterThan(0);
  const contenuAvant = await contenuListeVisible(page, entreesAvant);
  await expect(page.getByLabel(libelleDuCatalogue("Période"), { exact: false }).first()).toBeVisible();

  await choisirPeriode(page, periodeAujourdhui);
  await appliquerFiltresJournal(page);
  const entreesAujourdhui = await lireJournalPeriode(page, periodeAujourdhui);
  await expect
    .poll(async () => texteVisible(page), { message: "la liste du journal atteint son résultat filtré" })
    .not.toEqual("");
  const contenuAujourdhui = await contenuListeVisible(page, entreesAujourdhui);

  await ouvrirJournal(page);
  await choisirPeriode(page, periodeHier);
  await appliquerFiltresJournal(page);
  const entreesHier = await lireJournalPeriode(page, periodeHier);
  const texteApresHier = await texteVisible(page);
  const contenuHier = empreinteListe(entreesHier);

  expect(
    contenuHier !== contenuAvant || contenuAujourdhui !== contenuAvant,
    "appliquer une période change le contenu de la liste",
  ).toBeTruthy();
  expect(contenuHier, "Hier ne reprend pas la liste d'avant filtre si aucune entrée n'y appartient").not.toBe(
    contenuAvant,
  );

  expect(entreesHier.length, "la période Hier n'a aucune entrée sur une appliance du jour").toBe(0);
  await expect(page.getByText(messageVide).first()).toBeVisible();
  expect(texteApresHier).toContain(messageVide);
  expect(texteApresHier).toContain(libelleDuCatalogue("Période"));
  await affirmerEcranHonnete(page, secretsListe);
});
