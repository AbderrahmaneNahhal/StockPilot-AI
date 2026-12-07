import { mkdir, readFile } from "node:fs/promises";
import path from "node:path";
import { chromium, expect } from "@playwright/test";

const [accessPath, destination, origin = "http://127.0.0.1:55172"] = process.argv.slice(2);
if (!accessPath || !destination || !/^http:\/\/127\.0\.0\.1:\d+$/.test(origin))
  throw new Error("Indiquer les accès locaux, le dossier des captures et le port de recette.");
const access = JSON.parse(await readFile(accessPath, "utf8"));
if (access.username !== "recette_phase22") throw new Error("Compte de recette requis.");
await mkdir(destination, { recursive: true });

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1480, height: 900 }, locale: "fr-FR" });
  await page.goto(origin + "/#products");
  await page.getByLabel("Identifiant").fill(access.username);
  await page.getByPlaceholder("Votre mot de passe").fill(access.password);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByRole("heading", { name: "Catalogue produits" })).toBeVisible();
  const rows = page.locator("tbody tr");
  const sort = page.locator("select").filter({ has: page.locator('option[value="name_desc"]') });
  await expect(rows).toHaveCount(20);
  await expect(rows.first()).toContainText(/cahier/i);
  await expect(page.getByText("23 résultats · Page 1 sur 2")).toBeVisible();
  await page.screenshot({ path: path.join(destination, "01-nom-asc-page-1.png"), fullPage: true });

  await page.getByRole("button", { name: "Suivant" }).click();
  await expect(rows).toHaveCount(3);
  await expect(rows.last()).toContainText("دفتر مربع");
  await expect(page.getByText("23 résultats · Page 2 sur 2")).toBeVisible();
  await page.screenshot({ path: path.join(destination, "02-nom-asc-page-2.png"), fullPage: true });

  await sort.selectOption("name_desc");
  await expect(rows).toHaveCount(20);
  await expect(rows.first()).toContainText("دفتر مربع");
  await expect(page.getByText("23 résultats · Page 1 sur 2")).toBeVisible();
  await page.screenshot({ path: path.join(destination, "03-nom-desc.png"), fullPage: true });

  await sort.selectOption("sku_desc");
  await expect(rows.first()).toContainText("REC_A5");
  await page.screenshot({ path: path.join(destination, "04-sku-desc.png"), fullPage: true });
} finally {
  await browser.close();
}
