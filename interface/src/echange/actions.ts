import type { ActionOfferte } from "./types";

const CLES_PREUVE = new Set([
  "retirer_compte",
  "attribuer_role",
  "retirer_role",
  "activer_demonstration",
  "desactiver_demonstration",
]);

export function cleAction(action: ActionOfferte): string {
  return action.cle ?? action.identifiant ?? "";
}

export function exigePreuve(action: ActionOfferte): boolean {
  return Boolean(action.exige_preuve_identite) || CLES_PREUVE.has(cleAction(action));
}
