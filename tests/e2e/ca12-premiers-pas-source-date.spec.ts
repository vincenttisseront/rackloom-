import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { lireEchange } from "./outils/echange.ts";
import { affirmerEcranHonnete, affirmerJamaisPrete, texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  affirmerPremiersPas,
  creerPremierCompte,
  exigerApplianceNeuve,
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
  }
  return candidats;
}

test("CA12 — Premiers pas affiche une source et une date de vérification pour chaque étape", async ({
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
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await ouvrirPremiersPas(page);
  await affirmerPremiersPas(page, secretsListe);

  const lecture = await lireEchange(page, "/api/premiers-pas");
  expect(lecture.statut).toBe(200);
  expect(Array.isArray(lecture.corps.etapes), "Premiers pas renvoie ses étapes").toBeTruthy();
  const etapes = lecture.corps.etapes as Array<Record<string, unknown>>;
  expect(etapes).toHaveLength(4);

  const texte = await texteVisible(page);
  const verifieLe = libelleDuCatalogue("vérifié le");
  expect(texte, "Premiers pas n'annonce aucune étape faite").not.toMatch(/\bfait\b/i);
  expect(texte).not.toMatch(/\bfaite\b/i);
  await affirmerJamaisPrete(page);

  for (const [index, libelleSpec] of ETAPES.entries()) {
    const etape = etapes[index];
    expect(etape, `étape serveur absente : ${libelleSpec}`).toBeTruthy();
    const libelle = texteChamp(etape.libelle, "libelle");
    expect(libelle).toBe(libelleDuCatalogue(libelleSpec));
    expect(etape.faite, `${libelle} n'est pas faite en I01`).toBe(false);

    const source = texteChamp(etape.source, "source");
    const date = texteChamp(etape.date, "date");
    const dateVerification = texteChamp(etape.date_verification, "date_verification");
    expect(texte, `${libelle} affiche sa source`).toContain(source);
    const datesPossibles = [...dateVisible(dateVerification), ...dateVisible(date)];
    const dateAffichee = datesPossibles.some((candidat) => texte.includes(candidat));
    expect(dateAffichee, `${libelle} affiche une date de vérification`).toBeTruthy();
    expect(texte, `${libelle} porte le libellé de date de vérification`).toContain(verifieLe);
    await expect(page.getByText(libelle).first()).toBeVisible();
    await expect(page.getByText(source).first()).toBeVisible();
  }

  await affirmerEcranHonnete(page, secretsListe);
});
