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

  if (total === 1) {
    await cliquerBoutonVisible(boutons.first());
    return;
  }

  for (let index = total - 1; index >= 0; index -= 1) {
    const bouton = boutons.nth(index);
    if ((await bouton.isVisible()) && (await dansFormulaire(bouton))) {
      await cliquerBoutonVisible(bouton);
      return;
    }
  }
  await cliquerBoutonVisible(boutons.first());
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
  await expect(
    deconnexion.first().or(echec.first()),
    "la connexion atteint son résultat final",
  ).toBeVisible();

  if ((await deconnexion.count()) === 0 || !(await deconnexion.first().isVisible())) {
    return;
  }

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

export async function seDeconnecter(page: Page): Promise<void> {
  await cliquerAction(page, "Se déconnecter", "navigation");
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

export async function ouvrirComptes(page: Page): Promise<void> {
  const titre = libelleDuCatalogue("Comptes");
  const heading = page.getByRole("heading", { name: titre });
  if ((await heading.count()) > 0 && (await heading.first().isVisible())) {
    return;
  }
  await cliquerAction(page, "Créer un compte", "navigation");
  await expect(page.getByRole("heading", { name: titre }).first()).toBeVisible();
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
): Promise<void> {
  const action = libelleDuCatalogue(actionSpec);
  const texte = await texteVisible(page);
  expect(texte).toContain(action);
  expect(texte).toContain(nomPersonne);
  expect(texte).toMatch(/\d{1,2}.*\d{2}|\d{4}-\d{2}-\d{2}/);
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

export async function filtrerJournalSansResultat(page: Page): Promise<void> {
  const champPersonne = page.getByLabel(libelleDuCatalogue("Personne"), { exact: false });
  await expect(champPersonne.first()).toBeVisible();
  await champPersonne.first().fill("Personne Inexistante Socle");
  const formulaire = page.locator("form").filter({ has: champPersonne.first() });
  await expect(formulaire.first()).toBeVisible();
  await cliquerBoutonVisible(formulaire.getByRole("button").first());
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
