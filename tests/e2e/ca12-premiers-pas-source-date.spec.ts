import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import {
  affirmerDateVerificationHonneteSiPresente,
  affirmerLibelleAffichageSelonPreuve,
  affirmerPremiersPasDateReelNonVerifie,
  libellesDateCatalogue,
} from "./outils/date-preuve.ts";
import { lireEchange } from "./outils/echange.ts";
import { affirmerEcranHonnete, affirmerJamaisPrete, texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  affirmerPremiersPas,
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirComptes,
  ouvrirJournal,
  ouvrirPremiersPas,
  seConnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

const ETAPES = [
  "Connecter vCenter",
  "Connecter GitHub",
  "Connecter l'IA (facultatif)",
  "Créer un premier projet",
] as const;

function texteChamp(valeur: unknown, champ: string): string {
  expect(typeof valeur, `Premiers pas doit renvoyer ${champ}`).toBe("string");
  const texte = String(valeur).trim();
  expect(texte.length, `${champ} ne doit pas être vide`).toBeGreaterThan(0);
  return texte;
}

function dateVisible(dateServeur: string): string[] {
  const candidats = [dateServeur];
  const jour = dateServeur.slice(0, 10);
  if (/^\d{4}-\d{2}-\d{2}$/.test(jour)) {
    candidats.push(jour);
    const [annee, mois, jourMois] = jour.split("-");
    candidats.push(`${jourMois}/${mois}/${annee}`);
    candidats.push(`${Number(jourMois)}/${Number(mois)}/${annee}`);
    candidats.push(`${jourMois}/${mois}`);
    candidats.push(`${Number(jourMois)}/${Number(mois)}`);
  }
  const heure = dateServeur.match(/T(\d{2}):(\d{2})/);
  if (heure) {
    candidats.push(`${heure[1]}:${heure[2]}`);
    candidats.push(`${Number(heure[1])}:${heure[2]}`);
  }
  return candidats;
}

test("CA12 — Premiers pas affiche une source et une date de lecture selon le niveau de preuve", async ({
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
  const libellesDate = libellesDateCatalogue();

  await exigerApplianceNeuve(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await ouvrirPremiersPas(page);
  await affirmerPremiersPas(page, secretsListe);

  const lecture = await lireEchange(page, "/api/premiers-pas");
  expect(lecture.statut).toBe(200);
  expect(Array.isArray(lecture.corps.etapes), "Premiers pas renvoie ses étapes").toBeTruthy();
  const etapes = lecture.corps.etapes as Array<Record<string, unknown>>;
  expect(etapes).toHaveLength(4);

  const texte = await texteVisible(page);
  expect(texte, "Premiers pas n'annonce aucune étape faite").not.toMatch(/\bfait\b/i);
  expect(texte).not.toMatch(/\bfaite\b/i);
  await affirmerJamaisPrete(page);
  await affirmerPremiersPasDateReelNonVerifie(page);

  expect(
    lecture.corps.niveau_preuve,
    "la lecture de Premiers pas reste réel non vérifié en I01",
  ).toBe(libellesDate.preuveReelNonVerifie);

  for (const [index, libelleSpec] of ETAPES.entries()) {
    const etape = etapes[index];
    expect(etape, `étape serveur absente : ${libelleSpec}`).toBeTruthy();
    const libelle = texteChamp(etape.libelle, "libelle");
    expect(libelle).toBe(libelleDuCatalogue(libelleSpec));
    expect(etape.faite, `${libelle} n'est pas faite en I01`).toBe(false);

    const source = texteChamp(etape.source, "source");
    const date = texteChamp(etape.date, "date");
    const dateVerification = texteChamp(etape.date_verification, "date_verification");
    const niveauPreuve = texteChamp(etape.niveau_preuve, "niveau_preuve");
    const libelleAffichage = texteChamp(etape.libelle_affichage, "libelle_affichage");
    expect(niveauPreuve, `${libelle} reste réel non vérifié`).toBe(libellesDate.preuveReelNonVerifie);
    expect(texte, `${libelle} affiche sa source`).toContain(source);
    const datesPossibles = [...dateVisible(dateVerification), ...dateVisible(date)];
    const dateAffichee = datesPossibles.some((candidat) => texte.includes(candidat));
    expect(dateAffichee, `${libelle} affiche une date de lecture`).toBeTruthy();
    affirmerLibelleAffichageSelonPreuve(libelleAffichage, niveauPreuve, datesPossibles);
    expect(texte, `${libelle} affiche le libellé de date renvoyé par le serveur`).toContain(
      libelleAffichage,
    );
    expect(libelleAffichage).toContain(libellesDate.releveLe);
    expect(libelleAffichage).toContain(libellesDate.nonVerifie);
    expect(texte, `${libelle} n'est pas dit vérifié`).not.toContain(libellesDate.verifieLe);
    await expect(page.getByText(libelle).first()).toBeVisible();
    await expect(page.getByText(source).first()).toBeVisible();
    await expect(page.getByText(libelleAffichage).first()).toBeVisible();
  }

  await affirmerEcranHonnete(page, secretsListe);

  await ouvrirComptes(page);
  await affirmerDateVerificationHonneteSiPresente(page);
  await affirmerEcranHonnete(page, secretsListe);

  await ouvrirJournal(page);
  await affirmerDateVerificationHonneteSiPresente(page);
  await affirmerEcranHonnete(page, secretsListe);

  await page.goto(new URL("/projets", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") })).toHaveCount(1);
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") })).toBeVisible();
  await affirmerDateVerificationHonneteSiPresente(page);
  await affirmerEcranHonnete(page, secretsListe);

  await ouvrirPremiersPas(page);
  await affirmerPremiersPasDateReelNonVerifie(page);
  await affirmerDateVerificationHonneteSiPresente(page);
});
