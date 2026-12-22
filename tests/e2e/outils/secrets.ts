import { randomBytes } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { racineDepot } from "./racine.ts";

export type SecretsLocaux = Record<string, string>;

function secretAleatoire(): string {
  return `T-${randomBytes(18).toString("base64url")}-9a`;
}

export function chargerOuGenererSecrets(
  fichierRelatif: string,
  identifiants: string[],
): SecretsLocaux {
  const chemin = path.join(racineDepot, fichierRelatif);
  fs.mkdirSync(path.dirname(chemin), { recursive: true });
  let existants: SecretsLocaux = {};
  if (fs.existsSync(chemin)) {
    existants = JSON.parse(fs.readFileSync(chemin, "utf8")) as SecretsLocaux;
  }
  const secrets: SecretsLocaux = { ...existants };
  let modifies = false;
  for (const identifiant of identifiants) {
    if (!secrets[identifiant]) {
      secrets[identifiant] = secretAleatoire();
      modifies = true;
    }
  }
  if (modifies || !fs.existsSync(chemin)) {
    fs.writeFileSync(chemin, `${JSON.stringify(secrets, null, 2)}\n`, { mode: 0o600 });
  }
  return secrets;
}

export function secretDe(secrets: SecretsLocaux, identifiant: string): string {
  const secret = secrets[identifiant];
  if (!secret) {
    throw new Error(`Secret de test local absent pour ${identifiant}.`);
  }
  return secret;
}

export function tousLesSecrets(secrets: SecretsLocaux): string[] {
  return Object.values(secrets);
}
