import { expect, type Locator, type Page } from "@playwright/test";
import { libelleDuCatalogue } from "./catalogue.ts";
import { affirmerPremiersPasDateReelNonVerifie } from "./date-preuve.ts";
import {
  affirmerEcranHonnete,
  affirmerSsoAnnuaireNonDisponible,
  texteVisible,
} from "./honnetete.ts";
import { exigerUrlInterface } from "./url.ts";

type ContexteAction = "navigation" | "fiche" | "formulaire" | "unique";

export async function ouvrirInterface(page: Page, racine?: string): Promise<void> {
  const url = exigerUrlInterface(racine);
  const reponse = await page.goto(url, { waitUntil: "domcontentloaded" });
  expect(reponse, "l'interface doit répondre").not.toBeNull();
  expect(reponse?.ok() || (reponse?.status() ?? 0) < 500).toBeTruthy();
}

export async function exigerApplianceNeuve(page: Page): Promise<void> {
  await ouvrirInterface(page);
  const titre = libelleDuCatalogue("Créer le premier compte");
  await expect(page.getByText(titre).first()).toBeVisible();
}

async function champsParLibelle(page: Page, libelle: string): Promise<Locator> {
  return page.getByLabel(libelle, { exact: false });
}

export async function remplirChamp(page: Page, libelles: string[], valeur: string): Promise<void> {
  for (const libelle of libelles) {
    const champ = await champsParLibelle(page, libelle);
    const total = await champ.count();
    for (let index = total - 1; index >= 0; index -= 1) {
      const candidat = champ.nth(index);
      if (await candidat.isVisible()) {
        await candidat.fill(valeur);
        return;
      }
    }
  }
  throw new Error(`Aucun champ accessible pour : ${libelles.join(", ")}`);
}

async function boutonsParLibelle(page: Page, libelle: string): Promise<Locator> {
  return page.getByRole("button", { name: libelle, exact: true });
}

async function dansNav(bouton: Locator): Promise<boolean> {
  return bouton.evaluate((element) => Boolean(element.closest("nav")));
}

async function dansFormulaire(bouton: Locator): Promise<boolean> {
  return bouton.evaluate((element) => Boolean(element.closest("form")));
}

async function cliquerBoutonVisible(bouton: Locator): Promise<void> {
  await expect(bouton).toBeVisible();
  await bouton.click();
}

export async function cliquerAction(
  page: Page,
  libelleSpec: string,
  contexte: ContexteAction = "unique",
): Promise<void> {
  const libelle = libelleDuCatalogue(libelleSpec);
  const boutons = await boutonsParLibelle(page, libelle);
  const liens = page.getByRole("link", { name: libelle, exact: true });
  await expect(
    boutons.first().or(liens.first()),
    `Action offerte absente : « ${libelle} ».`,
  ).toBeVisible();
  const total = await boutons.count();
  if (total === 0) {
    if ((await liens.count()) > 0) {
      await cliquerBoutonVisible(liens.first());
      return;
    }
    throw new Error(`Action offerte absente : « ${libelle} ».`);
  }

  if (contexte === "formulaire") {
    for (let index = total - 1; index >= 0; index -= 1) {
      const bouton = boutons.nth(index);
      if ((await bouton.isVisible()) && (await dansFormulaire(bouton))) {
        await cliquerBoutonVisible(bouton);
        return;
      }
    }
    throw new Error(`Action de formulaire absente : « ${libelle} ».`);
  }

  if (contexte === "fiche") {
    const retirerCompte = libelleDuCatalogue("Retirer le compte");
    const ancreFiche = page.getByRole("button", { name: retirerCompte, exact: true });
    await expect(ancreFiche.last(), "la fiche du compte doit être ouverte").toBeVisible();
    const groupeFiche = ancreFiche.last().locator("xpath=..");
    const actionFiche = groupeFiche.getByRole("button", { name: libelle, exact: true });
    await expect(actionFiche.last(), `Action de fiche absente : « ${libelle} ».`).toBeVisible();
    await cliquerBoutonVisible(actionFiche.last());
    return;
  }

  if (contexte === "navigation") {
    if (libelle === libelleDuCatalogue("Se déconnecter")) {
      expect(
        total,
        "CA2 trouve un seul « Se déconnecter », sans ambiguïté de locator",
      ).toBe(1);
    }
    for (let index = 0; index < total; index += 1) {
      const bouton = boutons.nth(index);
      if ((await bouton.isVisible()) && (await dansNav(bouton))) {
        await cliquerBoutonVisible(bouton);
        return;
      }
    }
    for (let index = 0; index < total; index += 1) {
      const bouton = boutons.nth(index);
      if ((await bouton.isVisible()) && !(await dansFormulaire(bouton))) {
        await cliquerBoutonVisible(bouton);
        return;
      }
    }
    throw new Error(`Action de navigation absente : « ${libelle} ».`);
  }

  const visiblesUniques: Locator[] = [];
  for (let index = 0; index < total; index += 1) {
    const bouton = boutons.nth(index);
    if (await bouton.isVisible()) {
      visiblesUniques.push(bouton);
    }
  }
  expect(
    visiblesUniques.length,
    `L'action « ${libelle} » doit apparaître une seule fois, sans ambiguïté de locator.`,
  ).toBe(1);
  await cliquerBoutonVisible(visiblesUniques[0]);
}

export async function creerPremierCompte(
  page: Page,
  nom: string,
  identifiant: string,
  secret: string,
): Promise<void> {
  await remplirChamp(page, ["Nom affiché", "nom affiché", "Nom"], nom);
  await remplirChamp(page, ["Identifiant de connexion", "Identifiant"], identifiant);
  await remplirChamp(page, ["Secret de connexion", "Secret"], secret);
  await remplirChamp(page, ["Confirmation du secret", "Confirmation", "Confirmer le secret"], secret);
  await cliquerAction(page, "Créer le compte administrateur", "formulaire");
}

async function attendreResultatConnexion(page: Page): Promise<void> {
  const deconnexion = page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") });
  const echec = page.getByText(libelleDuCatalogue("La connexion a échoué"));
  const jetonRefuse = page.getByText(
    libelleDuCatalogue("La demande n'a pas pu être acceptée. Recommencez depuis l'écran."),
  );
  await expect(
    deconnexion.first().or(echec.first()).or(jetonRefuse.first()),
    "la connexion atteint son résultat final",
  ).toBeVisible();

  expect(
    await jetonRefuse.count(),
    "un jeton anonyme déjà utilisé ne doit pas bloquer une nouvelle écriture après relecture de l'écran",
  ).toBe(0);

  if ((await deconnexion.count()) === 0 || !(await deconnexion.first().isVisible())) {
    return;
  }

  await expect(
    deconnexion,
    "après connexion, « Se déconnecter » apparaît une seule fois",
  ).toHaveCount(1);

  await expect
    .poll(
      async () => {
        const reponse = await page.request.get(new URL("/api/session", page.url()).toString());
        return reponse.status();
      },
      { message: "la session est établie après la connexion" },
    )
    .toBe(200);
}

export async function seConnecter(page: Page, identifiant: string, secret: string): Promise<void> {
  await remplirChamp(page, ["Identifiant de connexion", "Identifiant"], identifiant);
  await remplirChamp(page, ["Secret de connexion", "Secret"], secret);
  await cliquerAction(page, "Se connecter", "formulaire");
  await attendreResultatConnexion(page);
}

export async function affirmerUnSeulSeDeconnecter(page: Page): Promise<void> {
  const bouton = page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter"), exact: true });
  await expect(bouton, "« Se déconnecter » est offert une seule fois").toHaveCount(1);
  await expect(bouton).toBeVisible();
}

export async function seDeconnecter(page: Page): Promise<void> {
  await affirmerUnSeulSeDeconnecter(page);
  await cliquerAction(page, "Se déconnecter", "navigation");
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se connecter") })).toHaveCount(1);
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se connecter") })).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("Connexion")).first()).toBeVisible();
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") })).toHaveCount(0);
}

export async function confirmerIdentite(
  page: Page,
  secret: string,
  actionSpec?: string,
): Promise<void> {
  const confirmation = libelleDuCatalogue("Confirmer votre identité");
  const secretLibelle = libelleDuCatalogue("Secret de connexion");
  const champSecret = page.locator("form").getByLabel(secretLibelle, { exact: false });
  await expect(champSecret.last()).toBeVisible();
  await champSecret.last().fill(secret);

  const boutonConfirmation = page.getByRole("button", { name: confirmation, exact: true });
  if ((await boutonConfirmation.count()) > 0) {
    await cliquerBoutonVisible(boutonConfirmation.last());
    return;
  }
  if (actionSpec) {
    await cliquerAction(page, actionSpec, "formulaire");
    return;
  }
  const formulaire = page.locator("form").filter({ has: page.getByLabel(secretLibelle, { exact: false }) }).last();
  await cliquerBoutonVisible(formulaire.getByRole("button").last());
}

export async function soumettreActionSansPreuve(page: Page, actionSpec: string): Promise<void> {
  await cliquerAction(page, actionSpec, "formulaire");
}

export async function choisirRole(page: Page, roleSpec: string): Promise<void> {
  const role = libelleDuCatalogue(roleSpec);
  const listes = page.locator("select");
  const totalListes = await listes.count();
  for (let index = totalListes - 1; index >= 0; index -= 1) {
    const liste = listes.nth(index);
    if (!(await liste.isVisible())) {
      continue;
    }
    const options = await liste.locator("option").allTextContents();
    if (options.map((option) => option.trim()).includes(role)) {
      await liste.selectOption({ label: role });
      return;
    }
  }
  const choix = page.getByLabel(role, { exact: false });
  if ((await choix.count()) > 0 && (await choix.last().isVisible())) {
    await choix.last().check();
    return;
  }
  throw new Error(`Rôle du catalogue introuvable à l'écran : « ${role} ».`);
}

export async function affirmerEcranConnexion(page: Page, secrets: string[]): Promise<void> {
  await expect(page.getByText(libelleDuCatalogue("Connexion")).first()).toBeVisible();
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se connecter") })).toBeVisible();
  await affirmerSsoAnnuaireNonDisponible(page);
  await affirmerEcranHonnete(page, secrets);
}

export async function affirmerPremiersPas(page: Page, secrets: string[]): Promise<void> {
  await expect(page.getByText(libelleDuCatalogue("Connecter vCenter")).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("Premiers pas")).first()).toBeVisible();
  const texte = await texteVisible(page);
  expect(texte).toContain(libelleDuCatalogue("Connecter vCenter"));
  expect(texte).toContain(libelleDuCatalogue("Connecter GitHub"));
  expect(texte).toContain(libelleDuCatalogue("Connecter l'IA (facultatif)"));
  expect(texte).toContain(libelleDuCatalogue("Créer un premier projet"));
  expect(texte).toContain(libelleDuCatalogue("non configuré"));
  expect(texte).toContain(libelleDuCatalogue("non disponible"));
  expect(texte).toContain(libelleDuCatalogue("L'appliance fonctionne sans IA"));
  expect(texte).toContain(libelleDuCatalogue("Aucun projet n'existe"));
  expect(texte).not.toContain(libelleDuCatalogue("Succès"));
  await affirmerPremiersPasDateReelNonVerifie(page);
  await affirmerEcranHonnete(page, secrets);
}

export async function ouvrirPremiersPas(page: Page): Promise<void> {
  await cliquerAction(page, "Premiers pas", "navigation");
  await expect(page.getByText(libelleDuCatalogue("Connecter vCenter")).first()).toBeVisible();
}

async function actionVisibleParLibelle(page: Page, libelle: string): Promise<Locator | undefined> {
  const liens = page.getByRole("link", { name: libelle, exact: true });
  const boutons = page.getByRole("button", { name: libelle, exact: true });
  const totalLiens = await liens.count();
  for (let index = 0; index < totalLiens; index += 1) {
    const lien = liens.nth(index);
    if (await lien.isVisible()) {
      return lien;
    }
  }
  const totalBoutons = await boutons.count();
  for (let index = 0; index < totalBoutons; index += 1) {
    const bouton = boutons.nth(index);
    if (await bouton.isVisible()) {
      return bouton;
    }
  }
  return undefined;
}

async function ecranComptesVisible(page: Page): Promise<boolean> {
  const heading = page.getByRole("heading", { name: libelleDuCatalogue("Comptes") });
  return (await heading.count()) > 0 && (await heading.first().isVisible());
}

export async function ouvrirComptes(page: Page): Promise<void> {
  const titre = libelleDuCatalogue("Comptes");
  const creer = libelleDuCatalogue("Créer un compte");
  if (await ecranComptesVisible(page)) {
    await expect(page.getByRole("heading", { name: titre }).first()).toBeVisible();
    await expect(page.getByRole("button", { name: creer, exact: true }).first()).toBeVisible();
    return;
  }

  const depuisEcran = await actionVisibleParLibelle(page, titre);
  if (depuisEcran) {
    await cliquerBoutonVisible(depuisEcran);
  } else {
    const premiersPas = libelleDuCatalogue("Premiers pas");
    const headingPremiersPas = page.getByRole("heading", { name: premiersPas });
    const dejaPremiersPas =
      (await headingPremiersPas.count()) > 0 && (await headingPremiersPas.first().isVisible());
    if (!dejaPremiersPas) {
      const navPremiersPas = await actionVisibleParLibelle(page, premiersPas);
      if (navPremiersPas) {
        await cliquerBoutonVisible(navPremiersPas);
        await expect(page.getByText(libelleDuCatalogue("Connecter vCenter")).first()).toBeVisible();
      }
    }
    const depuisPremiersPas = await actionVisibleParLibelle(page, titre);
    if (depuisPremiersPas) {
      await cliquerBoutonVisible(depuisPremiersPas);
    } else {
      const reponse = await page.goto(new URL("/comptes", page.url()).toString(), {
        waitUntil: "domcontentloaded",
      });
      expect(reponse, "l'écran Comptes doit répondre").not.toBeNull();
      expect(reponse?.ok() || (reponse?.status() ?? 0) < 500).toBeTruthy();
    }
  }

  await expect(page.getByRole("heading", { name: titre }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: creer, exact: true }).first()).toBeVisible();
  expect(page.url(), "l'adresse de l'écran Comptes").toContain("/comptes");
}

export async function creerCompteLocal(
  page: Page,
  nom: string,
  identifiant: string,
  secret: string,
): Promise<void> {
  await ouvrirComptes(page);
  await remplirChamp(page, ["Nom affiché", "nom affiché", "Nom"], nom);
  await remplirChamp(page, ["Identifiant de connexion", "Identifiant"], identifiant);
  await remplirChamp(page, ["Secret de connexion", "Secret initial", "Secret"], secret);
  await remplirChamp(page, ["Confirmation du secret", "Confirmation", "Confirmer le secret"], secret);
  await cliquerAction(page, "Créer un compte", "formulaire");
  await expect(page.getByRole("button", { name: nom, exact: true }).first()).toBeVisible();
  await expect(page.getByText(nom, { exact: true }).first()).toBeVisible();
  await expect(page.getByText(secret)).toHaveCount(0);
}

export async function ouvrirFicheCompte(page: Page, nomAffiche: string): Promise<void> {
  await ouvrirComptes(page);
  const bouton = page.getByRole("button", { name: nomAffiche, exact: true });
  if ((await bouton.count()) > 0) {
    await cliquerBoutonVisible(bouton.first());
  } else {
    await page.getByText(nomAffiche, { exact: true }).first().click();
  }
  await expect(page.getByText(nomAffiche, { exact: true }).first()).toBeVisible();
  await expect(page.locator("select").last(), "la fiche du compte doit exposer les rôles du catalogue").toBeVisible();
}

export async function attribuerRole(
  page: Page,
  roleSpec: string,
  secretAdmin: string,
): Promise<void> {
  await cliquerAction(page, "Attribuer un rôle", "fiche");
  await expect(page.locator("form").getByRole("button", { name: libelleDuCatalogue("Attribuer un rôle"), exact: true }).last()).toBeVisible();
  await choisirRole(page, roleSpec);
  await confirmerIdentite(page, secretAdmin, "Attribuer un rôle");
  await expect(page.getByText(libelleDuCatalogue(roleSpec)).first()).toBeVisible();
  const retirerRoleFiche = page
    .getByRole("button", { name: libelleDuCatalogue("Retirer le compte"), exact: true })
    .last()
    .locator("xpath=..")
    .getByRole("button", { name: libelleDuCatalogue("Retirer un rôle"), exact: true });
  await expect(retirerRoleFiche.last()).toBeVisible();
}

export async function retirerRole(page: Page, roleSpec: string, secretAdmin: string): Promise<void> {
  await cliquerAction(page, "Retirer un rôle", "fiche");
  await expect(page.locator("form").getByRole("button", { name: libelleDuCatalogue("Retirer un rôle"), exact: true }).last()).toBeVisible();
  await choisirRole(page, roleSpec);
  await confirmerIdentite(page, secretAdmin, "Retirer un rôle");
  await expect(page.getByText(libelleDuCatalogue("Sans rôle")).first()).toBeVisible();
}

export async function retirerCompte(page: Page, secretAdmin: string): Promise<void> {
  await cliquerAction(page, "Retirer le compte", "fiche");
  await expect(page.locator("form").getByRole("button", { name: libelleDuCatalogue("Retirer le compte"), exact: true }).last()).toBeVisible();
  await confirmerIdentite(page, secretAdmin, "Retirer le compte");
}

export async function ouvrirJournal(page: Page): Promise<void> {
  await cliquerAction(page, "Journal d'audit", "navigation");
  await expect(page.getByRole("heading", { name: libelleDuCatalogue("Journal d'audit") }).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("plateforme seule")).first()).toBeVisible();
}

export async function ouvrirDetailEntree(page: Page, actionSpec: string): Promise<void> {
  const action = libelleDuCatalogue(actionSpec);
  const voirLibelle = libelleDuCatalogue("Voir le détail");
  const ligne = page.locator("tr, li, article, [role='row']").filter({ hasText: action }).first();
  if ((await ligne.count()) > 0) {
    const voirLigne = ligne.getByRole("button", { name: voirLibelle, exact: true });
    if ((await voirLigne.count()) > 0) {
      await cliquerBoutonVisible(voirLigne.first());
      await expect(page.getByText(action).first()).toBeVisible();
      return;
    }
    await ligne.click();
  } else {
    await expect(page.getByText(action, { exact: false }).first()).toBeVisible();
  }
  const voir = page.getByRole("button", { name: voirLibelle, exact: true });
  if ((await voir.count()) > 0) {
    await cliquerBoutonVisible(voir.first());
  } else {
    const lienDetail = page.getByRole("link", { name: voirLibelle, exact: true });
    if ((await lienDetail.count()) > 0) {
      await cliquerBoutonVisible(lienDetail.first());
    }
  }
  await expect(page.getByText(action).first()).toBeVisible();
}

export async function affirmerEntreeJournal(
  page: Page,
  actionSpec: string,
  nomPersonne: string,
  secrets: string[],
  nomObjet: string,
): Promise<void> {
  const action = libelleDuCatalogue(actionSpec);
  expect(nomObjet.trim().length, "le détail de journal exige le nom d'objet").toBeGreaterThan(0);
  const texte = await texteVisible(page);
  expect(texte, "le détail montre le libellé d'action").toContain(action);
  expect(texte, "le détail montre le nom de la personne").toContain(nomPersonne);
  expect(texte, "le détail montre le nom de l'objet").toContain(nomObjet);
  expect(texte, "le détail montre la date et l'heure").toMatch(/\d{1,2}.*\d{2}|\d{4}-\d{2}-\d{2}/);
  await affirmerEcranHonnete(page, secrets);
}

export async function activerDemonstration(page: Page, secretAdmin: string): Promise<void> {
  await cliquerAction(page, "Activer le mode démonstration", "navigation");
  await confirmerIdentite(page, secretAdmin, "Activer le mode démonstration");
  await expect(page.getByText(libelleDuCatalogue("Mode démonstration actif")).first()).toBeVisible();
}

export async function desactiverDemonstration(page: Page, secretAdmin: string): Promise<void> {
  await cliquerAction(page, "Désactiver le mode démonstration", "navigation");
  await confirmerIdentite(page, secretAdmin, "Désactiver le mode démonstration");
  await expect(
    page.getByText(libelleDuCatalogue("Mode démonstration actif")),
    "après désactivation, le bandeau disparaît sur l'écran courant, sans rechargement",
  ).toHaveCount(0);
}

export async function appliquerFiltreJournal(page: Page): Promise<void> {
  const filtrer = libelleDuCatalogue("Filtrer");
  const bouton = page.getByRole("button", { name: filtrer, exact: true });
  await expect(bouton, "le serveur offre l'action Filtrer").toHaveCount(1);
  await expect(bouton).toBeVisible();
  expect(filtrer, "le bouton de filtre n'emprunte pas le titre de l'écran").not.toBe(
    libelleDuCatalogue("Journal d'audit"),
  );
  await bouton.click();
}

export async function filtrerJournalSansResultat(page: Page): Promise<void> {
  const champPersonne = page.getByLabel(libelleDuCatalogue("Personne"), { exact: false });
  await expect(champPersonne.first()).toBeVisible();
  await champPersonne.first().fill("Personne Inexistante Socle");
  await appliquerFiltreJournal(page);
  await expect(
    page.getByText(libelleDuCatalogue("Aucune entrée ne correspond à ces filtres")).first(),
  ).toBeVisible();
}

export async function tenterAttribuerRoleSansPreuve(page: Page, roleSpec: string): Promise<void> {
  await cliquerAction(page, "Attribuer un rôle", "fiche");
  await expect(page.locator("form").getByRole("button", { name: libelleDuCatalogue("Attribuer un rôle"), exact: true }).last()).toBeVisible();
  await choisirRole(page, roleSpec);
  await soumettreActionSansPreuve(page, "Attribuer un rôle");
}

export async function tenterRetirerRoleSansPreuve(page: Page, roleSpec: string): Promise<void> {
  await cliquerAction(page, "Retirer un rôle", "fiche");
  await expect(page.locator("form").getByRole("button", { name: libelleDuCatalogue("Retirer un rôle"), exact: true }).last()).toBeVisible();
  await choisirRole(page, roleSpec);
  await soumettreActionSansPreuve(page, "Retirer un rôle");
}

export async function tenterAttribuerRolePreuveRefusee(
  page: Page,
  roleSpec: string,
  preuveRefusee: string,
): Promise<void> {
  await cliquerAction(page, "Attribuer un rôle", "fiche");
  await expect(page.locator("form").getByRole("button", { name: libelleDuCatalogue("Attribuer un rôle"), exact: true }).last()).toBeVisible();
  await choisirRole(page, roleSpec);
  await confirmerIdentite(page, preuveRefusee, "Attribuer un rôle");
}
