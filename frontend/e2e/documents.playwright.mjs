import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const config = JSON.parse(fs.readFileSync(process.env.STOCKPILOT_E2E_CONFIG, "utf8"));
const root = path.resolve(import.meta.dirname, "../..");
const corpus = path.join(root, "ai_lab/datasets/synthetic/documents-v1");
const captures = config.capture_dir ?? path.join(root, "docs/phase_2a_1_captures");

async function login(page, role = "ADMIN") {
  await page.goto("/#documents");
  await page.getByLabel("Identifiant", { exact: true }).fill(config.accounts[role].username);
  await page.getByLabel("Mot de passe", { exact: true }).fill(config.accounts[role].password);
  const response = page.waitForResponse((reply) => reply.url().endsWith("/auth/login") && reply.request().method() === "POST");
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  const result = await response;
  expect(result.status()).toBe(200);
  await expect(page.getByLabel("Menu du profil", { exact: true })).toBeVisible();
  return (await result.json()).access_token;
}

function fixture(name, tag, directory = corpus) {
  const binary = fs.readFileSync(path.join(directory, name));
  const suffix = path.extname(name);
  const marker = Buffer.from(`StockPilot recette ${tag}-${Date.now()}`);
  return {
    name,
    mimeType: suffix === ".pdf" ? "application/pdf" : "image/jpeg",
    buffer: suffix === ".pdf" ? Buffer.concat([binary, Buffer.from("\n% "), marker, Buffer.from("\n")])
      : Buffer.concat([binary.subarray(0, 2), Buffer.from([0xff, 0xfe, 0, marker.length + 2]), marker, binary.subarray(2)]),
  };
}

async function importDocument(page, file) {
  await page.getByRole("button", { name: "Importer un document", exact: true }).click();
  await page.getByLabel("Fichier PDF, PNG ou JPEG").setInputFiles(file);
  const queued = page.waitForResponse((response) => response.url().endsWith("/api/v1/documents") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Importer et traiter" }).click();
  const response = await queued;
  expect(response.status(), await response.text()).toBe(202);
  const row = await response.json();
  expect(row.status).toBe("QUEUED");
  await expect(page.getByRole("heading", { name: "Informations extraites" })).toBeVisible({ timeout: 45000 });
  await expect(page.getByRole("img", { name: "Page 1 du document original" })).toBeVisible();
  return row.id;
}

async function validateDocument(page, number) {
  await page.getByLabel("Numéro du document", { exact: true }).fill(number);
  await expect(page.getByRole("button", { name: "Valider le document" })).toBeDisabled();
  const saved = page.waitForResponse((response) => response.url().endsWith("/review") && response.request().method() === "PUT");
  await page.getByRole("button", { name: "Enregistrer les corrections" }).click();
  expect((await saved).status()).toBe(200);
  await expect(page.getByRole("heading", { name: "Historique des corrections" })).toBeVisible();
  const acknowledgment = page.getByLabel("J’ai vérifié les points signalés.");
  if (await acknowledgment.count()) await acknowledgment.check();
  await page.getByRole("button", { name: "Valider le document" }).click();
  await expect(page.getByText(/Résultat documentaire validé le/)).toBeVisible();
  await expect(page.getByLabel("Numéro du document", { exact: true })).toHaveValue(number);
  await expect(page.getByLabel("Numéro du document", { exact: true })).toBeDisabled();
}

test.beforeAll(() => fs.mkdirSync(captures, { recursive: true }));

if (config.catalog_matching) {
  test("Catalogue multilingue, preuve et confirmation humaine", async ({ page }) => {
    await login(page);
    const source = path.join(root, "ai_lab/datasets/synthetic/catalog-matching-v1");
    await importDocument(page, fixture("test-fr-native.pdf", "catalog-matching", source));
    const first = page.getByRole("region", { name: "Rapprochement de la ligne 1" });
    await first.getByRole("button", { name: "Rapprocher avec le catalogue" }).click();
    await expect(first.getByRole("heading", { name: "Correspondance proposée" })).toBeVisible();
    await expect(first.getByRole("radio", { name: /QA23-N96G/ })).toBeChecked();
    if (config.catalog_retrieval) await expect(first.getByText(/Recherche sémantique|Alias rapproché par le modèle/).first()).toBeVisible();
    await first.scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(captures, "2a3-proposition-catalogue.png"), animations: "disabled" });
    await first.getByLabel("Alias validé").selectOption("supplier");
    await first.getByRole("button", { name: "Confirmer le produit" }).click();
    await expect(first.getByText(/Produit confirmé/)).toBeVisible();
    await page.reload();
    await expect(first.getByText(/Produit confirmé/)).toBeVisible();
    const firstLine = page.locator(".document-line").first();
    await firstLine.getByRole("button", { name: "Voir la preuve · Désignation" }).click();
    await expect(page.locator(".document-highlight")).toBeVisible();

    const ambiguous = page.locator(".document-line").filter({ has: page.locator("summary").getByText("Cahier quadrillé A4", { exact: true }) });
    await ambiguous.locator("summary").click();
    await ambiguous.getByRole("button", { name: "Rapprocher avec le catalogue" }).click();
    await expect(ambiguous.getByRole("heading", { name: "Plusieurs produits plausibles" })).toBeVisible();
    await expect(ambiguous.getByRole("button", { name: "Confirmer le produit" })).toBeDisabled();
    await ambiguous.getByRole("button", { name: "Voir la preuve · Désignation" }).click();
    await expect(page.locator(".document-proof")).toContainText("Cahier quadrillé A4");
    await ambiguous.scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(captures, "2a3-ambiguite-catalogue.png"), animations: "disabled" });
  });
}

if (config.database === "stockpilot_e2e_phase2c1_test") {
  test("États documentaires et retour au profil métier", async ({ page }) => {
    await login(page);
    const id = await importDocument(page, fixture("fictif-dev-fr-native.pdf", "phase2c1-capacites"));
    const capabilities = "**/api/v1/capabilities";
    let mode = "paused";
    await page.route(capabilities, (route) => route.fulfill({ json: { documents: mode } }));
    for (const status of ["paused", "worker_unavailable"]) {
      mode = status;
      await page.reload();
      await expect(page.getByRole("heading", { name: "Informations extraites" })).toBeVisible();
      await expect(page.getByRole("img", { name: "Page 1 du document original" })).toBeVisible();
      await page.goto("/#documents");
      await expect(page.getByRole("button", { name: "Importer un document" })).toBeDisabled();
      await page.goto(`/#documents/${id}`);
    }
    mode = "schema_unavailable";
    await page.goto("/#documents");
    await page.reload();
    await expect(page.getByRole("button", { name: "Importer un document" })).toBeDisabled();
    mode = "disabled";
    await page.reload();
    await expect(page.getByRole("heading", { name: "Accès non autorisé" })).toBeVisible();
    await expect(page.locator("aside").getByText("Documents intelligents", { exact: true })).toHaveCount(0);
    await page.goto("/#products");
    await expect(page.getByRole("heading", { name: "Catalogue produits" })).toBeVisible();
    await page.unroute(capabilities);
    await page.goto("/#documents");
    await page.reload();
    await expect(page.getByRole("button", { name: "Importer un document" })).toBeEnabled();
  });

  test("Motifs de repli et reprise manuelle sur dix cycles", async ({ page }) => {
    await login(page);
    const source = path.join(root, "ai_lab/datasets/synthetic/catalog-matching-v1");
    const id = await importDocument(page, fixture("test-fr-native.pdf", "phase2c1-repli", source));
    const match = page.getByRole("region", { name: "Rapprochement de la ligne 1" });
    const number = page.getByLabel("Numéro du document", { exact: true });
    await number.fill("FICT-CORRECTION-CONSERVEE");
    const save = page.waitForResponse((response) => response.url().endsWith("/review") && response.request().method() === "PUT");
    await page.getByRole("button", { name: "Enregistrer les corrections" }).click();
    expect((await save).status()).toBe(200);
    const endpoint = new RegExp(`/api/v1/documents/${id}/lines/0/catalog(?:\\?|$)`);
    const modes = Object.entries({
      timeout: "Délai de l’encodeur dépassé.",
      encoder_unavailable: "Encodeur indisponible.",
      saturated: "Encodeur occupé.",
      empty_index: "Index sémantique indisponible pour cette recherche.",
    });
    let fallback;
    let requests = 0;
    let nominal;
    await page.route(endpoint, async (route) => {
      requests += 1;
      if (!fallback) return route.continue();
      if (!nominal) {
        const actual = await route.fetch();
        nominal = await actual.json();
      }
      await route.fulfill({ json: { ...nominal, fallback, candidates: nominal.candidates.map(({ retrieval, ...candidate }) => candidate) } });
    });
    const button = match.getByRole("button", { name: "Relancer la recherche sémantique" });
    const first = match.getByRole("button", { name: "Rapprocher avec le catalogue" });
    const choice = match.getByRole("radio", { name: /QA23-N96G/ });
    const proof = match.getByText(/Recherche sémantique|Alias rapproché par le modèle/).first();
    const query = match.getByLabel("Rechercher un autre produit");
    for (let cycle = 0; cycle < 10; cycle += 1) {
      if (cycle) await page.reload();
      for (const [reason, message] of modes) {
        fallback = reason;
        const count = requests;
        const received = page.waitForResponse((response) => endpoint.test(response.url()));
        await (reason === modes[0][0] ? first : button).click();
        expect((await received).status()).toBe(200);
        await expect(match.getByRole("status")).toContainText(message);
        if (reason === modes[0][0]) await query.fill("choix fictif à vérifier");
        await expect(query).toHaveValue("choix fictif à vérifier");
        await expect(choice).toBeChecked();
        await expect(number).toHaveValue("FICT-CORRECTION-CONSERVEE");
        expect(requests).toBe(count + 1);
      }
      fallback = null;
      await button.click();
      await expect(proof).toBeVisible();
      await expect(query).toHaveValue("choix fictif à vérifier");
      await expect(choice).toBeChecked();
      await expect(number).toHaveValue("FICT-CORRECTION-CONSERVEE");
    }
    expect(requests).toBe(50);
  });
}

test("PDF natif, preuve, correction, validation, droits et liste", async ({ page, request }) => {
  const token = await login(page);
  await expect(page.getByRole("heading", { name: "Documents intelligents" })).toBeVisible();
  const id = await importDocument(page, fixture("fictif-dev-fr-native.pdf", "native"));
  await expect(page.getByText("Texte PDF natif")).toBeVisible();
  await expect(page.getByLabel("Numéro du document", { exact: true })).toHaveValue("FICT-0001");
  await page.getByRole("button", { name: "Voir la preuve · Numéro du document" }).click();
  await expect(page.locator(".document-highlight")).toBeVisible();
  await page.screenshot({ path: path.join(captures, "02-revue-pdf-natif.png") });
  const original = await request.get(`/api/v1/documents/${id}/original`, { headers: { Authorization: `Bearer ${token}` } });
  expect(original.headers()["content-disposition"]).toContain("attachment");
  expect((await request.get(`/api/v1/documents/${id}/original`)).status()).toBe(401);
  const manager = await request.post("/api/v1/auth/login", { data: config.accounts.STOCK_MANAGER });
  expect(manager.status()).toBe(200);
  const denied = await request.get(`/api/v1/documents/${id}/pages/1`, { headers: { Authorization: `Bearer ${(await manager.json()).access_token}` } });
  expect(denied.status()).toBe(404);
  await validateDocument(page, "FICT-0001-REVU");
  await page.reload();
  await expect(page.getByText(/Résultat documentaire validé le/)).toBeVisible();
  await page.getByRole("link", { name: "Tous les documents" }).click();
  await page.getByRole("searchbox", { name: "Rechercher" }).fill("dev-fr-native");
  await page.getByRole("combobox", { name: "Statut", exact: true }).selectOption("VALIDATED");
  await expect(page.getByRole("link", { name: /fictif-dev-fr-native.pdf/ }).first()).toBeVisible();
});

test("PDF scanné et photographié avec OCR réel et navigation mobile", async ({ page }) => {
  await login(page);
  await importDocument(page, fixture("fictif-dev-fr-scan.pdf", "scan"));
  await expect(page.getByText("OCR Tesseract · français et arabe")).toBeVisible();
  await expect(page.getByLabel("Numéro du document", { exact: true })).toHaveValue("FICT-0002");
  await page.getByRole("button", { name: "Voir la preuve · Numéro du document" }).click();
  await expect(page.locator(".document-proof")).toContainText("Score OCR minimal");
  await page.screenshot({ path: path.join(captures, "03-ocr-pdf-scanne.png") });
  await validateDocument(page, "FICT-0002-REVU");
  await page.getByRole("link", { name: "Tous les documents" }).click();
  await importDocument(page, fixture("fictif-dev-mix-photo.jpg", "photo"));
  await expect(page.getByText("OCR Tesseract · français et arabe")).toBeVisible();
  await expect(page.getByLabel("Numéro du document", { exact: true })).toHaveValue("FICT-0004");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.screenshot({ path: path.join(captures, "04-revue-photo-mobile.png"), fullPage: true, animations: "disabled" });
  await validateDocument(page, "FICT-0004-REVU");
  await page.screenshot({ path: path.join(captures, "05-validation-mobile.png"), fullPage: true, animations: "disabled" });
  await page.getByRole("link", { name: "Tous les documents" }).click();
  await page.setViewportSize({ width: 1440, height: 960 });
  await expect(page.getByRole("link", { name: /fictif-dev-mix-photo.jpg/ }).first()).toBeVisible();
  await page.screenshot({ path: path.join(captures, "01-liste-documents.png") });
});

test("PDF hybride, changement de page et conflit de révision", async ({ page, request }) => {
  const token = await login(page, "STOCK_MANAGER");
  const id = await importDocument(page, fixture("fictif-dev-fr-hybride.pdf", "hybrid"));
  await expect(page.getByText("Texte PDF natif")).toBeVisible();
  await page.getByRole("button", { name: "Page suivante" }).click();
  await expect(page.getByRole("img", { name: "Page 2 du document original" })).toBeVisible();
  await expect(page.getByText("OCR Tesseract · français et arabe")).toBeVisible();
  const headers = { Authorization: `Bearer ${token}` };
  const current = await (await request.get(`/api/v1/documents/${id}`, { headers })).json();
  const route = `/api/v1/documents/${id}/review`;
  const payload = (number) => ({ ...current.review, header: { ...current.review.header, number }, version: current.version });
  const replies = await Promise.all(["FICT-CONCURRENT-A", "FICT-CONCURRENT-B"].map((number) => request.put(route, { headers, data: payload(number) })));
  expect(replies.map((response) => response.status()).sort()).toEqual([200, 409]);
  await page.getByLabel("Numéro du document", { exact: true }).fill("FICT-LOCAL-EN-CONFLIT");
  await page.getByRole("button", { name: "Enregistrer les corrections" }).click();
  await expect(page.getByRole("alert")).toContainText("La version a changé");
  await expect(page.getByLabel("Numéro du document", { exact: true })).toHaveValue("FICT-LOCAL-EN-CONFLIT");
});

test("Le commercial ne peut pas ouvrir les documents", async ({ page }) => {
  await login(page, "SALES_AGENT");
  await expect(page.getByRole("heading", { name: "Accès non autorisé" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Documents intelligents" })).toHaveCount(0);
});
