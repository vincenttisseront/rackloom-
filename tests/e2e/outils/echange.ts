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

async function jetonCsrfDeLaSession(page: Page): Promise<string> {
  const session = await lireEchange(page, "/api/session");
  if (typeof session.corps.jeton_csrf === "string" && session.corps.jeton_csrf.trim()) {
    return session.corps.jeton_csrf;
  }
  const cookies = await page.context().cookies();
  const cookie = cookies.find((element) => element.name === "rackloom_csrf");
  if (cookie?.value) {
    return cookie.value;
  }
  throw new Error("La session n'a fourni aucun jeton de protection d'écriture.");
}

export async function ecrireEchange(
  page: Page,
  chemin: string,
  corps: Record<string, unknown>,
): Promise<ReponseEchange> {
  const url = new URL(chemin, page.url()).toString();
  const reponse = await page.request.post(url, {
    data: corps,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      "x-jeton-csrf": await jetonCsrfDeLaSession(page),
    },
  });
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

async function attendreSessionEtablie(page: Page): Promise<void> {
  await expect
    .poll(
      async () => {
        const session = await lireEchangeSiJson(page, "/api/session");
        return session?.statut ?? 0;
      },
      { message: "la session de l'auditeur doit être établie avant la lecture des comptes" },
    )
    .toBe(200);
}

export async function affirmerRefusAuditeurComptes(page: Page): Promise<string> {
  await attendreSessionEtablie(page);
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

export async function affirmerEcritureAuditeurRefusee(
  page: Page,
  secretTentative: string,
): Promise<string> {
  await expect(
    page.getByRole("button", { name: libelleDuCatalogue("Créer un compte") }),
    "l'écran de l'auditeur n'offre pas la création de compte",
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: libelleDuCatalogue("Attribuer un rôle") }),
    "l'écran de l'auditeur n'offre pas l'attribution de rôle",
  ).toHaveCount(0);

  const identifiantTentative = "tentative.auditeur.socle@rackloom.demo.invalid";
  const ecriture = await ecrireEchange(page, "/api/comptes", {
    nom_affiche: "Tentative Auditeur Socle",
    identifiant: identifiantTentative,
    secret_connexion: secretTentative,
    confirmation_secret: secretTentative,
  });
  expect(
    ecriture.statut,
    "une écriture tentée sans le droit répond par un refus explicite",
  ).toBe(403);
  expect(typeof ecriture.corps.motif, "le refus d'écriture porte un motif lisible").toBe("string");
  const motif = motifLisibleDuCatalogue(ecriture.corps.motif as string);
  const motifsRefus = [
    libelleDuCatalogue("L'auditeur ne fait que lire. Un administrateur de plateforme peut agir."),
    libelleDuCatalogue("Cette action n'est pas permise. Un administrateur de plateforme peut agir."),
  ];
  expect(motifsRefus, `motif de refus d'écriture inattendu : « ${motif} »`).toContain(motif);
  expect(motif).not.toBe(libelleDuCatalogue("L'objet n'existe pas."));
  expect(typeof ecriture.corps.qui_doit_agir).toBe("string");
  expect(typeof ecriture.corps.action_suivante).toBe("string");
  motifLisibleDuCatalogue(String(ecriture.corps.qui_doit_agir));
  motifLisibleDuCatalogue(String(ecriture.corps.action_suivante));
  const texteReponse = JSON.stringify(ecriture.corps);
  expect(texteReponse, "le refus d'écriture ne renvoie aucun secret").not.toContain(secretTentative);

  const lectureApres = await lireEchange(page, "/api/comptes");
  expect(lectureApres.statut, "après le refus d'écriture, la liste des comptes reste hors périmètre").toBe(
    404,
  );
  expect(lectureApres.corps.motif).toBe(libelleDuCatalogue("L'objet n'existe pas."));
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

  const aucunProjet = libelleDuCatalogue("Aucun projet n'existe");
  const objetInexistant = libelleDuCatalogue("L'objet n'existe pas.");
  await expect(
    page.getByText(aucunProjet).or(page.getByText(objetInexistant)).first(),
    "l'écran Projets atteint l'état vide ou le refus serveur",
  ).toBeVisible();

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
  const objetInexistant = libelleDuCatalogue("L'objet n'existe pas.");
  await page.goto(new URL("/sans-role", page.url()).toString(), { waitUntil: "domcontentloaded" });

  if (sansRole) {
    await expect(
      page.getByText(message).first(),
      "la personne sans rôle voit le message catalogue",
    ).toBeVisible();
    const lecture = await lireEchange(page, "/api/sans-role");
    expect(lecture.statut).toBe(200);
    const texte = await texteVisible(page);
    expect(texte).toContain(message);
    return;
  }

  const contenuRole = page.getByText(libelleDuCatalogue("Connecter vCenter"));
  const refus = page.getByText(objetInexistant);
  await expect(
    contenuRole.first().or(refus.first()),
    "l'administrateur voit l'écran de son rôle, ou le refus serveur",
  ).toBeVisible();
  await expect(page.getByText(message), "un administrateur connecté ne voit pas le message sans rôle").toHaveCount(
    0,
  );

  const lecture = await lireEchange(page, "/api/sans-role");
  if (lecture.statut === 404) {
    const motif = lecture.corps.motif;
    expect(typeof motif).toBe("string");
    expect(motifLisibleDuCatalogue(motif as string)).toBe(objetInexistant);
  } else if (lecture.statut === 200 && typeof lecture.corps.message_sans_role === "string") {
    expect(lecture.corps.message_sans_role).not.toBe(message);
  } else {
    expect(
      lecture.statut,
      "hors personne sans rôle, le serveur refuse ou n'expose pas l'écran sans rôle",
    ).not.toBe(401);
  }

  const texte = await texteVisible(page);
  expect(texte.includes(message), "un administrateur connecté ne voit pas le message sans rôle").toBeFalsy();
  const ecranRole =
    texte.includes(libelleDuCatalogue("Connecter vCenter")) || texte.includes(objetInexistant);
  expect(ecranRole, "l'administrateur voit l'écran de son rôle, ou le refus serveur").toBeTruthy();
}
