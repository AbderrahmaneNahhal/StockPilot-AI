import { useState } from "react";
import { Search } from "lucide-react";
import { ErrorMessage } from "../../components/feedback";
import { api } from "../../services/client";
import { catalogFallbackLabels } from "../../types/documents";
import type { CatalogMatchResult } from "../../types/documents";

type SearchResult = Pick<CatalogMatchResult, "state" | "candidates" | "fallback">;
const stateLabels: Record<SearchResult["state"], string> = {
  EXACT: "Référence exacte", PROPOSED: "Produit à vérifier", AMBIGUOUS: "Plusieurs produits plausibles",
  UNKNOWN: "Produit à identifier", CONTRADICTORY: "Informations contradictoires",
};
const meanings: Record<string, string> = {
  sku: "SKU", barcode: "Code-barres", supplier_reference: "Référence fournisseur", validated_alias: "Alias validé",
  supplier_alias: "Alias fournisseur", designation: "Désignation exacte", supplier_designation: "Désignation fournisseur",
  trigram: "Termes proches", terms: "Termes commerciaux",
};
const attributes: Record<string, string> = {
  pages: "nombre de pages", format: "format", color: "couleur", grid: "carreaux", ruling: "réglure",
  family: "famille", dimensions: "dimensions", brand: "marque", packaging: "conditionnement",
};

export function IntelligentProducts({ openProduct }: { openProduct: (id: string) => void }) {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<SearchResult>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function search() {
    setBusy(true);
    setResult(undefined);
    setError("");
    try {
      setResult(await api<SearchResult>(`/products/intelligent-search?${new URLSearchParams({ q: query.trim() })}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "La recherche a échoué.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="surface intelligent-products" aria-label="Recherche intelligente de produits">
    <h2>Recherche intelligente de produits</h2>
    <form className="catalog-search" onSubmit={(event) => { event.preventDefault(); if (query.trim() && !busy) void search(); }}>
      <Search size={18} />
      <input aria-label="Désignation multilingue" placeholder="Désignation, alias ou SKU" dir="auto" maxLength={200}
        value={query} onChange={(event) => setQuery(event.target.value)} />
      <button className="primary-button" disabled={busy || !query.trim()}>{busy ? "Recherche en cours…" : "Trouver les candidats"}</button>
    </form>
    <ErrorMessage message={error} />
    {result && <div aria-live="polite">
      <p><strong>{stateLabels[result.state]}</strong></p>
      {result.fallback && <small role="status">Recherche lexicale utilisée. {catalogFallbackLabels[result.fallback]}</small>}
      {result.candidates.length ? <ul>{result.candidates.map((item) => <li key={item.product_id}>
        <div><button type="button" className="text-button" onClick={() => openProduct(item.product_id)}>{item.sku}</button> · <bdi>{item.name}</bdi></div>
        <small>{[...Object.keys(item.sources).map((method) => meanings[method]),
          item.retrieval?.dense && (item.retrieval.dense.source_kind === "alias" ? "Alias rapproché par le modèle" : "Recherche sémantique")].filter(Boolean).join(" · ")}</small>
        {item.conflicts.length > 0 && <small className="intelligent-conflict">Contradictions · {item.conflicts.map((key) => attributes[key] || key).join(", ")}</small>}
      </li>)}</ul> : <p>Aucun candidat trouvé.</p>}
    </div>}
  </section>;
}
