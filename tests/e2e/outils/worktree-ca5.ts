import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { racineDepot } from "./racine.ts";

function dockerCompose(args: string[], cwd: string): void {
  const dockerOk = spawnSync("docker", ["info"], { encoding: "utf8" }).status === 0;
  if (dockerOk) {
    spawnSync("docker", ["compose", ...args], { cwd, encoding: "utf8" });
    return;
  }
  spawnSync("sudo", ["docker", "compose", ...args], { cwd, encoding: "utf8" });
}

function pidAppartientAuWorktree(pid: string, destination: string): boolean {
  try {
    const cwd = fs.readlinkSync(`/proc/${pid}/cwd`);
    const cmd = fs.readFileSync(`/proc/${pid}/cmdline`, "utf8");
    return cwd === destination || cwd.startsWith(`${destination}/`) || cmd.includes(destination);
  } catch {
    return false;
  }
}

function arreterPid(pid: string, destination: string): void {
  if (!pid || !pidAppartientAuWorktree(pid, destination)) {
    return;
  }
  spawnSync("pkill", ["-P", pid], { encoding: "utf8" });
  spawnSync("kill", [pid], { encoding: "utf8" });
  spawnSync("sleep", ["1"], { encoding: "utf8" });
  try {
    process.kill(Number(pid), 0);
    spawnSync("pkill", ["-9", "-P", pid], { encoding: "utf8" });
    spawnSync("kill", ["-9", pid], { encoding: "utf8" });
  } catch {
    // Le processus du worktree temporaire est déjà arrêté.
  }
}

export function urlInterfaceDuWorktree(destination: string): string {
  const fichiers = [
    path.join(destination, "tests/jeux/.local/environnement-worktree.env"),
    path.join(destination, ".env"),
  ];
  for (const fichier of fichiers) {
    if (!fs.existsSync(fichier)) {
      continue;
    }
    for (const ligne of fs.readFileSync(fichier, "utf8").split(/\r?\n/)) {
      const nette = ligne.trim();
      if (nette.startsWith("RACKLOOM_INTERFACE_URL=")) {
        const url = nette.slice("RACKLOOM_INTERFACE_URL=".length).trim();
        if (url) {
          return url;
        }
      }
    }
  }
  throw new Error(
    "URL de l'interface du worktree absente. La préparation doit publier RACKLOOM_INTERFACE_URL.",
  );
}

export function retirerWorktreeCa5(destination: string): void {
  const resolue = path.resolve(destination);
  const temporaire = path.resolve(os.tmpdir());
  if (!resolue.startsWith(`${temporaire}${path.sep}rackloom-ca5-`)) {
    return;
  }
  if (resolue === path.resolve(racineDepot)) {
    return;
  }

  const etat = path.join(resolue, ".rackloom-worktree");
  for (const nom of ["pid-serveur", "pid-interface"]) {
    const fichier = path.join(etat, nom);
    if (!fs.existsSync(fichier)) {
      continue;
    }
    arreterPid(fs.readFileSync(fichier, "utf8").trim(), resolue);
  }

  const envFichier = path.join(resolue, ".env");
  const composeFichier = path.join(resolue, "compose/compose.yaml");
  if (fs.existsSync(envFichier) && fs.existsSync(composeFichier)) {
    dockerCompose(
      ["-f", composeFichier, "--env-file", envFichier, "down", "--volumes", "--remove-orphans"],
      resolue,
    );
  }

  spawnSync("git", ["worktree", "remove", "--force", resolue], {
    cwd: racineDepot,
    encoding: "utf8",
  });
  if (fs.existsSync(resolue)) {
    fs.rmSync(resolue, { recursive: true, force: true });
    spawnSync("git", ["worktree", "prune"], { cwd: racineDepot, encoding: "utf8" });
  }
}
