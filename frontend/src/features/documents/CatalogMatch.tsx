import { useState } from "react";
import { ErrorMessage } from "../../components/feedback";
import { api } from "../../services/client";
import { catalogFallbackLabels } from "../../types/documents";
import type { CatalogCandidate, CatalogMatchResult, DocumentDetail } from "../../types/documents";

const states = {
  EXACT: "Correspondance exacte à confirmer", PROPOSED: "Correspondance proposée",
  AMBIGUOUS: "Plusieurs produits plausibles", UNKNOWN: "Produit non identifié",
  CONTRADICTORY: "Informations contradictoires",
};
const methods: Record<string, string> = {
  sku: "SKU", barcode: "Code-barres", supplier_reference: "Référence fournisseur",
  supplier_alias: "Alias fournisseur validé", validated_alias: "Alias validé",
  supplier_designation: "Désignation fournisseur", designation: "Désignation normalisée",
  trigram: "Similarité lexicale", terms: "Termes commerciaux", manual: "Sélection manuelle",
};
const attributes: Record<string, string> = {
  pages: "nombre de pages", format: "format", color: "couleur", grid: "taille des carreaux",
  ruling: "réglure", family: "famille", dimensions: "dimensions", brand: "marque", packaging: "conditionnement",
};
const alerts: Record<string, string> = {
  identifier_conflict: "La référence contredit un autre indice de la ligne.",
  unknown_reference: "La référence indiquée est inconnue dans ce contexte.",
  incompatible_attributes: "Les attributs commerciaux sont incompatibles.",
  missing_packaging: "Précisez le conditionnement si la pièce le permet.",
};

export function CatalogMatch({ doc, index, disabled, readonly, onConfirm }: {
  doc: DocumentDetail; index: number; disabled: boolean; readonly: boolean;
  onConfirm: (operation: () => Promise<DocumentDetail>) => Promise<void>;
}) {
  const [result, setResult] = useState<CatalogMatchResult>();
  const [selected, setSelected] = useState("");
  const [q, setQuery] = useState("");
  const [scope, setScope] = useState<"" | "supplier" | "global">("");
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const path = `/documents/${doc.id}/lines/${index}/catalog`;
  const confirmed = doc.checks?.catalog_confirmations?.[String(index)];

  async function lookup(search = "") {
    setBusy(true);
    setError("");
    try {
      const next = await api<CatalogMatchResult>(`${path}${search ? `?${new URLSearchParams({ q: search })}` : ""}`);
      if (!search) setSelected((previous) => previous || next.confirmed?.product_id || next.proposed_product_id || "");
      setResult(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rapprochement indisponible.");
    } finally {
      setBusy(false);
    }
  }

  function choose(id: string) {
    setSelected(id);
    setScope("");
    setAck(false);
  }

  const choice = result?.candidates.find((item) => item.product_id === selected);
  const contradicted = result?.state === "CONTRADICTORY" || Boolean(choice?.conflicts.length) ||
    (result?.state === "EXACT" && selected !== result.proposed_product_id);
  const needsAck = Boolean(selected && (contradicted || !choice));
  const blocked = busy || disabled;

  function candidate(item: CatalogCandidate) {
    return <li key={item.product_id}>
      <label>
        {!readonly && <input type="radio" name={`catalog-line-${index}`} checked={selected === item.product_id} onChange={() => choose(item.product_id)} />}
        <span><strong>{item.sku}</strong> · <bdi>{item.name}</bdi>{result?.proposed_product_id === item.product_id && <small> · Proposition</small>}</span>
      </label>
      <small>{[...Object.keys(item.sources).map((source) => methods[source]),
        item.retrieval?.dense && (item.retrieval.dense.source_kind === "alias" ? "Alias rapproché par le modèle" : "Recherche sémantique"),
        item.packaging?.label].filter(Boolean).join(" · ")}</small>
      {item.compatible.length > 0 && <small>Attributs compatibles · {item.compatible.map((key) => attributes[key] || key).join(", ")}</small>}
      {item.unverified.length > 0 && <small>Attributs à vérifier · {item.unverified.map((key) => attributes[key] || key).join(", ")}</small>}
      {item.conflicts.length > 0 && <small className="field-ambiguous">Contradictions · {item.conflicts.map((key) => attributes[key] || key).join(", ")}</small>}
    </li>;
  }

  return <section className="catalog-match" aria-label={`Rapprochement de la ligne ${index + 1}`}>
    {confirmed && <p className="document-match"><strong>Produit confirmé</strong> · {confirmed.sku} · <bdi>{confirmed.name}</bdi></p>}
    {!result && <button type="button" className="secondary-button" disabled={blocked} onClick={() => void lookup()}>
      {busy ? "Recherche en cours…" : "Rapprocher avec le catalogue"}
    </button>}
    <ErrorMessage message={error} />
    {result && <>
      <h3>{states[result.state]}</h3>
      {result.fallback && <>
        <small role="status">Recherche lexicale utilisée. {catalogFallbackLabels[result.fallback]}</small>
        <button type="button" className="secondary-button" disabled={blocked} onClick={() => void lookup()}>Relancer la recherche sémantique</button>
      </>}
      <dl><dt>Désignation originale</dt><dd dir="auto">{result.original_extracted || result.original || "Indisponible"}</dd>
        <dt>Désignation normalisée</dt><dd dir="auto">{result.normalized || "Indisponible"}</dd></dl>
      {result.alerts.length > 0 && <ul className="catalog-alerts">{result.alerts.map((alert) => <li key={alert}>{alerts[alert]}</li>)}</ul>}
      <fieldset disabled={blocked || readonly}><legend>Candidats du catalogue</legend>
        {result.candidates.length > 0 ? <ul className="catalog-options">{result.candidates.map(candidate)}</ul> : <p>Aucun candidat trouvé.</p>}
      </fieldset>
      {!readonly && <>
        <div className="catalog-search">
          <label>Rechercher un autre produit<input value={q} maxLength={120} onChange={(event) => setQuery(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && q.trim() && !blocked) void lookup(q.trim()); }} /></label>
          <button type="button" className="secondary-button" disabled={blocked || !q.trim()} onClick={() => void lookup(q.trim())}>Rechercher</button>
        </div>
        {result.manual_candidates.length > 0 && <fieldset disabled={blocked}><legend>Résultats de la recherche manuelle</legend><ul className="catalog-options">
          {result.manual_candidates.filter((item) => !result.candidates.some((other) => other.product_id === item.product_id)).map((item) => <li key={item.product_id}><label>
            <input type="radio" name={`catalog-line-${index}`} checked={selected === item.product_id} onChange={() => choose(item.product_id)} />
            <span><strong>{item.sku}</strong> · <bdi>{item.name}</bdi></span>
          </label></li>)}
        </ul></fieldset>}
        {needsAck && <label className="checkbox-label"><input type="checkbox" checked={ack} disabled={blocked} onChange={(event) => setAck(event.target.checked)} /> J’ai vérifié ce choix sur le document original.</label>}
        {selected && !contradicted && Boolean(result.normalized) && <label className="catalog-alias">Alias validé <select value={scope} onChange={(event) => setScope(event.target.value as typeof scope)} disabled={blocked}>
          <option value="">Sans alias</option>
          {result.supplier && <option value="supplier">Pour {result.supplier.name}</option>}
          <option value="global">Pour tous les fournisseurs</option>
        </select></label>}
        <button type="button" className="primary-button" disabled={blocked || !selected || (needsAck && !ack)} onClick={() => void onConfirm(() =>
          api<DocumentDetail>(path, { method: "PUT", body: JSON.stringify({ version: doc.version,
            product_id: selected, acknowledge_conflict: ack, alias_scope: scope || null }) }))}>Confirmer le produit</button>
      </>}
    </>}
  </section>;
}
