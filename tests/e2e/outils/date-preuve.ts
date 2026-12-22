import { expect, type Page } from "@playwright/test";
import { libelleDuCatalogue } from "./catalogue.ts";
import { texteVisible } from "./honnetete.ts";

export function libellesDateCatalogue(): {
  verifieLe: string;
  releveLe: string;
  nonVerifie: string;
  simuleLe: string;
  preuveReelVerifie: string;
  preuveReelNonVerifie: string;
  preuveSimule: string;
} {
  return {
    verifieLe: libelleDuCatalogue("Vérifié le"),
    releveLe: libelleDuCatalogue("Relevé le"),
    nonVerifie: libelleDuCatalogue("(non vérifié)"),
    simuleLe: libelleDuCatalogue("Simulé le"),
    preuveReelVerifie: libelleDuCatalogue("réel vérifié"),
    preuveReelNonVerifie: libelleDuCatalogue("réel non vérifié"),
    preuveSimule: libelleDuCatalogue("simulé"),
  };
}

export function prefixeDateSelonPreuve(niveauPreuve: string): string {
  const libelles = libellesDateCatalogue();
  if (niveauPreuve === libelles.preuveReelVerifie) {
    return libelles.verifieLe;
  }
  if (niveauPreuve === libelles.preuveReelNonVerifie) {
    return libelles.releveLe;
  }
  if (niveauPreuve === libelles.preuveSimule) {
    return libelles.simuleLe;
  }
  throw new Error(`Niveau de preuve sans libellé de date au catalogue : « ${niveauPreuve} ».`);
}

export function affirmerLibelleAffichageSelonPreuve(
  libelleAffichage: string,
  niveauPreuve: string,
  dateVisiblePossible: string[],
): void {
  const libelles = libellesDateCatalogue();
  const prefixe = prefixeDateSelonPreuve(niveauPreuve);
  expect(
    libelleAffichage.includes(prefixe),
    `le libellé de date suit le niveau « ${niveauPreuve} » : « ${libelleAffichage} »`,
  ).toBeTruthy();
  const datePresente = dateVisiblePossible.some((candidat) => libelleAffichage.includes(candidat));
  expect(datePresente, `le libellé de date porte la date serveur : « ${libelleAffichage} »`).toBeTruthy();

  if (niveauPreuve === libelles.preuveReelNonVerifie) {
    expect(libelleAffichage).toContain(libelles.nonVerifie);
    expect(libelleAffichage).not.toContain(libelles.verifieLe);
    expect(libelleAffichage.toLocaleLowerCase("fr-FR")).not.toContain("vérifié le");
  }
  if (niveauPreuve === libelles.preuveReelVerifie) {
    expect(libelleAffichage).not.toContain(libelles.nonVerifie);
    expect(libelleAffichage).not.toContain(libelles.simuleLe);
  }
  if (niveauPreuve === libelles.preuveSimule) {
    expect(libelleAffichage).not.toContain(libelles.verifieLe);
    expect(libelleAffichage.toLocaleLowerCase("fr-FR")).not.toContain("vérifié le");
  }
}

export async function affirmerPremiersPasDateReelNonVerifie(page: Page): Promise<void> {
  const texte = await texteVisible(page);
  const libelles = libellesDateCatalogue();
  expect(
    texte,
    "Premiers pas I01 affiche le libellé de date du réel non vérifié",
  ).toContain(libelles.releveLe);
  expect(texte, "Premiers pas I01 marque la lecture comme non vérifiée").toContain(libelles.nonVerifie);
  expect(
    texte,
    "une lecture I01 de Premiers pas n'est jamais dite vérifiée",
  ).not.toContain(libelles.verifieLe);
  expect(texte.toLocaleLowerCase("fr-FR")).not.toContain("vérifié le");
}

export async function affirmerDateVerificationHonneteSiPresente(page: Page): Promise<void> {
  const texte = await texteVisible(page);
  const libelles = libellesDateCatalogue();
  const texteMinuscule = texte.toLocaleLowerCase("fr-FR");

  if (texte.includes(libelles.verifieLe) || texteMinuscule.includes("vérifié le")) {
    throw new Error(
      "Un écran I01 affiche « Vérifié le » alors qu'aucune vérification réelle n'a eu lieu.",
    );
  }

  if (texte.includes(libelles.releveLe)) {
    expect(
      texte,
      "une date « Relevé le » s'accompagne de « (non vérifié) »",
    ).toContain(libelles.nonVerifie);
  }

  if (texte.includes(libelles.simuleLe)) {
    expect(texte.includes(libelles.simuleLe)).toBeTruthy();
  }
}
