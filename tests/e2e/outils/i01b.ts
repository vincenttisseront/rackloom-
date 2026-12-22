import { expect, type Page } from "@playwright/test";
import { chargerCatalogue, libelleDuCatalogue } from "./catalogue.ts";
import {
  actionsOffertesDe,
  lireEchange,
  motifLisibleDuCatalogue,
} from "./echange.ts";
import { affirmerEcranHonnete, texteVisible } from "./honnetete.ts";
import { appliquerFiltreJournal } from "./parcours.ts";

const LIBELLES_DE_ROLE = [
  "Administrateur de plateforme",
  "Auditeur",
  "Référent",
  "Opérateur",
  "Approbateur",
  "Sans rôle",
] as const;

export function objetJournalAttendu(actionSpec: string, noms: {
  administrateur: string;
  compteCree?: string;
  compteRetire?: string;
  role?: string;
}): string {
  if (actionSpec === "échec de connexion") {
    return libelleDuCatalogue("Connexion");
  }
  if (actionSpec === "activation du mode démonstration" || actionSpec === "désactivation du mode démonstration") {
    return libelleDuCatalogue("Appliance");
  }
  if (actionSpec === "création de compte") {
    return noms.compteCree ?? noms.administrateur;
  }
  if (actionSpec === "retrait de compte") {
    return noms.compteRetire ?? noms.administrateur;
  }
  if (actionSpec === "attribution de rôle" || actionSpec === "retrait de rôle") {
    return noms.compteCree ?? noms.administrateur;
  }
  if (actionSpec === "action refusée") {
    return libelleDuCatalogue("Comptes");
  }
  return noms.administrateur;
}

export async function affirmerQuiDoitAgirJournal(
  page: Page,
  nomAffiche: string,
): Promise<void> {
  const lecture = await lireEchange(page, "/api/journal");
  expect(lecture.statut).toBe(200);
  expect(typeof lecture.corps.qui_doit_agir).toBe("string");
  expect(typeof lecture.corps.action_suivante).toBe("string");
  const qui = String(lecture.corps.qui_doit_agir).trim();
  const suite = String(lecture.corps.action_suivante).trim();
  expect(qui, "qui doit agir est le nom affiché de la personne qui lit").toBe(nomAffiche);
  expect(qui, "l'administrateur n'est pas présenté comme Auditeur").not.toBe(libelleDuCatalogue("Auditeur"));
  expect(suite).toBe(libelleDuCatalogue("Filtrer, ou ouvrir le détail d'une entrée"));
  for (const role of LIBELLES_DE_ROLE) {
    expect(suite, "l'action suivante n'est jamais un libellé de rôle").not.toBe(libelleDuCatalogue(role));
  }
  const texte = await texteVisible(page);
  expect(texte).toContain(qui);
  expect(texte).toContain(suite);
}

export async function affirmerFiltrerOffert(page: Page): Promise<void> {
  const lecture = await lireEchange(page, "/api/journal");
  expect(lecture.statut).toBe(200);
  const actions = actionsOffertesDe(lecture.corps);
  const filtrer = libelleDuCatalogue("Filtrer");
  expect(
    actions.some((action) => action.libelle === filtrer),
    "le serveur offre l'action Filtrer",
  ).toBeTruthy();
  expect(filtrer).not.toBe(libelleDuCatalogue("Journal d'audit"));
  const bouton = page.getByRole("button", { name: filtrer, exact: true });
  await expect(bouton).toHaveCount(1);
  await expect(bouton).toBeVisible();
}

export async function affirmerNiveauPreuveChaqueLigne(page: Page): Promise<void> {
  const lecture = await lireEchange(page, "/api/journal");
  expect(lecture.statut).toBe(200);
  expect(Array.isArray(lecture.corps.entrees)).toBeTruthy();
  const entrees = lecture.corps.entrees as Array<Record<string, unknown>>;
  expect(entrees.length, "le journal a des lignes à lire").toBeGreaterThan(0);
  const catalogue = chargerCatalogue();
  const niveaux = [
    libelleDuCatalogue("réel vérifié"),
    libelleDuCatalogue("réel non vérifié"),
    libelleDuCatalogue("simulé"),
  ];
  const lignes = page.locator("tr, li, article, [role='row']");
  for (const entree of entrees) {
    expect(typeof entree.niveau_preuve, "chaque entrée porte un niveau de preuve").toBe("string");
    const niveau = String(entree.niveau_preuve).trim();
    expect(catalogue.valeurs.has(niveau), `niveau de preuve absent du catalogue : ${niveau}`).toBeTruthy();
    expect(niveaux).toContain(niveau);
    const action = String(entree.action_libelle ?? entree.action ?? "");
    const objet = String(entree.objet_libelle ?? entree.objet ?? "");
    expect(objet.trim().length, "chaque ligne nomme l'objet").toBeGreaterThan(0);
    const ligne = lignes.filter({ hasText: action }).filter({ hasText: objet }).first();
    await expect(ligne, `la ligne ${action} / ${objet} est visible`).toBeVisible();
    await expect(ligne, `la ligne ${action} montre son niveau de preuve`).toContainText(niveau);
  }
}

export async function choisirPeriodeJournal(page: Page, periode: string): Promise<void> {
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
  throw new Error(`Période du catalogue introuvable à l'écran : « ${periode} ».`);
}

export async function filtrerPeriode(page: Page, periode: string): Promise<void> {
  await choisirPeriodeJournal(page, periode);
  await appliquerFiltreJournal(page);
}

export async function affirmerDetailRetireApresFiltre(
  page: Page,
  detailOuvert: string,
): Promise<void> {
  const messageVide = libelleDuCatalogue("Aucune entrée ne correspond à ces filtres.");
  await expect(page.getByText(messageVide).first()).toBeVisible();
  await expect(page.getByLabel(libelleDuCatalogue("Période"), { exact: false }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Filtrer"), exact: true })).toHaveCount(1);
  if (detailOuvert.trim()) {
    await expect(
      page.getByText(detailOuvert, { exact: false }),
      "le détail hors filtre n'est plus affiché",
    ).toHaveCount(0);
  }
}

export async function affirmerActionsUniques(page: Page): Promise<void> {
  const session = await lireEchange(page, "/api/session");
  expect(session.statut).toBe(200);
  const actions = actionsOffertesDe(session.corps);
  const vus = new Map<string, number>();
  for (const action of actions) {
    vus.set(action.libelle, (vus.get(action.libelle) ?? 0) + 1);
  }
  for (const [libelle, total] of vus) {
    expect(total, `l'action offerte « ${libelle} » n'est calculée qu'une fois`).toBe(1);
    const boutons = page.getByRole("button", { name: libelle, exact: true });
    const liens = page.getByRole("link", { name: libelle, exact: true });
    const visiblesBoutons = await boutons.count();
    const visiblesLiens = await liens.count();
    expect(
      visiblesBoutons + visiblesLiens,
      `l'action offerte « ${libelle} » apparaît une seule fois à l'écran`,
    ).toBe(1);
  }
  await expect(
    page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter"), exact: true }),
  ).toHaveCount(1);

  if (page.url().includes("/journal")) {
    const journal = await lireEchange(page, "/api/journal");
    expect(journal.statut).toBe(200);
    for (const action of actionsOffertesDe(journal.corps)) {
      const boutons = page.getByRole("button", { name: action.libelle, exact: true });
      await expect(
        boutons,
        `l'action de journal « ${action.libelle} » apparaît une seule fois`,
      ).toHaveCount(1);
    }
  }
}

export async function affirmerRefusHorsPerimetre(
  statut: number,
  corps: Record<string, unknown>,
  secrets: string[],
): Promise<string> {
  expect(statut, "hors périmètre, l'objet n'existe pas").toBe(404);
  expect(typeof corps.motif).toBe("string");
  const motif = motifLisibleDuCatalogue(String(corps.motif));
  expect(motif).toBe(libelleDuCatalogue("L'objet n'existe pas."));
  const texte = JSON.stringify(corps);
  for (const secret of secrets) {
    expect(texte).not.toContain(secret);
  }
  expect(texte).not.toContain(libelleDuCatalogue("Créer un compte"));
  expect(texte).not.toContain(libelleDuCatalogue("Activer le mode démonstration"));
  return motif;
}

export async function affirmerEcranHonneteI01b(page: Page, secrets: string[]): Promise<void> {
  await affirmerEcranHonnete(page, secrets);
  const texte = await texteVisible(page);
  expect(texte).not.toMatch(/\bISO\b.*vérifi/i);
  expect(texte).not.toMatch(/premier démarrage.*vérifi/i);
  expect(texte).not.toMatch(/mise à jour.*vérifi/i);
  expect(texte).not.toMatch(/\bprête\b/i);
}
