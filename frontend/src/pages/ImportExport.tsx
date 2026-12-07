import { useState } from "react";
import { Download, Upload, CheckCircle2, FileSpreadsheet } from "lucide-react";
import { api } from "../services/client";
import { download } from "../services/download";
import { usePage } from "../hooks/usePage";
import { useSession } from "../features/auth/SessionContext";
import { ErrorMessage, Loading, Pagination } from "../components/feedback";
import type { Page, Taxonomy } from "../types/catalog";
import { productSortOptions } from "../types/catalog";

interface Issue {
  row: number;
  column: string;
  message: string;
  level: string;
  code: string;
}
interface Batch {
  id: string;
  kind: string;
  filename: string;
  mode: string;
  status: string;
  row_count: number;
  integrity: string;
  options?: { fields: string[] };
  expires_at: string;
  created_at: string;
  report: {
    total_rows: number;
    valid_products: number;
    new_products: number;
    existing_products: number;
    duplicates: number;
    warnings: number;
    invalid_rows: number;
    creations: number;
    updates: number;
    skipped: number;
    errors: number;
    analysis_ms: number;
    validation_ms: number;
    pending_taxonomies: { kind: string; name: string }[];
    sample: { row: number; identifier: string; name: string; action: string }[];
  };
  result: {
    created: number;
    updated: number;
    skipped: number;
    errors: number;
    packagings_created: number;
    execution_ms: number;
  } | null;
}
const fieldLabels: Record<string, string> = {
  name: "Nom",
  description: "Description",
  pieces_per_box: "Pièces par boîte",
  characteristics: "Caractéristiques",
  category_id: "Catégorie",
  brand_id: "Marque",
  contact_name: "Contact",
  phone: "Téléphone",
  whatsapp: "WhatsApp",
  email: "E-mail",
  address: "Adresse",
  city: "Ville",
  classification: "Classification",
  country: "Pays",
};
export function ImportExport() {
  const { user } = useSession();
  const [kind, setKind] = useState("products");
  const [format, setFormat] = useState("xlsx");
  const [file, setFile] = useState<File | null>(null);
  const [mode, setMode] = useState("CREATE");
  const [fields, setFields] = useState<string[]>([]);
  const [createTaxonomies, setCreateTaxonomies] = useState(false);
  const [mappings, setMappings] = useState<
    Record<string, Record<string, string>>
  >({ category: {}, brand: {} });
  const [mapNames, setMapNames] = useState({ category: "", brand: "" });
  const [mapIds, setMapIds] = useState({ category: "", brand: "" });
  const [lookup, setLookup] = useState({ category: "", brand: "" });
  const categories = usePage<Page<Taxonomy>>(
    `/categories?q=${encodeURIComponent(lookup.category)}&page_size=100`,
  );
  const brands = usePage<Page<Taxonomy>>(
    `/brands?q=${encodeURIComponent(lookup.brand)}&page_size=100`,
  );
  const [batch, setBatch] = useState<Batch | null>(null);
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [issuesPage, setIssuesPage] = useState(1);
  const [historyPage, setHistoryPage] = useState(1);
  const [version, setVersion] = useState(0);
  const issues = usePage<Page<Issue>>(
    batch
      ? `/imports/${batch.id}/issues?page=${issuesPage}&page_size=50`
      : null,
    version,
  );
  const history = usePage<Page<Batch>>(
    `/imports?page=${historyPage}&page_size=20`,
    version,
  );
  const [exportQ, setExportQ] = useState("");
  const [exportStatus, setExportStatus] = useState("active");
  const [productExportSort, setProductExportSort] = useState("sku");
  const [contactExportSort, setContactExportSort] = useState("name");
  const [exportCity, setExportCity] = useState("");
  const [exportCountry, setExportCountry] = useState("");
  const [exportCategory, setExportCategory] = useState("");
  const [exportBrand, setExportBrand] = useState("");
  const [exportType, setExportType] = useState("");
  const [exportClassification, setExportClassification] = useState("");
  const filtered = new URLSearchParams({
    format,
    q: exportQ,
    status: exportStatus,
    sort: kind === "products" ? productExportSort : contactExportSort,
    city: exportCity,
    country: exportCountry,
    customer_type: exportType,
    classification: exportClassification,
    ...(exportCategory ? { category_id: exportCategory } : {}),
    ...(exportBrand ? { brand_id: exportBrand } : {}),
  });
  const action = async (task: () => Promise<void>) => {
    setError("");
    setBusy(true);
    try {
      await task();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const analyze = () =>
    action(async () => {
      if (!file) throw new Error("Sélectionnez un fichier CSV ou Excel.");
      setBatch(null);
      setAck(false);
      const body = new FormData();
      body.append("kind", kind);
      body.append(
        "options",
        JSON.stringify({
          mode,
          fields,
          create_taxonomies: createTaxonomies,
          category_mapping: mappings.category,
          brand_mapping: mappings.brand,
        }),
      );
      body.append("file", file);
      const result = await api<Batch>("/imports/preview", {
        method: "POST",
        body,
        signal: AbortSignal.timeout(300000),
      });
      setBatch(result);
      setIssuesPage(1);
      setVersion((v) => v + 1);
    });
  const editable =
    kind === "products"
      ? [
          "name",
          "description",
          "pieces_per_box",
          "characteristics",
          "category_id",
          "brand_id",
        ]
      : [
          "name",
          "contact_name",
          "phone",
          "whatsapp",
          "email",
          "address",
          "city",
          "classification",
          ...(kind === "suppliers" ? ["country"] : []),
        ];
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">REPRISE CONTRÔLÉE DES DONNÉES</div>
          <h1>Import / Export</h1>
          <p>
            Prévisualisez, corrigez puis confirmez. Les données existantes
            restent protégées.
          </p>
        </div>
        <FileSpreadsheet size={32} />
      </div>
      <ErrorMessage message={error} />
      <ol className="import-steps">
        <li>Choisir</li>
        <li>Télécharger le modèle</li>
        <li>Analyser</li>
        <li>Vérifier</li>
        <li>Confirmer</li>
      </ol>
      <section className="form-section">
        <h2>1. Type de données et modèle</h2>
        <div className="form-grid">
          <label>
            Type de données
            <select
              value={kind}
              disabled={busy}
              onChange={(e) => {
                setKind(e.target.value);
                setMode("CREATE");
                setFile(null);
                setBatch(null);
                setAck(false);
                setFields([]);
              }}
            >
              <option value="products">Catalogue produits</option>
              <option value="suppliers">Fournisseurs</option>
              <option value="initial_stock">Stock initial compté</option>
              {user?.role === "ADMIN" && (
                <option value="customers">Clients</option>
              )}
            </select>
          </label>
          <label>
            Format
            <select value={format} onChange={(e) => setFormat(e.target.value)}>
              <option value="xlsx">Excel .xlsx</option>
              <option value="csv">CSV UTF-8</option>
            </select>
          </label>
        </div>
        <p>
          Utilisez le modèle officiel et ses exemples fictifs. Les identifiants
          doivent rester au format Texte dans Excel ; aucune formule ni macro.
        </p>
        <button
          disabled={busy}
          className="secondary-button"
          onClick={() =>
            void action(() =>
              download(
                `/imports/templates/${kind}?format=${format}`,
                `modele-${kind}.${format}`,
              ),
            )
          }
        >
          <Download size={16} />
          Télécharger le modèle fictif
        </button>
      </section>
      <section className="form-section">
        <h2>2. Fichier et règles d’importation</h2>
        <label>
          Fichier CSV ou Excel
          <input
            key={kind}
            type="file"
            accept=".csv,.xlsx"
            disabled={busy}
            onChange={(e) => {
              setFile(e.target.files?.[0] || null);
              setBatch(null);
              setAck(false);
            }}
          />
        </label>
        <p>
          Limites par défaut : 5 Mo, 10 000 lignes. Vos fichiers ne sont
          transmis à aucun service externe.
        </p>
        <label>
          Mode d’importation
          <select
            value={mode}
            disabled={busy || kind === "initial_stock"}
            onChange={(e) => {
              setMode(e.target.value);
              setBatch(null);
              setAck(false);
            }}
          >
            <option value="CREATE">
              Création uniquement — ignorer les références existantes
            </option>
            <option value="UPDATE">Création et mise à jour contrôlée</option>
          </select>
        </label>
        {kind === "initial_stock" && (
          <p>
            Une ligne par SKU, emplacement et état. Indiquez le nom exact du
            conditionnement ou son UUID, la quantité et le motif de comptage.
            Aucune structure JSON. Les couples déjà mouvementés sont refusés ;
            corrigez ensuite par mouvement ou inventaire.
          </p>
        )}
        {mode === "UPDATE" && kind !== "initial_stock" && (
          <fieldset>
            <legend>
              Champs existants dont vous autorisez la modification
            </legend>
            <div className="checkbox-grid">
              {editable.map((field) => (
                <label key={field}>
                  <input
                    type="checkbox"
                    checked={fields.includes(field)}
                    onChange={(e) => {
                      setFields((v) =>
                        e.target.checked
                          ? [...v, field]
                          : v.filter((f) => f !== field),
                      );
                      setBatch(null);
                      setAck(false);
                    }}
                  />
                  {fieldLabels[field]}
                </label>
              ))}
            </div>
            <p>
              SKU, identifiants, conditionnements, codes internes, images,
              associations et statut existants ne sont jamais modifiés par cet
              import.
            </p>
          </fieldset>
        )}
        {kind === "products" && (
          <details>
            <summary>Catégories et marques manquantes</summary>
            <p>
              Rapprochez les noms du fichier avec des valeurs existantes, ou
              proposez leur création. Une nouvelle analyse est requise après
              tout changement.
            </p>
            <ErrorMessage message={categories.error || brands.error} />
            {(["category", "brand"] as const).map((field) => (
              <div className="form-grid" key={field}>
                <label>
                  Nom dans le fichier (
                  {field === "category" ? "catégorie" : "marque"})
                  <input
                    value={mapNames[field]}
                    onChange={(e) =>
                      setMapNames((v) => ({ ...v, [field]: e.target.value }))
                    }
                  />
                </label>
                <label>
                  Rechercher une valeur existante
                  <input
                    value={lookup[field]}
                    onChange={(e) =>
                      setLookup((v) => ({ ...v, [field]: e.target.value }))
                    }
                  />
                </label>
                <label>
                  Rapprocher avec
                  <select
                    value={mapIds[field]}
                    onChange={(e) =>
                      setMapIds((v) => ({ ...v, [field]: e.target.value }))
                    }
                  >
                    <option value="">Sélectionner</option>
                    {(field === "category"
                      ? categories
                      : brands
                    ).data?.items.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  className="secondary-button"
                  disabled={!mapNames[field] || !mapIds[field]}
                  onClick={() => {
                    setMappings((v) => ({
                      ...v,
                      [field]: {
                        ...v[field],
                        [mapNames[field]]: mapIds[field],
                      },
                    }));
                    setBatch(null);
                    setAck(false);
                  }}
                >
                  Ajouter le rapprochement
                </button>
                <ul>
                  {Object.entries(mappings[field]).map(([name, id]) => (
                    <li key={name}>
                      {name} →{" "}
                      {(field === "category"
                        ? categories
                        : brands
                      ).data?.items.find((i) => i.id === id)?.name ||
                        "Valeur sélectionnée"}
                      <button
                        className="text-button"
                        onClick={() => {
                          setMappings((v) => ({
                            ...v,
                            [field]: Object.fromEntries(
                              Object.entries(v[field]).filter(
                                ([key]) => key !== name,
                              ),
                            ),
                          }));
                          setBatch(null);
                          setAck(false);
                        }}
                      >
                        Retirer
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
            <label>
              <input
                type="checkbox"
                checked={createTaxonomies}
                onChange={(e) => {
                  setCreateTaxonomies(e.target.checked);
                  setBatch(null);
                  setAck(false);
                }}
              />
              Proposer la création des catégories et marques inconnues ; elles
              seront listées avant confirmation.
            </label>
          </details>
        )}
        <div className="form-actions">
          <button
            className="primary-button"
            disabled={busy || !file || (mode === "UPDATE" && !fields.length)}
            onClick={() => void analyze()}
          >
            <Upload size={16} />
            {busy ? "Traitement en cours…" : "Analyser sans importer"}
          </button>
        </div>
      </section>
      {busy && <Loading />}
      {batch && (
        <section
          className="form-section"
          aria-label="Prévisualisation d’importation"
        >
          <h2>3. Rapport de validation</h2>
          <p>
            {batch.filename} ·{" "}
            {batch.mode === "CREATE"
              ? "Création uniquement"
              : "Mise à jour contrôlée"}{" "}
            · Expire le {new Date(batch.expires_at).toLocaleString("fr-MA")}
          </p>
          {batch.mode === "UPDATE" && (
            <p>
              Champs autorisés dans ce lot :{" "}
              {batch.options?.fields
                .map((field) => fieldLabels[field] || field)
                .join(", ") || "Consultez les options du lot."}
            </p>
          )}
          <div className="import-metrics">
            {(
              [
                ["Lignes", batch.row_count],
                ["Valides", batch.report.valid_products],
                ["Nouvelles", batch.report.new_products],
                ["Existantes", batch.report.existing_products],
                ["Doublons", batch.report.duplicates],
                ["Avertissements", batch.report.warnings],
                ["Invalides", batch.report.invalid_rows],
              ] as const
            ).map(([label, value]) => (
              <div key={label}>
                <strong>{value}</strong>
                <span>{label}</span>
              </div>
            ))}
          </div>
          {!!batch.report.pending_taxonomies.length && (
            <div className="alert">
              <p>Référentiels à créer seulement après confirmation :</p>
              <ul>
                {batch.report.pending_taxonomies.slice(0, 50).map((item) => (
                  <li key={item.kind + item.name}>
                    {item.kind === "category" ? "Catégorie" : "Marque"} :{" "}
                    {item.name}
                  </li>
                ))}
              </ul>
              {batch.report.pending_taxonomies.length > 50 && (
                <p>
                  50 référentiels affichés sur{" "}
                  {batch.report.pending_taxonomies.length}. Consultez la liste
                  complète dans le rapport téléchargeable avant confirmation.
                </p>
              )}
            </div>
          )}
          <h3>Échantillon interprété (10 lignes maximum)</h3>
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Ligne</th>
                  <th>Code / SKU</th>
                  <th>Nom</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {batch.report.sample.map((row) => (
                  <tr key={row.row}>
                    <td>{row.row}</td>
                    <td>{row.identifier}</td>
                    <td>{row.name}</td>
                    <td>
                      {row.action === "create"
                        ? "Création"
                        : row.action === "update"
                          ? "Mise à jour"
                          : "Ignorée"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h3>Erreurs et avertissements</h3>
          <ErrorMessage message={issues.error} />
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Ligne</th>
                  <th>Colonne</th>
                  <th>Niveau</th>
                  <th>Explication</th>
                </tr>
              </thead>
              <tbody>
                {issues.data?.items.map((issue, i) => (
                  <tr key={`${issue.row}-${i}`}>
                    <td>{issue.row || "Lot"}</td>
                    <td>{issue.column}</td>
                    <td>
                      {issue.level === "error" ? "Bloquant" : "Avertissement"}
                    </td>
                    <td>{issue.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            page={issuesPage}
            total={issues.data?.total || 0}
            pageSize={50}
            onPage={setIssuesPage}
          />
          <button
            className="secondary-button"
            onClick={() =>
              void action(() =>
                download(`/imports/${batch.id}/errors`, "rapport-erreurs.csv"),
              )
            }
          >
            Télécharger le rapport d’erreurs
          </button>
          {batch.status === "PREVIEW" ? (
            <>
              <p>
                {batch.report.errors
                  ? "Corrigez les erreurs bloquantes puis relancez l’analyse."
                  : `${batch.report.creations} création(s), ${batch.report.updates} mise(s) à jour, ${batch.report.skipped} fiche(s) ignorée(s).`}
              </p>
              <label className="confirmation-box">
                <input
                  type="checkbox"
                  disabled={!!batch.report.errors || busy}
                  checked={ack}
                  onChange={(e) => setAck(e.target.checked)}
                />
                J’ai vérifié les données, les champs autorisés et les éventuels
                référentiels à créer. Je confirme l’exécution de ce lot.
              </label>
              <button
                className="primary-button"
                disabled={!ack || busy || !!batch.report.errors}
                onClick={() =>
                  void action(async () => {
                    const completed = await api<Batch>(
                      `/imports/${batch.id}/confirm`,
                      {
                        method: "POST",
                        body: JSON.stringify({
                          confirmed: true,
                          integrity: batch.integrity,
                        }),
                        signal: AbortSignal.timeout(900000),
                      },
                    );
                    setBatch(completed);
                    setAck(false);
                    setVersion((v) => v + 1);
                  })
                }
              >
                <CheckCircle2 size={16} />
                Confirmer et importer
              </button>
            </>
          ) : (
            batch.result && (
              <div
                className={`alert ${batch.status === "COMPLETED" ? "success" : "error"}`}
                role="status"
              >
                <h3>
                  {batch.status === "COMPLETED"
                    ? "Import enregistré"
                    : "Import annulé — aucune écriture du lot"}
                </h3>
                <p>
                  {batch.result.created} création(s), {batch.result.updated}{" "}
                  mise(s) à jour, {batch.result.skipped} ignorée(s),{" "}
                  {batch.result.errors} erreur(s).
                </p>
              </div>
            )
          )}
        </section>
      )}
      <section className="form-section" hidden={kind === "initial_stock"}>
        <h2>Exporter des données filtrées</h2>
        <p>
          Export autorisé selon votre rôle. Les codes internes restent
          consultables dans l’export dédié ; ils ne sont jamais régénérés à la
          mise à jour.
        </p>
        <div className="form-grid">
          <label>
            Recherche pour l’export
            <input
              value={exportQ}
              onChange={(e) => setExportQ(e.target.value)}
            />
          </label>
          <label>
            Statut exporté
            <select
              value={exportStatus}
              onChange={(e) => setExportStatus(e.target.value)}
            >
              <option value="active">Actifs</option>
              <option value="archived">Archivés</option>
              <option value="all">Tous</option>
            </select>
          </label>
          <label>
            Tri exporté
            <select
              value={kind === "products" ? productExportSort : contactExportSort}
              onChange={(e) =>
                (kind === "products" ? setProductExportSort : setContactExportSort)(e.target.value)
              }
            >
              {productSortOptions
                .filter(({ value }) => kind === "products" || value === "name" || value === "name_desc")
                .map(({ value, label }) => (
                  <option key={value} value={value}>{label}</option>
                ))}
            </select>
          </label>
          {kind === "products" ? (
            <>
              <label>
                Catégorie exportée
                <select
                  value={exportCategory}
                  onChange={(e) => setExportCategory(e.target.value)}
                >
                  <option value="">Toutes</option>
                  {categories.data?.items.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Marque exportée
                <select
                  value={exportBrand}
                  onChange={(e) => setExportBrand(e.target.value)}
                >
                  <option value="">Toutes</option>
                  {brands.data?.items.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
            </>
          ) : (
            <>
              <label>
                Ville exportée
                <input
                  value={exportCity}
                  onChange={(e) => setExportCity(e.target.value)}
                />
              </label>
              {kind === "suppliers" ? (
                <label>
                  Pays exporté
                  <input
                    value={exportCountry}
                    onChange={(e) => setExportCountry(e.target.value)}
                  />
                </label>
              ) : (
                <>
                  <label>
                    Type exporté
                    <select
                      value={exportType}
                      onChange={(e) => setExportType(e.target.value)}
                    >
                      <option value="">Tous</option>
                      <option value="PROFESSIONAL">Professionnels</option>
                      <option value="INDIVIDUAL">Particuliers</option>
                    </select>
                  </label>
                  <label>
                    Classification exportée
                    <input
                      value={exportClassification}
                      onChange={(e) => setExportClassification(e.target.value)}
                    />
                  </label>
                </>
              )}
            </>
          )}
        </div>
        <div className="form-actions">
          <button
            disabled={busy}
            className="secondary-button"
            onClick={() =>
              void action(() =>
                download(
                  `/exports/${kind}?${filtered}`,
                  `export-${kind}.${format}`,
                ),
              )
            }
          >
            <Download size={16} />
            Exporter{" "}
            {kind === "products"
              ? "le catalogue"
              : kind === "customers"
                ? "les clients"
                : "les fournisseurs"}
          </button>
          {kind === "products" && (
            <button
              disabled={busy}
              className="secondary-button"
              onClick={() =>
                void action(() =>
                  download(
                    `/exports-codes?${filtered}`,
                    `conditionnements-codes.${format}`,
                  ),
                )
              }
            >
              Exporter conditionnements et codes-barres
            </button>
          )}
        </div>
      </section>
      <section className="form-section">
        <h2>Historique de mes imports</h2>
        <ErrorMessage message={history.error} />
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>Fichier / date</th>
                <th>Type</th>
                <th>Mode</th>
                <th>Lignes</th>
                <th>Statut</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {history.data?.items.map((item) => (
                <tr key={item.id}>
                  <td>
                    {item.filename}
                    <small>Responsable : {user?.display_name || "Vous"}</small>
                    <small>
                      {new Date(item.created_at).toLocaleString("fr-MA")}
                    </small>
                  </td>
                  <td>
                    {item.kind === "products"
                      ? "Produits"
                      : item.kind === "customers"
                        ? "Clients"
                        : item.kind === "initial_stock"
                          ? "Stock initial"
                          : "Fournisseurs"}
                  </td>
                  <td>{item.mode === "CREATE" ? "Création" : "Mise à jour"}</td>
                  <td>{item.row_count}</td>
                  <td>
                    {item.status === "COMPLETED"
                      ? "Terminé"
                      : item.status === "EXPIRED"
                        ? "Expiré"
                        : item.status === "FAILED"
                          ? "Échec annulé"
                          : "Prévisualisé"}
                  </td>
                  <td>
                    <button
                      className="text-button"
                      onClick={() => {
                        setBatch(item);
                        setAck(false);
                        setIssuesPage(1);
                      }}
                    >
                      Consulter
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Pagination
          page={historyPage}
          total={history.data?.total || 0}
          pageSize={20}
          onPage={setHistoryPage}
        />
      </section>
    </>
  );
}
