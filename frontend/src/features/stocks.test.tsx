import { beforeEach, expect, it, vi } from "vitest";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import {
  Stocks,
  ProductLookup,
  OperationForm,
  StockDashboard,
} from "../pages/Stocks";
import { visibleNavigation } from "./navigation";
import { formatQuantity, convertQuantity } from "./stockQuantities";
import type { Location } from "../types/stocks";

const mocks = vi.hoisted(() => ({
  api: vi.fn(),
  download: vi.fn(),
  role: "ADMIN",
}));
vi.mock("../services/client", () => ({ api: mocks.api, request: vi.fn() }));
vi.mock("../services/download", () => ({ download: mocks.download }));
vi.mock("./auth/SessionContext", () => ({
  useSession: () => ({ user: { id: "u", role: mocks.role } }),
}));
const locations: Location[] = [
  {
    id: "a",
    code: "DEP-FICTIF-1",
    name: "Dépôt fictif",
    type: "WAREHOUSE",
    is_active: true,
    address: "",
    description: "",
    vehicle_plate: "",
    responsible_id: null,
    sales_agent_id: null,
  },
  {
    id: "t",
    code: "CAM-FICTIF-1",
    name: "Camion fictif",
    type: "VEHICLE",
    is_active: true,
    address: "",
    description: "",
    vehicle_plate: "",
    responsible_id: null,
    sales_agent_id: null,
  },
];
const product = {
  id: "p",
  sku: "FICTIF-001",
  name: "Stylo fictif",
  is_active: true,
  packagings: [
    {
      id: "box",
      name: "Boîte",
      unit: "BOX",
      factor: "1",
      version: 1,
      is_reference: true,
      is_active: true,
      barcodes: [],
    },
    {
      id: "carton",
      name: "Carton",
      unit: "CARTON",
      factor: "20",
      version: 3,
      is_reference: false,
      is_active: true,
      barcodes: [
        {
          value: "000012345",
          id: "code",
          kind: "MANUFACTURER",
          format: "CODE128",
        },
      ],
    },
  ],
};
const stock = {
  product_id: "p",
  sku: "FICTIF-001",
  name: "Stylo fictif",
  location_id: "a",
  location: "Dépôt fictif",
  reference_unit: "Boîte",
  physical: "100",
  saleable: "95",
  reserved: "20",
  available: "75",
  damaged: "5",
  quarantine: "0",
  minimum: "80",
  state: "FAIBLE",
};
const page = (items: unknown[], total = items.length) => ({
  items,
  total,
  page: 1,
  page_size: 20,
});
beforeEach(() => {
  mocks.role = "ADMIN";
  mocks.api.mockReset();
  mocks.download.mockReset();
  mocks.api.mockImplementation(async (path: string) =>
    path.startsWith("/stock/locations")
      ? page(locations)
      : path.startsWith("/categories")
        ? page([])
        : path.startsWith("/products?")
          ? page([product])
          : path.startsWith("/stock/balances")
            ? page([stock])
            : page([]),
  );
});

it("affiche les quantités physiques, disponibles et non commercialisables", async () => {
  render(<Stocks />);
  expect(await screen.findByText("FAIBLE")).toBeInTheDocument();
  expect(screen.getByText("75")).toBeInTheDocument();
  expect(
    screen.getByRole("columnheader", { name: "Quarantaine" }),
  ).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Recherche des stocks"), {
    target: { value: "FICTIF-001" },
  });
  await waitFor(() =>
    expect(mocks.api).toHaveBeenCalledWith(
      expect.stringContaining("q=FICTIF-001"),
      expect.anything(),
    ),
  );
  fireEvent.change(screen.getByLabelText("État"), {
    target: { value: "reserved" },
  });
  await waitFor(() =>
    expect(mocks.api).toHaveBeenCalledWith(
      expect.stringContaining("state=reserved"),
      expect.anything(),
    ),
  );
});

it("pagine côté serveur sans charger le catalogue entier", async () => {
  mocks.api.mockImplementation(async (path: string) =>
    path.startsWith("/stock/locations")
      ? page(locations)
      : path.startsWith("/categories")
        ? page([])
        : page([stock], 4001),
  );
  render(<Stocks />);
  await screen.findByText("FAIBLE");
  fireEvent.click(screen.getByRole("button", { name: /Suivant/i }));
  await waitFor(() =>
    expect(mocks.api).toHaveBeenCalledWith(
      expect.stringContaining("page=2"),
      expect.anything(),
    ),
  );
  expect(
    mocks.api.mock.calls.some(([p]) => String(p).includes("page_size=4001")),
  ).toBe(false);
});

it("sélectionne le conditionnement du code exact sans incrément implicite", async () => {
  const pick = vi.fn();
  render(<ProductLookup onPick={pick} />);
  const input = screen.getByLabelText(
    "Rechercher un produit ou scanner un code-barres",
  );
  fireEvent.change(input, { target: { value: "000012345" } });
  await waitFor(() =>
    expect(pick).toHaveBeenCalledWith(product, product.packagings[1]),
  );
  expect(input).toHaveValue("");
  expect(pick).toHaveBeenCalledTimes(1);
});

it("prévisualise puis confirme les lignes avec facteur et version figés", async () => {
  const done = vi.fn();
  let resolveConfirm: (v: unknown) => void = () => {};
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/stock/operations/preview")
      return { id: "preview", entries: [] };
    if (path === "/stock/operations")
      return await new Promise((resolve) => {
        resolveConfirm = resolve;
      });
    if (path.startsWith("/products?")) return page([product]);
    return page([stock]);
  });
  render(
    <OperationForm
      places={locations}
      transfer
      onDone={done}
      onClose={vi.fn()}
    />,
  );
  fireEvent.change(screen.getByLabelText("Source"), { target: { value: "a" } });
  fireEvent.change(screen.getByLabelText("Destination"), {
    target: { value: "t" },
  });
  fireEvent.change(screen.getByLabelText("Motif obligatoire"), {
    target: { value: "Chargement fictif" },
  });
  fireEvent.change(
    screen.getByLabelText("Rechercher un produit ou scanner un code-barres"),
    { target: { value: "000012345" } },
  );
  await screen.findByText("FICTIF-001 · Stylo fictif");
  fireEvent.change(screen.getByLabelText("Quantité"), {
    target: { value: "5" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Ajouter la ligne" }));
  fireEvent.click(screen.getByRole("button", { name: "Prévisualiser" }));
  await screen.findByText("Aperçu validé");
  const preview = mocks.api.mock.calls.find(
    ([p]) => p === "/stock/operations/preview",
  )!;
  const payload = JSON.parse(preview[1].body);
  expect(payload.lines[0]).toMatchObject({
    quantity: "5",
    factor: "20",
    packaging_version: 3,
    packaging_id: "carton",
  });
  const confirm = screen.getByRole("button", { name: "Confirmer l’opération" });
  fireEvent.click(confirm);
  fireEvent.click(confirm);
  expect(
    mocks.api.mock.calls.filter(([p]) => p === "/stock/operations"),
  ).toHaveLength(1);
  expect(
    JSON.parse(
      mocks.api.mock.calls.find(([p]) => p === "/stock/operations")![1].body,
    ).idempotency_key,
  ).toBe(payload.idempotency_key);
  resolveConfirm({ id: "ok" });
  await waitFor(() => expect(done).toHaveBeenCalledOnce());
});

it("affiche un refus de disponibilité sans annoncer de succès", async () => {
  mocks.api.mockImplementation(async (path: string) => {
    if (path.startsWith("/stock/balances"))
      throw new Error("Stock disponible insuffisant.");
    return page([]);
  });
  render(<Stocks />);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Stock disponible insuffisant.",
  );
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
});

it("propose des écritures uniquement aux rôles autorisés", async () => {
  mocks.role = "SALES_AGENT";
  render(<Stocks view="vehicle-stock" />);
  await screen.findByText("FAIBLE");
  expect(
    screen.queryByRole("button", { name: "Charger / décharger" }),
  ).not.toBeInTheDocument();
  expect(screen.queryByText("Configurer")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Exporter XLSX" }),
  ).not.toBeInTheDocument();
  expect(
    visibleNavigation("SALES_AGENT").some((n) => n.id === "inventories"),
  ).toBe(false);
  expect(visibleNavigation("CUSTOMER").map((n) => n.id)).toEqual(["profile"]);
});

it("filtre le camion et permet de choisir un dépôt pour son chargement", async () => {
  render(<Stocks view="vehicle-stock" />);
  await screen.findByText("FAIBLE");
  expect(mocks.api).toHaveBeenCalledWith(
    expect.stringContaining("location_id=t"),
    expect.anything(),
  );
  fireEvent.click(screen.getByRole("button", { name: "Charger / décharger" }));
  const dialog = screen.getByRole("dialog");
  expect(
    within(dialog).getAllByRole("option", { name: /DEP-FICTIF-1/ }),
  ).toHaveLength(2);
});

it("rend un état vide sans stock fictif", async () => {
  mocks.api.mockResolvedValue(page([]));
  render(<Stocks />);
  expect(await screen.findByText("Aucun résultat")).toBeInTheDocument();
  expect(screen.getByText(/Aucun stock fictif/)).toBeInTheDocument();
});

it("exporte avec les filtres actifs", async () => {
  render(<Stocks />);
  await screen.findByText("FAIBLE");
  fireEvent.change(screen.getByLabelText("Emplacement"), {
    target: { value: "a" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Exporter XLSX" }));
  await waitFor(() =>
    expect(mocks.download).toHaveBeenCalledWith(
      expect.stringContaining("location_id=a"),
      expect.stringContaining(".xlsx"),
    ),
  );
});

it("distingue une ligne non comptée de zéro et réserve la validation à ADMIN", async () => {
  mocks.role = "STOCK_MANAGER";
  const inv = {
    id: "i",
    reference: "INV-FICTIF",
    location_id: "a",
    status: "IN_PROGRESS",
    reason: "Comptage fictif",
    lines: [
      {
        product_id: "p",
        sku: "FICTIF-001",
        name: "Fictif",
        theoretical: { saleable: "100", damaged: "0", quarantine: "0" },
        counted: null,
        differences: null,
        reason: "",
      },
    ],
  };
  mocks.api.mockImplementation(async (path: string) =>
    path === "/stock/inventories/i"
      ? inv
      : path.startsWith("/stock/inventories")
        ? page([inv])
        : path.startsWith("/stock/locations")
          ? page(locations)
          : page([]),
  );
  render(<Stocks view="inventories" />);
  fireEvent.click(await screen.findByRole("button", { name: "Ouvrir" }));
  await screen.findByText("Non renseigné");
  expect(
    screen.getByRole("button", { name: "Soumettre les comptages" }),
  ).toBeDisabled();
  expect(
    screen.queryByRole("button", { name: "Valider et ajuster le stock" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Compter" }));
  expect(screen.getByLabelText("Commercialisable compté")).toHaveValue(null);
});

it("calcule les indicateurs à partir des seules données API", async () => {
  mocks.api.mockResolvedValue({
    in_stock: 12,
    out_of_stock: 4,
    low_stock: 3,
    reserved: 2,
    damaged: 1,
    pending_inventories: 0,
    locations: [{ id: "a", name: "Dépôt fictif", references: 12 }],
    recent_movements: [],
    recent_transfers: [],
  });
  render(<StockDashboard />);
  expect(await screen.findByText("12")).toBeInTheDocument();
  expect(screen.getByText("Aucun mouvement enregistré.")).toBeInTheDocument();
  expect(screen.queryByText(/chiffre d’affaires/i)).not.toBeInTheDocument();
});

it("conserve les chiffres des grandes quantites et detecte les conversions non representables", () => {
  expect(formatQuantity("9007199254740993.123456")).toBe(
    BigInt("9007199254740993").toLocaleString("fr-MA") + ",123456",
  );
  expect(convertQuantity("5", "20.000000")).toBe("100");
  expect(convertQuantity("0.000001", "0.123456")).toBe("0.000000123456");
  expect(convertQuantity("NaN", "20")).toBeNull();
  expect(formatQuantity("-0.500000")).toBe("-0,5");
});

it("valide les codes des emplacements avec le motif HTML Unicode v", async () => {
  render(<Stocks view="stock-locations" />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Créer un emplacement" }),
  );
  const code = screen.getByLabelText("Code stable");
  const pattern = code.getAttribute("pattern")!;
  const valid = new RegExp("^(?:" + pattern + ")$", "v");
  expect(valid.test("DEP-FICTIF_1")).toBe(true);
  expect(valid.test("DEP FICTIF")).toBe(false);
});
