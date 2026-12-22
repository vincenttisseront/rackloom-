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
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") })).toHaveCount(1);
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
    "hors périmètre, y compris à l'écriture, l'objet n'existe pas",
  ).toBe(404);
  expect(typeof ecriture.corps.motif, "le refus d'écriture porte un motif lisible").toBe("string");
  const motif = motifLisibleDuCatalogue(ecriture.corps.motif as string);
  expect(motif).toBe(libelleDuCatalogue("L'objet n'existe pas."));
  expect(motif).not.toBe(
    libelleDuCatalogue("Cette action n'est pas permise. Un administrateur de plateforme peut agir."),
  );
  expect(typeof ecriture.corps.qui_doit_agir).toBe("string");
  expect(typeof ecriture.corps.action_suivante).toBe("string");
  motifLisibleDuCatalogue(String(ecriture.corps.qui_doit_agir));
  motifLisibleDuCatalogue(String(ecriture.corps.action_suivante));
  const texteReponse = JSON.stringify(ecriture.corps);
  expect(texteReponse, "le refus d'écriture ne renvoie aucun secret").not.toContain(secretTentative);
  expect(texteReponse, "le refus ne révèle pas une action d'administration").not.toContain(
    libelleDuCatalogue("Créer un compte"),
  );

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

type ProfilPageProjets = "administrateur" | "sans_role" | "hors_perimetre";

function libellesRolesDeLaSession(corps: Record<string, unknown>): string[] {
  const personne = corps.personne;
  expect(
    personne && typeof personne === "object" && !Array.isArray(personne),
    "la session porte la personne connectée",
  ).toBeTruthy();
  const roles = (personne as Record<string, unknown>).roles;
  expect(Array.isArray(roles), "la session porte les rôles de la personne").toBeTruthy();
  return (roles as unknown[]).map((role) => {
    expect(
      role && typeof role === "object" && !Array.isArray(role),
      "chaque rôle de session est un objet lisible",
    ).toBeTruthy();
    const libelle = (role as Record<string, unknown>).libelle;
    expect(typeof libelle, "chaque rôle de session porte un libellé").toBe("string");
    const texte = String(libelle).trim();
    expect(texte.length, "le libellé de rôle n'est pas vide").toBeGreaterThan(0);
    return texte;
  });
}

function profilPageProjetsDepuisSession(corps: Record<string, unknown>): ProfilPageProjets {
  const messageSansRole = libelleDuCatalogue(
    "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme.",
  );
  const administrateur = libelleDuCatalogue("Administrateur de plateforme");
  const rolesHorsListeProjets = [
    libelleDuCatalogue("Auditeur"),
    libelleDuCatalogue("Référent"),
    libelleDuCatalogue("Opérateur"),
    libelleDuCatalogue("Approbateur"),
  ];
  const libelles = libellesRolesDeLaSession(corps);
  const messageSession = corps.message_sans_role;

  if (messageSession === messageSansRole) {
    expect(libelles, "une personne sans rôle n'a aucun rôle attribué").toEqual([]);
    return "sans_role";
  }

  expect(
    messageSession ?? null,
    "hors personne sans rôle, la session n'expose pas le message sans rôle",
  ).not.toBe(messageSansRole);

  if (libelles.includes(administrateur)) {
    return "administrateur";
  }

  const horsPerimetre = libelles.some((libelle) => rolesHorsListeProjets.includes(libelle));
  expect(
    horsPerimetre,
    "la session doit être administrateur, auditeur, membre de projet ou personne sans rôle",
  ).toBeTruthy();
  return "hors_perimetre";
}

async function affirmerPasRecyclagePremiersPas(page: Page): Promise<void> {
  const texte = await texteVisible(page);
  expect(texte, "la page Projets ne recycle pas Connecter vCenter").not.toContain(
    libelleDuCatalogue("Connecter vCenter"),
  );
  expect(texte, "la page Projets ne recycle pas Connecter GitHub").not.toContain(
    libelleDuCatalogue("Connecter GitHub"),
  );
  expect(texte, "la page Projets ne recycle pas Connecter l'IA").not.toContain(
    libelleDuCatalogue("Connecter l'IA (facultatif)"),
  );
  await expect(page.getByRole("heading", { name: libelleDuCatalogue("Premiers pas") })).toHaveCount(0);
}

function nomsProjetsDeLaReponse(corps: Record<string, unknown>): string[] {
  if (!Array.isArray(corps.projets)) {
    return [];
  }
  return corps.projets.flatMap((projet) => {
    if (!projet || typeof projet !== "object" || Array.isArray(projet)) {
      return [];
    }
    const objet = projet as Record<string, unknown>;
    const nom =
      (typeof objet.identite_lisible === "string" && objet.identite_lisible.trim()) ||
      (typeof objet.libelle === "string" && objet.libelle.trim()) ||
      "";
    return nom ? [nom] : [];
  });
}

async function affirmerAucuneDonneeProjetVisible(page: Page, nomsServeur: string[]): Promise<void> {
  const texte = await texteVisible(page);
  expect(texte).not.toContain("Finance");
  expect(texte).not.toContain("Paie");
  for (const nom of nomsServeur) {
    expect(texte, `le projet serveur « ${nom} » doit être lisible s'il est renvoyé`).toContain(nom);
  }
}

export async function affirmerPageProjetsSansRecyclerPremiersPas(page: Page): Promise<void> {
  const session = await lireEchange(page, "/api/session");
  expect(session.statut, "la session doit être établie avant d'ouvrir Projets").toBe(200);
  const profil = profilPageProjetsDepuisSession(session.corps);

  const aucunProjet = libelleDuCatalogue("Aucun projet n'existe");
  const objetInexistant = libelleDuCatalogue("L'objet n'existe pas.");
  const nonDisponible = libelleDuCatalogue("non disponible");
  const messageSansRole = libelleDuCatalogue(
    "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme.",
  );

  await page.goto(new URL("/projets", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") })).toHaveCount(1);
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") })).toBeVisible();
  expect(page.url(), "l'adresse reste Projets").toContain("/projets");

  const lecture = await lireEchange(page, "/api/projets");

  if (profil === "administrateur") {
    expect(lecture.statut, "l'administrateur lit l'objet Projets").toBe(200);
    expect(Array.isArray(lecture.corps.projets), "la liste Projets est un tableau").toBeTruthy();
    expect(lecture.corps.projets, "I01 ne crée aucun projet visible pour l'administrateur").toEqual([]);
    const noms = nomsProjetsDeLaReponse(lecture.corps);
    expect(noms).toEqual([]);
    const messageServeur =
      typeof lecture.corps.message === "string" && lecture.corps.message.trim()
        ? lecture.corps.message.trim()
        : typeof lecture.corps.libelle === "string"
          ? lecture.corps.libelle.trim()
          : "";
    expect(messageServeur, "le serveur renvoie le libellé de l'état vide").toBe(aucunProjet);
    expect(chargerCatalogue().valeurs.has(messageServeur)).toBeTruthy();
    const creation = lecture.corps.creation;
    expect(creation && typeof creation === "object" && !Array.isArray(creation)).toBeTruthy();
    const creationObjet = creation as Record<string, unknown>;
    const niveauCreation =
      (typeof creationObjet.niveau_libelle === "string" && creationObjet.niveau_libelle.trim()) ||
      (typeof creationObjet.capacite === "string" && creationObjet.capacite.trim()) ||
      "";
    expect(niveauCreation, "la création de projet est non disponible").toBe(nonDisponible);
    await expect(
      page.getByText(aucunProjet).first(),
      "l'administrateur voit l'état vide des projets",
    ).toBeVisible();
    await expect(page.getByText(nonDisponible).first()).toBeVisible();
    const texte = await texteVisible(page);
    expect(texte).toContain(aucunProjet);
    expect(texte).toContain(nonDisponible);
    expect(texte).not.toContain(messageSansRole);
    expect(texte).not.toContain(objetInexistant);
    await affirmerAucuneDonneeProjetVisible(page, noms);
    await affirmerPasRecyclagePremiersPas(page);
    return;
  }

  if (profil === "sans_role") {
    expect(session.corps.message_sans_role).toBe(messageSansRole);
    expect(lecture.statut, "hors périmètre, l'objet Projets n'existe pas").toBe(404);
    expect(typeof lecture.corps.motif, "le refus serveur porte un motif lisible").toBe("string");
    expect(motifLisibleDuCatalogue(lecture.corps.motif as string)).toBe(objetInexistant);
    expect(lecture.corps.projets, "le refus ne renvoie aucune liste de projets").toBeUndefined();
    expect(typeof lecture.corps.qui_doit_agir).toBe("string");
    expect(typeof lecture.corps.action_suivante).toBe("string");
    await expect(
      page.getByText(objetInexistant).first(),
      "la personne sans rôle voit l'absence de l'objet Projets",
    ).toBeVisible();
    await expect(page.getByText(messageSansRole)).toHaveCount(0);
    const texte = await texteVisible(page);
    expect(texte).toContain(objetInexistant);
    expect(texte, "l'écran sans rôle n'est pas le résultat de Projets").not.toContain(messageSansRole);
    expect(texte, "la personne sans rôle ne voit pas l'état vide administrateur").not.toContain(
      aucunProjet,
    );
    expect(texte).not.toContain(libelleDuCatalogue("Premiers pas"));
    expect(texte).toContain(String(lecture.corps.qui_doit_agir));
    expect(texte).toContain(String(lecture.corps.action_suivante));
    await expect(page.getByText(aucunProjet)).toHaveCount(0);
    await affirmerAucuneDonneeProjetVisible(page, []);
    await affirmerPasRecyclagePremiersPas(page);
    return;
  }

  expect(profil).toBe("hors_perimetre");
  expect(lecture.statut, "l'auditeur ou le membre de projet reçoit le refus de l'objet").toBe(404);
  expect(typeof lecture.corps.motif, "le refus serveur porte un motif lisible").toBe("string");
  const motif = motifLisibleDuCatalogue(lecture.corps.motif as string);
  expect(motif).toBe(objetInexistant);
  expect(lecture.corps.projets, "le refus ne renvoie aucune liste de projets").toBeUndefined();
  await expect(
    page.getByText(motif).first(),
    "l'écran affiche le refus serveur de l'objet Projets",
  ).toBeVisible();
  const texte = await texteVisible(page);
  expect(texte).toContain(motif);
  expect(texte).not.toContain(messageSansRole);
  expect(texte).not.toContain(aucunProjet);
  await expect(page.getByText(messageSansRole)).toHaveCount(0);
  await affirmerAucuneDonneeProjetVisible(page, []);
  await affirmerPasRecyclagePremiersPas(page);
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

export async function lireJetonAnonyme(page: Page): Promise<string> {
  const accueil = await lireEchange(page, "/api/accueil");
  expect(accueil.statut, "l'accueil anonyme répond").toBe(200);
  expect(typeof accueil.corps.jeton_csrf, "l'accueil fournit un jeton de protection").toBe("string");
  const jeton = String(accueil.corps.jeton_csrf).trim();
  expect(jeton.length, "le jeton anonyme n'est pas vide").toBeGreaterThan(0);
  return jeton;
}

export async function lireJetonDeLaVisite(page: Page): Promise<string> {
  await expect
    .poll(
      async () => {
        const cookies = await page.context().cookies();
        const cookie = cookies.find((element) => element.name === "rackloom_csrf");
        return cookie?.value?.trim() ?? "";
      },
      { message: "la visite détient déjà le jeton de protection de l'écran ouvert" },
    )
    .not.toBe("");
  const cookies = await page.context().cookies();
  const cookie = cookies.find((element) => element.name === "rackloom_csrf");
  const jeton = cookie?.value?.trim() ?? "";
  expect(jeton.length, "le jeton de la visite n'est pas vide").toBeGreaterThan(0);
  const texte = await texteVisible(page);
  expect(texte, "aucun jeton n'apparaît à l'écran").not.toContain(jeton);
  expect(page.url(), "aucun jeton n'entre dans une URL").not.toContain(jeton);
  return jeton;
}

export async function ecrireAnonyme(
  page: Page,
  chemin: string,
  corps: Record<string, unknown>,
  jeton: string,
): Promise<ReponseEchange> {
  const url = new URL(chemin, page.url()).toString();
  const reponse = await page.request.post(url, {
    data: corps,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      "x-jeton-csrf": jeton,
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

export async function ecrireMethode(
  page: Page,
  methode: "put" | "patch" | "delete" | "post",
  chemin: string,
  corps?: Record<string, unknown>,
): Promise<ReponseEchange> {
  const url = new URL(chemin, page.url()).toString();
  const session = await lireEchangeSiJson(page, "/api/session");
  const jeton =
    session?.statut === 200 && typeof session.corps.jeton_csrf === "string"
      ? session.corps.jeton_csrf
      : await jetonCsrfDeLaSession(page);
  const reponse = await page.request.fetch(url, {
    method: methode.toUpperCase(),
    data: corps,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      "x-jeton-csrf": jeton,
    },
  });
  const texte = await reponse.text();
  if (!texte.trim()) {
    return { statut: reponse.status(), corps: { motif: "" } };
  }
  try {
    return { statut: reponse.status(), corps: objetJson(JSON.parse(texte) as unknown) };
  } catch {
    throw new Error(`Réponse serveur non JSON pour ${methode.toUpperCase()} ${chemin}.`);
  }
}

export function actionsOffertesDe(corps: Record<string, unknown>): Array<{ cle: string; libelle: string }> {
  expect(Array.isArray(corps.actions_offertes), "le serveur renvoie les actions offertes").toBeTruthy();
  return (corps.actions_offertes as unknown[]).map((action) => {
    expect(action && typeof action === "object" && !Array.isArray(action)).toBeTruthy();
    const objet = action as Record<string, unknown>;
    expect(typeof objet.cle).toBe("string");
    expect(typeof objet.libelle).toBe("string");
    return { cle: String(objet.cle), libelle: String(objet.libelle) };
  });
}
