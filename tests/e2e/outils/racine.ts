import path from "node:path";
import { fileURLToPath } from "node:url";

const ici = path.dirname(fileURLToPath(import.meta.url));

export const racineDepot = path.resolve(ici, "../../..");
export const dossierE2e = path.resolve(ici, "..");
export const dossierJeux = path.join(racineDepot, "tests/jeux");
export const dossierLibelles = path.join(racineDepot, "contrat/libelles");
export const dossierEchange = path.join(racineDepot, "contrat/echange");
export const dossierTypesDerives = path.join(dossierE2e, "generated");
