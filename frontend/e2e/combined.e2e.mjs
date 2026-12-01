import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { pathToFileURL } from "node:url";

const config = JSON.parse(
  fs.readFileSync(process.env.STOCKPILOT_E2E_CONFIG, "utf8"),
);
const root = path.resolve(import.meta.dirname, "../..");
const files = path.join(root, ".cache/phase1c-fixtures");
const output = config.run_dir;
const scenarios = [];
const observations = {};
const tokens = {};
let page,
  context,
  locations = {},
  product = {},
  codes = {},
  initialBatch;
const save = () =>
  fs.writeFileSync(
    path.join(output, "scenarios.json"),
    JSON.stringify({ scenarios, observations }, null, 2),
  );
function probe() {
  return JSON.parse(
    execFileSync(
      config.python,
      [
        path.join(root, "scripts/e2e_probe.py"),
        process.env.STOCKPILOT_E2E_CONFIG,
      ],
      { encoding: "utf8" },
    ),
  );
}
function balance(sku, place) {
  return (
    probe().balances.find((b) => b.sku === sku && b.code === place) || {
      saleable: "0",
      damaged: "0",
      quarantine: "0",
      reserved: "0",
      physical: "0",
      available: "0",
    }
  );
}
function stock(place, expected, sku = "DEMO-STOCK-001") {
  const actual = balance(sku, place);
  for (const [k, v] of Object.entries(expected))
    expect(Number(actual[k]), `${sku}/${place}/${k}`).toBe(v);
  return actual;
}
function globalPhysical(sku = "DEMO-STOCK-001") {
  return probe()
    .balances.filter((b) => b.sku === sku)
    .reduce((n, b) => n + Number(b.physical), 0);
}
async function response(action, route, status = 200, method) {
  const pending = page.waitForResponse(
    (r) =>
      (route instanceof RegExp
        ? route.test(new URL(r.url()).pathname)
        : new URL(r.url()).pathname === `/api/v1${route}`) &&
      (!method || r.request().method() === method),
  );
  await action();
  const r = await pending;
  expect(r.status(), String(route)).toBe(status);
  return r;
}
async function go(hash, heading) {
  if (hash === "products") heading = "Catalogue produits";
  await page.goto(config.base_url + "/#" + hash);
  if (heading)
    await expect(
      page.getByRole("heading", { name: heading, exact: true, level: 1 }),
    ).toBeVisible();
  await expect(page.locator(".loading").first())
    .toHaveCount(0)
    .catch(() => {});
}
async function closeDialog(name) {
  const dialog = page.getByRole("dialog", name ? { name } : {}).last();
  await dialog
    .getByRole("button", { name: "Fermer", exact: true })
    .first()
    .click();
  await expect(dialog).not.toBeVisible();
}
async function shot(name, p = page) {
  await expect(p.locator(".loading-state")).toHaveCount(0);
  await p.screenshot({
    path: path.join(output, name + ".png"),
    fullPage: true,
  });
}
async function login(p, role) {
  const account = config.accounts[role];
  await p.goto(config.base_url);
  await p.getByLabel("Identifiant", { exact: true }).fill(account.username);
  await p.getByLabel("Mot de passe", { exact: true }).fill(account.password);
  const pending = p.waitForResponse(
    (r) =>
      r.url().endsWith("/api/v1/auth/login") && r.request().method() === "POST",
  );
  await p.getByRole("button", { name: "Se connecter", exact: true }).click();
  const r = await pending;
  expect(r.status()).toBe(200);
  tokens[role] = (await r.json()).access_token;
  await expect(p.getByLabel("Menu du profil", { exact: true })).toBeVisible();
}
async function importPreview(kind, file, errors = 0) {
  await go("transfers", "Import / Export");
  await page
    .getByRole("combobox", { name: "Type de données", exact: true })
    .selectOption(kind);
  if (kind === "products") {
    const summary = page
      .locator("summary")
      .filter({ hasText: /marques manquantes/ });
    if ((await summary.locator("..").getAttribute("open")) === null)
      await summary.click();
  }
  if (kind === "products")
    await page
      .getByRole("checkbox", { name: /création des catégories/i })
      .check();
  await page
    .getByLabel("Fichier CSV ou Excel", { exact: true })
    .setInputFiles(file);
  const r = await response(
    () =>
      page
        .getByRole("button", { name: "Analyser sans importer", exact: true })
        .click(),
    "/imports/preview",
    201,
    "POST",
  );
  const batch = await r.json();
  if (errors !== null) expect(batch.report.errors).toBe(errors);
  await expect(
    page.getByRole("heading", { name: "3. Rapport de validation" }),
  ).toBeVisible();
  return batch;
}
async function confirmImport(batch) {
  await page
    .getByRole("checkbox", { name: /J’ai vérifié les données/ })
    .check();
  const r = await response(
    () =>
      page
        .getByRole("button", { name: "Confirmer et importer", exact: true })
        .click(),
    `/imports/${batch.id}/confirm`,
    200,
    "POST",
  );
  const complete = await r.json();
  expect(complete.status).toBe("COMPLETED");
  return complete;
}
async function contactRow(kind, code) {
  await go(kind, kind === "customers" ? "Clients" : "Fournisseurs");
  return page.getByRole("row").filter({ hasText: code });
}
async function editContact(kind, code, field, value) {
  const row = await contactRow(kind, code);
  await row.getByRole("button", { name: "Modifier", exact: true }).click();
  const d = page.getByRole("dialog");
  await d.getByLabel(field, { exact: true }).fill(value);
  const route = `/${kind}/`;
  const pending = page.waitForResponse(
    (r) =>
      new URL(r.url()).pathname.startsWith("/api/v1" + route) &&
      r.request().method() === "PUT",
  );
  await d
    .getByRole("button", { name: "Enregistrer la fiche", exact: true })
    .click();
  expect((await pending).status()).toBe(200);
  await expect(d).not.toBeVisible();
}
async function archiveContact(kind, code) {
  let row = await contactRow(kind, code);
  await row.getByRole("button", { name: "Archiver", exact: true }).click();
  await expect(
    page.getByText("Statut mis à jour.", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("combobox", { name: "Statut", exact: true })
    .selectOption("archived");
  row = page.getByRole("row").filter({ hasText: code });
  await row.getByRole("button", { name: "Réactiver", exact: true }).click();
  await page
    .getByRole("combobox", { name: "Statut", exact: true })
    .selectOption("active");
  await expect(page.getByRole("row").filter({ hasText: code })).toBeVisible();
}
async function chooseProduct(dialog, sku = "DEMO-STOCK-001", barcode) {
  const query = dialog.getByLabel(
    "Rechercher un produit ou scanner un code-barres",
    { exact: true },
  );
  await query.fill(barcode || sku);
  if (!barcode)
    await dialog
      .getByRole("button", { name: new RegExp("^" + sku + " ·") })
      .click();
  else await expect(query).toHaveValue("");
}
async function operation({
  type = "TRANSFER",
  source,
  destination,
  quantity = "1",
  pack = "Boîte",
  state = "SALEABLE",
  lines,
  expected = 200,
}) {
  await go(
    type === "TRANSFER" ? "stock-transfers" : "stocks",
    type === "TRANSFER" ? "Transferts internes" : "Stocks par emplacement",
  );
  await page
    .getByRole("button", {
      name:
        type === "TRANSFER" ? "Nouveau transfert" : "Entrée / sortie / état",
      exact: true,
    })
    .click();
  const d = page.getByRole("dialog");
  await d
    .getByRole("combobox", { name: "Type", exact: true })
    .selectOption(type);
  if (source)
    await d
      .getByRole("combobox", { name: "Source", exact: true })
      .selectOption(locations[source]);
  if (destination)
    await d
      .getByRole("combobox", { name: "Destination", exact: true })
      .selectOption(locations[destination]);
  await d
    .getByLabel("Motif obligatoire", { exact: true })
    .fill("FICTIF E2E " + type);
  for (const line of lines || [{ quantity, pack, state }]) {
    await chooseProduct(d, line.sku || "DEMO-STOCK-001", line.barcode);
    if (line.repeatScan) {
      await expect(
        d.getByRole("combobox", { name: "Conditionnement", exact: true }),
      ).toHaveValue(product.packagings.find((p) => p.name === "Carton").id);
      await expect(d.getByLabel("Quantité", { exact: true })).toHaveValue("1");
      await chooseProduct(d, line.sku || "DEMO-STOCK-001", line.barcode);
      await expect(d.getByLabel("Quantité", { exact: true })).toHaveValue("1");
    }
    const options = await d
      .getByRole("combobox", { name: "Conditionnement", exact: true })
      .locator("option")
      .allTextContents();
    await d
      .getByRole("combobox", { name: "Conditionnement", exact: true })
      .selectOption({
        label: options.find((o) =>
          o.startsWith(line.pack + " " + String.fromCharCode(183)),
        ),
      });
    await d.getByLabel("Quantité", { exact: true }).fill(String(line.quantity));
    await d
      .getByRole("combobox", { name: "État", exact: true })
      .selectOption(line.state || "SALEABLE");
    await d
      .getByRole("button", { name: "Ajouter la ligne", exact: true })
      .click();
  }
  const r = await response(
    () => d.getByRole("button", { name: "Prévisualiser", exact: true }).click(),
    "/stock/operations/preview",
    expected,
    "POST",
  );
  if (expected !== 200) {
    await expect(d.getByRole("alert")).toContainText(
      /insuffisant|protég|distinct/i,
    );
    await closeDialog();
    return null;
  }
  await expect(d.getByRole("heading", { name: "Aperçu validé" })).toBeVisible();
  const result = await response(
    () =>
      d
        .getByRole("button", { name: "Confirmer l’opération", exact: true })
        .click(),
    "/stock/operations",
    201,
    "POST",
  );
  await expect(d).not.toBeVisible();
  return result.json();
}
async function createInventory(sku, place, reason) {
  await go("inventories", "Inventaires");
  await page
    .getByRole("button", { name: "Créer un inventaire", exact: true })
    .click();
  const d = page.getByRole("dialog");
  await d
    .getByRole("combobox", { name: "Emplacement", exact: true })
    .selectOption(locations[place]);
  await chooseProduct(d, sku);
  await d.getByLabel("Motif", { exact: true }).fill(reason);
  const r = await response(
    () =>
      d
        .getByRole("button", { name: "Créer le brouillon", exact: true })
        .click(),
    "/stock/inventories",
    201,
    "POST",
  );
  const inv = await r.json();
  await expect(d).not.toBeVisible();
  await page
    .getByRole("row")
    .filter({ hasText: inv.reference })
    .getByRole("button", { name: "Ouvrir", exact: true })
    .click();
  return inv;
}
async function openCount(inv, counts) {
  const d = page.getByRole("dialog");
  await response(
    () =>
      d
        .getByRole("button", {
          name: "Ouvrir et figer le théorique",
          exact: true,
        })
        .click(),
    `/stock/inventories/${inv.id}/open`,
    200,
    "POST",
  );
  await expect(d.getByText("Non renseigné", { exact: true })).toBeVisible();
  await expect(
    d.getByRole("button", { name: "Soumettre les comptages" }),
  ).toBeDisabled();
  await d.getByRole("button", { name: "Compter", exact: true }).click();
  for (const [label, value] of Object.entries({
    "Commercialisable compté": counts[0],
    "Endommagé compté": counts[1],
    "Quarantaine comptée": counts[2],
  }))
    await d.getByLabel(label, { exact: true }).fill(String(value));
  await d
    .getByLabel("Justification", { exact: true })
    .fill("FICTIF comptage justifié");
  const line = inv.lines[0];
  await response(
    () =>
      d
        .getByRole("button", { name: "Enregistrer le comptage", exact: true })
        .click(),
    `/stock/inventories/${inv.id}/lines/${line.product_id}`,
    200,
    "PUT",
  );
  return d;
}
async function submitValidate(inv, { status = 200 } = {}) {
  const d = page.getByRole("dialog");
  await response(
    () => d.getByRole("button", { name: "Soumettre les comptages" }).click(),
    `/stock/inventories/${inv.id}/submit`,
    200,
    "POST",
  );
  const r = await response(
    () =>
      d.getByRole("button", { name: "Valider et ajuster le stock" }).click(),
    `/stock/inventories/${inv.id}/validate`,
    status,
    "POST",
  );
  return r;
}
async function apiAs(role, method, route, data) {
  const r = await context.request.fetch(config.base_url + "/api/v1" + route, {
    method,
    headers: { Authorization: "Bearer " + tokens[role] },
    data,
  });
  return r;
}

async function concurrentHttpChecks() {
  const catalog = await (
    await apiAs("ADMIN", "GET", "/products?page_size=100")
  ).json();
  const p = catalog.items.find((x) => x.sku === "DEMO-STOCK-002");
  const pack = p.packagings.find((x) => x.is_reference);
  const line = {
    product_id: p.id,
    packaging_id: pack.id,
    quantity: "70",
    factor: pack.factor,
    packaging_version: pack.version,
    state: "SALEABLE",
  };
  const transfer = () => ({
    idempotency_key: crypto.randomUUID(),
    type: "TRANSFER",
    source_id: locations["DEP-FICTIF-1"],
    destination_id: locations["DEP-FICTIF-2"],
    reason: "FICTIF concurrence HTTP",
    confirmed: true,
    lines: [line],
  });
  const undo = async (id) =>
    expect(
      (
        await apiAs("ADMIN", "POST", `/stock/operations/${id}/reverse`, {
          idempotency_key: crypto.randomUUID(),
          reason: "FICTIF remise en place après course",
          confirmed: true,
        })
      ).status(),
    ).toBe(200);
  const requests = await Promise.all([
    apiAs("ADMIN", "POST", "/stock/operations", transfer()),
    apiAs("ADMIN", "POST", "/stock/operations", transfer()),
  ]);
  expect(requests.map((r) => r.status()).sort()).toEqual([201, 409]);
  stock("DEP-FICTIF-1", { physical: 30 }, p.sku);
  await undo((await requests.find((r) => r.status() === 201).json()).id);
  stock("DEP-FICTIF-1", { physical: 100 }, p.sku);
  const reserve = () => ({
    idempotency_key: crypto.randomUUID(),
    location_id: locations["DEP-FICTIF-1"],
    reason: "FICTIF concurrence réservation HTTP",
    product_id: p.id,
    packaging_id: pack.id,
    quantity: "70",
    factor: pack.factor,
    packaging_version: pack.version,
  });
  const reservations = await Promise.all([
    apiAs("ADMIN", "POST", "/stock/reservations", reserve()),
    apiAs("ADMIN", "POST", "/stock/reservations", reserve()),
  ]);
  expect(reservations.map((r) => r.status()).sort()).toEqual([201, 409]);
  stock("DEP-FICTIF-1", { reserved: 70, available: 30 }, p.sku);
  const reserved = await reservations.find((r) => r.status() === 201).json();
  expect(
    (
      await apiAs(
        "ADMIN",
        "POST",
        `/stock/reservations/${reserved.id}/release`,
        {
          idempotency_key: crypto.randomUUID(),
          reason: "FICTIF libération après course",
        },
      )
    ).status(),
  ).toBe(200);
  const identical = transfer();
  const replays = await Promise.all([
    apiAs("ADMIN", "POST", "/stock/operations", identical),
    apiAs("ADMIN", "POST", "/stock/operations", identical),
  ]);
  expect(replays.map((r) => r.status())).toEqual([201, 201]);
  const results = await Promise.all(replays.map((r) => r.json()));
  expect(results[0].id).toBe(results[1].id);
  stock("DEP-FICTIF-1", { physical: 30 }, p.sku);
  await undo(results[0].id);
  observations.httpConcurrency = {
    transfers: [201, 409],
    reservations: [201, 409],
    idempotency: [201, 201],
    restored_product_002: stock(
      "DEP-FICTIF-1",
      { physical: 100, reserved: 0 },
      p.sku,
    ),
  };
}
function scenario(number, title, expected, fn) {
  test(`${String(number).padStart(2, "0")} — ${title}`, async () => {
    await fn();
    scenarios.push({
      number,
      title,
      status: "réussi",
      expected,
      observed: observations[number] || expected,
    });
    save();
  });
}

test.describe.serial("Recette 1B / 1C via React et Chromium headless", () => {
  test.beforeAll(async ({ browser }) => {
    context = await browser.newContext({
      viewport: { width: 1920, height: 1080 },
      locale: "fr-FR",
      acceptDownloads: true,
    });
    page = await context.newPage();
    page.on("dialog", (d) => d.accept());
    observations.pageErrors = [];
    page.on("pageerror", (e) => observations.pageErrors.push(e.message));
    await login(page, "ADMIN");
    await shot("00-dashboard-desktop");
  });
  test.afterEach(async ({}, info) => {
    if (info.status !== "passed") {
      const number = Number(info.title.slice(0, 2));
      scenarios.push({
        number,
        title: info.title,
        status: info.status === "skipped" ? "non exécuté" : "échoué",
        expected: "Voir le guide de recette",
        observed: info.error?.message?.slice(0, 800) || info.status,
      });
      save();
    }
  });
  test.afterAll(async () => {
    observations.integrity = probe();
    save();
    await context?.close();
  });

  scenario(
    1,
    "Client : imports Excel/CSV, création et modification",
    "Client fictif importé, CSV répété ignoré, ville modifiée",
    async () => {
      const batch = await importPreview(
        "customers",
        path.join(files, "customers-fictif.xlsx"),
      );
      expect(probe().counts.customers).toBe(0);
      await confirmImport(batch);
      await confirmImport(
        await importPreview(
          "customers",
          path.join(files, "customers-fictif.csv"),
        ),
      );
      expect(probe().counts.customers).toBe(1);
      await editContact(
        "customers",
        "CLI-FICTIF-001",
        "Ville",
        "Ville E2E fictive",
      );
      await shot("01-clients-desktop");
    },
  );
  scenario(
    2,
    "Fournisseur : imports Excel/CSV, modification, archive et réactivation",
    "Une fiche conservée et réactivée",
    async () => {
      await confirmImport(
        await importPreview(
          "suppliers",
          path.join(files, "suppliers-fictif.xlsx"),
        ),
      );
      await confirmImport(
        await importPreview(
          "suppliers",
          path.join(files, "suppliers-fictif.csv"),
        ),
      );
      await editContact(
        "suppliers",
        "FOU-FICTIF-001",
        "Pays",
        "Maroc E2E fictif",
      );
      await archiveContact("suppliers", "FOU-FICTIF-001");
      expect(probe().counts.suppliers).toBe(1);
      await shot("02-fournisseurs-desktop");
    },
  );
  scenario(
    3,
    "Catalogue Excel et CSV",
    "Deux produits, quatre conditionnements, stock nul",
    async () => {
      await confirmImport(
        await importPreview(
          "products",
          path.join(files, "products-fictif.xlsx"),
        ),
      );
      await confirmImport(
        await importPreview(
          "products",
          path.join(files, "products-fictif.csv"),
        ),
      );
      expect(probe().counts.products).toBe(2);
      expect(probe().counts.product_packagings).toBe(4);
      expect(probe().counts.stock_balances || 0).toBe(0);
      await go("products", "Produits");
      await shot("03-produits-desktop");
    },
  );
  scenario(
    4,
    "Association produit-fournisseur",
    "Référence, conditionnement et prix de référence persistés",
    async () => {
      await go("products", "Produits");
      const row = page.getByRole("row").filter({ hasText: "DEMO-STOCK-001" });
      await row.getByRole("button").first().click();
      const d = page.getByRole("dialog", { name: "Fiche produit" });
      product = (
        await (await apiAs("ADMIN", "GET", "/products?page_size=100")).json()
      ).items.find((p) => p.sku === "DEMO-STOCK-001");
      const packageNodes = d.locator(".packaging-detail");
      for (const name of ["Boîte", "Carton"])
        codes[name] = await packageNodes
          .filter({ hasText: name })
          .locator("code")
          .first()
          .textContent();
      await d.getByRole("button", { name: "Associer un fournisseur" }).click();
      await d
        .getByRole("combobox", { name: "Fournisseur", exact: true })
        .selectOption({ label: "FOU-FICTIF-001 · [FICTIF] Fournisseur 1" });
      await d
        .getByLabel("Référence chez ce fournisseur", { exact: true })
        .fill("REF-FICTIF-001");
      await d
        .getByRole("combobox", {
          name: "Conditionnement fournisseur / minimum",
          exact: true,
        })
        .selectOption({ label: "Boîte" });
      await d
        .getByRole("combobox", { name: "Conditionnement du prix", exact: true })
        .selectOption({ label: "Boîte" });
      await d
        .getByLabel("Dernier prix d’achat de référence", { exact: true })
        .fill("12.25");
      const r = await response(
        () =>
          d.getByRole("button", { name: "Enregistrer l’association" }).click(),
        /^\/api\/v1\/products\/[^/]+\/suppliers$/,
        201,
        "POST",
      );
      await expect(
        d.getByText("REF-FICTIF-001", { exact: true }),
      ).toBeVisible();
      await shot("04-association-fournisseur");
      await closeDialog("Fiche produit");
    },
  );
  scenario(
    5,
    "Codes et documents d’étiquettes",
    "Boîte et carton recherchés exactement ; A4 et thermique générés",
    async () => {
      for (const name of ["Boîte", "Carton"]) {
        await go("products", "Produits");
        await page.getByLabel("Rechercher dans le catalogue").fill(codes[name]);
        await page
          .getByRole("button", { name: "Rechercher", exact: true })
          .click();
        const row = page.getByRole("row").filter({ hasText: "DEMO-STOCK-001" });
        await expect(row).toBeVisible();
        await row.getByRole("button").first().click();
        await page
          .getByRole("dialog", { name: "Fiche produit" })
          .locator(".packaging-detail")
          .filter({ hasText: name })
          .locator(".barcode-chip")
          .first()
          .click();
        const label = page.getByRole("dialog", {
          name: "Étiquettes imprimables",
        });
        await expect(label.locator("iframe")).toBeVisible();
        await expect(
          page.frameLocator("iframe").getByAltText("Code-barres").first(),
        ).toBeVisible();
        await shot("05-etiquette-" + (name === "Boîte" ? "boite" : "carton"));
        const dataUrl = await page
          .frameLocator("iframe")
          .getByAltText("Code-barres")
          .first()
          .getAttribute("src");
        fs.writeFileSync(
          path.join(
            output,
            "code-" + (name === "Boîte" ? "boite" : "carton") + ".png",
          ),
          Buffer.from(dataUrl.split(",")[1], "base64"),
        );
        observations.codes = codes;
        for (const layout of ["A4", "THERMAL_80X45"]) {
          const support = label.getByRole("combobox", {
            name: "Support d’impression",
            exact: true,
          });
          if ((await support.inputValue()) !== layout)
            await support.selectOption(layout);
          await expect(
            page.frameLocator("iframe").getByAltText("Code-barres").first(),
          ).toBeVisible();
          const html = await label.locator("iframe").getAttribute("srcdoc");
          const doc = await context.newPage();
          await doc.setContent(html);
          await doc.pdf({
            path: path.join(
              output,
              `etiquette-${name === "Boîte" ? "boite" : "carton"}-${layout}.pdf`,
            ),
            preferCSSPageSize: true,
            printBackground: true,
          });
          await doc.close();
        }
        await closeDialog("Étiquettes imprimables");
        await closeDialog("Fiche produit");
      }
    },
  );
  scenario(
    6,
    "Doublons et erreur de conditionnement",
    "Aperçu bloqué ; aucune création de produit",
    async () => {
      const batch = await importPreview(
        "products",
        path.join(output, "products-invalid.csv"),
        null,
      );
      expect(batch.report.errors).toBeGreaterThan(0);
      await expect(
        page.getByRole("button", { name: "Confirmer et importer" }),
      ).toBeDisabled();
      expect(probe().counts.products).toBe(2);
      await shot("06-erreurs-import");
    },
  );
  for (const [number, code, name, type] of [
    [7, "DEP-FICTIF-1", "[FICTIF] Dépôt 1", "WAREHOUSE"],
    [8, "DEP-FICTIF-2", "[FICTIF] Dépôt 2", "WAREHOUSE"],
    [9, "CAM-FICTIF-1", "[FICTIF] Camion 1", "VEHICLE"],
  ])
    scenario(
      number,
      name,
      "Emplacement actif créé sans quantité fictive",
      async () => {
        await go("stock-locations", "Emplacements");
        await page
          .getByRole("button", { name: "Créer un emplacement" })
          .click();
        const d = page.getByRole("dialog");
        await d.getByLabel("Code stable", { exact: true }).fill(code);
        expect(
          await d
            .getByLabel("Code stable", { exact: true })
            .evaluate((el) => el.checkValidity()),
        ).toBe(true);
        await d.getByLabel("Nom", { exact: true }).fill(name);
        await d
          .getByRole("combobox", { name: "Type", exact: true })
          .selectOption(type);
        if (type === "VEHICLE") {
          await d
            .getByLabel("Rechercher un responsable")
            .fill(config.accounts.SALES_AGENT.username);
          await d
            .getByRole("combobox", {
              name: "Commercial affecté au camion",
              exact: true,
            })
            .selectOption(config.accounts.SALES_AGENT.id);
        }
        const r = await response(
          () =>
            d.getByRole("button", { name: "Enregistrer", exact: true }).click(),
          "/stock/locations",
          201,
          "POST",
        );
        locations[code] = (await r.json()).id;
        await expect(d).not.toBeVisible();
        expect(probe().counts.stock_operations).toBe(0);
        if (number === 9) await shot("09-emplacements-desktop");
      },
    );
  scenario(
    10,
    "Import du stock initial",
    "D1=1000, D2=300, camion=0 ; global=1300, deuxième initialisation refusée",
    async () => {
      initialBatch = await importPreview(
        "initial_stock",
        path.join(files, "stock-initial-fictif.xlsx"),
      );
      await confirmImport(initialBatch);
      stock("DEP-FICTIF-1", { physical: 1000 });
      stock("DEP-FICTIF-2", { physical: 300 });
      expect(globalPhysical()).toBe(1300);
      expect(
        (
          await apiAs("ADMIN", "POST", `/imports/${initialBatch.id}/confirm`, {
            confirmed: true,
            integrity: initialBatch.integrity,
          })
        ).status(),
      ).toBe(409);
      await importPreview(
        "initial_stock",
        path.join(files, "stock-initial-fictif.csv"),
        3,
      );
    },
  );
  scenario(11, "Entrée comptée", "D1=1010, global=1310", async () => {
    await operation({
      type: "STOCK_IN",
      destination: "DEP-FICTIF-1",
      quantity: "10",
    });
    stock("DEP-FICTIF-1", { physical: 1010 });
    expect(globalPhysical()).toBe(1310);
  });
  scenario(
    12,
    "Transfert entre dépôts",
    "D1=910, D2=400 ; global conservé1310",
    async () => {
      const op = await operation({
        source: "DEP-FICTIF-1",
        destination: "DEP-FICTIF-2",
        quantity: "5",
        pack: "Carton",
      });
      observations.transferId = op.id;
      stock("DEP-FICTIF-1", { physical: 910 });
      stock("DEP-FICTIF-2", { physical: 400 });
      expect(globalPhysical()).toBe(1310);
    },
  );
  scenario(
    13,
    "Chargement du camion",
    "D1=710, camion=200 ; global1310",
    async () => {
      await operation({
        source: "DEP-FICTIF-1",
        destination: "CAM-FICTIF-1",
        lines: [
          {
            quantity: "10",
            pack: "Carton",
            barcode: codes.Carton,
            repeatScan: true,
          },
        ],
      });
      stock("DEP-FICTIF-1", { physical: 710 });
      stock("CAM-FICTIF-1", { physical: 200 });
      expect(globalPhysical()).toBe(1310);
      await go("vehicle-stock", "Stock camion");
      await shot("13-stock-camion");
    },
  );
  scenario(
    14,
    "Réservation camion",
    "Physique200, réservé150, disponible50",
    async () => {
      await go("reservations", "Réservations");
      await page.getByRole("button", { name: "Créer une réservation" }).click();
      const d = page.getByRole("dialog");
      await chooseProduct(d);
      await d
        .getByRole("combobox", { name: "Emplacement", exact: true })
        .selectOption(locations["CAM-FICTIF-1"]);
      await d.getByLabel("Quantité", { exact: true }).fill("150");
      await d
        .getByLabel("Motif", { exact: true })
        .fill("FICTIF commande préparée");
      await d
        .getByLabel("Référence externe", { exact: true })
        .fill("CMD-FICTIF-001");
      const r = await response(
        () =>
          d.getByRole("button", { name: "Confirmer la réservation" }).click(),
        "/stock/reservations",
        201,
        "POST",
      );
      observations.reservationId = (await r.json()).id;
      stock("CAM-FICTIF-1", { physical: 200, reserved: 150, available: 50 });
      await shot("14-reservations");
    },
  );
  scenario(
    15,
    "Protection du réservé et atomicité multi-lignes",
    "Sortie51 et transfert30+30 refusés, aucun changement de quantité",
    async () => {
      await operation({
        type: "STOCK_OUT",
        source: "CAM-FICTIF-1",
        quantity: "51",
        expected: 409,
      });
      await operation({
        source: "CAM-FICTIF-1",
        destination: "DEP-FICTIF-1",
        lines: [
          { quantity: "30", pack: "Boîte" },
          { quantity: "30", pack: "Boîte" },
        ],
        expected: 409,
      });
      stock("CAM-FICTIF-1", { physical: 200, reserved: 150, available: 50 });
    },
  );
  scenario(
    16,
    "Déchargement des invendus",
    "Camion180, réservé150, disponible30 ; D1=730",
    async () => {
      await operation({
        source: "CAM-FICTIF-1",
        destination: "DEP-FICTIF-1",
        quantity: "20",
      });
      stock("CAM-FICTIF-1", { physical: 180, reserved: 150, available: 30 });
      stock("DEP-FICTIF-1", { physical: 730 });
      expect(globalPhysical()).toBe(1310);
    },
  );
  scenario(
    17,
    "Dommage et retour endommagé",
    "Camion175 ; D1physique735 dont5 endommagés",
    async () => {
      await operation({
        type: "DAMAGE",
        source: "CAM-FICTIF-1",
        quantity: "5",
      });
      stock("CAM-FICTIF-1", {
        physical: 180,
        saleable: 175,
        damaged: 5,
        available: 25,
      });
      await operation({
        source: "CAM-FICTIF-1",
        destination: "DEP-FICTIF-1",
        quantity: "5",
        state: "DAMAGED",
      });
      stock("CAM-FICTIF-1", { physical: 175, damaged: 0 });
      stock("DEP-FICTIF-1", { physical: 735, saleable: 730, damaged: 5 });
      expect(globalPhysical()).toBe(1310);
    },
  );
  scenario(
    18,
    "Inventaire avec écart",
    "Théorique730/5/0, compté728/5/0 ; ajustement unique−2",
    async () => {
      const inv = await createInventory(
        "DEMO-STOCK-001",
        "DEP-FICTIF-1",
        "FICTIF inventaire avec écart",
      );
      await openCount(inv, [728, 5, 0]);
      stock("DEP-FICTIF-1", { physical: 735 });
      await shot("18-inventaire-comptage");
      await submitValidate(inv);
      stock("DEP-FICTIF-1", { physical: 733 });
      expect(globalPhysical()).toBe(1308);
      expect(
        (
          await apiAs("ADMIN", "POST", `/stock/inventories/${inv.id}/validate`)
        ).status(),
      ).toBe(409);
      await closeDialog();
    },
  );
  scenario(
    19,
    "Inventaire sans écart",
    "Produit002=50, aucune nouvelle écriture de quantité",
    async () => {
      const before = probe().counts.stock_movements;
      const inv = await createInventory(
        "DEMO-STOCK-002",
        "DEP-FICTIF-1",
        "FICTIF inventaire sans écart",
      );
      await openCount(inv, [50, 0, 0]);
      await submitValidate(inv);
      expect(probe().counts.stock_movements).toBe(before);
      stock("DEP-FICTIF-1", { physical: 50 }, "DEMO-STOCK-002");
      await closeDialog();
    },
  );
  scenario(
    20,
    "Inventaire périmé par un mouvement",
    "Ancien comptage400 refusé ; nouveau401 validé, entrée conservée",
    async () => {
      const inv = await createInventory(
        "DEMO-STOCK-001",
        "DEP-FICTIF-2",
        "FICTIF inventaire concurrence",
      );
      await openCount(inv, [400, 0, 0]);
      await closeDialog();
      await operation({
        type: "STOCK_IN",
        destination: "DEP-FICTIF-2",
        quantity: "1",
      });
      await go("inventories", "Inventaires");
      await page
        .getByRole("row")
        .filter({ hasText: inv.reference })
        .getByRole("button", { name: "Ouvrir", exact: true })
        .click();
      await submitValidate(inv, { status: 409 });
      await expect(page.getByRole("dialog").getByRole("alert")).toContainText(
        "Stock modifié",
      );
      await response(
        () =>
          page
            .getByRole("dialog")
            .getByRole("button", { name: "Annuler l’inventaire" })
            .click(),
        `/stock/inventories/${inv.id}/cancel`,
        200,
        "POST",
      );
      await closeDialog();
      const replacement = await createInventory(
        "DEMO-STOCK-001",
        "DEP-FICTIF-2",
        "FICTIF inventaire rapprochement",
      );
      await openCount(replacement, [401, 0, 0]);
      await submitValidate(replacement);
      stock("DEP-FICTIF-2", { physical: 401 });
      await closeDialog();
    },
  );
  scenario(
    21,
    "Libérations partielle et totale",
    "Réservé150→100→0, physique175 inchangé",
    async () => {
      for (const quantity of ["50", ""]) {
        await go("reservations", "Réservations");
        await page.getByRole("button", { name: "Libérer / expirer" }).click();
        const d = page.getByRole("dialog");
        await d
          .getByLabel("Quantité à libérer (vide = totalité)")
          .fill(quantity);
        await d
          .getByLabel("Motif", { exact: true })
          .fill("FICTIF libération contrôlée");
        await response(
          () =>
            d.getByRole("button", { name: "Confirmer la libération" }).click(),
          `/stock/reservations/${observations.reservationId}/release`,
          200,
          "POST",
        );
        stock("CAM-FICTIF-1", { physical: 175, reserved: quantity ? 100 : 0 });
      }
    },
  );
  scenario(
    22,
    "Seuils et alerte",
    "Minimum200, cible300 ; camion175 sous seuil",
    async () => {
      await go("vehicle-stock", "Stock camion");
      const row = page.getByRole("row").filter({ hasText: "DEMO-STOCK-001" });
      await row.getByRole("button", { name: "Configurer" }).click();
      const d = page.getByRole("dialog");
      await d.getByLabel("Minimum", { exact: true }).fill("200");
      await d.getByLabel("Cible facultative").fill("300");
      await response(
        () => d.getByRole("button", { name: "Enregistrer le seuil" }).click(),
        "/stock/thresholds",
        200,
        "PUT",
      );
      await page
        .getByRole("combobox", { name: "État", exact: true })
        .selectOption("low");
      await expect(
        page.getByRole("row").filter({ hasText: "DEMO-STOCK-001" }),
      ).toContainText("FAIBLE");
      await shot("22-alerte-camion");
    },
  );
  scenario(
    23,
    "Historique, exports et bon imprimable",
    "CSV et Excel téléchargés avec filtres ; PDF du transfert généré",
    async () => {
      observations.downloads = [];
      for (const view of ["stocks", "global", "movements", "inventories"]) {
        if (view === "global") {
          await go("stocks");
          await page
            .getByRole("combobox", { name: "Emplacement", exact: true })
            .selectOption("");
          await page
            .getByRole("checkbox", {
              name: "Vue globale par produit",
              exact: true,
            })
            .check();
        } else {
          await go(view);
          await page
            .getByRole("combobox", { name: "Emplacement", exact: true })
            .selectOption(locations["DEP-FICTIF-1"]);
        }
        for (const format of ["XLSX", "CSV"]) {
          const pending = page.waitForEvent("download");
          await page
            .getByRole("button", { name: "Exporter " + format, exact: true })
            .click();
          const download = await pending;
          expect(await download.failure()).toBeNull();
          const target = path.join(
            output,
            view + "-" + download.suggestedFilename(),
          );
          await download.saveAs(target);
          expect(fs.statSync(target).size).toBeGreaterThan(20);
          observations.downloads.push(path.basename(target));
        }
      }
      await go("movements", "Mouvements");
      const first = page.getByRole("row").filter({ hasText: /STK-/ }).first();
      await first.getByRole("button", { name: "Détail" }).click();
      await expect(
        page
          .getByRole("dialog")
          .getByRole("columnheader", { name: "Facteur figé" }),
      ).toBeVisible();
      await closeDialog();
      await page
        .getByRole("combobox", { name: "Type", exact: true })
        .selectOption("TRANSFER");
      await page
        .getByRole("row")
        .filter({ hasText: /STK-/ })
        .first()
        .getByRole("button", { name: "Détail" })
        .click();
      await page
        .getByRole("button", { name: "Bon de transfert imprimable / PDF" })
        .click();
      const d = page.getByRole("dialog", { name: "Bon de transfert" });
      await expect(
        page
          .frameLocator("iframe")
          .getByRole("heading", { name: /Bon de transfert/ }),
      ).toBeVisible();
      await shot("23-bon-transfert");
      const html = await d.locator("iframe").getAttribute("srcdoc");
      const doc = await context.newPage();
      await doc.setContent(html);
      await doc.pdf({
        path: path.join(output, "bon-transfert.pdf"),
        preferCSSPageSize: true,
        printBackground: true,
      });
      await doc.close();
      await closeDialog();
    },
  );
  scenario(
    24,
    "Archivage protégé",
    "Archivage D1 et camion occupés refusé",
    async () => {
      for (const code of ["DEP-FICTIF-1", "CAM-FICTIF-1"]) {
        await go("stock-locations", "Emplacements");
        await page
          .getByRole("row")
          .filter({ hasText: code })
          .getByRole("button", { name: "Modifier / archiver" })
          .click();
        const d = page.getByRole("dialog");
        await d.getByRole("checkbox", { name: /Actif/ }).uncheck();
        await response(
          () =>
            d.getByRole("button", { name: "Enregistrer", exact: true }).click(),
          "/stock/locations/" + locations[code],
          409,
          "PUT",
        );
        await expect(d.getByRole("alert")).toContainText(
          "Archivage impossible",
        );
        await shot("24-archivage-refuse-" + code);
        await closeDialog();
      }
    },
  );
  scenario(
    25,
    "Les quatre rôles : interface et API",
    "Droits appliqués ; commercial limité au camion, client sans stock interne",
    async () => {
      for (const role of ["STOCK_MANAGER", "SALES_AGENT", "CUSTOMER"]) {
        const ctx = await context.browser().newContext({
          viewport: { width: 1920, height: 1080 },
          locale: "fr-FR",
        });
        const p = await ctx.newPage();
        p.on("dialog", (d) => d.accept());
        await login(p, role);
        await p.goto(config.base_url + "/#stocks");
        if (role === "CUSTOMER") {
          await expect(
            p.getByRole("heading", { name: "Accès non autorisé" }),
          ).toBeVisible();
          expect((await apiAs(role, "GET", "/stock/balances")).status()).toBe(
            403,
          );
        } else {
          await expect(
            p.getByRole("heading", { name: "Stocks par emplacement" }),
          ).toBeVisible();
          expect((await apiAs(role, "GET", "/stock/balances")).status()).toBe(
            200,
          );
          if (role === "SALES_AGENT") {
            const r = await apiAs(role, "GET", "/stock/balances");
            const read = await r.json();
            expect(read.items.length).toBeGreaterThan(0);
            expect(
              read.items.every(
                (i) => i.location_id === locations["CAM-FICTIF-1"],
              ),
            ).toBeTruthy();
            await expect(
              p.getByRole("button", { name: "Entrée / sortie / état" }),
            ).toHaveCount(0);
            expect(
              (
                await apiAs(
                  role,
                  "GET",
                  "/stock/locations/" + locations["DEP-FICTIF-1"],
                )
              ).status(),
            ).toBe(403);
          }
        }
        expect(
          (
            await apiAs(role, "POST", "/stock/locations", {
              code: "NOPE",
              name: "FICTIF interdit",
              type: "WAREHOUSE",
            })
          ).status(),
        ).toBe(403);
        expect((await apiAs(role, "GET", "/users")).status()).toBe(403);
        expect(
          (
            await apiAs(role, "POST", "/users", {
              username: "e2e.denied",
              display_name: "FICTIF interdit",
              password: "Fictitious-Unused-Password-Only!",
              role: "CUSTOMER",
            })
          ).status(),
        ).toBe(403);
        expect(
          (
            await apiAs(role, "PATCH", "/users/" + config.accounts.ADMIN.id, {
              is_active: false,
            })
          ).status(),
        ).toBe(403);
        if (role === "SALES_AGENT" || role === "CUSTOMER") {
          const packages = product.packagings.map((x) => ({
            id: x.id,
            name: x.name,
            unit: x.unit,
            factor: x.factor,
            is_reference: x.is_reference,
            is_saleable: x.is_saleable,
            is_active: x.is_active,
            version: x.version,
          }));
          const values = {
            name: "[FICTIF] Essai interdit",
            category_id: product.category_id,
            packagings: packages,
          };
          expect(
            (
              await apiAs(role, "POST", "/products", {
                ...values,
                sku: "E2E-DENIED",
                packagings: packages.map(({ id, version, ...x }) => x),
              })
            ).status(),
          ).toBe(403);
          expect(
            (
              await apiAs(role, "PUT", "/products/" + product.id, values)
            ).status(),
          ).toBe(403);
          expect(
            (
              await apiAs(role, "POST", "/products/" + product.id + "/archive")
            ).status(),
          ).toBe(403);
        }
        if (role === "STOCK_MANAGER") {
          const originalPage = page;
          page = p;
          try {
            await operation({
              type: "STOCK_IN",
              destination: "DEP-FICTIF-1",
              lines: [{ sku: "DEMO-STOCK-002", quantity: "50", pack: "Boîte" }],
            });
            stock("DEP-FICTIF-1", { physical: 100 }, "DEMO-STOCK-002");
            await concurrentHttpChecks();
            await operation({
              type: "STOCK_OUT",
              source: "DEP-FICTIF-1",
              lines: [{ sku: "DEMO-STOCK-002", quantity: "50", pack: "Boîte" }],
            });
            stock("DEP-FICTIF-1", { physical: 50 }, "DEMO-STOCK-002");
            const inv = await createInventory(
              "DEMO-STOCK-002",
              "DEP-FICTIF-1",
              "FICTIF contrôle des droits de validation",
            );
            const d = await openCount(inv, [50, 0, 0]);
            await response(
              () =>
                d
                  .getByRole("button", { name: "Soumettre les comptages" })
                  .click(),
              `/stock/inventories/${inv.id}/submit`,
              200,
              "POST",
            );
            await expect(
              d.getByRole("button", { name: "Valider et ajuster le stock" }),
            ).toHaveCount(0);
            expect(
              (
                await apiAs(
                  role,
                  "POST",
                  `/stock/inventories/${inv.id}/validate`,
                )
              ).status(),
            ).toBe(403);
            await response(
              () =>
                d.getByRole("button", { name: "Annuler l’inventaire" }).click(),
              `/stock/inventories/${inv.id}/cancel`,
              200,
              "POST",
            );
            await closeDialog();
            const concurrent = await createInventory(
              "DEMO-STOCK-002",
              "DEP-FICTIF-1",
              "FICTIF validation concurrente HTTP",
            );
            const counting = await openCount(concurrent, [50, 0, 0]);
            await response(
              () =>
                counting
                  .getByRole("button", { name: "Soumettre les comptages" })
                  .click(),
              `/stock/inventories/${concurrent.id}/submit`,
              200,
              "POST",
            );
            const validations = await Promise.all([
              apiAs(
                "ADMIN",
                "POST",
                `/stock/inventories/${concurrent.id}/validate`,
              ),
              apiAs(
                "ADMIN",
                "POST",
                `/stock/inventories/${concurrent.id}/validate`,
              ),
            ]);
            expect(validations.map((r) => r.status()).sort()).toEqual([
              200, 409,
            ]);
            observations.httpConcurrency.inventory_validation = [200, 409];
            await closeDialog();
          } finally {
            page = originalPage;
          }
        }
        await shot("25-role-" + role, p);
        await ctx.close();
      }
    },
  );
  scenario(
    26,
    "Déconnexion et révocation",
    "Ancien Bearer refusé401, reconnexion possible",
    async () => {
      await go("profile");
      expect((await apiAs("ADMIN", "GET", "/stock/balances")).status()).toBe(
        200,
      );
      await page.getByLabel("Menu du profil", { exact: true }).click();
      await page
        .getByRole("button", { name: /déconnexion|déconnecter/i })
        .click();
      await expect(
        page.getByRole("button", { name: "Se connecter", exact: true }),
      ).toBeVisible();
      expect((await apiAs("ADMIN", "GET", "/stock/balances")).status()).toBe(
        401,
      );
      await login(page, "ADMIN");
    },
  );
  scenario(
    27,
    "Persistance et revue responsive",
    "Après rechargement : D1=733, D2=401, camion175 ; registre cohérent",
    async () => {
      await page.reload();
      await go("stocks", "Stocks par emplacement");
      stock("DEP-FICTIF-1", {
        physical: 733,
        saleable: 728,
        damaged: 5,
        reserved: 0,
      });
      stock("DEP-FICTIF-2", { physical: 401 });
      stock("CAM-FICTIF-1", { physical: 175, reserved: 0 });
      expect(globalPhysical()).toBe(1309);
      const integrity = probe();
      expect(integrity.negative_or_invalid_balances).toBe(0);
      expect(integrity.reconciliation.consistent).toBe(true);
      expect(Object.values(integrity.duplicates).every((n) => n === 0)).toBe(
        true,
      );
      observations.final = integrity;
      observations.responsive = [];
      for (const [name, width, height] of [
        ["desktop", 1920, 1080],
        ["tablette", 1024, 768],
        ["mobile", 400, 844],
      ]) {
        await page.setViewportSize({ width, height });
        for (const view of [
          "dashboard",
          "stocks",
          "customers",
          "suppliers",
          "stock-locations",
          "movements",
          "reservations",
          "inventories",
          "transfers",
        ]) {
          await go(view);
          await page.locator("h1").first().waitFor();
          await shot(`27-${name}-${view}`);
          const dimensions = await page.evaluate(() => ({
            viewport: innerWidth,
            width: document.documentElement.scrollWidth,
          }));
          observations.responsive.push({ name, view, ...dimensions });
          expect(
            dimensions.width,
            `${name}/${view} débordement global`,
          ).toBeLessThanOrEqual(width + 1);
        }
      }
      await page
        .getByRole("button", { name: "Ouvrir le menu", exact: true })
        .click();
      await expect(
        page.getByRole("button", { name: "Ouvrir le menu", exact: true }),
      ).toHaveAttribute("aria-expanded", "true");
      await shot("27-mobile-menu");
      await page
        .getByRole("complementary", { name: "Navigation principale" })
        .getByRole("link", { name: "Stocks", exact: true })
        .click();
      await page
        .getByRole("button", { name: "Entrée / sortie / état", exact: true })
        .click();
      const modal = page.getByRole("dialog");
      await chooseProduct(modal);
      await shot("27-mobile-formulaire-mouvement");
      await modal
        .getByRole("button", { name: "Ajouter la ligne", exact: true })
        .click();
      await modal
        .getByRole("button", { name: "Prévisualiser", exact: true })
        .scrollIntoViewIfNeeded();
      await shot("27-mobile-formulaire-actions");
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(401);
      await closeDialog();
      await page
        .getByLabel("Recherche des stocks")
        .fill("FICTIF-AUCUN-RESULTAT");
      await expect(
        page.getByRole("heading", { name: "Aucun résultat", exact: true }),
      ).toBeVisible();
      await shot("27-mobile-etat-vide");
      for (const file of fs
        .readdirSync(output)
        .filter((f) => f.endsWith(".html"))) {
        const projection = await context.newPage();
        await projection.goto(pathToFileURL(path.join(output, file)).href);
        await shot("excel-" + file.replace(".html", ""), projection);
        await projection.close();
      }
      expect(observations.pageErrors).toEqual([]);
      await page.setViewportSize({ width: 1920, height: 1080 });
      await go("stocks", "Stocks par emplacement");
    },
  );
});
