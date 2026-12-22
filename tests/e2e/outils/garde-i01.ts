import { test } from "@playwright/test";
import { exigerLibellesSpecPresents } from "./catalogue.ts";
import { deriverTypes } from "./deriver-types.ts";
import { chargerSchemaEchange, exigerTypesDerives } from "./schema.ts";

export function enregistrerGardesI01(): void {
  test.beforeEach(() => {
    deriverTypes();
    chargerSchemaEchange();
    exigerTypesDerives();
    exigerLibellesSpecPresents();
  });
}
