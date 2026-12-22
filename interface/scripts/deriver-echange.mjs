#!/usr/bin/env node
/**
 * Dérive les types et la carte d'opérations depuis contrat/echange/.
 * Tant que le schéma n'est pas publié, écrit une enveloppe minimale
 * alignée sur le contrat I01, sans table de libellés.
 */
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ici = dirname(fileURLToPath(import.meta.url));
const racineInterface = resolve(ici, "..");
const racineDepot = resolve(racineInterface, "..");
const dossierEchange = join(racineDepot, "contrat", "echange");
const dossierLibelles = join(racineDepot, "contrat", "libelles");
const sortie = join(racineInterface, "src", "echange");

mkdirSync(sortie, { recursive: true });

function listerJson(dossier) {
  if (!existsSync(dossier)) return [];
  return readdirSync(dossier)
    .filter((nom) => nom.endsWith(".json"))
    .map((nom) => join(dossier, nom));
}

function chargerJson(chemin) {
  return JSON.parse(readFileSync(chemin, "utf8"));
}

function trouverOpenApi() {
  const candidats = [
    join(dossierEchange, "openapi.json"),
    join(dossierEchange, "schema.json"),
    ...listerJson(dossierEchange),
  ];
  for (const chemin of candidats) {
    if (!existsSync(chemin)) continue;
    const doc = chargerJson(chemin);
    if (doc && (doc.openapi || doc.swagger || doc.paths || doc.components)) {
      return { chemin, doc };
    }
  }
  return null;
}

function typeDepuisSchema(schema, schemas, vus = new Set()) {
  if (!schema) return "unknown";
  if (schema.$ref) {
    const nom = schema.$ref.split("/").pop();
    return nom ?? "unknown";
  }
  if (schema.enum) {
    return schema.enum.map((v) => JSON.stringify(v)).join(" | ");
  }
  if (schema.anyOf || schema.oneOf) {
    return (schema.anyOf || schema.oneOf)
      .map((s) => typeDepuisSchema(s, schemas, vus))
      .join(" | ");
  }
  if (schema.type === "array") {
    return `Array<${typeDepuisSchema(schema.items, schemas, vus)}>`;
  }
  if (schema.type === "object" || schema.properties) {
    const props = schema.properties ?? {};
    const requis = new Set(schema.required ?? []);
    const lignes = Object.entries(props).map(([cle, val]) => {
      const opt = requis.has(cle) ? "" : "?";
      return `  ${JSON.stringify(cle)}${opt}: ${typeDepuisSchema(val, schemas, vus)};`;
    });
    if (schema.additionalProperties && typeof schema.additionalProperties === "object") {
      lignes.push(
        `  [cle: string]: ${typeDepuisSchema(schema.additionalProperties, schemas, vus)};`,
      );
    }
    return `{\n${lignes.join("\n")}\n}`;
  }
  if (schema.type === "integer" || schema.type === "number") return "number";
  if (schema.type === "boolean") return "boolean";
  if (schema.type === "string") return "string";
  if (schema.type === "null") return "null";
  return "unknown";
}

function genererDepuisOpenApi(doc) {
  const schemas = doc.components?.schemas ?? {};
  const types = [];
  types.push("/* Généré depuis contrat/echange/. Ne pas éditer. */");
  types.push("");
  for (const [nom, schema] of Object.entries(schemas)) {
    types.push(`export type ${nom} = ${typeDepuisSchema(schema, schemas)};`);
    types.push("");
  }
  const operations = [];
  operations.push("/* Généré depuis contrat/echange/. Ne pas éditer. */");
  operations.push("export type OperationEchange = {");
  operations.push("  methode: string;");
  operations.push("  chemin: string;");
  operations.push("};");
  operations.push("export const operations: Record<string, OperationEchange> = {");
  for (const [chemin, methodes] of Object.entries(doc.paths ?? {})) {
    for (const [methode, op] of Object.entries(methodes ?? {})) {
      if (!op || typeof op !== "object") continue;
      const id = `${op.operationId || "operation"}_${methode}_${chemin}`.replace(/[^a-zA-Z0-9_]/g, "_");
      operations.push(
        `  ${JSON.stringify(id)}: { methode: ${JSON.stringify(methode.toUpperCase())}, chemin: ${JSON.stringify(chemin)} },`,
      );
    }
  }
  operations.push("};");
  operations.push("");
  return { types: types.join("\n"), operations: operations.join("\n") };
}

function enveloppeMinimale() {
  return `/* Enveloppe dérivée du contrat I01, en attendant contrat/echange/. */
export type ActionOfferte = {
  cle?: string;
  identifiant?: string;
  libelle: string;
  exige_preuve_identite?: boolean;
  destination?: string;
};

export type ChampSaisie = {
  nom: string;
  libelle: string;
  valeur?: string;
  origine?: string;
  origine_libelle?: string;
  origine_si_saisie_libelle?: string;
  secret?: boolean;
  obligatoire?: boolean;
};

export type CapaciteIndisponible = {
  identifiant: string;
  libelle: string;
  niveau_libelle: string;
};

export type Bandeau = {
  visible: boolean;
  libelle: string;
};

export type ObjetVisible = {
  identite_lisible: string;
  etat: string;
  libelle: string;
  qui_doit_agir: string;
  action_suivante: string;
  actions_offertes: ActionOfferte[];
  niveau_de_preuve?: string;
  niveau_de_preuve_libelle?: string;
  niveau_preuve?: string;
  badge_simule?: { visible: boolean; libelle: string } | null;
  bandeau?: Bandeau | null;
  navigation?: ActionOfferte[];
};

export type ErreurLisible = {
  motif: string;
  qui_doit_agir: string;
  action_suivante: string;
};

export type EtapePremiersPas = {
  identite_lisible?: string;
  libelle: string;
  niveau?: string;
  niveau_libelle?: string;
  obligatoire: boolean;
  mention?: string;
  capacite?: string;
  faite?: boolean;
  actions_offertes?: ActionOfferte[];
  capacites?: CapaciteIndisponible[];
};

export type RoleVisible = {
  libelle: string;
  portee?: string;
};

export type CompteVisible = ObjetVisible & {
  nom_affiche: string;
  identifiant?: string;
  identifiant_connexion?: string;
  roles?: RoleVisible[];
  roles_libelles?: string[];
  reference: string;
};

export type EntreeJournal = ObjetVisible & {
  date_heure: string;
  personne: string;
  action?: string;
  objet?: string;
  action_libelle?: string;
  objet_libelle?: string;
  perimetre?: string;
  perimetre_libelle?: string;
  detail?: string;
  reference: string;
};

export type ReponseAccueil = ObjetVisible & {
  destination: string;
  sso: CapaciteIndisponible;
  annuaire: CapaciteIndisponible;
  champs?: ChampSaisie[];
};

export type ReponseSession = ObjetVisible & {
  destination: string;
  personne?: {
    nom_affiche: string;
    roles_libelles: string[];
  };
  champ_preuve?: ChampSaisie;
  jeton_csrf?: string;
};

export type ReponsePremiersPas = ObjetVisible & {
  etapes: EtapePremiersPas[];
  aucun_ecran_ne_dit_prete: boolean;
};

export type ReponseComptes = ObjetVisible & {
  comptes: CompteVisible[];
  roles_projet?: {
    libelle: string;
    mention?: string;
    capacite?: string;
    capacites?: CapaciteIndisponible[];
  };
  champs_creation?: ChampSaisie[];
  champ_preuve?: ChampSaisie;
  roles_attribuables?: { identifiant: string; libelle: string }[];
};

export type ReponseJournal = ObjetVisible & {
  perimetre?: string;
  perimetre_libelle?: string;
  entrees: EntreeJournal[];
  message?: string | null;
  message_liste_vide?: string;
  filtres?: ChampSaisie[];
  projets_disponibles?: { identite_lisible: string }[];
  mention_filtre_projet?: string;
  ajout_seul?: string;
  aucun_projet?: boolean;
};

export type ReponseEcriture = ObjetVisible & {
  destination?: string;
};
`;
}

function operationsEnAttente() {
  return `/* Carte d'opérations en attendant contrat/echange/. Les chemins exacts seront dérivés du schéma. */
export type OperationEchange = {
  methode: string;
  chemin: string;
};

export const operations: Record<string, OperationEchange> = {};
`;
}

function ecrireCatalogueIndex() {
  const fichiers = listerJson(dossierLibelles);
  const index = {
    present: fichiers.length > 0,
    fichiers: fichiers.map((f) => f.replace(racineDepot + "/", "")),
  };
  writeFileSync(join(sortie, "catalogue-present.json"), JSON.stringify(index, null, 2));
}

const openapi = trouverOpenApi();
if (openapi) {
  const genere = genererDepuisOpenApi(openapi.doc);
  writeFileSync(join(sortie, "types.gen.ts"), genere.types);
  writeFileSync(join(sortie, "operations.gen.ts"), genere.operations);
  writeFileSync(
    join(sortie, "source-schema.json"),
    JSON.stringify({ source: openapi.chemin, derive: true }, null, 2),
  );
} else {
  writeFileSync(join(sortie, "types.gen.ts"), enveloppeMinimale());
  writeFileSync(join(sortie, "operations.gen.ts"), operationsEnAttente());
  writeFileSync(
    join(sortie, "source-schema.json"),
    JSON.stringify({ source: null, derive: false, attente: "contrat/echange/" }, null, 2),
  );
}

ecrireCatalogueIndex();
console.log(
  openapi
    ? `Types dérivés depuis ${openapi.chemin}`
    : "Schéma absent : enveloppe minimale écrite, consommation de contrat/echange/ prête.",
);
