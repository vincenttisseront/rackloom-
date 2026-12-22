import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { chargerJeuDemonstration } from "./outils/jeux.ts";
import { affirmerPremiersPas } from "./outils/parcours.ts";
import { racineDepot } from "./outils/racine.ts";
import { secretDe, tousLesSecrets, type SecretsLocaux } from "./outils/secrets.ts";
import { exigerUrlInterface } from "./outils/url.ts";
import { remplirChamp, cliquerAction } from "./outils/parcours.ts";
import { affirmerEcranHonnete } from "./outils/honnetete.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";

enregistrerGardesI01();

function lireCommandesPreparation(racine: string): string[] {
  const fichier = path.join(racine, ".cursor/worktrees.json");
  if (!fs.existsSync(fichier)) {
    throw new Error("Fichier de préparation du worktree absent.");
  }
  const document = JSON.parse(fs.readFileSync(fichier, "utf8")) as {
    "setup-worktree"?: string[];
  };
  const commandes = document["setup-worktree"];
  if (!commandes || commandes.length === 0) {
    throw new Error("Aucune commande de préparation de worktree n'est publiée.");
  }
  return commandes;
}

test("CA5 — un nouveau worktree se prépare sans intervention manuelle", async ({ page }) => {
  const jeu = chargerJeuDemonstration();

  const destination = path.join(os.tmpdir(), `rackloom-ca5-${Date.now()}`);
  const ajout = spawnSync("git", ["worktree", "add", "--detach", destination, "HEAD"], {
    cwd: racineDepot,
    encoding: "utf8",
  });
  expect(ajout.status, ajout.stderr || ajout.stdout).toBe(0);

  const commandes = lireCommandesPreparation(destination);
  let sortiePreparation = "";
  let codePreparation = 0;
  for (const commande of commandes) {
    const execution = spawnSync("bash", ["-lc", commande], {
      cwd: destination,
      encoding: "utf8",
      env: { ...process.env, RACKLOOM_WORKTREE: destination },
    });
    sortiePreparation += `${execution.stdout}\n${execution.stderr}`;
    codePreparation = execution.status ?? 1;
    if (codePreparation !== 0) {
      break;
    }
  }

  const motifLisible = sortiePreparation.trim();
  expect(motifLisible.length, "un échec silencieux de préparation est interdit").toBeGreaterThan(0);
  expect(codePreparation, `préparation en échec : ${motifLisible}`).toBe(0);
  expect(motifLisible.toLowerCase()).not.toMatch(/prête/);
  expect(fs.existsSync(path.join(destination, "tests/e2e"))).toBeTruthy();
  expect(fs.existsSync(path.join(destination, "serveur"))).toBeTruthy();
  expect(fs.existsSync(path.join(destination, "interface"))).toBeTruthy();
  expect(jeu.appliance.projets).toEqual([]);
  for (const interdit of jeu.interdits.projets) {
    expect(JSON.stringify(jeu)).not.toContain(`"nom": "${interdit}"`);
  }

  const candidatsSecrets = [
    path.join(destination, jeu.secrets.fichier_local),
    process.env.RACKLOOM_FICHIER_SECRETS_DEMONSTRATION ?? "",
  ].filter(Boolean);
  const fichierSecrets = candidatsSecrets.find((chemin) => fs.existsSync(chemin));
  expect(
    fichierSecrets,
    "la préparation doit publier les secrets de démonstration hors Git",
  ).toBeTruthy();
  const secrets = JSON.parse(fs.readFileSync(fichierSecrets as string, "utf8")) as SecretsLocaux;
  const secretsListe = tousLesSecrets(secrets);

  const url = exigerUrlInterface(destination);
  const reponse = await page.goto(url, { waitUntil: "domcontentloaded" });
  expect(reponse, "l'interface du worktree doit répondre").not.toBeNull();

  const secretAdmin = secretDe(secrets, jeu.compte_connexion_ca5.identifiant);
  await remplirChamp(page, ["Identifiant de connexion", "Identifiant"], jeu.compte_connexion_ca5.identifiant);
  await remplirChamp(page, ["Secret de connexion", "Secret"], secretAdmin);
  await cliquerAction(page, "Se connecter", "formulaire");
  await expect(page.getByText(libelleDuCatalogue("Connecter vCenter")).first()).toBeVisible();
  await affirmerPremiersPas(page, secretsListe);
  await affirmerEcranHonnete(page, secretsListe);
  await expect(page.getByText(secretAdmin)).toHaveCount(0);

  spawnSync("git", ["worktree", "remove", "--force", destination], {
    cwd: racineDepot,
    encoding: "utf8",
  });
});
