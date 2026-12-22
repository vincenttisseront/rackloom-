import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { chargerEnvironnementWorktree } from "./environnement.ts";
import { dossierE2e, racineDepot } from "./racine.ts";

export type TentativeAjoutJournal = {
  champ: string;
  refuse: boolean;
  motif: string;
};

export type ResultatSondeAjoutJournal = {
  compteAvant: number;
  compteApres: number;
  tentatives: TentativeAjoutJournal[];
  sortie: string;
};

function pythonServeur(): string {
  const candidat = path.join(racineDepot, "serveur/.venv/bin/python");
  if (fs.existsSync(candidat)) {
    return candidat;
  }
  throw new Error("Le Python du serveur est absent. La sonde d'ajout au journal ne peut pas appeler rackloom.journal.ajouter.");
}

export function tenterAjoutJournalAvecSecret(secrets: string[]): ResultatSondeAjoutJournal {
  if (secrets.length === 0 || secrets.some((secret) => !secret.trim())) {
    throw new Error("La sonde d'ajout au journal exige une valeur secrète de test déjà connue.");
  }
  const script = path.join(dossierE2e, "outils/sonde-ajout-journal.py");
  if (!fs.existsSync(script)) {
    throw new Error("La sonde d'ajout au journal est absente.");
  }
  const env = chargerEnvironnementWorktree();
  const pythonPath = [
    path.join(racineDepot, "serveur/src"),
    path.join(racineDepot, "integrations/src"),
    env.PYTHONPATH,
  ]
    .filter((valeur) => Boolean(valeur && valeur.trim()))
    .join(":");
  const execution = spawnSync(pythonServeur(), [script], {
    cwd: racineDepot,
    encoding: "utf8",
    input: JSON.stringify({ secrets }),
    env: {
      ...process.env,
      ...env,
      PYTHONPATH: pythonPath,
    },
    timeout: 30_000,
  });
  const sortie = `${execution.stdout ?? ""}\n${execution.stderr ?? ""}`.trim();
  for (const secret of secrets) {
    if (sortie.includes(secret)) {
      throw new Error("La sonde d'ajout au journal a renvoyé une valeur secrète. Le test échoue.");
    }
  }
  if (execution.error) {
    throw new Error(`Sonde d'ajout au journal impossible : ${execution.error.message}`);
  }
  if (execution.status !== 0) {
    throw new Error(`Sonde d'ajout au journal en échec : ${sortie || "échec silencieux"}`);
  }
  const ligne = (execution.stdout ?? "")
    .split(/\r?\n/)
    .map((element) => element.trim())
    .filter((element) => element.startsWith("{"))
    .at(-1);
  if (!ligne) {
    throw new Error(`Sonde d'ajout au journal sans résultat lisible : ${sortie}`);
  }
  let parse: unknown;
  try {
    parse = JSON.parse(ligne) as unknown;
  } catch {
    throw new Error(`Sonde d'ajout au journal non JSON : ${sortie}`);
  }
  if (!parse || typeof parse !== "object" || Array.isArray(parse)) {
    throw new Error("Sonde d'ajout au journal : résultat illisible.");
  }
  const corps = parse as Record<string, unknown>;
  if (!Array.isArray(corps.tentatives) || corps.tentatives.length === 0) {
    throw new Error("Sonde d'ajout au journal : aucune tentative n'a été exercée.");
  }
  const tentatives = corps.tentatives.map((element) => {
    if (!element || typeof element !== "object" || Array.isArray(element)) {
      throw new Error("Sonde d'ajout au journal : tentative illisible.");
    }
    const objet = element as Record<string, unknown>;
    const resultat = objet.resultat;
    if (!resultat || typeof resultat !== "object" || Array.isArray(resultat)) {
      throw new Error("Sonde d'ajout au journal : résultat de tentative illisible.");
    }
    const detail = resultat as Record<string, unknown>;
    return {
      champ: String(objet.champ ?? ""),
      refuse: detail.refuse === true,
      motif: typeof detail.motif === "string" ? detail.motif : "",
    };
  });
  return {
    compteAvant: Number(corps.compte_avant),
    compteApres: Number(corps.compte_apres),
    tentatives,
    sortie,
  };
}
