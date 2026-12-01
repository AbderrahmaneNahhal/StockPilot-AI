import { useState } from "react";
import { Plus, Search, Users, Building2 } from "lucide-react";
import { useSession } from "../features/auth/SessionContext";
import { usePage } from "../hooks/usePage";
import { api } from "../services/client";
import {
  Modal,
  ErrorMessage,
  Loading,
  Pagination,
} from "../components/feedback";
import type { Page, Product, User } from "../types/catalog";
import type { Contact } from "../types/partners";
import { contactFields } from "../types/partners";

function payloadOf(item: Contact) {
  const { id, code, created_at, updated_at, ...fields } = item;
  void id;
  void code;
  void created_at;
  void updated_at;
  return fields;
}

export function Contacts({ kind }: { kind: "customers" | "suppliers" }) {
  const { user } = useSession();
  const write =
    kind === "customers"
      ? user?.role === "ADMIN"
      : ["ADMIN", "STOCK_MANAGER"].includes(user?.role || "");
  const title = kind === "customers" ? "Clients" : "Fournisseurs";
  const singular = kind === "customers" ? "client" : "fournisseur";
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("active");
  const [city, setCity] = useState("");
  const [country, setCountry] = useState("");
  const [type, setType] = useState("");
  const [classification, setClassification] = useState("");
  const [page, setPage] = useState(1);
  const [version, setVersion] = useState(0);
  const [editing, setEditing] = useState<Contact | null | undefined>();
  const [detail, setDetail] = useState<Contact | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const filters = new URLSearchParams({
    q,
    status,
    city,
    country,
    customer_type: type,
    classification,
    page: String(page),
    page_size: "20",
  });
  const result = usePage<Page<Contact>>(`/${kind}?${filters}`, version);
  const archive = async (item: Contact) => {
    if (
      !window.confirm(
        `${item.is_active ? "Archiver" : "Réactiver"} cette fiche ?`,
      )
    )
      return;
    try {
      await api(`/${kind}/${item.id}`, {
        method: "PUT",
        body: JSON.stringify({
          ...payloadOf(item),
          is_active: !item.is_active,
        }),
      });
      setVersion((v) => v + 1);
      setNotice("Statut mis à jour.");
    } catch (err) {
      setError((err as Error).message);
    }
  };
  const Icon = kind === "customers" ? Users : Building2;
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">RÉFÉRENTIEL COMMERCIAL</div>
          <h1>{title}</h1>
          <p>Des contacts structurés, sans solde ni transaction fictive.</p>
        </div>
        {write && (
          <button className="primary-button" onClick={() => setEditing(null)}>
            <Plus size={16} />
            Nouveau {singular}
          </button>
        )}
      </div>
      {notice && (
        <div className="alert success" role="status">
          {notice}
        </div>
      )}
      <ErrorMessage message={error || result.error} />
      <section className="catalog-toolbar">
        <form
          className="catalog-search"
          onSubmit={(e) => {
            e.preventDefault();
            setQ(search);
            setPage(1);
          }}
        >
          <Search size={18} />
          <input
            aria-label={`Rechercher les ${title.toLowerCase()}`}
            placeholder="Nom, code ou téléphone…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <button className="secondary-button">Rechercher</button>
        </form>
        <div className="catalog-filters">
          <label>
            Ville
            <input
              value={city}
              onChange={(e) => {
                setCity(e.target.value);
                setPage(1);
              }}
            />
          </label>
          {kind === "suppliers" ? (
            <label>
              Pays
              <input
                value={country}
                onChange={(e) => {
                  setCountry(e.target.value);
                  setPage(1);
                }}
              />
            </label>
          ) : (
            <>
              <label>
                Type
                <select
                  value={type}
                  onChange={(e) => {
                    setType(e.target.value);
                    setPage(1);
                  }}
                >
                  <option value="">Tous</option>
                  <option value="PROFESSIONAL">Professionnel</option>
                  <option value="INDIVIDUAL">Particulier</option>
                </select>
              </label>
              <label>
                Classification
                <input
                  value={classification}
                  onChange={(e) => {
                    setClassification(e.target.value);
                    setPage(1);
                  }}
                />
              </label>
            </>
          )}
          {write && (
            <label>
              Statut
              <select
                value={status}
                onChange={(e) => {
                  setStatus(e.target.value);
                  setPage(1);
                }}
              >
                <option value="active">Actifs</option>
                <option value="archived">Archivés</option>
                <option value="all">Tous</option>
              </select>
            </label>
          )}
        </div>
      </section>
      {result.loading ? (
        <Loading />
      ) : result.data?.items.length ? (
        <>
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Code / nom</th>
                  <th>Type / classification</th>
                  <th>Ville</th>
                  <th>Téléphone</th>
                  <th>Statut</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {result.data.items.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <button
                        className="product-cell"
                        onClick={() => setDetail(item)}
                      >
                        {item.name}
                      </button>
                      <small>{item.code}</small>
                    </td>
                    <td>
                      {item.customer_type === "INDIVIDUAL"
                        ? "Particulier"
                        : item.customer_type
                          ? "Professionnel"
                          : item.country}
                      <small>{item.classification || "Non classé"}</small>
                    </td>
                    <td>{item.city || "—"}</td>
                    <td>{item.phone || "—"}</td>
                    <td>{item.is_active ? "Actif" : "Archivé"}</td>
                    <td>
                      <button
                        className="text-button"
                        onClick={() => setDetail(item)}
                      >
                        Consulter
                      </button>
                      {write && (
                        <>
                          <button
                            className="text-button"
                            onClick={() => setEditing(item)}
                          >
                            Modifier
                          </button>
                          <button
                            className="text-button"
                            onClick={() => void archive(item)}
                          >
                            {item.is_active ? "Archiver" : "Réactiver"}
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            page={page}
            total={result.data.total}
            pageSize={20}
            onPage={setPage}
          />
        </>
      ) : (
        <div className="empty-state">
          <Icon />
          <h2>Aucune fiche trouvée</h2>
          <p>Ajustez les filtres ou créez votre premier {singular}.</p>
        </div>
      )}
      {editing !== undefined && (
        <ContactForm
          kind={kind}
          item={editing}
          onClose={() => setEditing(undefined)}
          onSaved={() => {
            setEditing(undefined);
            setVersion((v) => v + 1);
            setNotice("Fiche enregistrée.");
          }}
        />
      )}
      {detail && (
        <Modal title={`Fiche ${singular}`} onClose={() => setDetail(null)} wide>
          <h3>{detail.name}</h3>
          <p className="muted">
            {detail.code} · {detail.is_active ? "Actif" : "Archivé"}
          </p>
          <dl className="detail-grid">
            {Object.entries(contactFields)
              .filter(([key]) => detail[key as keyof Contact] !== undefined)
              .map(([key, label]) => (
                <div key={key}>
                  <dt>{label}</dt>
                  <dd>
                    {String(detail[key as keyof Contact] || "Non renseigné")}
                  </dd>
                </div>
              ))}
          </dl>
          {kind === "customers" && user?.role === "ADMIN" && (
            <section className="form-section">
              <h3>Conditions de référence</h3>
              <p>
                Plafond : {detail.credit_limit ?? "Non renseigné"}{" "}
                {detail.currency} · Délai :{" "}
                {detail.payment_days ?? "Non renseigné"} jours
              </p>
              <p>
                Modes autorisés :{" "}
                {detail.payment_methods?.join(", ") || "Non renseignés"}
              </p>
              <p>
                Compte CUSTOMER : {detail.user_id ? "Associé" : "Aucun"} ·
                Espace B2B prévu ultérieurement.
              </p>
            </section>
          )}
          {kind === "suppliers" && <SupplierProducts id={detail.id} />}
        </Modal>
      )}
    </>
  );
}

function SupplierProducts({ id }: { id: string }) {
  const [page, setPage] = useState(1);
  const result = usePage<Page<Product>>(
    `/suppliers/${id}/products?page=${page}&page_size=20`,
  );
  return (
    <section className="form-section">
      <h3>Produits associés</h3>
      <ErrorMessage message={result.error} />
      {result.loading ? (
        <Loading />
      ) : (
        <>
          <ul>
            {result.data?.items.map((item) => (
              <li key={item.id}>
                {item.sku} · {item.name}
              </li>
            ))}
          </ul>
          {!result.data?.total && <p>Aucun produit associé.</p>}
          <Pagination
            page={page}
            total={result.data?.total || 0}
            pageSize={20}
            onPage={setPage}
          />
        </>
      )}
    </section>
  );
}

export function ContactForm({
  kind,
  item,
  onClose,
  onSaved,
}: {
  kind: "customers" | "suppliers";
  item: Contact | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [values, setValues] = useState<Record<string, unknown>>(
    item
      ? { ...item }
      : {
          code: "",
          name: "",
          customer_type: "PROFESSIONAL",
          currency: "MAD",
          country: "Maroc",
          is_active: true,
        },
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [duplicates, setDuplicates] = useState<
    { id: string; code: string; name: string }[]
  >([]);
  const [ack, setAck] = useState(false);
  const [userSearch, setUserSearch] = useState("");
  const users = usePage<Page<User>>(
    kind === "customers" && userSearch
      ? `/users?q=${encodeURIComponent(userSearch)}&page_size=100`
      : null,
  );
  const set = (key: string, value: unknown) =>
    setValues((v) => ({ ...v, [key]: value }));
  const checkDuplicates = async () => {
    if (String(values.name || "").length < 2) return;
    try {
      const found = await api<{ id: string; code: string; name: string }[]>(
        `/${kind}/duplicates?${new URLSearchParams({ name: String(values.name), phone: String(values.phone || ""), ...(item ? { exclude_id: item.id } : {}) })}`,
      );
      setDuplicates(found);
      setAck(false);
    } catch (err) {
      setError((err as Error).message);
    }
  };
  const keys = Object.keys(contactFields).filter((key) =>
    kind === "customers" ? key !== "country" : key !== "commercial_notes",
  );
  return (
    <Modal
      title={`${item ? "Modifier" : "Nouveau"} ${kind === "customers" ? "client" : "fournisseur"}`}
      onClose={onClose}
      wide
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          setBusy(true);
          setError("");
          const common = Object.fromEntries(
            keys.map((key) => [key, values[key] || ""]),
          );
          const payload = {
            ...common,
            is_active: values.is_active,
            version: item?.version,
            ...(!item ? { code: values.code } : {}),
            ...(kind === "customers"
              ? {
                  customer_type: values.customer_type,
                  user_id: values.user_id || null,
                  payment_methods: String(
                    values.payment_methods instanceof Array
                      ? values.payment_methods.join(",")
                      : values.payment_methods || "",
                  )
                    .split(",")
                    .map((v) => v.trim())
                    .filter(Boolean),
                  credit_limit: values.credit_limit || null,
                  payment_days:
                    values.payment_days === "" ||
                    values.payment_days === undefined
                      ? null
                      : Number(values.payment_days),
                  currency: values.currency || "MAD",
                }
              : {}),
          };
          void api(`/${kind}${item ? `/${item.id}` : ""}`, {
            method: item ? "PUT" : "POST",
            body: JSON.stringify(payload),
          })
            .then(onSaved)
            .catch((err) => setError(err.message))
            .finally(() => setBusy(false));
        }}
      >
        <ErrorMessage message={error} />
        <div className="form-grid">
          <label>
            Code {kind === "customers" ? "client" : "fournisseur"}
            <input
              required
              disabled={!!item}
              minLength={2}
              maxLength={64}
              pattern="[A-Z0-9][A-Z0-9_\x2D]+"
              value={String(values.code || "")}
              onChange={(e) => set("code", e.target.value.trim().toUpperCase())}
            />
            <small>Unique et stable</small>
          </label>
          {kind === "customers" && (
            <label>
              Type de client
              <select
                value={String(values.customer_type)}
                onChange={(e) => set("customer_type", e.target.value)}
              >
                <option value="PROFESSIONAL">Professionnel</option>
                <option value="INDIVIDUAL">Particulier</option>
              </select>
            </label>
          )}
          {keys.map((key) => (
            <label key={key}>
              {contactFields[key]}
              {key.includes("notes") ? (
                <textarea
                  maxLength={5000}
                  value={String(values[key] || "")}
                  onChange={(e) => set(key, e.target.value)}
                />
              ) : (
                <input
                  required={key === "name"}
                  type={key === "email" ? "email" : "text"}
                  maxLength={
                    key === "address"
                      ? 1000
                      : key === "name"
                        ? 200
                        : key === "classification"
                          ? 80
                          : key === "phone" || key === "whatsapp"
                            ? 40
                            : 120
                  }
                  value={String(values[key] || "")}
                  onChange={(e) => set(key, e.target.value)}
                  onBlur={() => {
                    if (key === "name" || key === "phone")
                      void checkDuplicates();
                  }}
                />
              )}
            </label>
          ))}
        </div>
        {!!duplicates.length && (
          <div className="alert" role="status">
            <p>Doublons potentiels, sans fusion automatique :</p>
            <ul>
              {duplicates.map((d) => (
                <li key={d.id}>
                  {d.code} · {d.name}
                </li>
              ))}
            </ul>
            <label>
              <input
                type="checkbox"
                checked={ack}
                onChange={(e) => setAck(e.target.checked)}
              />
              J’ai vérifié ces fiches ; il s’agit d’une fiche distincte.
            </label>
          </div>
        )}
        {kind === "customers" && (
          <section className="form-section">
            <h3>Conditions de référence facultatives</h3>
            <p>Ces informations ne calculent ni solde ni créance.</p>
            <div className="form-grid">
              <label>
                Modes de paiement autorisés
                <input
                  placeholder="Libellés séparés par une virgule"
                  value={
                    values.payment_methods instanceof Array
                      ? values.payment_methods.join(", ")
                      : String(values.payment_methods || "")
                  }
                  onChange={(e) => set("payment_methods", e.target.value)}
                />
              </label>
              <label>
                Plafond de crédit
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={String(values.credit_limit ?? "")}
                  onChange={(e) => set("credit_limit", e.target.value)}
                />
              </label>
              <label>
                Devise
                <input
                  maxLength={3}
                  pattern="[A-Z]{3}"
                  value={String(values.currency || "MAD")}
                  onChange={(e) =>
                    set("currency", e.target.value.toUpperCase())
                  }
                />
              </label>
              <label>
                Délai de paiement (jours)
                <input
                  type="number"
                  min="0"
                  max="3650"
                  value={String(values.payment_days ?? "")}
                  onChange={(e) => set("payment_days", e.target.value)}
                />
              </label>
            </div>
            <h3>Compte de connexion facultatif</h3>
            <p>
              Une fiche ne crée aucun compte. Un compte CUSTOMER peut être
              associé à une seule fiche.
            </p>
            <label>
              Rechercher un compte CUSTOMER
              <input
                value={userSearch}
                onChange={(e) => setUserSearch(e.target.value)}
                placeholder="Identifiant du compte"
              />
            </label>
            <ErrorMessage message={users.error} />
            <label>
              Compte associé
              <select
                value={String(values.user_id || "")}
                onChange={(e) => set("user_id", e.target.value)}
              >
                <option value="">Aucun compte</option>
                {item?.user_id &&
                  !users.data?.items.some((u) => u.id === item.user_id) && (
                    <option value={item.user_id}>
                      Compte actuellement associé
                    </option>
                  )}
                {users.data?.items
                  .filter((u) => u.role === "CUSTOMER")
                  .map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.username} · {u.display_name}
                    </option>
                  ))}
              </select>
            </label>
          </section>
        )}
        <div className="form-actions">
          <button type="button" className="secondary-button" onClick={onClose}>
            Annuler
          </button>
          <button
            className="primary-button"
            disabled={busy || (duplicates.length > 0 && !ack)}
          >
            {busy ? "Enregistrement…" : "Enregistrer la fiche"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
