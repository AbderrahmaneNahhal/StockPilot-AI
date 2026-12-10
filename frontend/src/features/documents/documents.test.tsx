import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Documents } from "../../pages/Documents";
import { visibleNavigation } from "../navigation";
import { DocumentReview } from "./DocumentReview";
import type { CatalogMatchResult, DocumentDetail } from "../../types/documents";

const doc: DocumentDetail = {
  id: "650ee964-1033-4d09-97b6-70a5f737fc8b", filename: "fictif.pdf", media_type: "application/pdf",
  document_type: "INVOICE", created_at: "2026-12-07T12:00:00Z", status: "REVIEW", page_count: 1, pages_done: 1, version: 3,
  max_attempts: 3, sha256: "a".repeat(64), size: 2500, attempts: [], corrections: [], validated_at: null, validated_version: null,
  extraction: { header: { number: { state: "FOUND", value: "FICT-001", raw: "FICT-001", evidence: [] } }, lines: [], pages: [] },
  review: { header: { document_type: "INVOICE", number: "FICT-001", total_incl_tax: "10" }, lines: [], source_lines: [] },
  checks: { issues: [{ code: "MISSING_HEADER", line: null, field: "supplier", message: "Champ documentaire à compléter." }], matches: [], calculated: {} },
};
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

describe("Documents intelligents", () => {
  it("limite la navigation aux rôles documentaires", () => {
    for (const role of ["ADMIN", "STOCK_MANAGER", "SALES_AGENT", "CUSTOMER"] as const) {
      expect(visibleNavigation(role).some((item) => item.id === "documents")).toBe(role === "ADMIN" || role === "STOCK_MANAGER");
    }
  });

  it("filtre la liste, affiche la date et ouvre l’import", async () => {
    window.history.replaceState(null, "", "#documents");
    const fetchMock = vi.fn(async () => json({ items: [doc], total: 1, page: 1, page_size: 20 }));
    vi.stubGlobal("fetch", fetchMock);
    render(<Documents />);
    expect(await screen.findByRole("link", { name: /fictif.pdf/ })).toBeVisible();
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "fictif" } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("q=fictif"), expect.any(Object)));
    fireEvent.click(screen.getByRole("button", { name: "Importer un document" }));
    expect(screen.getByRole("dialog", { name: "Importer un document" })).toBeVisible();
  });

  it("envoie les corrections décimales sous la version affichée et conserve la saisie après un conflit", async () => {
    const fetchMock = vi.fn(async (_url: string, options: RequestInit) => options.method === "PUT"
      ? json({ detail: "La version a changé." }, 409) : json({}, 404));
    vi.stubGlobal("fetch", fetchMock);
    render(<DocumentReview doc={doc} onResult={vi.fn()} onReload={vi.fn()} />);
    const validate = screen.getByRole("button", { name: "Valider le document" });
    expect(validate).toBeDisabled();
    fireEvent.click(screen.getByLabelText("J’ai vérifié les points signalés."));
    expect(validate).toBeEnabled();
    fireEvent.change(screen.getByLabelText("Total TTC"), { target: { value: "23,10" } });
    expect(validate).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer les corrections" }));
    await screen.findByText("La version a changé.");
    const save = fetchMock.mock.calls.find(([url]) => url.endsWith("/review"));
    expect(JSON.parse(save![1].body as string)).toMatchObject({ version: 3, header: { total_incl_tax: "23.10" } });
    expect(screen.getByLabelText("Total TTC")).toHaveValue("23,10");
  });

  it("demande un choix explicite en cas d’alias ambigu et confirme sous la version affichée", async () => {
    const review = { ...doc, matching_enabled: true, review: { ...doc.review!,
      lines: [{ description: "دفتر مربعات", packaging: "Pièce" }], source_lines: [0] } };
    const match: CatalogMatchResult = { state: "AMBIGUOUS", original: "دفتر مربعات", original_extracted: "دفتر مربعات",
      normalized: "cahier damier", language: "ar", proposed_product_id: null, supplier: { id: "f", name: "Atelier" },
      confirmed: null, alerts: [], manual_candidates: [], candidates: ["P-48", "P-96"].map((sku) => ({
        sku, product_id: sku, name: `Cahier ${sku}`, sources: { supplier_alias: 1 }, compatible: [],
        unverified: [], conflicts: [], score: 85, packaging: null,
      })) };
    const onResult = vi.fn();
    const fetchMock = vi.fn(async (url: string, options: RequestInit) => url.endsWith("/catalog")
      ? json(options.method === "PUT" ? { ...review, version: 4 } : match) : json({}, 404));
    vi.stubGlobal("fetch", fetchMock);
    render(<DocumentReview doc={review} onResult={onResult} onReload={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Rapprocher avec le catalogue" }));
    await screen.findByRole("heading", { name: "Plusieurs produits plausibles" });
    expect(screen.getByText("cahier damier")).toBeVisible();
    const confirm = screen.getByRole("button", { name: "Confirmer le produit" });
    expect(confirm).toBeDisabled();
    fireEvent.click(screen.getByRole("radio", { name: /P-96/ }));
    fireEvent.change(screen.getByLabelText("Alias validé"), { target: { value: "supplier" } });
    fireEvent.click(confirm);
    await waitFor(() => expect(onResult).toHaveBeenCalledWith({ ...review, version: 4 }));
    const request = fetchMock.mock.calls.find(([, options]) => options.method === "PUT");
    expect(JSON.parse(request![1].body as string)).toEqual({ version: 3, product_id: "P-96", alias_scope: "supplier", acknowledge_conflict: false });
  });
});
