import { randomUUID } from "node:crypto";
import { spawnSync } from "node:child_process";
import { chargerEnvironnementWorktree, exigerValeurEnvironnement } from "./environnement.ts";
import { chargerJeuMembreProjetFixture } from "./jeux.ts";
import { racineDepot } from "./racine.ts";

function litteralSql(valeur: string): string {
  return `'${valeur.replace(/'/g, "''")}'`;
}

function executerPsql(sql: string): string {
  const env = chargerEnvironnementWorktree();
  const port = exigerValeurEnvironnement(env, "RACKLOOM_PG_PORT");
  const base = exigerValeurEnvironnement(env, "RACKLOOM_PG_DB");
  const motDePasse = exigerValeurEnvironnement(env, "RACKLOOM_PG_PASSWORD");
  const execution = spawnSync(
    "psql",
    ["-h", "127.0.0.1", "-p", port, "-U", "rackloom", "-d", base, "-v", "ON_ERROR_STOP=1", "-t", "-A", "-c", sql],
    {
      cwd: racineDepot,
      encoding: "utf8",
      env: { ...process.env, PGPASSWORD: motDePasse },
      timeout: 15_000,
    },
  );
  if (execution.error) {
    throw new Error(`Fixture de rôle de projet impossible : ${execution.error.message}`);
  }
  if (execution.status !== 0) {
    const motif = `${execution.stderr ?? ""}\n${execution.stdout ?? ""}`.trim() || "échec silencieux";
    throw new Error(`Fixture de rôle de projet refusée par la base de test : ${motif}`);
  }
  return (execution.stdout ?? "").trim();
}

export function attribuerRoleProjetFixture(identifiant: string): void {
  const jeu = chargerJeuMembreProjetFixture();
  if (identifiant !== jeu.personne.identifiant) {
    throw new Error("La fixture de rôle de projet n'accepte que l'identité du jeu de test.");
  }
  if (!identifiant.endsWith(".demo.invalid")) {
    throw new Error(`Identité hors *.demo.invalid : ${identifiant}`);
  }

  const projetsInterdits = executerPsql(
    "select projet_nom from role_projet where projet_nom in ('Finance', 'Paie');",
  );
  if (projetsInterdits) {
    throw new Error("Un projet Finance ou Paie est déjà présent. I01 n'en crée aucun.");
  }

  const personneId = executerPsql(
    `select id from personne where identifiant = ${litteralSql(identifiant)} and etat = 'actif';`,
  );
  if (!personneId) {
    throw new Error(`Compte de fixture introuvable : ${identifiant}.`);
  }

  const rolesGlobaux = executerPsql(
    `select count(*) from role_global where personne_id = ${litteralSql(personneId)} and retire_le is null;`,
  );
  if (rolesGlobaux !== "0") {
    throw new Error("La fixture de membre de projet n'attribue aucun rôle global.");
  }

  executerPsql(
    `insert into role_projet (id, personne_id, projet_nom, role, attribue_le, retire_le)
     values (
       ${litteralSql(randomUUID())},
       ${litteralSql(personneId)},
       ${litteralSql(jeu.role_projet.projet_nom)},
       ${litteralSql(jeu.role_projet.role)},
       now(),
       null
     );`,
  );

  const attribues = executerPsql(
    `select count(*) from role_projet
     where personne_id = ${litteralSql(personneId)}
       and role = ${litteralSql(jeu.role_projet.role)}
       and projet_nom = ${litteralSql(jeu.role_projet.projet_nom)}
       and retire_le is null;`,
  );
  if (attribues !== "1") {
    throw new Error("La fixture n'a pas attribué le rôle de projet sur l'appliance de test.");
  }

  const visiblesInterdits = executerPsql(
    "select count(*) from role_projet where projet_nom in ('Finance', 'Paie') and retire_le is null;",
  );
  if (visiblesInterdits !== "0") {
    throw new Error("La fixture a créé un projet Finance ou Paie, interdit en I01.");
  }
}
