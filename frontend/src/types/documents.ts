export type DocumentStatus = "QUEUED" | "PROCESSING" | "REVIEW" | "FAILED" | "VALIDATED";
export type DocumentType = "INVOICE" | "DELIVERY_NOTE";

export const DOCUMENT_TYPES: Record<DocumentType, string> = { INVOICE: "Facture fournisseur", DELIVERY_NOTE: "Bon de livraison" };
export const documentDate = (date: string) => new Intl.DateTimeFormat("fr-MA", {
  dateStyle: "medium", timeStyle: "short",
}).format(new Date(date));

export interface DocumentSummary {
  id: string;
  filename: string;
  media_type: string;
  document_type: DocumentType | null;
  created_at: string;
  status: DocumentStatus;
  page_count: number;
  pages_done: number;
  version: number;
}

export type Engine = "pdfium" | "tesseract";
export interface Evidence {
  page: number;
  text: string;
  box: [number, number, number, number] | null;
  engine: Engine;
  confidence: number | null;
}
export interface ExtractedField {
  state: "FOUND" | "AMBIGUOUS" | "MISSING";
  raw: string | null;
  value: string | null;
  evidence: Evidence[];
}
export type Fields = Record<string, string | null>;
export interface Review {
  header: Fields;
  lines: Fields[];
  source_lines: (number | null)[];
}
export interface CatalogCandidate {
  product_id: string; sku: string; name: string; score: number; sources: Record<string, number>;
  compatible: string[]; conflicts: string[]; unverified: string[];
  packaging: { id: string; label: string; unit: string } | null;
  retrieval?: Record<string, { rank: number; source_kind?: string }>;
}
export interface CatalogConfirmation {
  product_id: string; sku: string; name: string; confirmed_at: string; version: number;
}
export interface CatalogMatchResult {
  state: "EXACT" | "PROPOSED" | "AMBIGUOUS" | "UNKNOWN" | "CONTRADICTORY";
  original: string; original_extracted: string | null; normalized: string; language: string;
  proposed_product_id: string | null; candidates: CatalogCandidate[]; alerts: string[];
  supplier: { id: string; name: string } | null; confirmed: CatalogConfirmation | null;
  manual_candidates: Pick<CatalogCandidate, "product_id" | "sku" | "name">[];
  fallback?: "timeout" | "encoder_unavailable" | "saturated" | "empty_index" | null;
}
export const catalogFallbackLabels: Record<NonNullable<CatalogMatchResult["fallback"]>, string> = {
  timeout: "Délai de l’encodeur dépassé.",
  encoder_unavailable: "Encodeur indisponible.",
  saturated: "Encodeur occupé.",
  empty_index: "Index sémantique indisponible pour cette recherche.",
};
export interface DocumentDetail extends DocumentSummary {
  max_attempts: number;
  matching_enabled?: boolean;
  sha256: string;
  size: number;
  attempts: {
    number: number;
    status: "RUNNING" | "SUCCEEDED" | "FAILED" | "INTERRUPTED";
    error_code: string | null;
    error: string | null;
    started_at: string;
    finished_at: string | null;
  }[];
  extraction: {
    header: Record<string, ExtractedField>;
    lines: Record<string, ExtractedField>[];
    pages: { page: number; engine: Engine; width: number; height: number; seconds: number }[];
  } | null;
  review: Review | null;
  checks: {
    issues: { code: string; message: string; line: number | null; field: string | null }[];
    matches: { line: number; sku: string; packaging: { label: string; quantity: string | null } | null }[];
    calculated: Record<string, string>;
    catalog_confirmations?: Record<string, CatalogConfirmation>;
  } | null;
  corrections: { created_at: string; actor_id: string; actor: string | null; changes: { version: number } }[];
  validated_at: string | null;
  validated_version: number | null;
}
