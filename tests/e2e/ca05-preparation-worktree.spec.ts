import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { chargerJeuDemonstration } from "./outils/jeux.ts";
import {
  affirmerEcranConnexion,
  affirmerPremiersPas,
  seConnecter,
} from "./outils/parcours.ts";
import { dossierE2e, racineDepot } from "./outils/racine.ts";
import { secretDe, tousLesSecrets, type SecretsLocaux } from "./outils/secrets.ts";
import { affirmerEcranHonnete } from "./outils/honnetete.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { retirerWorktreeCa5, urlInterfaceDuWorktree } from "./outils/worktree-ca5.ts";

enregistrerGardesI01();

let destinationCa5: string | undefined;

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

test.afterEach(() => {
  if (destinationCa5) {
    retirerWorktreeCa5(destinationCa5);
    destinationCa5 = undefined;
  }
});

test("CA5 — un nouveau worktree se prépare sans intervention manuelle", async ({ page }) => {
  const jeu = chargerJeuDemonstration();

  const destination = path.join(os.tmpdir(), `rackloom-ca5-${Date.now()}`);
  destinationCa5 = destination;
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
  const dossierPreuve = path.join(dossierE2e, "test-results");
  fs.mkdirSync(dossierPreuve, { recursive: true });
  const preuvePreparation = {
    commandes,
    code: codePreparation,
    destination,
    fichier_secrets_hors_git: null as string | null,
    url_interface: null as string | null,
  };
  fs.writeFileSync(path.join(dossierPreuve, "ca5-preparation.log"), `${sortiePreparation}\n`);
  fs.writeFileSync(
    path.join(dossierPreuve, "ca5-preuve.json"),
    `${JSON.stringify(preuvePreparation, null, 2)}\n`,
  );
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

  const fichierSecrets = path.join(destination, jeu.secrets.fichier_local);
  expect(
    fs.existsSync(fichierSecrets),
    "la préparation doit publier les secrets de démonstration hors Git, dans ce worktree",
  ).toBeTruthy();
  const secrets = JSON.parse(fs.readFileSync(fichierSecrets, "utf8")) as SecretsLocaux;
  const secretsListe = tousLesSecrets(secrets);

  const url = urlInterfaceDuWorktree(destination);
  preuvePreparation.fichier_secrets_hors_git = fichierSecrets;
  preuvePreparation.url_interface = url;
  fs.writeFileSync(
    path.join(dossierPreuve, "ca5-preuve.json"),
    `${JSON.stringify(preuvePreparation, null, 2)}\n`,
  );
  const suiviGit = spawnSync("git", ["check-ignore", "-q", jeu.secrets.fichier_local], {
    cwd: destination,
    encoding: "utf8",
  });
  expect(
    suiviGit.status,
    "le fichier de secrets de démonstration reste hors Git",
  ).toBe(0);
  const reponse = await page.goto(url, { waitUntil: "domcontentloaded" });
  expect(reponse, "l'interface du worktree doit répondre").not.toBeNull();
  await affirmerEcranConnexion(page, secretsListe);

  const secretAdmin = secretDe(secrets, jeu.compte_connexion_ca5.identifiant);
  await seConnecter(page, jeu.compte_connexion_ca5.identifiant, secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Connecter vCenter")).first()).toBeVisible();
  await affirmerPremiersPas(page, secretsListe);
  await affirmerEcranHonnete(page, secretsListe);
  await expect(page.getByText(secretAdmin)).toHaveCount(0);
});
