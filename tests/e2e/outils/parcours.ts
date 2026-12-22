import { expect, type Page } from "@playwright/test";
import { libelleDuCatalogue } from "./catalogue.ts";
import {
  affirmerEcranHonnete,
  affirmerSsoAnnuaireNonDisponible,
  texteVisible,
} from "./honnetete.ts";
import { exigerUrlInterface } from "./url.ts";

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

export async function remplirChamp(page: Page, libelles: string[], valeur: string): Promise<void> {
  for (const libelle of libelles) {
    const champ = page.getByLabel(libelle, { exact: false });
    if ((await champ.count()) > 0) {
      await champ.first().fill(valeur);
      return;
    }
  }
  throw new Error(`Aucun champ accessible pour : ${libelles.join(", ")}`);
}

export async function cliquerAction(page: Page, libelleSpec: string): Promise<void> {
  const libelle = libelleDuCatalogue(libelleSpec);
  const bouton = page.getByRole("button", { name: libelle });
  if ((await bouton.count()) > 0) {
    await bouton.first().click();
    return;
  }
  const lien = page.getByRole("link", { name: libelle });
  if ((await lien.count()) > 0) {
    await lien.first().click();
    return;
  }
  await page.getByText(libelle, { exact: false }).first().click();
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
  await cliquerAction(page, "Créer le compte administrateur");
}

export async function seConnecter(page: Page, identifiant: string, secret: string): Promise<void> {
  await remplirChamp(page, ["Identifiant de connexion", "Identifiant"], identifiant);
  await remplirChamp(page, ["Secret de connexion", "Secret"], secret);
  await cliquerAction(page, "Se connecter");
}

export async function seDeconnecter(page: Page): Promise<void> {
  await cliquerAction(page, "Se déconnecter");
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se connecter") })).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("Connexion")).first()).toBeVisible();
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") })).toHaveCount(0);
}

export async function confirmerIdentite(page: Page, secret: string): Promise<void> {
  const confirmation = libelleDuCatalogue("Confirmer votre identité");
  await expect(page.getByText(confirmation).first()).toBeVisible();
  await remplirChamp(page, ["Secret de connexion", "Secret", confirmation], secret);
  const bouton = page.getByRole("button", { name: confirmation });
  if ((await bouton.count()) > 0) {
    await bouton.first().click();
  } else {
    await page.getByRole("button", { name: /confirmer/i }).first().click();
  }
}

export async function affirmerEcranConnexion(page: Page, secrets: string[]): Promise<void> {
  await expect(page.getByText(libelleDuCatalogue("Connexion")).first()).toBeVisible();
  await expect(page.getByRole("button", { name: libelleDuCatalogue("Se connecter") })).toBeVisible();
  await affirmerSsoAnnuaireNonDisponible(page);
  await affirmerEcranHonnete(page, secrets);
}

export async function affirmerPremiersPas(page: Page, secrets: string[]): Promise<void> {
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
  await affirmerEcranHonnete(page, secrets);
}

export async function ouvrirComptes(page: Page): Promise<void> {
  const lien = page.getByRole("link", { name: /compte/i });
  if ((await lien.count()) > 0) {
    await lien.first().click();
    return;
  }
  await page.getByRole("button", { name: /compte/i }).first().click();
}

export async function creerCompteLocal(
  page: Page,
  nom: string,
  identifiant: string,
  secret: string,
): Promise<void> {
  await cliquerAction(page, "Créer un compte");
  await remplirChamp(page, ["Nom affiché", "nom affiché", "Nom"], nom);
  await remplirChamp(page, ["Identifiant de connexion", "Identifiant"], identifiant);
  await remplirChamp(page, ["Secret de connexion", "Secret initial", "Secret"], secret);
  await remplirChamp(page, ["Confirmation du secret", "Confirmation", "Confirmer le secret"], secret);
  await cliquerAction(page, "Créer un compte");
}

export async function ouvrirFicheCompte(page: Page, nomAffiche: string): Promise<void> {
  await page.getByText(nomAffiche, { exact: true }).first().click();
}

export async function attribuerRole(
  page: Page,
  roleSpec: string,
  secretAdmin: string,
): Promise<void> {
  await cliquerAction(page, "Attribuer un rôle");
  const role = libelleDuCatalogue(roleSpec);
  const choix = page.getByLabel(role, { exact: false });
  if ((await choix.count()) > 0) {
    await choix.first().check();
  } else {
    await page.getByText(role, { exact: true }).first().click();
  }
  await confirmerIdentite(page, secretAdmin);
}

export async function retirerRole(page: Page, roleSpec: string, secretAdmin: string): Promise<void> {
  await cliquerAction(page, "Retirer un rôle");
  const role = libelleDuCatalogue(roleSpec);
  await page.getByText(role, { exact: true }).first().click();
  await confirmerIdentite(page, secretAdmin);
}

export async function retirerCompte(page: Page, secretAdmin: string): Promise<void> {
  await cliquerAction(page, "Retirer le compte");
  await confirmerIdentite(page, secretAdmin);
}

export async function ouvrirJournal(page: Page): Promise<void> {
  await cliquerAction(page, "Journal d'audit");
  await expect(page.getByText(libelleDuCatalogue("Journal d'audit")).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("plateforme seule")).first()).toBeVisible();
}

export async function ouvrirDetailEntree(page: Page, actionSpec: string): Promise<void> {
  const action = libelleDuCatalogue(actionSpec);
  const ligne = page.getByText(action, { exact: false }).first();
  await expect(ligne).toBeVisible();
  const voir = page.getByRole("button", { name: libelleDuCatalogue("Voir le détail") });
  if ((await voir.count()) > 0) {
    await ligne.click();
    if ((await voir.count()) > 0) {
      await voir.first().click();
    }
  } else {
    await ligne.click();
    const lienDetail = page.getByRole("link", { name: libelleDuCatalogue("Voir le détail") });
    if ((await lienDetail.count()) > 0) {
      await lienDetail.first().click();
    }
  }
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
  await cliquerAction(page, "Activer le mode démonstration");
  await confirmerIdentite(page, secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Mode démonstration actif")).first()).toBeVisible();
}

export async function desactiverDemonstration(page: Page, secretAdmin: string): Promise<void> {
  await cliquerAction(page, "Désactiver le mode démonstration");
  await confirmerIdentite(page, secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Mode démonstration actif"))).toHaveCount(0);
}

export async function filtrerJournalSansResultat(page: Page): Promise<void> {
  const champPersonne = page.getByLabel(/personne/i);
  if ((await champPersonne.count()) > 0) {
    await champPersonne.first().fill("Personne Inexistante Socle");
  }
  const appliquer = page.getByRole("button", { name: /filtrer|appliquer/i });
  if ((await appliquer.count()) > 0) {
    await appliquer.first().click();
  }
  await expect(
    page.getByText(libelleDuCatalogue("Aucune entrée ne correspond à ces filtres")).first(),
  ).toBeVisible();
}
