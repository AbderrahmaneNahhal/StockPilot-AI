import { useEffect, useState } from "react";
import { ArrowLeft, ChevronRight, Download, FileText, RotateCcw, Search, Upload } from "lucide-react";
import { ErrorMessage, Loading, Modal, Pagination } from "../components/feedback";
import { DocumentReview } from "../features/documents/DocumentReview";
import { usePage } from "../hooks/usePage";
import { api } from "../services/client";
import { download } from "../services/download";
import type { Page } from "../types/catalog";
import type { DocumentDetail, DocumentStatus, DocumentSummary } from "../types/documents";
import { DOCUMENT_TYPES, documentDate } from "../types/documents";
import "../documents.css";

const STATUS: Record<DocumentStatus, string> = {
  QUEUED: "En attente",
  PROCESSING: "En traitement",
  REVIEW: "À vérifier",
  FAILED: "Échec",
  VALIDATED: "Validé",
};
const ATTEMPT_STATUS = { RUNNING: "En cours", SUCCEEDED: "Terminé", FAILED: "Échec", INTERRUPTED: "Interrompu" };
const pending = (status?: DocumentStatus) => status === "QUEUED" || status === "PROCESSING";
const docId = () => /^#documents\/([\da-f-]{36})$/i.exec(window.location.hash)?.[1];

function Badge({ status }: { status: DocumentStatus }) {
  return <span className={`document-status document-${status.toLowerCase()}`}>{STATUS[status]}</span>;
}

export function Documents({ admissionOpen = true }: { admissionOpen?: boolean }) {
  const [selected, setSelected] = useState(docId);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    const navigate = () => setSelected(docId());
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  return selected ? <DocumentDetails key={selected} id={selected} notice={notice} admissionOpen={admissionOpen} /> : <DocumentList admissionOpen={admissionOpen} onImported={(item) => {
    setNotice(item.duplicate ? "Ce fichier avait déjà été importé dans votre espace." : "Document importé. Le traitement a été ajouté à la file.");
    window.location.hash = `documents/${item.id}`;
  }} onOpen={() => setNotice("")} />;
}

function DocumentList({ onImported, onOpen, admissionOpen }: {
  admissionOpen: boolean;
  onImported: (item: DocumentSummary & { duplicate: boolean }) => void;
  onOpen: () => void;
}) {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [type, setType] = useState("");
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [upload, setUpload] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const params = new URLSearchParams({ q, page: String(page), ...(status ? { status } : {}), ...(type ? { document_type: type } : {}) });
  const listing = usePage<Page<DocumentSummary>>(`/documents?${params}`, refresh);
  useEffect(() => {
    if (listing.loading || !(pending(status as DocumentStatus) || listing.data?.items.some((doc) => pending(doc.status)))) return;
    const timer = window.setTimeout(() => setRefresh((value) => value + 1), 3000);
    return () => window.clearTimeout(timer);
  }, [listing.data, listing.loading, status]);
  async function submit(body: FormData) {
    setError("");
    setBusy(true);
    try {
      const item = await api<DocumentSummary & { duplicate: boolean }>("/documents", { method: "POST", body });
      onImported(item);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return <div className="documents-page">
    <div className="document-heading">
      <div><h1>Documents intelligents</h1><p>Importez et vérifiez vos factures fournisseurs et bons de livraison.</p></div>
      <button className="primary-button" disabled={!admissionOpen} onClick={() => { setError(""); setUpload(true); }}><Upload size={17} /> Importer un document</button>
    </div>
    {!admissionOpen && <p role="status">Les nouveaux traitements documentaires sont temporairement suspendus.</p>}
    <div className="surface documents-list">
      <div className="document-filters">
        <label><span>Rechercher</span><div className="document-search"><Search size={16} /><input type="search" value={q} placeholder="Nom du fichier" onChange={(event) => { setQ(event.target.value); setPage(1); }} /></div></label>
        <label><span>Statut</span><select value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }}><option value="">Tous les statuts</option>{Object.entries(STATUS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label><span>Type de pièce</span><select value={type} onChange={(event) => { setType(event.target.value); setPage(1); }}><option value="">Tous les types</option>{Object.entries(DOCUMENT_TYPES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <button className="secondary-button" aria-label="Actualiser la liste" onClick={() => setRefresh((value) => value + 1)}><RotateCcw size={16} /></button>
      </div>
      <ErrorMessage message={listing.error} />
      {!listing.data && listing.loading && <Loading />}
      {listing.data && (listing.data.items.length ? <>
        <table className="data-table document-table">
          <thead><tr><th>Document</th><th>Type de pièce</th><th>Date d’ajout</th><th>Statut</th></tr></thead>
          <tbody>{listing.data.items.map((doc) => <tr key={doc.id}>
            <td><a className="document-file" href={`#documents/${doc.id}`} onClick={onOpen}><span className="document-file-icon"><FileText size={18} /></span><span><strong>{doc.filename}</strong><small>{doc.page_count} page{doc.page_count > 1 ? "s" : ""} · {doc.media_type.split("/")[1].toUpperCase()}</small></span><ChevronRight size={16} /></a></td>
            <td>{doc.document_type ? DOCUMENT_TYPES[doc.document_type] : "Type indéterminé"}</td>
            <td>{documentDate(doc.created_at)}</td>
            <td><Badge status={doc.status} /></td>
          </tr>)}</tbody>
        </table>
        <Pagination page={page} total={listing.data.total} pageSize={listing.data.page_size} onPage={setPage} />
      </> : <div className="empty-state"><FileText size={28} /><h2>Aucun document</h2><p>{q || status || type ? "Aucun résultat pour ces filtres." : "Importez une pièce PDF, PNG ou JPEG pour commencer."}</p></div>)}
    </div>
    {upload && <Modal title="Importer un document" onClose={() => { if (!busy) setUpload(false); }}>
      <form className="document-upload" onSubmit={(event) => { event.preventDefault(); void submit(new FormData(event.currentTarget)); }}>
        <label><span>Fichier PDF, PNG ou JPEG</span><input name="file" type="file" accept=".pdf,.png,.jpg,.jpeg" required disabled={busy} /></label>
        <small>5 Mo maximum. L’original est conservé dans votre espace documentaire.</small>
        <ErrorMessage message={error} />
        <div className="form-actions"><button type="submit" className="primary-button" disabled={busy || !admissionOpen}><Upload size={16} /> {busy ? "Vérification du fichier…" : "Importer et traiter"}</button></div>
      </form>
    </Modal>}
  </div>;
}

function DocumentDetails({ id, notice, admissionOpen }: { id: string; notice: string; admissionOpen: boolean }) {
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [pollFailed, setPollFailed] = useState(false);
  const [loading, setLoading] = useState(true);
  const [edited, setEdited] = useState(0);
  const path = `/documents/${id}`;
  const status = doc?.status;
  useEffect(() => {
    const controller = new AbortController();
    let timer: number;
    async function load() {
      try {
        const result = await api<DocumentDetail>(path, { signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]) });
        if (controller.signal.aborted) return;
        setDoc(result);
        setError("");
        setPollFailed(false);
        if (pending(result.status)) timer = window.setTimeout(() => void load(), 1200);
      } catch (err) {
        if (controller.signal.aborted) return;
        setError((err as Error).message);
        setPollFailed(true);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void load();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [path, refresh]);

  async function retry() {
    setBusy(true);
    setError("");
    try {
      setDoc(await api<DocumentDetail>(`${path}/retry`, { method: "POST" }));
      setRefresh((value) => value + 1);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return <div className="documents-page">
    <a href="#documents" className="text-button document-back"><ArrowLeft size={17} /> Tous les documents</a>
    {notice && <div className="alert info" role="status">{notice}</div>}
    <ErrorMessage message={error} />
    {pollFailed && <button className="secondary-button" onClick={() => setRefresh((value) => value + 1)}>Actualiser le document</button>}
    {loading && <Loading />}
    {doc && <>
      <div className="document-heading document-detail-heading">
        <div><div className="document-title-row"><h1>{doc.filename}</h1><Badge status={doc.status} /></div><p>{doc.document_type ? DOCUMENT_TYPES[doc.document_type] : "Type indéterminé"} · Ajouté le {documentDate(doc.created_at)}</p></div>
        <button className="secondary-button" onClick={() => void download(`${path}/original`, doc.filename).catch((err: Error) => setError(err.message))}><Download size={16} /> Télécharger l’original</button>
      </div>
      {pending(status) && <section className="surface document-processing" aria-live="polite"><h2>{status === "QUEUED" ? "Dans la file de traitement" : "Analyse en cours"}</h2>
        {status === "PROCESSING" && <><progress value={doc.pages_done} max={doc.page_count} aria-label="Pages traitées" /><p>{doc.pages_done} / {doc.page_count} page{doc.page_count > 1 ? "s" : ""} traitée{doc.pages_done > 1 ? "s" : ""}</p></>}
      </section>}
      {status === "FAILED" && <section className="surface document-processing"><h2>Traitement en échec</h2><p role="alert">{doc.attempts[0]?.error ?? "Le document n’a pas pu être traité."}</p><small>{doc.attempts.length} / {doc.max_attempts} tentatives utilisées</small>
        {doc.attempts.length < doc.max_attempts && <button className="primary-button" disabled={busy || !admissionOpen} onClick={() => void retry()}><RotateCcw size={16} /> Relancer le traitement</button>}
      </section>}
      {doc.review && <DocumentReview key={`${doc.id}-${doc.version}-${edited}`} doc={doc} onResult={setDoc} onReload={async () => {
        setDoc(await api<DocumentDetail>(path));
        setEdited((value) => value + 1);
      }} />}
      <section className="surface document-history"><h2>Historique des traitements</h2>
        {doc.attempts.length ? <ol>{doc.attempts.map((attempt) => <li key={attempt.number}><strong>Tentative {attempt.number} · {ATTEMPT_STATUS[attempt.status]}</strong><span>{documentDate(attempt.started_at)}{attempt.finished_at && ` → ${documentDate(attempt.finished_at)}`}</span>{attempt.error && <small>{attempt.error}</small>}</li>)}</ol> : <p>Aucune tentative commencée.</p>}
        <details><summary>Informations du fichier</summary><small>{doc.size.toLocaleString("fr-MA")} octets</small><code>SHA-256 {doc.sha256}</code></details>
      </section>
    </>}
  </div>;
}
