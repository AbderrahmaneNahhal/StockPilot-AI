import { useEffect, useRef, useState } from "react";
import { AlertCircle, Check, ChevronLeft, ChevronRight, Crosshair, FileText, Plus, Save, Trash2 } from "lucide-react";
import { ErrorMessage, Loading } from "../../components/feedback";
import { api, ApiError, request } from "../../services/client";
import { DOCUMENT_TYPES, documentDate } from "../../types/documents";
import type { DocumentDetail, Evidence, ExtractedField, Fields, Review } from "../../types/documents";
import { CatalogMatch } from "./CatalogMatch";

const HEADER: Record<string, string> = {
  document_type: "Type de pièce", supplier: "Fournisseur", number: "Numéro du document", date: "Date",
  currency: "Devise", total_excl_tax: "Total HT", tax: "TVA", total_incl_tax: "Total TTC",
};
const LINE: Record<string, string> = {
  reference: "Référence", description: "Désignation", quantity: "Quantité", packaging: "Conditionnement",
  unit_price: "Prix unitaire", discount: "Remise (%)", amount: "Montant HT",
};
const NUMBERS = new Set(["total_excl_tax", "tax", "total_incl_tax", "quantity", "unit_price", "discount", "amount"]);
const FIELD_STATE = { FOUND: "Extrait", AMBIGUOUS: "Ambigu", MISSING: "Manquant" };

interface Selection {
  label: string;
  field: ExtractedField;
  index: number;
}

function Preview({ doc, page, setPage, selection, onEvidence }: {
  doc: DocumentDetail;
  page: number;
  setPage: (page: number) => void;
  selection: Selection | null;
  onEvidence: (index: number) => void;
}) {
  const [picture, setPicture] = useState("");
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const proof = selection?.field.evidence[selection.index];
  const box = proof?.page === page ? proof.box : null;
  const pageInfo = doc.extraction?.pages.find((item) => item.page === page);
  useEffect(() => {
    const controller = new AbortController();
    let url: string | undefined;
    const path = `/documents/${doc.id}/pages/${page}`;
    void request(path, { signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]) })
      .then((response) => response.blob())
      .then((image) => {
        if (!controller.signal.aborted) {
          url = URL.createObjectURL(image);
          setPicture(url);
        }
      })
      .catch((err: Error) => { if (!controller.signal.aborted) setError(err.message); });
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url); };
  }, [doc.id, page, retry]);

  return <section className="surface document-preview" aria-label="Aperçu de l’original">
    <header><div><FileText size={18} /><h2>Document original</h2></div>
      <nav aria-label="Navigation des pages"><button className="icon-button" aria-label="Page précédente" disabled={page === 1} onClick={() => setPage(page - 1)}><ChevronLeft size={18} /></button>
        <span>Page {page} / {doc.page_count}</span><button className="icon-button" aria-label="Page suivante" disabled={page === doc.page_count} onClick={() => setPage(page + 1)}><ChevronRight size={18} /></button></nav>
    </header>
    <div className="document-preview-body">
      {error && <><ErrorMessage message={error} /><button className="secondary-button" onClick={() => { setError(""); setRetry((value) => value + 1); }}>Recharger l’aperçu</button></>}
      {!error && !picture && <Loading />}
      {picture && <div className="document-sheet"><img src={picture} alt={`Page ${page} du document original`} width={pageInfo?.width} height={pageInfo?.height} />
        {box && <span className="document-highlight" title={selection?.label} style={{ left: `${box[0] * 100}%`, top: `${box[1] * 100}%`, width: `${(box[2] - box[0]) * 100}%`, height: `${(box[3] - box[1]) * 100}%` }} />}
      </div>}
    </div>
    <footer>
      {pageInfo && <small>{pageInfo.engine === "pdfium" ? "Texte PDF natif" : "OCR Tesseract · français et arabe"}</small>}
      {selection && proof && <div className="document-proof" aria-live="polite">
        <strong>{selection.label}</strong>
        {selection.field.evidence.length > 1 && <label>Occurrence <select value={selection.index} onChange={(event) => onEvidence(Number(event.target.value))}>{selection.field.evidence.map((item, index) => <option key={index} value={index}>{index + 1} · Page {item.page}</option>)}</select></label>}
        <blockquote dir="auto">{proof.text}</blockquote>
        <small>Page {proof.page}{proof.confidence !== null && ` · Score OCR minimal ${Math.round(proof.confidence)}/100`}{selection.field.raw !== null && ` · Valeur brute ${selection.field.raw}`}</small>
      </div>}
    </footer>
  </section>;
}

function FieldControl({ name, label, value, source, disabled, change, show }: {
  name: string;
  label: string;
  value: string | null;
  source?: ExtractedField;
  disabled: boolean;
  change: (value: string) => void;
  show: (label: string, field: ExtractedField, proof: Evidence) => void;
}) {
  const proof = source?.evidence[0];
  const corrected = (source?.value ?? "") !== (value ?? "");
  return <div className="document-field">
    <label><span>{label}</span>{name === "document_type" ? <select value={value ?? ""} disabled={disabled} onChange={(event) => change(event.target.value)}>
      <option value="">Sélectionner</option>{Object.entries(DOCUMENT_TYPES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
    </select> : <input type={name === "date" ? "date" : "text"} dir="auto" inputMode={NUMBERS.has(name) ? "decimal" : undefined} maxLength={name === "currency" ? 3 : 250} value={value ?? ""} disabled={disabled} onChange={(event) => change(event.target.value)} />}</label>
    <div className="document-field-meta"><small className={corrected ? "document-corrected" : `field-${source?.state.toLowerCase() ?? "missing"}`}>
      {corrected ? `Corrigé${source?.value ? ` · Extrait ${source.value}` : ""}` : FIELD_STATE[source?.state ?? "MISSING"]}
    </small>{source && proof && <button type="button" className="text-button" aria-label={`Voir la preuve · ${label}`} onClick={() => show(label, source, proof)}><Crosshair size={14} /> P. {proof.page}</button>}</div>
  </div>;
}

function reviewBody(draft: Review) {
  const clean = (fields: Fields) => Object.fromEntries(Object.entries(fields).map(([key, value]) => {
    const trimmed = value?.trim();
    const normalized = key === "currency" ? trimmed?.toUpperCase() : NUMBERS.has(key) ? trimmed?.replace(/\s/g, "").replace(",", ".") : trimmed;
    return [key, normalized || null];
  }));
  return { header: clean(draft.header), lines: draft.lines.map(clean), source_lines: draft.source_lines };
}

export function DocumentReview({ doc, onResult, onReload }: {
  doc: DocumentDetail;
  onResult: (value: DocumentDetail) => void;
  onReload: () => Promise<void>;
}) {
  const [draft, setDraft] = useState<Review>(doc.review!);
  const [page, setPage] = useState(1);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [busy, setBusy] = useState(false);
  const [ack, setAck] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const preview = useRef<HTMLDivElement>(null);
  const readonly = doc.status === "VALIDATED";
  const dirty = JSON.stringify(draft) !== JSON.stringify(doc.review);
  const issues = doc.checks?.issues ?? [];

  function show(label: string, field: ExtractedField, proof: Evidence) {
    setSelection({ label, field, index: 0 });
    setPage(proof.page);
    if (window.matchMedia("(max-width: 1040px)").matches) preview.current?.scrollIntoView({ block: "start", behavior: "smooth" });
  }

  async function act(task: () => Promise<void>) {
    setError("");
    setBusy(true);
    try { await task(); }
    catch (err) { setError((err as Error).message); setConflict(err instanceof ApiError && err.status === 409); }
    finally { setBusy(false); }
  }

  function submit(validate: boolean) {
    void act(async () => {
      const result = await api<DocumentDetail>(`/documents/${doc.id}/${validate ? "validate" : "review"}`, {
        method: validate ? "POST" : "PUT",
        body: JSON.stringify(validate ? { version: doc.version, acknowledge_issues: ack } : { version: doc.version, ...reviewBody(draft) }),
      });
      setDraft(result.review!);
      onResult(result);
    });
  }

  function update(name: string, value: string, index?: number) {
    setDraft((current) => index === undefined
      ? { ...current, header: { ...current.header, [name]: value || null } }
      : { ...current, lines: current.lines.map((line, i) => i === index ? { ...line, [name]: value || null } : line) });
  }

  return <div className="document-review">
    <div className="document-preview-column" ref={preview}><Preview key={page} doc={doc} page={page} setPage={setPage} selection={selection} onEvidence={(index) => {
      if (selection) { setPage(selection.field.evidence[index].page); setSelection({ ...selection, index }); }
    }} /></div>
    <div className="document-review-column">
      {readonly && <div className="alert success" role="status"><Check size={18} /> Résultat documentaire validé le {documentDate(doc.validated_at!)} · Version {doc.validated_version}</div>}
      <section className="surface document-card"><header><h2>Informations extraites</h2><span>Version {doc.version}</span></header>
        <div className="document-field-grid">{Object.entries(HEADER).map(([key, label]) => <FieldControl key={key} name={key} label={label} value={draft.header[key]} source={doc.extraction?.header[key]} change={(value) => update(key, value)} disabled={readonly || busy} show={show} />)}</div>
      </section>
      <section className="surface document-card"><header><h2>Lignes de produits <small>{draft.lines.length}</small></h2>
        {!readonly && <button className="secondary-button" disabled={busy || draft.lines.length >= 400} onClick={() => setDraft({ ...draft, lines: [...draft.lines, {}], source_lines: [...draft.source_lines, null] })}><Plus size={16} /> Ajouter une ligne</button>}</header>
        {draft.lines.length === 0 && <p className="muted">Aucune ligne extraite.</p>}
        {draft.lines.map((line, index) => {
          const source = draft.source_lines[index];
          const match = !dirty && doc.checks?.matches.find((item) => item.line === index);
          const subtotal = !dirty && doc.checks?.calculated[`line_${index + 1}`];
          return <details className="document-line" key={`${source ?? "manual"}-${index}`} open={index === 0 || source === null}>
            <summary><span><strong>Ligne {index + 1}</strong> {line.reference && <code>{line.reference}</code>}</span><span dir="auto">{line.description || "Désignation à préciser"}</span><small>{line.quantity && `${line.quantity} ${line.packaging || ""}`}</small></summary>
            <div className="document-line-body">
              <div className="document-field-grid">{Object.entries(LINE).map(([key, label]) => <FieldControl key={key} name={key} label={label} value={line[key]} source={source !== null ? doc.extraction?.lines[source]?.[key] : undefined} change={(value) => update(key, value, index)} disabled={readonly || busy} show={show} />)}</div>
              {match && <small className="document-match">Catalogue {match.sku}{match.packaging && ` · ${match.packaging.label}`}{match.packaging?.quantity && ` · ${match.packaging.quantity} en unité de référence`}</small>}
              {subtotal && <small className="document-match">Montant recalculé {subtotal}</small>}
              {doc.matching_enabled && <CatalogMatch doc={doc} index={index} disabled={busy || dirty || conflict}
                readonly={readonly} onConfirm={(operation) => act(async () => {
                  const updated = await operation();
                  setDraft(updated.review!);
                  onResult(updated);
                })} />}
              {!readonly && <button disabled={busy} className="text-button danger" onClick={() => setDraft({ ...draft, lines: draft.lines.filter((_, i) => i !== index), source_lines: draft.source_lines.filter((_, i) => i !== index) })}><Trash2 size={14} /> Retirer cette ligne</button>}
            </div>
          </details>;
        })}
      </section>
      <section className="surface document-card document-issues"><header><h2><AlertCircle size={18} /> Contrôles métier</h2></header>
        {dirty && <p className="muted">Les contrôles seront recalculés à l’enregistrement.</p>}
        {!dirty && (issues.length ? <ul>{issues.map((issue, index) => <li key={index}><strong>{issue.line !== null ? `Ligne ${issue.line + 1} · ` : ""}{issue.field ? LINE[issue.field] || HEADER[issue.field] || "" : ""}</strong><span>{issue.message}</span></li>)}</ul> : <p>Aucune incohérence détectée.</p>)}
        {!dirty && doc.checks && Object.entries(doc.checks.calculated).filter(([key]) => key in HEADER).map(([key, value]) => <small className="document-match" key={key}>{HEADER[key]} recalculé {value}</small>)}
        {!readonly && !dirty && issues.length > 0 && <label className="checkbox-label"><input type="checkbox" checked={ack} onChange={(event) => setAck(event.target.checked)} /> J’ai vérifié les points signalés.</label>}
      </section>
      <ErrorMessage message={error} />
      {conflict && <button className="secondary-button" disabled={busy} onClick={() => void act(onReload)}>Recharger et abandonner les modifications locales</button>}
      {!readonly && <div className="document-actions">
        <button className="secondary-button" disabled={busy || !dirty || conflict} onClick={() => submit(false)}><Save size={17} /> Enregistrer les corrections</button>
        <button className="primary-button" disabled={busy || dirty || conflict || !draft.header.document_type || (issues.length > 0 && !ack)} onClick={() => submit(true)}><Check size={17} /> Valider le document</button>
      </div>}
      {doc.corrections.length > 0 && <section className="surface document-history"><h2>Historique des corrections</h2><ol>{doc.corrections.map((item) => <li key={item.changes.version}><strong>Version {item.changes.version} · {item.actor || item.actor_id}</strong><span>{documentDate(item.created_at)}</span></li>)}</ol></section>}
    </div>
  </div>;
}
