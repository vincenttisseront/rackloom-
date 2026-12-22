export type CatalogueLibelles = Record<string, string>;

export function texteDepuisReponse(valeur: string | undefined | null): string {
  return typeof valeur === "string" ? valeur : "";
}
