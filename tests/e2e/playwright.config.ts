import { defineConfig } from "@playwright/test";
import { urlInterfaceSiPresente } from "./outils/url.ts";

const url = urlInterfaceSiPresente();

export default defineConfig({
  testDir: ".",
  testMatch: /(ca\d{2}|i01b-ca\d{2})-.*\.spec\.ts/,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  reporter: [["list"]],
  globalSetup: "./outils/preparation-globale.ts",
  use: {
    baseURL: url ?? "http://interface-absente.demo.invalid",
    trace: "off",
    screenshot: "off",
    video: "off",
    locale: "fr-FR",
  },
});
