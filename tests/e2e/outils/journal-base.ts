import { spawnSync } from "node:child_process";
import { chargerEnvironnementWorktree, exigerValeurEnvironnement } from "./environnement.ts";
import { racineDepot } from "./racine.ts";

function executerPsql(sql: string): { code: number; sortie: string } {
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
  const sortie = `${execution.stdout ?? ""}\n${execution.stderr ?? ""}`.trim();
  if (execution.error) {
    throw new Error(`Lecture de la base de test impossible : ${execution.error.message}`);
  }
  return { code: execution.status ?? 1, sortie };
}

export function tablesJournal(): string[] {
  const lecture = executerPsql(
    "select tablename from pg_tables where schemaname = 'public' and tablename ilike '%journal%' order by tablename;",
  );
  if (lecture.code !== 0) {
    throw new Error(`Impossible de lister les tables du journal : ${lecture.sortie}`);
  }
  return lecture.sortie
    .split(/\r?\n/)
    .map((ligne) => ligne.trim())
    .filter((ligne) => ligne.length > 0);
}

export function compterEntreesJournal(): number {
  const tables = tablesJournal();
  if (tables.length === 0) {
    throw new Error("Aucune table de journal n'est présente sur la base de test.");
  }
  let total = 0;
  for (const table of tables) {
    if (!/^[a-z_][a-z0-9_]*$/.test(table)) {
      throw new Error(`Nom de table de journal inattendu : ${table}`);
    }
    const lecture = executerPsql(`select count(*) from ${table};`);
    if (lecture.code !== 0) {
      throw new Error(`Comptage du journal impossible : ${lecture.sortie}`);
    }
    total += Number(lecture.sortie);
  }
  return total;
}

export function tenterTruncateJournal(): { code: number; sortie: string } {
  const tables = tablesJournal();
  if (tables.length === 0) {
    throw new Error("Aucune table de journal n'est présente pour tenter le vidage.");
  }
  const liste = tables.map((table) => {
    if (!/^[a-z_][a-z0-9_]*$/.test(table)) {
      throw new Error(`Nom de table de journal inattendu : ${table}`);
    }
    return table;
  });
  return executerPsql(`truncate table ${liste.join(", ")};`);
}

export function tenterUpdateJournal(): { code: number; sortie: string } {
  const tables = tablesJournal();
  if (tables.length === 0) {
    throw new Error("Aucune table de journal n'est présente pour tenter la modification.");
  }
  if (!tables.includes("journal_entree")) {
    throw new Error("La table journal_entree est absente. La modification ne peut pas exercer l'ajout seul.");
  }
  const lecture = executerPsql(`update journal_entree set personne_nom = personne_nom;`);
  const sortie = lecture.sortie.toLowerCase();
  if (sortie.includes("does not exist") || sortie.includes("n'existe pas")) {
    throw new Error(
      `La sonde d'UPDATE a visé une colonne absente. Un échec de colonne n'est pas une preuve d'ajout seul : ${lecture.sortie}`,
    );
  }
  return lecture;
}

export function tenterDeleteJournal(): { code: number; sortie: string } {
  const tables = tablesJournal();
  if (tables.length === 0) {
    throw new Error("Aucune table de journal n'est présente pour tenter l'effacement.");
  }
  const table = tables[0];
  if (!/^[a-z_][a-z0-9_]*$/.test(table)) {
    throw new Error(`Nom de table de journal inattendu : ${table}`);
  }
  return executerPsql(`delete from ${table};`);
}
