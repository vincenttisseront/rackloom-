import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { racineDepot } from "./racine.ts";

const SCRIPT = "compose/remettre-appliance-neuve.sh";

export function remettreApplianceNeuve(racine = racineDepot): void {
  const script = path.join(racine, SCRIPT);
  if (!fs.existsSync(script)) {
    throw new Error(
      `Remise à l'état neuf impossible : le script ${SCRIPT} est absent. Motif lisible exigé, le test échoue.`,
    );
  }

  const execution = spawnSync("bash", [script], {
    cwd: racine,
    encoding: "utf8",
    env: { ...process.env, RACKLOOM_WORKTREE: racine },
    timeout: 90_000,
  });

  const sortie = `${execution.stdout ?? ""}\n${execution.stderr ?? ""}`.trim();
  const motif = sortie.length > 0 ? sortie : "échec silencieux de la remise à l'état neuf";

  if (execution.error) {
    throw new Error(`Remise à l'état neuf en échec : ${execution.error.message}. ${motif}`);
  }
  if (execution.status !== 0) {
    throw new Error(`Remise à l'état neuf en échec : ${motif}`);
  }
}
