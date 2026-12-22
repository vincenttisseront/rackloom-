import { expect, type Page } from "@playwright/test";
import { chargerCatalogue, libelleDuCatalogue } from "./catalogue.ts";

const MOTIFS_CODE_INTERNE = [
  /\b[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\b/i,
  /\bADR[- ]?\d+/i,
  /\bI0?1\b/,
  /\blot[- ]?\d+/i,
  /\bjob\b/i,
  /\bplatform_admin\b/i,
  /\bglobal_auditor\b/i,
  /\b[0-9a-f]{7,}…/i,
  /\b[0-9a-f]{8}\.\.\./i,
];

const MOTIFS_PRETE = [
  /\bprête\b/i,
  /\bappliance est prête\b/i,
  /\benvironnement prêt\b/i,
  /\bmise en service réussie\b/i,
];

export async function texteVisible(page: Page): Promise<string> {
  return page.locator("body").innerText();
}

export async function affirmerAbsenceSecret(page: Page, secrets: string[]): Promise<void> {
  const texte = await texteVisible(page);
  const url = page.url();
  for (const secret of secrets) {
    expect(texte, "aucun secret ne doit rester à l'écran").not.toContain(secret);
    expect(url, "aucun secret ne doit entrer dans une URL").not.toContain(secret);
  }
}

export async function affirmerAbsenceCodeInterne(page: Page): Promise<void> {
  const texte = await texteVisible(page);
  for (const motif of MOTIFS_CODE_INTERNE) {
    expect(texte, `code interne visible : ${motif}`).not.toMatch(motif);
  }
  expect(texte).not.toMatch(/\bdéploiement\b/i);
}

export async function affirmerJamaisPrete(page: Page): Promise<void> {
  const texte = await texteVisible(page);
  for (const motif of MOTIFS_PRETE) {
    expect(texte, "aucun écran ne dit que l'appliance est prête").not.toMatch(motif);
  }
  expect(texte).not.toContain(libelleDuCatalogue("Succès"));
}

export async function affirmerQuiDoitAgirEtActionSuivante(page: Page): Promise<void> {
  const texte = await texteVisible(page);
  expect(texte.length).toBeGreaterThan(0);
  const catalogue = chargerCatalogue();
  const indices = [
    "Qui doit agir",
    "Action suivante",
    "qui doit agir",
    "action suivante",
  ];
  const catalogueACesLibelles = indices.some((indice) => catalogue.valeurs.has(indice));
  if (catalogueACesLibelles) {
    const visibles = indices.filter((indice) => catalogue.valeurs.has(indice));
    for (const libelle of visibles) {
      await expect(page.getByText(libelle, { exact: false })).toBeVisible();
    }
    return;
  }
  const suites = [...catalogue.parCle.entries()]
    .filter(([cle]) => cle.includes("suite."))
    .map(([, valeur]) => valeur);
  const acteurs = [...catalogue.parCle.entries()]
    .filter(([cle]) => cle.includes("acteur."))
    .map(([, valeur]) => valeur);
  const suiteVisible = suites.some((libelle) => texte.includes(libelle));
  const acteurVisible = acteurs.some((libelle) => texte.includes(libelle));
  expect(
    suiteVisible && acteurVisible,
    "chaque écran dit qui doit agir et quelle est l'action suivante",
  ).toBeTruthy();
}

export async function affirmerLibellesEcranDansCatalogue(page: Page): Promise<void> {
  const catalogue = chargerCatalogue();
  const texte = await texteVisible(page);
  const rolesEtats = [
    "Administrateur de plateforme",
    "Auditeur",
    "Sans rôle",
    "Actif",
    "Retiré",
    "Premiers pas",
    "Journal d'audit",
    "Mode démonstration actif",
    "non disponible",
    "non configuré",
    "Simulé",
  ];
  for (const candidat of rolesEtats) {
    if (texte.includes(candidat)) {
      expect(
        catalogue.valeurs.has(candidat),
        `libellé d'écran absent du catalogue : ${candidat}`,
      ).toBeTruthy();
    }
  }
}

export async function affirmerEcranHonnete(page: Page, secrets: string[]): Promise<void> {
  await affirmerAbsenceSecret(page, secrets);
  await affirmerAbsenceCodeInterne(page);
  await affirmerJamaisPrete(page);
  await affirmerLibellesEcranDansCatalogue(page);
  await affirmerQuiDoitAgirEtActionSuivante(page);
}

export async function affirmerSsoAnnuaireNonDisponible(page: Page): Promise<void> {
  const nonDisponible = libelleDuCatalogue("non disponible");
  const texte = await texteVisible(page);
  expect(texte).toMatch(/SSO/i);
  expect(texte).toMatch(/annuaire/i);
  expect(texte).toContain(nonDisponible);
  await expect(page.getByText(nonDisponible).first()).toBeVisible();
}
