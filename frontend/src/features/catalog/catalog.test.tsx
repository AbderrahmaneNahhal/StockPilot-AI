import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Products } from "../../pages/Products";
import { ProductForm } from "./ProductForm";
import { visibleNavigation } from "../navigation";
import { Workspace } from "../../App";
import skuCases from "./sku-cases.json";

const mocks = vi.hoisted(() => ({
  api: vi.fn(),
  role: "ADMIN",
  authenticated: true,
}));
vi.mock("../../services/client", () => ({
  api: mocks.api,
  request: vi.fn(),
  logout: vi.fn(),
}));
vi.mock("../auth/SessionContext", () => ({
  useSession: () => ({
    user: mocks.authenticated
      ? {
          id: "test",
          username: "test",
          display_name: "Fictif",
          role: mocks.role,
        }
      : null,
    loading: false,
    error: "",
    retry: vi.fn(),
  }),
  SessionProvider: ({ children }: { children: unknown }) => children,
}));
const category = { id: "cat-1", name: "Écriture fictive", is_active: true };
const product = {
  id: "prod-1",
  sku: "TEST-001",
  name: "Stylo fictif",
  description: "",
  category_id: "cat-1",
  brand_id: null,
  category,
  brand: null,
  supplier_reference: null,
  characteristics: {},
  pieces_per_box: 50,
  is_active: true,
  is_demo: true,
  has_image: false,
  packagings: [
    {
      id: "box-1",
      name: "Boîte",
      unit: "BOX",
      factor: "1",
      is_reference: true,
      is_saleable: true,
      is_active: true,
      version: 1,
      barcodes: [
        { id: "code-1", value: "SP-TEST", kind: "INTERNAL", format: "CODE128" },
      ],
    },
  ],
  created_at: "",
  updated_at: "",
};

beforeEach(() => {
  mocks.role = "ADMIN";
  mocks.authenticated = true;
  mocks.api.mockReset();
  mocks.api.mockImplementation(async (path: string) =>
    path.startsWith("/products?")
      ? { items: [product], total: 45, page: 1, page_size: 20 }
      : path.startsWith("/categories")
        ? { items: [category], total: 1, page: 1, page_size: 100 }
        : { items: [], total: 0, page: 1, page_size: 100 },
  );
});

describe("Catalogue et permissions", () => {
  it.each(skuCases)(
    "valide le SKU $input dans le vrai attribut HTML",
    (testCase) => {
      render(
        <ProductForm
          categories={[category]}
          brands={[]}
          onClose={vi.fn()}
          onSaved={vi.fn()}
        />,
      );
      const input = screen.getByLabelText(/^SKU interne/) as HTMLInputElement;
      fireEvent.change(input, { target: { value: testCase.input } });
      expect(new RegExp(`^(?:${input.pattern})$`, "v").test(input.value)).toBe(
        testCase.valid,
      );
      expect(input.checkValidity()).toBe(testCase.valid);
    },
  );
  it("enregistre un SKU avec tirets sans les supprimer", async () => {
    mocks.api.mockResolvedValue(product);
    const saved = vi.fn();
    render(
      <ProductForm
        categories={[category]}
        brands={[]}
        onClose={vi.fn()}
        onSaved={saved}
      />,
    );
    fireEvent.change(screen.getByLabelText("Nom commercial"), {
      target: { value: "Stylo fictif" },
    });
    fireEvent.change(screen.getByLabelText(/^SKU interne/), {
      target: { value: "sty-bic-001" },
    });
    fireEvent.change(screen.getByLabelText("Catégorie"), {
      target: { value: category.id },
    });
    fireEvent.change(screen.getByLabelText("Facteur 2"), {
      target: { value: "20" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Enregistrer le produit" }),
    );
    await waitFor(() => expect(saved).toHaveBeenCalled());
    expect(JSON.parse(mocks.api.mock.calls[0][1].body).sku).toBe("STY-BIC-001");
  });
  it("affiche les produits et envoie recherche et pagination au serveur", async () => {
    render(<Products />);
    expect(await screen.findByText("Stylo fictif")).toBeInTheDocument();
    expect(screen.getByText("TEST-001")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Rechercher dans le catalogue"), {
      target: { value: "cahier" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Rechercher" }));
    await waitFor(() =>
      expect(
        mocks.api.mock.calls.some(
          ([path]) => path.includes("q=cahier") && path.includes("page=1"),
        ),
      ).toBe(true),
    );
    fireEvent.click(await screen.findByRole("button", { name: "Suivant" }));
    await waitFor(() =>
      expect(
        mocks.api.mock.calls.some(([path]) => path.includes("page=2")),
      ).toBe(true),
    );
  });
  it("retire les actions d’écriture au commercial", async () => {
    mocks.role = "SALES_AGENT";
    render(<Products />);
    expect(await screen.findByText("Stylo fictif")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Nouveau produit" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Modifier" }),
    ).not.toBeInTheDocument();
    expect(
      visibleNavigation("SALES_AGENT").some((item) => item.id === "users"),
    ).toBe(false);
    expect(visibleNavigation("CUSTOMER").map((item) => item.id)).toEqual([
      "profile",
    ]);
  });
  it("protège les routes administratives même après navigation directe", async () => {
    mocks.role = "SALES_AGENT";
    window.location.hash = "users";
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Offline")));
    render(<Workspace />);
    expect(
      await screen.findByRole("heading", { name: "Accès non autorisé" }),
    ).toBeInTheDocument();
    expect(mocks.api).not.toHaveBeenCalled();
  });
  it("affiche la connexion pour une route privée sans session", async () => {
    mocks.authenticated = false;
    window.location.hash = "products";
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Offline")));
    render(<Workspace />);
    expect(
      await screen.findByRole("button", { name: "Se connecter" }),
    ).toBeInTheDocument();
    expect(mocks.api).not.toHaveBeenCalled();
  });
  it("bloque un facteur nul dans le formulaire et conserve la référence à 1", async () => {
    render(
      <ProductForm
        categories={[category]}
        brands={[]}
        onClose={vi.fn()}
        onSaved={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("Facteur 1")).toHaveValue(1);
    fireEvent.change(screen.getByLabelText("Facteur 2"), {
      target: { value: "0" },
    });
    fireEvent.submit(
      screen
        .getByRole("button", { name: "Enregistrer le produit" })
        .closest("form")!,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "strictement positif",
    );
    expect(mocks.api).not.toHaveBeenCalled();
  });
  it("affiche une erreur API au lieu d’un catalogue fictif", async () => {
    mocks.api.mockRejectedValue(new Error("Catalogue inaccessible."));
    render(<Products />);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Catalogue inaccessible.",
    );
    expect(screen.queryByText("Stylo fictif")).not.toBeInTheDocument();
  });
});
