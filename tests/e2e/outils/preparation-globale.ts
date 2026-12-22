import { deriverTypes } from "./deriver-types.ts";
import { exigerLibellesSpecPresents } from "./catalogue.ts";
import { chargerSchemaEchange, exigerTypesDerives } from "./schema.ts";
import { chargerJeuDemonstration, chargerJeuNeuve } from "./jeux.ts";

export default async function preparationGlobale(): Promise<void> {
  chargerJeuNeuve();
  chargerJeuDemonstration();
  try {
    deriverTypes();
    chargerSchemaEchange();
    exigerTypesDerives();
  } catch {
    // Chaque test retente la dérivation et échoue s'il n'y a pas de schéma.
  }
  try {
    exigerLibellesSpecPresents();
  } catch {
    // Chaque test relit le catalogue et échoue s'il est absent.
  }
}
