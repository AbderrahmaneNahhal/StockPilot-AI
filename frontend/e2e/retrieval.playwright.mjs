import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const config = JSON.parse(fs.readFileSync(process.env.STOCKPILOT_E2E_CONFIG, "utf8"));

test("Recherche catalogue arabe avec E5 et ouverture de la fiche", async ({ page }) => {
  await page.goto("/#products");
  await page.getByLabel("Identifiant", { exact: true }).fill(config.accounts.ADMIN.username);
  await page.getByLabel("Mot de passe", { exact: true }).fill(config.accounts.ADMIN.password);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Catalogue produits" })).toBeVisible();
  await page.getByRole("button", { name: "Recherche intelligente", exact: true }).click();
  const region = page.getByRole("region", { name: "Recherche intelligente de produits" });
  await region.getByRole("textbox", { name: "Désignation multilingue" }).fill("مقص مكتب 21 cm");
  await region.getByRole("button", { name: "Trouver les candidats" }).click();
  await expect(region.getByText("Recherche sémantique", { exact: true }).first()).toBeVisible();
  const sku = region.getByRole("button", { name: "QA2B-SCISL", exact: true });
  await expect(sku).toBeVisible();
  fs.mkdirSync(config.capture_dir, { recursive: true });
  await page.screenshot({ path: path.join(config.capture_dir, "2b-catalogue-multilingue.png"), animations: "disabled" });
  await sku.click();
  await expect(page.getByRole("heading", { name: "Ciseaux de bureau 21 cm" })).toBeVisible();
});
