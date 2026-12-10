import { useState } from "react";
import { Barcode, Package, Plus, Printer, Search } from "lucide-react";
import { useSession } from "../features/auth/SessionContext";
import type { Page, Product, Taxonomy } from "../types/catalog";
import { canWrite, productSortOptions } from "../types/catalog";
import { api } from "../services/client";
import { usePage } from "../hooks/usePage";
import { ErrorMessage, Loading, Pagination } from "../components/feedback";
import { ProductImage } from "../components/ProductImage";
import { ProductForm } from "../features/catalog/ProductForm";
import { ProductDetail } from "../features/catalog/ProductDetail";
import { LabelPreview } from "../features/catalog/LabelPreview";
import { IntelligentProducts } from "../features/catalog/IntelligentProducts";

export function Products() {
  const { user } = useSession();
  const write = !!user && canWrite(user.role);
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [category, setCategory] = useState("");
  const [brand, setBrand] = useState("");
  const [status, setStatus] = useState("active");
  const [sort, setSort] = useState("name");
  const [version, setVersion] = useState(0);
  const [editing, setEditing] = useState<Product | null | undefined>(undefined);
  const [detail, setDetail] = useState<Product | null>(null);
  const [labels, setLabels] = useState<string[] | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [scanning, setScanning] = useState(false);
  const [intelligent, setIntelligent] = useState(false);
  const params = new URLSearchParams({
    q: query,
    page: String(page),
    page_size: "20",
    status,
    sort,
  });
  if (category) params.set("category_id", category);
  if (brand) params.set("brand_id", brand);
  const result = usePage<Page<Product>>(`/products?${params}`, version);
  const categories = usePage<Page<Taxonomy>>("/categories?page_size=100");
  const brands = usePage<Page<Taxonomy>>("/brands?page_size=100");
  const selectFilter = (setter: (value: string) => void, value: string) => {
    setter(value);
    setPage(1);
    setSelected([]);
  };
  const openDetail = async (id: string) => {
    setError("");
    try {
      setDetail(await api<Product>(`/products/${id}`));
    } catch (err) {
      setError((err as Error).message);
    }
  };
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">RÉFÉRENTIEL COMMERCIAL</div>
          <h1>Catalogue produits</h1>
          <p>Vos références, vos conditionnements et vos codes-barres.</p>
        </div>
        {write && (
          <button className="primary-button" onClick={() => setEditing(null)}>
            <Plus size={17} />
            Nouveau produit
          </button>
        )}
      </div>
      {notice && (
        <div className="alert success" role="status">
          {notice}
          <button
            onClick={() => setNotice("")}
            aria-label="Fermer la notification"
          >
            ×
          </button>
        </div>
      )}
      <ErrorMessage
        message={error || result.error || categories.error || brands.error}
      />
      <button type="button" className="secondary-button intelligent-toggle" aria-expanded={intelligent}
        onClick={() => setIntelligent(!intelligent)}><Search size={16} /> Recherche intelligente</button>
      {intelligent && <IntelligentProducts openProduct={(id) => void openDetail(id)} />}
      <section className="catalog-toolbar">
        <form
          className="catalog-search"
          onSubmit={(event) => {
            event.preventDefault();
            setQuery(search);
            setPage(1);
            setSelected([]);
          }}
        >
          <Search size={18} />
          <input
            aria-label="Rechercher dans le catalogue"
            maxLength={200}
            placeholder="Nom, SKU ou code-barres…"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <button className="secondary-button">Rechercher</button>
        </form>
        <button
          className="secondary-button"
          disabled={!search || scanning}
          onClick={() => {
            setScanning(true);
            setError("");
            void api<{ product: Product; packaging_id: string }>(
              `/barcodes/lookup?value=${encodeURIComponent(search)}`,
            )
              .then((match) => {
                setDetail(match.product);
                setNotice(
                  `Code reconnu · ${match.product.packagings.find((item) => item.id === match.packaging_id)?.name || "Conditionnement"}`,
                );
              })
              .catch((err) => setError(err.message))
              .finally(() => setScanning(false));
          }}
        >
          <Barcode size={18} />
          Recherche exacte / scan
        </button>
        <div className="catalog-filters">
          <label>
            Catégorie
            <select
              aria-label="Filtrer par catégorie"
              value={category}
              onChange={(event) =>
                selectFilter(setCategory, event.target.value)
              }
            >
              <option value="">Toutes les catégories</option>
              {categories.data?.items.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Marque
            <select
              aria-label="Filtrer par marque"
              value={brand}
              onChange={(event) => selectFilter(setBrand, event.target.value)}
            >
              <option value="">Toutes les marques</option>
              {brands.data?.items.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          {write && (
            <label>
              Statut
              <select
                value={status}
                onChange={(event) =>
                  selectFilter(setStatus, event.target.value)
                }
              >
                <option value="active">Actifs</option>
                <option value="archived">Archivés</option>
                <option value="all">Tous les statuts</option>
              </select>
            </label>
          )}
          <label>
            Tri
            <select
              value={sort}
              onChange={(event) => selectFilter(setSort, event.target.value)}
            >
              {productSortOptions.map(({ value, label }) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
        </div>
      </section>
      <div className="catalog-summary">
        <span>
          {result.data?.total ?? "…"} référence(s) · Pagination serveur
        </span>
        <button
          disabled={!selected.length}
          className="text-button"
          onClick={() => setLabels(selected)}
        >
          <Printer size={16} />
          Étiquettes sélectionnées ({selected.length})
        </button>
      </div>
      {result.loading ? (
        <Loading />
      ) : result.data?.items.length ? (
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>
                  <span className="sr-only">Sélection d’étiquettes</span>
                </th>
                <th>Produit</th>
                <th>Catégorie / marque</th>
                <th>Conditionnements</th>
                <th>Codes-barres</th>
                <th>Statut</th>
                <th>
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.map((product) => {
                const codeIds = product.packagings
                  .filter((item) => item.is_active)
                  .flatMap((item) => item.barcodes || [])
                  .map((item) => item.id);
                const checked =
                  codeIds.length > 0 &&
                  codeIds.every((id) => selected.includes(id));
                return (
                  <tr key={product.id}>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`Sélectionner ${product.sku}`}
                        checked={checked}
                        onChange={() =>
                          setSelected((items) =>
                            checked
                              ? items.filter((id) => !codeIds.includes(id))
                              : [...new Set([...items, ...codeIds])].slice(
                                  0,
                                  100,
                                ),
                          )
                        }
                      />
                    </td>
                    <td>
                      <button
                        className="product-cell"
                        onClick={() => void openDetail(product.id)}
                      >
                        <ProductImage
                          id={product.id}
                          hasImage={product.has_image}
                          version={product.updated_at}
                        />
                        <span>
                          <strong>{product.name}</strong>
                          <code>{product.sku}</code>
                          {product.is_demo && (
                            <small className="demo-tag">Fictif</small>
                          )}
                        </span>
                      </button>
                    </td>
                    <td>
                      {product.category.name}
                      <small>{product.brand?.name || "Sans marque"}</small>
                    </td>
                    <td>
                      {product.packagings
                        .filter((item) => item.is_active)
                        .map((item) => (
                          <span className="pack-tag" key={item.id}>
                            {item.name}
                            {!item.is_reference && ` × ${Number(item.factor)}`}
                          </span>
                        ))}
                    </td>
                    <td>
                      <span className="barcode-count">
                        <Barcode size={16} />
                        {codeIds.length} code(s)
                      </span>
                      <button
                        className="text-button"
                        disabled={!codeIds.length}
                        onClick={() => setLabels(codeIds)}
                      >
                        Étiquettes
                      </button>
                    </td>
                    <td>
                      <span
                        className={`record-status ${product.is_active ? "active" : "archived"}`}
                      >
                        {product.is_active ? "Actif" : "Archivé"}
                      </span>
                    </td>
                    <td>
                      <button
                        className="secondary-button"
                        onClick={() => void openDetail(product.id)}
                      >
                        Consulter
                      </button>
                      {write && (
                        <button
                          className="text-button"
                          onClick={() => setEditing(product)}
                        >
                          Modifier
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        !result.error && (
          <div className="empty-state">
            <Package size={40} strokeWidth={1.2} />
            <h2>Aucune référence à afficher</h2>
            <p>Ajoutez votre premier produit ou adaptez vos filtres.</p>
            {write && (
              <button
                className="primary-button"
                onClick={() => setEditing(null)}
              >
                Créer un produit
              </button>
            )}
          </div>
        )
      )}
      {result.data && (
        <Pagination
          page={page}
          total={result.data.total}
          pageSize={20}
          onPage={(value) => {
            setPage(value);
            setSelected([]);
          }}
        />
      )}
      <p className="muted catalog-help">
        Une douchette peut saisir le code dans la recherche puis valider avec
        Entrée. Le scan caméra viendra ultérieurement.
      </p>
      {editing !== undefined && (
        <ProductForm
          product={editing || undefined}
          categories={categories.data?.items || []}
          brands={brands.data?.items || []}
          onClose={() => {
            setEditing(undefined);
            setVersion((value) => value + 1);
          }}
          onSaved={(product) => {
            setEditing(undefined);
            setDetail(product);
            setNotice("Produit enregistré.");
            setVersion((value) => value + 1);
          }}
        />
      )}
      {detail && editing === undefined && !labels && (
        <ProductDetail
          product={detail}
          onClose={() => setDetail(null)}
          onEdit={() => {
            setEditing(detail);
            setDetail(null);
          }}
          onLabels={setLabels}
          onChanged={(product) => {
            setDetail(product);
            setVersion((value) => value + 1);
            setNotice("Modification enregistrée.");
          }}
        />
      )}
      {labels && <LabelPreview ids={labels} onClose={() => setLabels(null)} />}
    </>
  );
}
