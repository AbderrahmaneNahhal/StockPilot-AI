import { useEffect, useRef, useState } from "react";
import { api, request } from "../services/client";
import { download } from "../services/download";
import { usePage } from "../hooks/usePage";
import { useSession } from "../features/auth/SessionContext";
import {
  ErrorMessage,
  Loading,
  Modal,
  Pagination,
} from "../components/feedback";
import { ProductDetail } from "../features/catalog/ProductDetail";
import type { Page, Product, Packaging, Taxonomy } from "../types/catalog";
import type {
  Location,
  StockRow,
  Movement,
  Reservation,
  Inventory,
} from "../types/stocks";
import { stockTypes, stockStates, stockStatuses } from "../types/stocks";
import {
  formatQuantity as amount,
  convertQuantity,
} from "../features/stockQuantities";

const message = (e: unknown) =>
  e instanceof Error ? e.message : "Opération refusée.";
const date = (v: string) => new Date(v).toLocaleString("fr-MA");
const json = (value: unknown) => JSON.stringify(value);

export function ProductLookup({
  onPick,
}: {
  onPick: (product: Product, pack: Packaging) => void;
}) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState<Product[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    if (q.trim().length < 2) {
      setItems([]);
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      setLoading(true);
      setError("");
      api<Page<Product>>(
        "/products?status=active&page_size=20&q=" + encodeURIComponent(q),
        { signal: controller.signal },
      )
        .then((page) => {
          const exact = page.items.flatMap((p) =>
            p.packagings.flatMap((pack) =>
              pack.barcodes?.some((b) => b.value === q.trim())
                ? [{ p, pack }]
                : [],
            ),
          );
          if (exact.length === 1) {
            onPick(exact[0].p, exact[0].pack);
            setQ("");
            setItems([]);
          } else setItems(page.items);
        })
        .catch((e) => {
          if (!controller.signal.aborted) setError(message(e));
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
    }, 300);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
    // Le callback est volontairement lu au prochain résultat, sans relancer la recherche à chaque rendu.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);
  return (
    <div className="stock-lookup">
      <label>
        Rechercher un produit ou scanner un code-barres
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") e.preventDefault();
          }}
          placeholder="Nom, SKU ou code exact"
          maxLength={200}
        />
      </label>
      <small>
        Le code exact sélectionne son conditionnement. Un nouveau scan ne change
        jamais la quantité.
      </small>
      {loading && <Loading />}
      <ErrorMessage message={error} />
      {q.length >= 2 && !loading && items.length === 0 && (
        <p className="muted">Aucun résultat à sélectionner.</p>
      )}
      <div className="stock-search-results">
        {items.map((p) => (
          <button
            type="button"
            key={p.id}
            onClick={() => {
              onPick(
                p,
                p.packagings.find((pack) => pack.is_reference)!,
              );
              setItems([]);
              setQ("");
            }}
          >
            {p.sku} · {p.name}
          </button>
        ))}
      </div>
    </div>
  );
}

function PlaceSelect({
  places,
  value,
  onChange,
  label,
  required = true,
}: {
  places: Location[];
  value: string;
  onChange: (v: string) => void;
  label: string;
  required?: boolean;
}) {
  return (
    <label>
      {label}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        required={required}
      >
        <option value="">
          {required ? "Choisir un emplacement" : "Tous les emplacements"}
        </option>
        {places.map((p) => (
          <option key={p.id} value={p.id}>
            {p.code} · {p.name}
            {p.type === "VEHICLE" ? " · Camion" : ""}
          </option>
        ))}
      </select>
    </label>
  );
}

interface Line {
  product_id: string;
  packaging_id: string;
  quantity: string;
  factor: string;
  packaging_version: number;
  state: string;
  sku: string;
  name: string;
  packaging_name: string;
}

export function OperationForm({
  places,
  onDone,
  onClose,
  transfer = false,
}: {
  places: Location[];
  onDone: () => void;
  onClose: () => void;
  transfer?: boolean;
}) {
  const { user } = useSession();
  const [type, setType] = useState(transfer ? "TRANSFER" : "STOCK_IN");
  const [source, setSource] = useState("");
  const [destination, setDestination] = useState("");
  const [reason, setReason] = useState("");
  const [doc, setDoc] = useState("");
  const [product, setProduct] = useState<Product | null>(null);
  const [pack, setPack] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [state, setState] = useState("SALEABLE");
  const [lines, setLines] = useState<Line[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const [preview, setPreview] = useState<Movement | null>(null);
  const [payload, setPayload] = useState<unknown>(null);
  const incoming = type === "INITIAL_STOCK" || type === "STOCK_IN";
  const availability = usePage<Page<StockRow>>(
    product && source
      ? "/stock/balances?location_id=" +
          source +
          "&q=" +
          encodeURIComponent(product.sku)
      : null,
  );
  function change() {
    setPreview(null);
    setPayload(null);
    setError("");
  }
  function add() {
    change();
    const packaging = product?.packagings.find((p) => p.id === pack);
    if (
      !product ||
      !packaging ||
      !/^\d+(\.\d{1,6})?$/.test(quantity) ||
      Number(quantity) <= 0
    ) {
      setError(
        "Choisir un produit, un conditionnement et une quantité positive (six décimales maximum).",
      );
      return;
    }
    const converted = convertQuantity(quantity, packaging.factor);
    if (converted === null || (converted.split(".")[1]?.length || 0) > 6) {
      setError(
        "La conversion exige plus de six décimales ; aucun arrondi n’est autorisé.",
      );
      return;
    }
    setLines((old) => [
      ...old,
      {
        product_id: product.id,
        packaging_id: packaging.id!,
        quantity,
        factor: packaging.factor,
        packaging_version: packaging.version!,
        state,
        sku: product.sku,
        name: product.name,
        packaging_name: packaging.name,
      },
    ]);
    setProduct(null);
    setQuantity("1");
  }
  async function submit(confirm = false) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      if (!confirm && !lines.length)
        throw new Error("Ajouter au moins une ligne.");
      const data = confirm
        ? payload
        : {
            idempotency_key: crypto.randomUUID(),
            type,
            source_id: incoming ? null : source,
            destination_id:
              incoming || type === "TRANSFER" ? destination : null,
            reason,
            document_reference: doc,
            confirmed: true,
            lines: lines.map(
              ({
                product_id,
                packaging_id,
                quantity,
                factor,
                packaging_version,
                state,
              }) => ({
                product_id,
                packaging_id,
                quantity,
                factor,
                packaging_version,
                state,
              }),
            ),
          };
      const result = await api<Movement>(
        "/stock/operations" + (confirm ? "" : "/preview"),
        { method: "POST", body: json(data) },
      );
      if (confirm) {
        onDone();
      } else {
        setPayload(data);
        setPreview(result);
      }
    } catch (e) {
      setError(message(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return (
    <Modal
      title={
        transfer
          ? "Transfert interne multi-produits"
          : "Enregistrer un mouvement"
      }
      onClose={onClose}
      wide
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit(false);
        }}
      >
        <fieldset disabled={busy} className="stock-fieldset">
          <div className="form-grid">
            <label>
              Type
              <select
                value={type}
                onChange={(e) => {
                  setType(e.target.value);
                  change();
                }}
              >
                {Object.entries(stockTypes)
                  .filter(
                    ([k]) =>
                      !["REVERSAL", "INVENTORY_ADJUSTMENT"].includes(k) &&
                      (user?.role === "ADMIN" || k !== "DISPOSAL") &&
                      (!transfer || k === "TRANSFER"),
                  )
                  .map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
              </select>
            </label>
            {!incoming && (
              <PlaceSelect
                places={places}
                value={source}
                onChange={(v) => {
                  setSource(v);
                  change();
                }}
                label="Source"
              />
            )}
            {(incoming || type === "TRANSFER") && (
              <PlaceSelect
                places={places}
                value={destination}
                onChange={(v) => {
                  setDestination(v);
                  change();
                }}
                label="Destination"
              />
            )}
            <label>
              Motif obligatoire
              <input
                value={reason}
                onChange={(e) => {
                  setReason(e.target.value);
                  change();
                }}
                minLength={3}
                maxLength={1000}
                required
              />
            </label>
            <label>
              Référence du document (facultatif)
              <input
                value={doc}
                onChange={(e) => {
                  setDoc(e.target.value);
                  change();
                }}
                maxLength={150}
              />
            </label>
          </div>
          {!preview && (
            <>
              <ProductLookup
                onPick={(p, pack) => {
                  setProduct(p);
                  setPack(pack.id!);
                  change();
                }}
              />
              {product && (
                <div className="stock-line-editor">
                  <strong>
                    {product.sku} · {product.name}
                  </strong>
                  <div className="form-grid">
                    <label>
                      Conditionnement
                      <select
                        value={pack}
                        onChange={(e) => setPack(e.target.value)}
                      >
                        {product.packagings
                          .filter((p) => p.is_active)
                          .map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.name} · facteur {amount(p.factor)}
                            </option>
                          ))}
                      </select>
                    </label>
                    <label>
                      Quantité
                      <input
                        type="number"
                        min="0.000001"
                        step="0.000001"
                        max="999999999999"
                        value={quantity}
                        onChange={(e) => setQuantity(e.target.value)}
                      />
                    </label>
                    <label>
                      État
                      <select
                        value={state}
                        onChange={(e) => setState(e.target.value)}
                      >
                        {Object.entries(stockStates).map(([k, v]) => (
                          <option key={k} value={k}>
                            {v}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <p>
                    Conversion indicative :{" "}
                    {amount(
                      convertQuantity(
                        quantity,
                        product.packagings.find((p) => p.id === pack)?.factor ||
                          "1",
                      ) || "",
                    )}{" "}
                    unité(s) de référence. Le serveur vérifie le calcul exact.
                  </p>
                  {availability.data?.items[0] && (
                    <p>
                      Disponible à la source :{" "}
                      {amount(availability.data.items[0].available)} ; endommagé
                      : {amount(availability.data.items[0].damaged)} ;
                      quarantaine :{" "}
                      {amount(availability.data.items[0].quarantine)}.
                    </p>
                  )}
                  <button
                    type="button"
                    className="secondary-button"
                    onClick={add}
                  >
                    Ajouter la ligne
                  </button>
                </div>
              )}
            </>
          )}
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>SKU / produit</th>
                  <th>Conditionnement</th>
                  <th>Quantité saisie</th>
                  <th>État</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {lines.map((l, i) => (
                  <tr key={i}>
                    <td>
                      {l.sku} · {l.name}
                    </td>
                    <td>
                      {l.packaging_name} × {amount(l.factor)}
                    </td>
                    <td>{amount(l.quantity)}</td>
                    <td>{stockStates[l.state as keyof typeof stockStates]}</td>
                    <td>
                      <button
                        type="button"
                        onClick={() => {
                          change();
                          setLines((old) => old.filter((_, n) => n !== i));
                        }}
                      >
                        Retirer
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {preview && (
            <div className="stock-confirm">
              <h3>Aperçu validé</h3>
              <p>
                Les disponibilités seront contrôlées à nouveau à la
                confirmation. Le chargement du camion conserve le stock global.
              </p>
              <button
                type="button"
                className="primary-button"
                onClick={() => void submit(true)}
              >
                Confirmer l’opération
              </button>
            </div>
          )}
          <ErrorMessage message={error} />
          <button
            className="secondary-button"
            type="submit"
            disabled={!lines.length || busy}
          >
            {busy ? "Vérification…" : "Prévisualiser"}
          </button>
        </fieldset>
      </form>
    </Modal>
  );
}

function LocationForm({
  item,
  onDone,
  onClose,
}: {
  item?: Location;
  onDone: () => void;
  onClose: () => void;
}) {
  const [values, setValues] = useState({
    code: item?.code || "",
    name: item?.name || "",
    type: item?.type || "WAREHOUSE",
    address: item?.address || "",
    description: item?.description || "",
    vehicle_plate: item?.vehicle_plate || "",
    responsible_id: item?.responsible_id || "",
    sales_agent_id: item?.sales_agent_id || "",
    is_active: item?.is_active ?? true,
  });
  const [q, setQ] = useState("");
  const users = usePage<Page<{ id: string; username: string; role: string }>>(
    "/users?page_size=20&q=" + encodeURIComponent(q),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <Modal
      title={item ? "Modifier un emplacement" : "Créer un emplacement"}
      onClose={onClose}
    >
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          setBusy(true);
          setError("");
          try {
            await api("/stock/locations" + (item ? "/" + item.id : ""), {
              method: item ? "PUT" : "POST",
              body: json({
                ...values,
                responsible_id: values.responsible_id || null,
                sales_agent_id: values.sales_agent_id || null,
              }),
            });
            onDone();
          } catch (e) {
            setError(message(e));
          } finally {
            setBusy(false);
          }
        }}
      >
        <fieldset disabled={busy} className="stock-fieldset">
          <div className="form-grid">
            {(
              [
                "code",
                "name",
                "address",
                "description",
                "vehicle_plate",
              ] as const
            ).map((k) => (
              <label key={k}>
                {
                  {
                    code: "Code stable",
                    name: "Nom",
                    address: "Adresse",
                    description: "Description",
                    vehicle_plate: "Immatriculation",
                  }[k]
                }
                <input
                  value={values[k]}
                  disabled={k === "code" && !!item}
                  required={k === "name" || k === "code"}
                  pattern={k === "code" ? "[A-Z0-9][A-Z0-9_\\x2D]+" : undefined}
                  maxLength={
                    k === "code" || k === "vehicle_plate"
                      ? 40
                      : k === "name"
                        ? 150
                        : k === "address"
                          ? 500
                          : 1000
                  }
                  onChange={(e) =>
                    setValues({ ...values, [k]: e.target.value })
                  }
                />
              </label>
            ))}
            <label>
              Type
              <select
                value={values.type}
                disabled={!!item}
                onChange={(e) =>
                  setValues({
                    ...values,
                    type: e.target.value as Location["type"],
                    sales_agent_id: "",
                    vehicle_plate: "",
                  })
                }
              >
                <option value="WAREHOUSE">Dépôt</option>
                <option value="VEHICLE">Véhicule</option>
              </select>
            </label>
            <label>
              Rechercher un responsable
              <input value={q} onChange={(e) => setQ(e.target.value)} />
            </label>
            {(["responsible_id", "sales_agent_id"] as const)
              .filter(
                (k) => k !== "sales_agent_id" || values.type === "VEHICLE",
              )
              .map((k) => (
                <label key={k}>
                  {k === "sales_agent_id"
                    ? "Commercial affecté au camion"
                    : "Responsable"}
                  <select
                    value={values[k]}
                    onChange={(e) =>
                      setValues({ ...values, [k]: e.target.value })
                    }
                  >
                    <option value="">Aucun</option>
                    {values[k] &&
                      !users.data?.items.some((u) => u.id === values[k]) && (
                        <option value={values[k]}>Affectation actuelle</option>
                      )}
                    {users.data?.items
                      .filter(
                        (u) =>
                          k !== "sales_agent_id" || u.role === "SALES_AGENT",
                      )
                      .map((u) => (
                        <option key={u.id} value={u.id}>
                          {u.username} · {u.role}
                        </option>
                      ))}
                  </select>
                </label>
              ))}
          </div>
          <label>
            <input
              type="checkbox"
              checked={values.is_active}
              onChange={(e) =>
                setValues({ ...values, is_active: e.target.checked })
              }
            />{" "}
            Actif (l’archivage exige un stock vide et aucune réservation)
          </label>
          <ErrorMessage message={error} />
          <button className="primary-button" disabled={busy}>
            Enregistrer
          </button>
        </fieldset>
      </form>
    </Modal>
  );
}

function ReservationForm({
  places,
  onDone,
  onClose,
}: {
  places: Location[];
  onDone: () => void;
  onClose: () => void;
}) {
  const [product, setProduct] = useState<Product | null>(null);
  const [pack, setPack] = useState("");
  const [place, setPlace] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [reason, setReason] = useState("");
  const [reference, setReference] = useState("");
  const [expires, setExpires] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const key = useRef(crypto.randomUUID());
  return (
    <Modal title="Réserver des marchandises" onClose={onClose}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          setBusy(true);
          setError("");
          try {
            const packaging = product?.packagings.find((p) => p.id === pack);
            if (!product || !packaging) throw new Error("Choisir un produit.");
            await api("/stock/reservations", {
              method: "POST",
              body: json({
                idempotency_key: key.current,
                product_id: product.id,
                packaging_id: pack,
                quantity,
                factor: packaging.factor,
                packaging_version: packaging.version!,
                location_id: place,
                reason,
                external_reference: reference,
                expires_at: expires ? new Date(expires).toISOString() : null,
              }),
            });
            onDone();
          } catch (e) {
            setError(message(e));
          } finally {
            setBusy(false);
          }
        }}
      >
        <fieldset disabled={busy} className="stock-fieldset">
          <ProductLookup
            onPick={(p, pack) => {
              setProduct(p);
              setPack(pack.id!);
            }}
          />
          {product && (
            <p>
              {product.sku} · {product.name}
            </p>
          )}
          <div className="form-grid">
            <PlaceSelect
              places={places}
              value={place}
              onChange={setPlace}
              label="Emplacement"
            />
            <label>
              Conditionnement
              <select
                required
                value={pack}
                onChange={(e) => setPack(e.target.value)}
              >
                <option value="">Choisir</option>
                {product?.packagings
                  .filter((p) => p.is_active)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} · × {amount(p.factor)}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Quantité
              <input
                required
                type="number"
                min="0.000001"
                step="0.000001"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
              />
            </label>
            <label>
              Motif
              <input
                required
                minLength={3}
                maxLength={1000}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
            </label>
            <label>
              Référence externe
              <input
                maxLength={150}
                value={reference}
                onChange={(e) => setReference(e.target.value)}
              />
            </label>
            <label>
              Expiration facultative
              <input
                type="datetime-local"
                value={expires}
                onChange={(e) => setExpires(e.target.value)}
              />
            </label>
          </div>
          <p>
            La réservation réduit la disponibilité et conserve le stock
            physique.
          </p>
          <ErrorMessage message={error} />
          <button className="primary-button" disabled={busy}>
            Confirmer la réservation
          </button>
        </fieldset>
      </form>
    </Modal>
  );
}

function InventoryCreate({
  places,
  onDone,
  onClose,
}: {
  places: Location[];
  onDone: () => void;
  onClose: () => void;
}) {
  const [place, setPlace] = useState("");
  const [ids, setIds] = useState<Product[]>([]);
  const [category, setCategory] = useState("");
  const cats = usePage<Page<Taxonomy>>("/categories?page_size=100");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Modal title="Préparer un inventaire partiel" onClose={onClose}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          setBusy(true);
          try {
            await api("/stock/inventories", {
              method: "POST",
              body: json({
                location_id: place,
                product_ids: ids.map((p) => p.id),
                category_id: ids.length ? null : category || null,
                reason,
              }),
            });
            onDone();
          } catch (e) {
            setError(message(e));
          } finally {
            setBusy(false);
          }
        }}
      >
        <fieldset className="stock-fieldset" disabled={busy}>
          <PlaceSelect
            places={places}
            value={place}
            onChange={setPlace}
            label="Emplacement"
          />
          <label>
            Catégorie (si aucun produit sélectionné)
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              <option value="">Choisir</option>
              {cats.data?.items.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <ProductLookup
            onPick={(p) =>
              setIds((old) =>
                old.some((i) => i.id === p.id) ? old : [...old, p],
              )
            }
          />
          {ids.map((p) => (
            <p key={p.id}>
              {p.sku}{" "}
              <button
                type="button"
                onClick={() =>
                  setIds((old) => old.filter((i) => i.id !== p.id))
                }
              >
                Retirer
              </button>
            </p>
          ))}
          <label>
            Motif
            <input
              required
              minLength={3}
              maxLength={1000}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          <p>
            Les quantités théoriques seront figées à l’ouverture. Un produit non
            compté ne sera jamais assimilé à zéro.
          </p>
          <ErrorMessage message={error} />
          <button className="primary-button">Créer le brouillon</button>
        </fieldset>
      </form>
    </Modal>
  );
}

function InventoryDetail({
  id,
  onClose,
  onDone,
}: {
  id: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const { user } = useSession();
  const [item, setItem] = useState<Inventory | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const [count, setCount] = useState({
    saleable: "",
    damaged: "",
    quarantine: "",
    reason: "",
  });
  useEffect(() => {
    api<Inventory>("/stock/inventories/" + id)
      .then(setItem)
      .catch((e) => setError(message(e)));
  }, [id]);
  async function action(name: string) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      setItem(
        await api<Inventory>("/stock/inventories/" + id + "/" + name, {
          method: "POST",
        }),
      );
      onDone();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title={item?.reference || "Inventaire"} onClose={onClose} wide>
      <ErrorMessage message={error} />
      {!item ? (
        <Loading />
      ) : (
        <>
          <p>
            Statut : {stockStatuses[item.status] || item.status} · {item.reason}
          </p>
          <p>
            Quantités en unité de référence, séparées par état. Toute
            modification du stock depuis l’ouverture impose un nouvel inventaire
            de rapprochement.
          </p>
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Produit</th>
                  <th>
                    Théorique : commercialisable / endommagé / quarantaine
                  </th>
                  <th>Compté</th>
                  <th>Écarts</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {item.lines.map((l) => (
                  <tr key={l.product_id}>
                    <td>
                      {l.sku} · {l.name}
                    </td>
                    <td>
                      {l.theoretical
                        ? Object.values(l.theoretical).map(amount).join(" / ")
                        : "Non ouvert"}
                    </td>
                    <td>
                      {l.counted
                        ? Object.values(l.counted).map(amount).join(" / ")
                        : "Non renseigné"}
                    </td>
                    <td>
                      {l.differences
                        ? Object.values(l.differences).map(amount).join(" / ")
                        : "—"}
                    </td>
                    <td>
                      {item.status === "IN_PROGRESS" && (
                        <button
                          disabled={busy}
                          onClick={() => {
                            setEditing(l.product_id);
                            setCount({
                              saleable: l.counted?.saleable ?? "",
                              damaged: l.counted?.damaged ?? "",
                              quarantine: l.counted?.quarantine ?? "",
                              reason: l.reason,
                            });
                          }}
                        >
                          Compter
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {editing && (
            <form
              className="stock-line-editor"
              onSubmit={async (e) => {
                e.preventDefault();
                setBusy(true);
                try {
                  setItem(
                    await api<Inventory>(
                      "/stock/inventories/" + id + "/lines/" + editing,
                      { method: "PUT", body: json(count) },
                    ),
                  );
                  setEditing(null);
                } catch (e) {
                  setError(message(e));
                } finally {
                  setBusy(false);
                }
              }}
            >
              <fieldset disabled={busy} className="stock-fieldset">
                <div className="form-grid">
                  {(["saleable", "damaged", "quarantine"] as const).map((k) => (
                    <label key={k}>
                      {
                        {
                          saleable: "Commercialisable compté",
                          damaged: "Endommagé compté",
                          quarantine: "Quarantaine comptée",
                        }[k]
                      }
                      <input
                        type="number"
                        min="0"
                        step="0.000001"
                        required
                        value={count[k]}
                        onChange={(e) =>
                          setCount({ ...count, [k]: e.target.value })
                        }
                      />
                    </label>
                  ))}
                  <label>
                    Justification
                    <input
                      required
                      minLength={3}
                      maxLength={1000}
                      value={count.reason}
                      onChange={(e) =>
                        setCount({ ...count, reason: e.target.value })
                      }
                    />
                  </label>
                </div>
                <button className="primary-button">
                  Enregistrer le comptage
                </button>
              </fieldset>
            </form>
          )}
          <div className="stock-actions">
            {item.status === "DRAFT" && (
              <button disabled={busy} onClick={() => void action("open")}>
                Ouvrir et figer le théorique
              </button>
            )}
            {item.status === "IN_PROGRESS" && (
              <button
                disabled={busy || item.lines.some((l) => !l.counted)}
                onClick={() => void action("submit")}
              >
                Soumettre les comptages
              </button>
            )}
            {item.status === "PENDING_VALIDATION" && user?.role === "ADMIN" && (
              <button
                disabled={busy}
                className="primary-button"
                onClick={() => {
                  if (
                    window.confirm(
                      "Valider les écarts et générer les ajustements de stock ?",
                    )
                  )
                    void action("validate");
                }}
              >
                Valider et ajuster le stock
              </button>
            )}
            {!["VALIDATED", "CANCELLED"].includes(item.status) && (
              <button
                disabled={busy}
                onClick={() => {
                  if (
                    window.confirm(
                      "Annuler cet inventaire sans modifier le stock ?",
                    )
                  )
                    void action("cancel");
                }}
              >
                Annuler l’inventaire
              </button>
            )}
          </div>
        </>
      )}
    </Modal>
  );
}

export function Stocks({ view = "stocks" }: { view?: string }) {
  const { user } = useSession();
  const writer = user?.role === "ADMIN" || user?.role === "STOCK_MANAGER";
  const [version, setVersion] = useState(0);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [place, setPlace] = useState("");
  const [state, setState] = useState("all");
  const [category, setCategory] = useState("");
  const [global, setGlobal] = useState(false);
  const [type, setType] = useState(
    view === "stock-transfers" ? "TRANSFER" : "",
  );
  const [status, setStatus] = useState("");
  const [form, setForm] = useState("");
  const [edit, setEdit] = useState<Location | undefined>();
  const [detail, setDetail] = useState<Movement | null>(null);
  const [inventory, setInventory] = useState("");
  const [product, setProduct] = useState<Product | null>(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [busy, setBusy] = useState(false);
  const [print, setPrint] = useState("");
  const [release, setRelease] = useState<Reservation | null>(null);
  const [releaseQty, setReleaseQty] = useState("");
  const [releaseReason, setReleaseReason] = useState("");
  const releaseKey = useRef(crypto.randomUUID());
  const mobile = view === "vehicle-stock";
  const isBalance = view === "stocks" || mobile;
  const locations = usePage<Page<Location>>(
    "/stock/locations?page_size=100",
    version,
  );
  const cats = usePage<Page<Taxonomy>>(
    isBalance ? "/categories?page_size=100" : null,
  );
  const activePlaces = locations.data?.items || [];
  const params = new URLSearchParams({
    page: String(page),
    q,
    ...(place ? { location_id: place } : {}),
    ...(category ? { category_id: category } : {}),
    ...(isBalance ? { state, global_stock: String(global) } : {}),
    ...(type ? { type } : {}),
    ...(status ? { status } : {}),
  });
  const vehicle = activePlaces.find((p) => p.type === "VEHICLE");
  if (mobile && !place && vehicle) params.set("location_id", vehicle.id);
  const endpoint = isBalance
    ? "balances"
    : view === "stock-locations"
      ? "locations"
      : view === "reservations"
        ? "reservations"
        : view === "inventories"
          ? "inventories"
          : "operations";
  const data = usePage<
    Page<StockRow | Location | Movement | Reservation | Inventory>
  >(
    mobile && !vehicle ? null : "/stock/" + endpoint + "?" + params.toString(),
    version,
  );
  useEffect(() => {
    setPage(1);
  }, [q, place, category, state, global, type, status]);
  function done() {
    setVersion((v) => v + 1);
    setForm("");
    setEdit(undefined);
    setRelease(null);
    setSuccess("Opération enregistrée. Les quantités ont été recalculées.");
  }
  async function openProduct(id: string) {
    try {
      setProduct(await api<Product>("/products/" + id));
    } catch (e) {
      setError(message(e));
    }
  }
  async function exportData(format: string) {
    setBusy(true);
    setError("");
    try {
      const kind = isBalance
        ? global
          ? "global"
          : "locations"
        : view === "inventories"
          ? "inventories"
          : "movements";
      await download(
        "/stock/exports/" +
          kind +
          "?" +
          new URLSearchParams({
            format,
            q,
            ...(place || (mobile && vehicle?.id)
              ? { location_id: place || vehicle!.id }
              : {}),
            ...(category ? { category_id: category } : {}),
            state,
            ...(type ? { type } : {}),
            ...(status ? { status } : {}),
          }),
        "stock-" + kind + "." + format,
      );
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  const labels: Record<string, string> = {
    stocks: "Stocks par emplacement",
    "stock-locations": "Emplacements",
    movements: "Mouvements",
    "stock-transfers": "Transferts internes",
    reservations: "Réservations",
    inventories: "Inventaires",
    "vehicle-stock": "Stock camion",
  };
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">LOGISTIQUE</div>
          <h1>{labels[view] || "Stocks"}</h1>
          <p>
            {mobile
              ? "Chargements, marchandises réservées, retours dépôt et disponibilité du stock mobile."
              : "Des quantités normalisées dans l’unité de référence propre à chaque produit."}
          </p>
        </div>
      </div>
      <nav className="stock-tabs" aria-label="Logistique">
        {Object.entries(labels)
          .filter(
            ([k]) => writer || !["inventories", "stock-transfers"].includes(k),
          )
          .map(([k, label]) => (
            <a
              key={k}
              href={"#" + k}
              aria-current={k === view ? "page" : undefined}
            >
              {label}
            </a>
          ))}
      </nav>
      <div className="catalog-toolbar">
        <div className="catalog-filters">
          {(isBalance || view === "stock-locations") && (
            <label>
              Recherche
              <input
                aria-label="Recherche des stocks"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Nom, SKU ou code exact"
                maxLength={200}
              />
            </label>
          )}
          {view !== "stock-locations" && (
            <PlaceSelect
              places={
                mobile
                  ? activePlaces.filter((l) => l.type === "VEHICLE")
                  : activePlaces
              }
              value={place}
              onChange={setPlace}
              label={mobile ? "Camion" : "Emplacement"}
              required={false}
            />
          )}
          <ErrorMessage message={locations.error} />
          {isBalance && (
            <>
              <label>
                Catégorie
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                >
                  <option value="">Toutes</option>
                  {cats.data?.items.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                État
                <select
                  value={state}
                  onChange={(e) => setState(e.target.value)}
                >
                  <option value="all">Tous</option>
                  <option value="out">Rupture</option>
                  <option value="low">Sous le minimum</option>
                  <option value="reserved">Réservations</option>
                  <option value="damaged">
                    À vérifier / non commercialisable
                  </option>
                </select>
              </label>
              {!mobile && (
                <label>
                  <input
                    type="checkbox"
                    checked={global}
                    onChange={(e) => setGlobal(e.target.checked)}
                  />{" "}
                  Vue globale par produit
                </label>
              )}
            </>
          )}
          {["movements", "stock-transfers"].includes(view) && (
            <label>
              Type
              <select value={type} onChange={(e) => setType(e.target.value)}>
                <option value="">Tous</option>
                {Object.entries(stockTypes).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
          )}
          {["reservations", "inventories", "stock-locations"].includes(
            view,
          ) && (
            <label>
              Statut
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value)}
              >
                <option value="">Tous</option>
                {(view === "reservations"
                  ? ["ACTIVE", "RELEASED", "EXPIRED"]
                  : view === "inventories"
                    ? [
                        "DRAFT",
                        "IN_PROGRESS",
                        "PENDING_VALIDATION",
                        "VALIDATED",
                        "CANCELLED",
                      ]
                    : ["active", "archived", "all"]
                ).map((s) => (
                  <option key={s} value={s}>
                    {stockStatuses[s] || s}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <div className="stock-actions">
          {writer && isBalance && (
            <button
              className="primary-button"
              onClick={() => setForm("operation")}
            >
              Entrée / sortie / état
            </button>
          )}
          {writer && (view === "stock-transfers" || mobile) && (
            <button
              className="primary-button"
              onClick={() => setForm("transfer")}
            >
              {mobile ? "Charger / décharger" : "Nouveau transfert"}
            </button>
          )}
          {view === "stock-locations" && user?.role === "ADMIN" && (
            <button
              className="primary-button"
              onClick={() => setForm("location")}
            >
              Créer un emplacement
            </button>
          )}
          {view === "reservations" && writer && (
            <button
              className="primary-button"
              onClick={() => setForm("reservation")}
            >
              Créer une réservation
            </button>
          )}
          {view === "inventories" && writer && (
            <button
              className="primary-button"
              onClick={() => setForm("inventory")}
            >
              Créer un inventaire
            </button>
          )}
          {writer &&
            (isBalance ||
              ["movements", "inventories", "stock-transfers"].includes(view)) &&
            ["xlsx", "csv"].map((f) => (
              <button
                disabled={busy}
                key={f}
                onClick={() => void exportData(f)}
              >
                Exporter {f.toUpperCase()}
              </button>
            ))}
        </div>
      </div>
      <ErrorMessage message={error || data.error} />
      {success && (
        <p role="status" className="stock-success">
          {success}
        </p>
      )}
      {data.loading ? (
        <Loading />
      ) : data.data?.items.length ? (
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              {isBalance ? (
                <tr>
                  {[
                    "Produit / SKU",
                    "Emplacement",
                    "Unité",
                    "Physique",
                    "Commercialisable",
                    "Réservé",
                    "Disponible",
                    "Endommagé",
                    "Quarantaine",
                    "Minimum",
                    "État",
                    ...(writer ? ["Seuil"] : []),
                  ].map((t) => (
                    <th key={t}>{t}</th>
                  ))}
                </tr>
              ) : view === "stock-locations" ? (
                <tr>
                  <th>Code / nom</th>
                  <th>Type</th>
                  <th>Actif</th>
                  <th>Actions</th>
                </tr>
              ) : view === "reservations" ? (
                <tr>
                  <th>SKU</th>
                  <th>Emplacement</th>
                  <th>Réservé restant</th>
                  <th>Expiration</th>
                  <th>Motif / référence</th>
                  <th>Statut</th>
                  <th />
                </tr>
              ) : view === "inventories" ? (
                <tr>
                  <th>Référence</th>
                  <th>Emplacement</th>
                  <th>Motif</th>
                  <th>Statut</th>
                  <th />
                </tr>
              ) : (
                <tr>
                  <th>Référence / date</th>
                  <th>Type</th>
                  <th>Produits / emplacements / quantités</th>
                  <th>Responsable</th>
                  <th>Motif</th>
                  <th />
                </tr>
              )}
            </thead>
            <tbody>
              {data.data.items.map((value, index) => {
                if (isBalance) {
                  const r = value as StockRow;
                  return (
                    <tr key={index}>
                      <td>
                        <button
                          className="product-cell"
                          onClick={() => void openProduct(r.product_id)}
                        >
                          {r.sku} · {r.name}
                        </button>
                      </td>
                      <td>{r.location || "Global autorisé"}</td>
                      <td>{r.reference_unit}</td>
                      {(
                        [
                          "physical",
                          "saleable",
                          "reserved",
                          "available",
                          "damaged",
                          "quarantine",
                          "minimum",
                        ] as const
                      ).map((k) => (
                        <td key={k}>{amount(r[k])}</td>
                      ))}
                      <td>{r.state}</td>
                      {writer && (
                        <td>
                          <button
                            onClick={() => {
                              setProduct(null);
                              setForm(
                                "threshold:" +
                                  r.product_id +
                                  ":" +
                                  (r.location_id || ""),
                              );
                            }}
                          >
                            Configurer
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                }
                if (view === "stock-locations") {
                  const r = value as Location;
                  return (
                    <tr key={r.id}>
                      <td>
                        {r.code} · {r.name}
                      </td>
                      <td>{r.type === "VEHICLE" ? "Véhicule" : "Dépôt"}</td>
                      <td>{r.is_active ? "Oui" : "Non"}</td>
                      <td>
                        {user?.role === "ADMIN" && (
                          <button
                            onClick={() => {
                              setEdit(r);
                              setForm("location");
                            }}
                          >
                            Modifier / archiver
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                }
                if (view === "reservations") {
                  const r = value as Reservation;
                  return (
                    <tr key={r.id}>
                      <td>{r.sku}</td>
                      <td>
                        {activePlaces.find((l) => l.id === r.location_id)
                          ?.name || r.location_id}
                      </td>
                      <td>{amount(r.remaining)} unité(s) de référence</td>
                      <td>
                        {r.expires_at ? date(r.expires_at) : "Sans échéance"}
                      </td>
                      <td>
                        {r.reason} · {r.external_reference}
                      </td>
                      <td>{stockStatuses[r.status] || r.status}</td>
                      <td>
                        {writer && r.status === "ACTIVE" && (
                          <button
                            onClick={() => {
                              setRelease(r);
                              setReleaseQty("");
                              setReleaseReason("");
                              releaseKey.current = crypto.randomUUID();
                            }}
                          >
                            Libérer / expirer
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                }
                if (view === "inventories") {
                  const r = value as Inventory;
                  return (
                    <tr key={r.id}>
                      <td>{r.reference}</td>
                      <td>
                        {activePlaces.find((l) => l.id === r.location_id)?.name}
                      </td>
                      <td>{r.reason}</td>
                      <td>{stockStatuses[r.status] || r.status}</td>
                      <td>
                        <button onClick={() => setInventory(r.id)}>
                          Ouvrir
                        </button>
                      </td>
                    </tr>
                  );
                }
                const r = value as Movement;
                return (
                  <tr key={r.id}>
                    <td>
                      {r.reference}
                      <small>{date(r.created_at)}</small>
                    </td>
                    <td>{stockTypes[r.type]}</td>
                    <td>
                      {r.entries.slice(0, 3).map((e) => (
                        <div key={e.id}>
                          {e.sku} · {e.location} · {amount(e.quantity)}{" "}
                          {e.packaging_name}
                        </div>
                      ))}
                      {(r.entry_count ?? r.entries.length) > 3 && (
                        <small>
                          {r.entries.length} écritures, ouvrir le détail
                        </small>
                      )}
                    </td>
                    <td>{r.actor}</td>
                    <td>{r.reason}</td>
                    <td>
                      <button
                        onClick={async () => {
                          try {
                            setDetail(
                              await api<Movement>("/stock/operations/" + r.id),
                            );
                          } catch (e) {
                            setError(message(e));
                          }
                        }}
                      >
                        Détail
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="empty-state">
          <h2>Aucun résultat</h2>
          <p>
            {activePlaces.length
              ? "Adaptez les filtres ou enregistrez une opération autorisée."
              : "Configurez des emplacements pour commencer. Aucun stock fictif n’est initialisé."}
          </p>
        </div>
      )}
      {data.data && (
        <Pagination
          page={page}
          pageSize={20}
          total={data.data.total}
          onPage={setPage}
        />
      )}
      {mobile && (
        <p>
          Le chargement et le déchargement sont des transferts internes. Les
          quantités réservées restent protégées. Consultez Mouvements en
          filtrant le camion pour son historique.
        </p>
      )}
      {form === "location" && (
        <LocationForm
          item={edit}
          onDone={done}
          onClose={() => {
            setForm("");
            setEdit(undefined);
          }}
        />
      )}
      {(form === "operation" || form === "transfer") && (
        <OperationForm
          places={activePlaces}
          transfer={form === "transfer"}
          onDone={done}
          onClose={() => setForm("")}
        />
      )}
      {form === "reservation" && (
        <ReservationForm
          places={activePlaces}
          onDone={done}
          onClose={() => setForm("")}
        />
      )}
      {form === "inventory" && (
        <InventoryCreate
          places={activePlaces}
          onDone={done}
          onClose={() => setForm("")}
        />
      )}
      {form.startsWith("threshold:") && (
        <ThresholdForm
          productId={form.split(":")[1]}
          locationId={form.split(":")[2]}
          onClose={() => setForm("")}
          onDone={done}
        />
      )}
      {inventory && (
        <InventoryDetail
          id={inventory}
          onClose={() => setInventory("")}
          onDone={() => setVersion((v) => v + 1)}
        />
      )}
      {product && (
        <ProductDetail
          product={product}
          onClose={() => setProduct(null)}
          onEdit={() => {
            window.location.hash = "products";
          }}
          onLabels={() => {
            window.location.hash = "products";
          }}
          onChanged={() => {
            setProduct(null);
            setVersion((v) => v + 1);
          }}
        />
      )}
      {detail && (
        <Modal title={detail.reference} onClose={() => setDetail(null)} wide>
          <p>
            {stockTypes[detail.type]} · {date(detail.created_at)} ·{" "}
            {detail.actor}
          </p>
          <p>{detail.reason}</p>
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>SKU</th>
                  <th>Emplacement</th>
                  <th>Saisie</th>
                  <th>Facteur figé</th>
                  <th>Normalisé</th>
                  <th>Δ commercialisable / endommagé / quarantaine</th>
                </tr>
              </thead>
              <tbody>
                {detail.entries.map((e) => (
                  <tr key={e.id}>
                    <td>{e.sku}</td>
                    <td>{e.location}</td>
                    <td>
                      {amount(e.quantity)} {e.packaging_name}
                    </td>
                    <td>
                      {amount(e.factor)} · version {e.packaging_version}
                    </td>
                    <td>{amount(e.normalized_quantity)}</td>
                    <td>
                      {[e.saleable_delta, e.damaged_delta, e.quarantine_delta]
                        .map(amount)
                        .join(" / ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {detail.type === "TRANSFER" && writer && (
            <button
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  setPrint(
                    await (
                      await request("/stock/operations/" + detail.id + "/print")
                    ).text(),
                  );
                  setDetail(null);
                } catch (e) {
                  setError(message(e));
                } finally {
                  setBusy(false);
                }
              }}
            >
              Bon de transfert imprimable / PDF
            </button>
          )}
          {user?.role === "ADMIN" && detail.type !== "REVERSAL" && (
            <button
              disabled={busy}
              onClick={async () => {
                const reason = window.prompt(
                  "Motif obligatoire de contrepassation (au moins 3 caractères)",
                );
                if (!reason || reason.length < 3) return;
                setBusy(true);
                try {
                  await api("/stock/operations/" + detail.id + "/reverse", {
                    method: "POST",
                    body: json({
                      idempotency_key: crypto.randomUUID(),
                      reason,
                      confirmed: true,
                    }),
                  });
                  setDetail(null);
                  done();
                } catch (e) {
                  setError(message(e));
                } finally {
                  setBusy(false);
                }
              }}
            >
              Contrepasser avec justification
            </button>
          )}
        </Modal>
      )}
      {print && (
        <Modal title="Bon de transfert" onClose={() => setPrint("")} wide>
          <iframe
            className="label-preview"
            title="Bon de transfert imprimable"
            srcDoc={print}
          />
        </Modal>
      )}
      {release && (
        <Modal title="Libérer une réservation" onClose={() => setRelease(null)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (busy) return;
              setBusy(true);
              try {
                await api("/stock/reservations/" + release.id + "/release", {
                  method: "POST",
                  body: json({
                    idempotency_key: releaseKey.current,
                    quantity: releaseQty || null,
                    reason: releaseReason,
                  }),
                });
                done();
              } catch (e) {
                setError(message(e));
              } finally {
                setBusy(false);
              }
            }}
          >
            <p>Reliquat : {amount(release.remaining)} unité(s) de référence.</p>
            <label>
              Quantité à libérer (vide = totalité)
              <input
                type="number"
                min="0.000001"
                step="0.000001"
                max={release.remaining}
                value={releaseQty}
                onChange={(e) => setReleaseQty(e.target.value)}
              />
            </label>
            <label>
              Motif
              <input
                required
                minLength={3}
                maxLength={1000}
                value={releaseReason}
                onChange={(e) => setReleaseReason(e.target.value)}
              />
            </label>
            <ErrorMessage message={error} />
            <button disabled={busy}>Confirmer la libération</button>
            {release.expires_at &&
              new Date(release.expires_at) <= new Date() && (
                <button
                  type="button"
                  disabled={busy || releaseReason.length < 3}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      await api(
                        "/stock/reservations/" + release.id + "/expire",
                        {
                          method: "POST",
                          body: json({
                            idempotency_key: releaseKey.current,
                            reason: releaseReason,
                          }),
                        },
                      );
                      done();
                    } catch (e) {
                      setError(message(e));
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  Constater l’expiration et libérer le reliquat
                </button>
              )}
          </form>
        </Modal>
      )}
    </>
  );
}

function ThresholdForm({
  productId,
  locationId,
  onClose,
  onDone,
}: {
  productId: string;
  locationId: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const [minimum, setMinimum] = useState("");
  const [target, setTarget] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Modal
      title={
        locationId ? "Seuil de cet emplacement" : "Seuil global du produit"
      }
      onClose={onClose}
    >
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          setBusy(true);
          try {
            await api("/stock/thresholds", {
              method: "PUT",
              body: json({
                product_id: productId,
                location_id: locationId || null,
                minimum,
                target: target || null,
              }),
            });
            onDone();
          } catch (e) {
            setError(message(e));
          } finally {
            setBusy(false);
          }
        }}
      >
        <p>Quantités dans l’unité de référence du produit.</p>
        <label>
          Minimum
          <input
            type="number"
            required
            min="0"
            step="0.000001"
            value={minimum}
            onChange={(e) => setMinimum(e.target.value)}
          />
        </label>
        <label>
          Cible facultative
          <input
            type="number"
            min={minimum || 0}
            step="0.000001"
            value={target}
            onChange={(e) => setTarget(e.target.value)}
          />
        </label>
        <ErrorMessage message={error} />
        <button disabled={busy}>Enregistrer le seuil</button>
      </form>
    </Modal>
  );
}

export function StockDashboard() {
  const [data, setData] = useState<{
    in_stock: number;
    out_of_stock: number;
    low_stock: number;
    reserved: number;
    damaged: number;
    pending_inventories: number;
    locations: { id: string; name: string; references: number }[];
    recent_movements: Movement[];
    recent_transfers: Movement[];
  } | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    api<typeof data>("/stock/dashboard", { signal: controller.signal })
      .then(setData)
      .catch((e) => {
        if (!controller.signal.aborted) setError(message(e));
      });
    return () => controller.abort();
  }, []);
  return (
    <section className="stock-dashboard">
      <h2>Logistique — données réelles</h2>
      <ErrorMessage message={error} />
      {!data && !error ? (
        <Loading />
      ) : (
        data && (
          <>
            <div className="stock-metrics">
              {[
                ["Références en stock", data.in_stock],
                ["Références en rupture globale", data.out_of_stock],
                ["Sous un seuil local", data.low_stock],
                ["Avec réservations", data.reserved],
                ["À vérifier", data.damaged],
                ["Inventaires à valider", data.pending_inventories],
              ].map(([label, value]) => (
                <article key={label}>
                  <strong>{value}</strong>
                  <span>{label}</span>
                </article>
              ))}
            </div>
            <div className="stock-summary-columns">
              <div>
                <h3>Présence par emplacement</h3>
                {data.locations.length ? (
                  data.locations.map((l) => (
                    <p key={l.id}>
                      {l.name} : {l.references} référence(s)
                    </p>
                  ))
                ) : (
                  <p>Aucun emplacement configuré.</p>
                )}
              </div>
              <div>
                <h3>Derniers mouvements</h3>
                {data.recent_movements.length ? (
                  data.recent_movements.map((m) => (
                    <p key={m.id}>
                      {m.reference} · {stockTypes[m.type]}
                    </p>
                  ))
                ) : (
                  <p>Aucun mouvement enregistré.</p>
                )}
                <h3>Derniers transferts</h3>
                {data.recent_transfers.length ? (
                  data.recent_transfers.map((m) => (
                    <p key={m.id}>{m.reference}</p>
                  ))
                ) : (
                  <p>Aucun transfert enregistré.</p>
                )}
              </div>
            </div>
          </>
        )
      )}
    </section>
  );
}
