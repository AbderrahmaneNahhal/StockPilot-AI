import { useState } from "react";
import type { Page, Product } from "../../types/catalog";
import type { Contact } from "../../types/partners";
import { usePage } from "../../hooks/usePage";
import { api } from "../../services/client";
import { ErrorMessage, Loading, Pagination } from "../../components/feedback";

interface Link {
  id: string;
  supplier_id: string;
  supplier_code: string;
  supplier_name: string;
  reference: string;
  designation: string;
  packaging_id: string | null;
  last_purchase_price: string | null;
  price_packaging_id: string | null;
  currency: string;
  minimum_order_quantity: string | null;
  lead_time_days: number | null;
  is_preferred: boolean;
  is_active: boolean;
  version: number;
}
export function SuppliersPanel({ product }: { product: Product }) {
  const [page, setPage] = useState(1);
  const [version, setVersion] = useState(0);
  const [search, setSearch] = useState("");
  const [editing, setEditing] = useState<Link | null | undefined>();
  const [values, setValues] = useState<Record<string, string | boolean>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const links = usePage<Page<Link>>(
    `/products/${product.id}/suppliers?page=${page}&page_size=20`,
    version,
  );
  const suppliers = usePage<Page<Contact>>(
    editing !== undefined
      ? `/suppliers?q=${encodeURIComponent(search)}&page_size=100`
      : null,
  );
  const edit = (link: Link | null) => {
    setEditing(link);
    setError("");
    setValues(
      link
        ? Object.fromEntries(
            Object.entries(link).map(([key, value]) => [key, value ?? ""]),
          )
        : {
            supplier_id: "",
            currency: "MAD",
            is_active: true,
            is_preferred: false,
          },
    );
  };
  const set = (key: string, value: string | boolean) =>
    setValues((v) => ({ ...v, [key]: value }));
  const packageOptions = product.packagings.filter((p) => p.is_active);
  return (
    <section className="form-section">
      <div className="section-heading">
        <h3>Fournisseurs du produit</h3>
        <button className="secondary-button" onClick={() => edit(null)}>
          Associer un fournisseur
        </button>
      </div>
      <p>
        Les prix renseignés sont des références, sans transaction d’achat. La
        référence provisoire du produit est conservée tant que son rapprochement
        n’est pas validé.
      </p>
      <ErrorMessage message={error || links.error} />
      {links.loading ? (
        <Loading />
      ) : (
        <>
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Fournisseur</th>
                  <th>Référence</th>
                  <th>Prix de référence</th>
                  <th>Statut</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {links.data?.items.map((link) => (
                  <tr key={link.id}>
                    <td>
                      {link.supplier_name}
                      <small>
                        {link.supplier_code}
                        {link.is_preferred ? " · Préféré" : ""}
                      </small>
                    </td>
                    <td>
                      {link.reference || "Non renseignée"}
                      <small>{link.designation}</small>
                    </td>
                    <td>
                      {link.last_purchase_price ?? "Non renseigné"}{" "}
                      {link.last_purchase_price !== null ? link.currency : ""}
                      <small>
                        {
                          product.packagings.find(
                            (p) => p.id === link.price_packaging_id,
                          )?.name
                        }
                      </small>
                    </td>
                    <td>{link.is_active ? "Actif" : "Archivé"}</td>
                    <td>
                      <button
                        className="text-button"
                        onClick={() => edit(link)}
                      >
                        Modifier
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!links.data?.total && <p>Aucune association pour le moment.</p>}
          <Pagination
            page={page}
            total={links.data?.total || 0}
            pageSize={20}
            onPage={setPage}
          />
        </>
      )}
      {editing !== undefined && (
        <form
          className="form-section"
          onSubmit={(e) => {
            e.preventDefault();
            setBusy(true);
            setError("");
            const payload = {
              supplier_id: values.supplier_id,
              reference: values.reference || "",
              designation: values.designation || "",
              packaging_id: values.packaging_id || null,
              last_purchase_price: values.last_purchase_price || null,
              price_packaging_id: values.price_packaging_id || null,
              currency: values.currency || "MAD",
              minimum_order_quantity: values.minimum_order_quantity || null,
              lead_time_days: values.lead_time_days
                ? Number(values.lead_time_days)
                : null,
              is_preferred: !!values.is_preferred,
              is_active: !!values.is_active,
              version: editing?.version,
            };
            if (
              editing?.is_active &&
              !payload.is_active &&
              !window.confirm("Archiver cette association ?")
            ) {
              setBusy(false);
              return;
            }
            void api(
              `/products/${product.id}/suppliers${editing ? `/${editing.id}` : ""}`,
              {
                method: editing ? "PUT" : "POST",
                body: JSON.stringify(payload),
              },
            )
              .then(() => {
                setEditing(undefined);
                setVersion((v) => v + 1);
              })
              .catch((err) => setError(err.message))
              .finally(() => setBusy(false));
          }}
        >
          <h4>{editing ? "Modifier l’association" : "Nouvelle association"}</h4>
          <ErrorMessage message={suppliers.error} />
          <label>
            Rechercher le fournisseur
            <input value={search} onChange={(e) => setSearch(e.target.value)} />
          </label>
          <div className="form-grid">
            <label>
              Fournisseur
              <select
                required
                value={String(values.supplier_id || "")}
                onChange={(e) => set("supplier_id", e.target.value)}
              >
                <option value="">Sélectionner</option>
                {editing &&
                  !suppliers.data?.items.some(
                    (s) => s.id === editing.supplier_id,
                  ) && (
                    <option value={editing.supplier_id}>
                      {editing.supplier_name}
                    </option>
                  )}
                {suppliers.data?.items.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code} · {s.name}
                  </option>
                ))}
              </select>
            </label>
            {(
              [
                ["reference", "Référence chez ce fournisseur"],
                ["designation", "Désignation fournisseur"],
                ["last_purchase_price", "Dernier prix d’achat de référence"],
                ["currency", "Devise"],
                ["minimum_order_quantity", "Quantité minimale"],
                ["lead_time_days", "Délai estimé (jours)"],
              ] as const
            ).map(([key, label]) => (
              <label key={key}>
                {label}
                <input
                  maxLength={
                    key === "reference"
                      ? 120
                      : key === "designation"
                        ? 200
                        : key === "currency"
                          ? 3
                          : undefined
                  }
                  type={
                    [
                      "last_purchase_price",
                      "minimum_order_quantity",
                      "lead_time_days",
                    ].includes(key)
                      ? "number"
                      : "text"
                  }
                  min={key === "minimum_order_quantity" ? "0.000001" : "0"}
                  step={
                    key === "minimum_order_quantity"
                      ? "0.000001"
                      : key === "last_purchase_price"
                        ? "0.01"
                        : "1"
                  }
                  value={String(values[key] || "")}
                  onChange={(e) =>
                    set(
                      key,
                      key === "currency"
                        ? e.target.value.toUpperCase()
                        : e.target.value,
                    )
                  }
                />
              </label>
            ))}
            {(
              [
                ["packaging_id", "Conditionnement fournisseur / minimum"],
                ["price_packaging_id", "Conditionnement du prix"],
              ] as const
            ).map(([key, label]) => (
              <label key={key}>
                {label}
                <select
                  value={String(values[key] || "")}
                  onChange={(e) => set(key, e.target.value)}
                >
                  <option value="">Non renseigné</option>
                  {packageOptions.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>
          <label>
            <input
              type="checkbox"
              checked={!!values.is_preferred}
              onChange={(e) => set("is_preferred", e.target.checked)}
            />
            Fournisseur préféré (un seul actif par produit)
          </label>
          <label>
            <input
              type="checkbox"
              checked={!!values.is_active}
              onChange={(e) => set("is_active", e.target.checked)}
            />
            Association active
          </label>
          <div className="form-actions">
            <button
              type="button"
              className="secondary-button"
              onClick={() => setEditing(undefined)}
            >
              Annuler
            </button>
            <button className="primary-button" disabled={busy}>
              Enregistrer l’association
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
