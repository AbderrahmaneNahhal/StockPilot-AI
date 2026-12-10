import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { IntelligentProducts } from "./IntelligentProducts";

it("explains a semantic candidate and opens its catalogue record only after selection", async () => {
  const open = vi.fn();
  const request = vi.fn(async () => new Response(JSON.stringify({ state: "UNKNOWN", candidates: [{
    product_id: "test-product", sku: "TEST-A4", name: "Chemise A4", sources: {}, conflicts: [],
    retrieval: { dense: { rank: 1, source_kind: "enriched" } },
  }] })));
  vi.stubGlobal("fetch", request);
  render(<IntelligentProducts openProduct={open} />);
  fireEvent.change(screen.getByLabelText("Désignation multilingue"), { target: { value: "غلاف ورق" } });
  fireEvent.click(screen.getByRole("button", { name: "Trouver les candidats" }));
  expect(await screen.findByText("Recherche sémantique")).toBeVisible();
  expect(screen.getByText("Produit à identifier")).toBeVisible();
  expect(open).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "TEST-A4" }));
  expect(open).toHaveBeenCalledWith("test-product");
});

it("shows the lexical fallback reason and keeps the query for a manual retry", async () => {
  const request = vi.fn(async () => new Response(JSON.stringify({ state: "UNKNOWN", candidates: [], fallback: "saturated" })));
  vi.stubGlobal("fetch", request);
  render(<IntelligentProducts openProduct={vi.fn()} />);
  const query = screen.getByLabelText("Désignation multilingue");
  fireEvent.change(query, { target: { value: "Chemise A4" } });
  fireEvent.click(screen.getByRole("button", { name: "Trouver les candidats" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Encodeur occupé.");
  expect(query).toHaveValue("Chemise A4");
  expect(request).toHaveBeenCalledTimes(1);
});
