import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { Contacts, ContactForm } from "../pages/Contacts";
import { ImportExport } from "../pages/ImportExport";
import { SuppliersPanel } from "./catalog/SuppliersPanel";
import { visibleNavigation } from "./navigation";
import type { Product } from "../types/catalog";

const mocks = vi.hoisted(() => ({
  api: vi.fn(),
  download: vi.fn(),
  role: "ADMIN",
}));
vi.mock("../services/client", () => ({ api: mocks.api }));
vi.mock("../services/download", () => ({ download: mocks.download }));
vi.mock("./auth/SessionContext", () => ({
  useSession: () => ({ user: { role: mocks.role }, loading: false }),
}));
const contact = {
  id: "client-1",
  code: "CLI-FICTIF-001",
  name: "[FICTIF] Papeterie",
  contact_name: "",
  phone: "",
  whatsapp: "",
  email: "",
  address: "",
  city: "Rabat",
  classification: "Papeterie",
  customer_type: "PROFESSIONAL",
  is_active: true,
  version: 1,
};
const batch = {
  id: "batch-1",
  kind: "products",
  filename: "fictif.csv",
  mode: "CREATE",
  status: "PREVIEW",
  integrity: "1".repeat(64),
  row_count: 1,
  expires_at: "2099-01-01",
  created_at: "2026-01-01",
  report: {
    total_rows: 1,
    valid_products: 1,
    new_products: 1,
    existing_products: 0,
    duplicates: 0,
    warnings: 0,
    invalid_rows: 0,
    creations: 1,
    updates: 0,
    skipped: 0,
    errors: 0,
    pending_taxonomies: [],
    sample: [
      {
        row: 2,
        identifier: "IMP-FICTIF-001",
        name: "Stylo fictif",
        action: "create",
      },
    ],
  },
  result: null,
};
beforeEach(() => {
  mocks.role = "ADMIN";
  mocks.api.mockReset();
  mocks.download.mockReset();
  mocks.api.mockImplementation(async (path: string) =>
    path.startsWith("/customers?")
      ? { items: [contact], total: 45 }
      : path.startsWith("/imports/batch-1/issues")
        ? { items: [], total: 0 }
        : path === "/imports/preview"
          ? batch
          : path.includes("/confirm")
            ? {
                ...batch,
                status: "COMPLETED",
                result: { created: 1, updated: 0, skipped: 0, errors: 0 },
              }
            : { items: [], total: 0 },
  );
});

it("ne présente jamais un lot échoué comme enregistré", async () => {
  mocks.api.mockImplementation(async (path: string) =>
    path.startsWith("/imports?")
      ? {
          items: [
            {
              ...batch,
              status: "FAILED",
              result: { created: 0, updated: 0, skipped: 0, errors: 1 },
            },
          ],
          total: 1,
        }
      : { items: [], total: 0 },
  );
  render(<ImportExport />);
  fireEvent.click(await screen.findByRole("button", { name: "Consulter" }));
  expect(
    await screen.findByText("Import annulé — aucune écriture du lot"),
  ).toBeInTheDocument();
  expect(screen.queryByText("Import enregistré")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Confirmer et importer" }),
  ).not.toBeInTheDocument();
});

it("affiche les clients avec recherche et pagination serveur", async () => {
  render(<Contacts kind="customers" />);
  expect(await screen.findByText("[FICTIF] Papeterie")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Rechercher les clients"), {
    target: { value: "Rabat" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Rechercher" }));
  await waitFor(() =>
    expect(
      mocks.api.mock.calls.some(([path]) => path.includes("q=Rabat")),
    ).toBe(true),
  );
  fireEvent.click(screen.getByRole("button", { name: "Suivant" }));
  await waitFor(() =>
    expect(mocks.api.mock.calls.some(([path]) => path.includes("page=2"))).toBe(
      true,
    ),
  );
});

it("retire les écritures clients et les imports du commercial", async () => {
  mocks.role = "SALES_AGENT";
  render(<Contacts kind="customers" />);
  await screen.findByText("[FICTIF] Papeterie");
  expect(
    screen.queryByRole("button", { name: "Nouveau client" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Modifier" }),
  ).not.toBeInTheDocument();
  expect(
    visibleNavigation("SALES_AGENT").some((item) =>
      ["suppliers", "transfers"].includes(item.id),
    ),
  ).toBe(false);
  expect(
    visibleNavigation("STOCK_MANAGER").some((item) => item.id === "customers"),
  ).toBe(false);
});

it("crée un fournisseur sans ouvrir de compte utilisateur", async () => {
  const saved = vi.fn();
  mocks.api.mockResolvedValue(contact);
  render(
    <ContactForm
      kind="suppliers"
      item={null}
      onClose={vi.fn()}
      onSaved={saved}
    />,
  );
  fireEvent.change(screen.getByLabelText(/^Code fournisseur/), {
    target: { value: "FOU-FICTIF" },
  });
  fireEvent.change(screen.getByLabelText("Nom ou raison sociale"), {
    target: { value: "Fournisseur fictif" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer la fiche" }));
  await waitFor(() => expect(saved).toHaveBeenCalled());
  expect(mocks.api.mock.calls[0][0]).toBe("/suppliers");
  expect(JSON.parse(mocks.api.mock.calls[0][1].body).code).toBe("FOU-FICTIF");
  expect(mocks.api.mock.calls.some(([path]) => path === "/users")).toBe(false);
});

it("propose une modification versionnée et garde le code stable", () => {
  render(
    <ContactForm
      kind="customers"
      item={contact}
      onClose={vi.fn()}
      onSaved={vi.fn()}
    />,
  );
  expect(screen.getByLabelText(/^Code client/)).toBeDisabled();
  expect(screen.getByLabelText("Nom ou raison sociale")).toHaveValue(
    contact.name,
  );
  expect(
    screen.getByText(/ne calculent ni solde ni créance/),
  ).toBeInTheDocument();
});

it("impose aperçu puis confirmation explicite avant import", async () => {
  render(<ImportExport />);
  fireEvent.change(screen.getByLabelText("Fichier CSV ou Excel"), {
    target: {
      files: [new File(["SKU;Nom"], "fictif.csv", { type: "text/csv" })],
    },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Analyser sans importer" }),
  );
  expect(await screen.findByText("Stylo fictif")).toBeInTheDocument();
  const confirm = screen.getByRole("button", { name: "Confirmer et importer" });
  expect(confirm).toBeDisabled();
  expect(mocks.api.mock.calls.some(([path]) => path.includes("/confirm"))).toBe(
    false,
  );
  fireEvent.click(screen.getByLabelText(/J’ai vérifié les données/));
  fireEvent.click(confirm);
  expect(await screen.findByText("Import enregistré")).toBeInTheDocument();
  const request = mocks.api.mock.calls.find(([path]) =>
    path.includes("/confirm"),
  )!;
  expect(JSON.parse(request[1].body)).toEqual({
    confirmed: true,
    integrity: batch.integrity,
  });
});

it("bloque les erreurs et propose modèle, rapport et export", async () => {
  mocks.api.mockImplementation(async (path: string) =>
    path === "/imports/preview"
      ? { ...batch, report: { ...batch.report, errors: 1, invalid_rows: 1 } }
      : { items: [], total: 0 },
  );
  render(<ImportExport />);
  fireEvent.click(
    screen.getByRole("button", { name: "Télécharger le modèle fictif" }),
  );
  await waitFor(() =>
    expect(mocks.download).toHaveBeenCalledWith(
      "/imports/templates/products?format=xlsx",
      "modele-products.xlsx",
    ),
  );
  fireEvent.change(screen.getByLabelText("Fichier CSV ou Excel"), {
    target: { files: [new File(["bad"], "fictif.csv")] },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Analyser sans importer" }),
  );
  await screen.findByText(/Corrigez les erreurs bloquantes/);
  expect(
    screen.getByRole("button", { name: "Confirmer et importer" }),
  ).toBeDisabled();
  fireEvent.click(
    screen.getByRole("button", { name: "Télécharger le rapport d’erreurs" }),
  );
  await waitFor(() =>
    expect(mocks.download).toHaveBeenCalledWith(
      "/imports/batch-1/errors",
      "rapport-erreurs.csv",
    ),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Exporter le catalogue" }),
  );
  await waitFor(() =>
    expect(
      mocks.download.mock.calls.some(([path]) =>
        path.startsWith("/exports/products?"),
      ),
    ).toBe(true),
  );
});

it("permet une association fournisseur avec prix et unité explicites", async () => {
  const supplier = {
    ...contact,
    id: "supplier-1",
    code: "FOU-FICTIF",
    name: "Fournisseur fictif",
  };
  mocks.api.mockImplementation(async (path: string) =>
    path.startsWith("/suppliers?")
      ? { items: [supplier], total: 1 }
      : { items: [], total: 0 },
  );
  const product = {
    id: "product-1",
    packagings: [{ id: "box-1", name: "Boîte", is_active: true }],
  } as Product;
  render(<SuppliersPanel product={product} />);
  fireEvent.click(
    screen.getByRole("button", { name: "Associer un fournisseur" }),
  );
  await screen.findByRole("option", {
    name: "FOU-FICTIF · Fournisseur fictif",
  });
  fireEvent.change(screen.getByLabelText("Fournisseur"), {
    target: { value: supplier.id },
  });
  fireEvent.change(screen.getByLabelText("Référence chez ce fournisseur"), {
    target: { value: "000123" },
  });
  fireEvent.change(screen.getByLabelText("Dernier prix d’achat de référence"), {
    target: { value: "10.25" },
  });
  fireEvent.change(screen.getByLabelText("Conditionnement du prix"), {
    target: { value: "box-1" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l’association" }),
  );
  await waitFor(() =>
    expect(
      mocks.api.mock.calls.some(
        ([path, options]) =>
          path === "/products/product-1/suppliers" &&
          options?.method === "POST",
      ),
    ).toBe(true),
  );
});
