import { expect, type Page } from "@playwright/test";
import { chargerCatalogue, libelleDuCatalogue } from "./catalogue.ts";
import { texteVisible } from "./honnetete.ts";

export type ReponseEchange = {
  statut: number;
  corps: Record<string, unknown>;
};

function objetJson(valeur: unknown): Record<string, unknown> {
  if (!valeur || typeof valeur !== "object" || Array.isArray(valeur)) {
    throw new Error("La réponse serveur n'est pas un objet d'échange.");
  }
  return valeur as Record<string, unknown>;
}

export async function lireEchange(page: Page, chemin: string): Promise<ReponseEchange> {
  const url = new URL(chemin, page.url()).toString();
  const reponse = await page.request.get(url);
  const texte = await reponse.text();
  if (!texte.trim()) {
    throw new Error(`Réponse serveur vide pour ${chemin}.`);
  }
  let parse: unknown;
  try {
    parse = JSON.parse(texte) as unknown;
  } catch {
    throw new Error(`Réponse serveur non JSON pour ${chemin}.`);
  }
  return { statut: reponse.status(), corps: objetJson(parse) };
}

function bandeauVisible(valeur: unknown): boolean {
  if (valeur == null) {
    return false;
  }
  if (typeof valeur !== "object" || Array.isArray(valeur)) {
    throw new Error("Le bandeau de démonstration renvoyé par le serveur est illisible.");
  }
  const bandeau = valeur as Record<string, unknown>;
  if (bandeau.visible === true) {
    return true;
  }
  if (typeof bandeau.libelle === "string" && bandeau.libelle === libelleDuCatalogue("Mode démonstration actif")) {
    return true;
  }
  return false;
}

export async function affirmerModeDemonstrationServeur(
  page: Page,
  actif: boolean,
): Promise<void> {
  const demonstration = await lireEchange(page, "/api/demonstration");
  expect(demonstration.statut, "GET /api/demonstration doit répondre").toBe(200);
  const libelleAttendu = actif
    ? libelleDuCatalogue("Mode démonstration actif")
    : libelleDuCatalogue("Mode démonstration inactif");
  expect(demonstration.corps.libelle).toBe(libelleAttendu);
  expect(demonstration.corps.etat).toBe(actif ? "actif" : "inactif");
  expect(bandeauVisible(demonstration.corps.bandeau_demonstration)).toBe(actif);

  const session = await lireEchange(page, "/api/session");
  if (session.statut === 200) {
    expect(bandeauVisible(session.corps.bandeau_demonstration)).toBe(actif);
  } else {
    const accueil = await lireEchange(page, "/api/accueil");
    expect(accueil.statut).toBe(200);
    expect(bandeauVisible(accueil.corps.bandeau_demonstration)).toBe(actif);
  }
}

export async function affirmerBandeauAbsentSansRechargementIncoherent(page: Page): Promise<void> {
  const marquage = libelleDuCatalogue("Mode démonstration actif");
  await expect(
    page.getByText(marquage),
    "après désactivation, le bandeau disparaît sans rechargement",
  ).toHaveCount(0);
  await affirmerModeDemonstrationServeur(page, false);

  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") })).toBeVisible();
  await expect(
    page.getByText(marquage),
    "un rechargement ne doit pas réafficher un bandeau que le serveur a retiré",
  ).toHaveCount(0);
  await affirmerModeDemonstrationServeur(page, false);
}

export async function affirmerBandeauPresentSelonServeur(page: Page): Promise<void> {
  await affirmerModeDemonstrationServeur(page, true);
  await expect(page.getByText(libelleDuCatalogue("Mode démonstration actif")).first()).toBeVisible();
}

export function motifLisibleDuCatalogue(motif: string): string {
  const catalogue = chargerCatalogue();
  const texte = motif.trim();
  expect(texte.length, "le serveur doit renvoyer un motif lisible").toBeGreaterThan(0);
  expect(
    catalogue.valeurs.has(texte),
    `motif serveur absent du catalogue : « ${texte} »`,
  ).toBeTruthy();
  return texte;
}

export async function affirmerRefusAuditeurComptes(page: Page): Promise<string> {
  const lecture = await lireEchange(page, "/api/comptes");
  expect(
    lecture.statut,
    "hors périmètre, la liste des comptes n'existe pas pour l'auditeur",
  ).toBe(404);
  const motifServeur = lecture.corps.motif;
  expect(typeof motifServeur, "le refus serveur porte un motif lisible").toBe("string");
  const motif = motifLisibleDuCatalogue(motifServeur as string);
  expect(motif).toBe(libelleDuCatalogue("L'objet n'existe pas."));
  expect(typeof lecture.corps.qui_doit_agir).toBe("string");
  expect(typeof lecture.corps.action_suivante).toBe("string");
  motifLisibleDuCatalogue(String(lecture.corps.qui_doit_agir));
  motifLisibleDuCatalogue(String(lecture.corps.action_suivante));

  await page.goto(new URL("/comptes", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(motif).first()).toBeVisible();
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Créer un compte") })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: libelleDuCatalogue("Comptes") })).toHaveCount(0);
  return motif;
}

async function lireEchangeSiJson(page: Page, chemin: string): Promise<ReponseEchange | undefined> {
  const url = new URL(chemin, page.url()).toString();
  const reponse = await page.request.get(url);
  const texte = await reponse.text();
  if (!texte.trim()) {
    return { statut: reponse.status(), corps: {} };
  }
  try {
    return { statut: reponse.status(), corps: objetJson(JSON.parse(texte) as unknown) };
  } catch {
    return undefined;
  }
}

export async function affirmerPageProjetsSansRecyclerPremiersPas(page: Page): Promise<void> {
  await page.goto(new URL("/projets", page.url()).toString(), { waitUntil: "domcontentloaded" });

  const texte = await texteVisible(page);
  const vcenter = libelleDuCatalogue("Connecter vCenter");
  const github = libelleDuCatalogue("Connecter GitHub");
  const ia = libelleDuCatalogue("Connecter l'IA (facultatif)");
  expect(
    texte.includes(vcenter) && texte.includes(github),
    "la page Projets ne recycle pas les étapes de Premiers pas",
  ).toBeFalsy();
  expect(texte.includes(vcenter) && texte.includes(ia)).toBeFalsy();
  await expect(page.getByRole("heading", { name: libelleDuCatalogue("Premiers pas") })).toHaveCount(0);

  const aucunProjet = libelleDuCatalogue("Aucun projet n'existe");
  const objetInexistant = libelleDuCatalogue("L'objet n'existe pas.");
  const lecture = await lireEchangeSiJson(page, "/api/projets");
  if (lecture && lecture.statut === 404 && typeof lecture.corps.motif === "string") {
    const motifCatalogue = motifLisibleDuCatalogue(lecture.corps.motif);
    expect(motifCatalogue).toBe(objetInexistant);
    await expect(page.getByText(motifCatalogue).first()).toBeVisible();
    return;
  }

  if (texte.includes(objetInexistant)) {
    await expect(page.getByText(objetInexistant).first()).toBeVisible();
    return;
  }

  expect(texte, "l'écran Projets dit qu'aucun projet n'existe").toContain(aucunProjet);
  expect(texte).toContain(libelleDuCatalogue("non disponible"));
  await expect(page.getByText(aucunProjet).first()).toBeVisible();
}

export async function affirmerSansRoleSelonPersonne(
  page: Page,
  sansRole: boolean,
): Promise<void> {
  const message = libelleDuCatalogue(
    "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme.",
  );
  const lecture = await lireEchange(page, "/api/sans-role");
  await page.goto(new URL("/sans-role", page.url()).toString(), { waitUntil: "domcontentloaded" });
  const texte = await texteVisible(page);

  if (sansRole) {
    expect(lecture.statut).toBe(200);
    await expect(page.getByText(message).first()).toBeVisible();
    expect(texte).toContain(message);
    return;
  }

  expect(texte.includes(message), "un administrateur connecté ne voit pas le message sans rôle").toBeFalsy();
  await expect(page.getByText(message)).toHaveCount(0);

  const objetInexistant = libelleDuCatalogue("L'objet n'existe pas.");
  if (lecture.statut === 404) {
    const motif = lecture.corps.motif;
    expect(typeof motif).toBe("string");
    expect(motifLisibleDuCatalogue(motif as string)).toBe(objetInexistant);
  } else if (lecture.statut === 200 && typeof lecture.corps.message_sans_role === "string") {
    expect(lecture.corps.message_sans_role).not.toBe(message);
  }

  const ecranRole =
    texte.includes(libelleDuCatalogue("Premiers pas")) ||
    texte.includes(libelleDuCatalogue("Connecter vCenter")) ||
    texte.includes(objetInexistant);
  expect(ecranRole, "l'administrateur voit l'écran de son rôle, ou le refus serveur").toBeTruthy();
}
