import type { ActionOfferte } from "./types";

const CLES_PREUVE = new Set([
  "retirer_compte",
  "attribuer_role",
  "retirer_role",
  "activer_demonstration",
  "desactiver_demonstration",
]);

const CLES_SESSION_NAVIGATION = new Set([
  "se_deconnecter",
  "ouvrir_premiers_pas",
  "ouvrir_projets",
  "consulter_journal",
  "activer_demonstration",
  "desactiver_demonstration",
]);

export function cleAction(action: ActionOfferte): string {
  return action.cle ?? action.identifiant ?? "";
}

export function exigePreuve(action: ActionOfferte): boolean {
  return Boolean(action.exige_preuve_identite) || CLES_PREUVE.has(cleAction(action));
}

export function estActionSessionNavigation(action: ActionOfferte): boolean {
  return CLES_SESSION_NAVIGATION.has(cleAction(action));
}

export function actionsUniques(actions: ActionOfferte[] | undefined): ActionOfferte[] {
  const vues = new Set<string>();
  const resultat: ActionOfferte[] = [];
  for (const action of actions ?? []) {
    const cle = cleAction(action);
    if (!cle || vues.has(cle)) continue;
    vues.add(cle);
    resultat.push(action);
  }
  return resultat;
}

export function actionsSessionNavigation(actions: ActionOfferte[] | undefined): ActionOfferte[] {
  return actionsUniques(actions).filter(estActionSessionNavigation);
}

export function actionsObjet(actions: ActionOfferte[] | undefined): ActionOfferte[] {
  return actionsUniques(actions).filter((action) => !estActionSessionNavigation(action));
}

export function actionsEntete(
  actions: ActionOfferte[] | undefined,
  _ecranCourant?: string,
  masquerCle?: string,
): ActionOfferte[] {
  return actionsSessionNavigation(actions).filter((action) => {
    const cle = cleAction(action);
    return !masquerCle || cle !== masquerCle;
  });
}

export function actionFiltreJournal(actions: ActionOfferte[] | undefined): ActionOfferte | undefined {
  return actionsUniques(actions).find((action) => cleAction(action) === "filtrer");
}

const CLES_JOURNAL_DEJA_RENDUES = new Set(["filtrer", "voir_detail"]);

export function actionsObjetJournal(actions: ActionOfferte[] | undefined): ActionOfferte[] {
  return actionsObjet(actions).filter((action) => !CLES_JOURNAL_DEJA_RENDUES.has(cleAction(action)));
}
