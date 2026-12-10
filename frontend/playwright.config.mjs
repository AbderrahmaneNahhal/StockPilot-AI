import { defineConfig } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

if (!process.env.STOCKPILOT_E2E_CONFIG)
  throw new Error("Exécuter scripts/run_e2e.py pour garantir une base isolée.");
const config = JSON.parse(
  fs.readFileSync(process.env.STOCKPILOT_E2E_CONFIG, "utf8"),
);
if (
  !config.database?.startsWith("stockpilot_e2e_") ||
  !config.database.endsWith("_test")
)
  throw new Error("Base E2E refusée.");
export default defineConfig({
  testDir: "./e2e",
  testMatch: config.documents ? (config.catalog_retrieval
    ? ["**/documents.playwright.mjs", "**/retrieval.playwright.mjs"] : "**/documents.playwright.mjs") : "**/*.e2e.mjs",
  timeout: 90000,
  expect: { timeout: 12000 },
  workers: 1,
  fullyParallel: false,
  retries: 0,
  reporter: [
    ["line"],
    [
      "json",
      { outputFile: path.join(config.run_dir, "playwright-results.json") },
    ],
  ],
  outputDir: path.join(config.run_dir, "test-results"),
  use: {
    baseURL: config.base_url,
    browserName: "chromium",
    headless: true,
    actionTimeout: 12000,
    navigationTimeout: 30000,
    viewport: { width: 1920, height: 1080 },
    locale: "fr-FR",
    trace: "off",
    video: "off",
    screenshot: "only-on-failure",
    acceptDownloads: true,
  },
});
