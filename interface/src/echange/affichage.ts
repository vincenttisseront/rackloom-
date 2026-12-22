/** Affiche uniquement ce que le serveur a déjà nommé. Aucun code n'est traduit. */
export function texteVisible(valeur: string | undefined | null, repliCatalogue?: string): string {
  if (typeof valeur === "string" && valeur.trim().length > 0) return valeur;
  if (repliCatalogue && repliCatalogue.trim().length > 0) return repliCatalogue;
  return "";
}

const MOTIFS_CODE = [
  /\bI0\d\b/,
  /\bCA\d+\b/,
  /\bADR-?\d+/i,
  /\bjob\b/i,
  /\bE\d{1,2}\b/,
  /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/i,
];

export function contientCodeInterne(texte: string): boolean {
  return MOTIFS_CODE.some((motif) => motif.test(texte));
}
