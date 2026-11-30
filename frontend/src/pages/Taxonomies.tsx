import { useState } from "react";
import { Plus, Search, Tags } from "lucide-react";
import { useSession } from "../features/auth/SessionContext";
import { canWrite } from "../types/catalog";
import type { Taxonomy, Page } from "../types/catalog";
import { usePage } from "../hooks/usePage";
import { api } from "../services/client";
import {
  ErrorMessage,
  Loading,
  Modal,
  Pagination,
} from "../components/feedback";

export function Taxonomies({ kind }: { kind: "categories" | "brands" }) {
  const { user } = useSession();
  const write = !!user && canWrite(user.role);
  const title = kind === "categories" ? "Catégories" : "Marques";
  const singular = kind === "categories" ? "catégorie" : "marque";
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("active");
  const [page, setPage] = useState(1);
  const [version, setVersion] = useState(0);
  const [editing, setEditing] = useState<Taxonomy | null | undefined>();
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const result = usePage<Page<Taxonomy>>(
    `/${kind}?${new URLSearchParams({ q, status, page: String(page), page_size: "20" })}`,
    version,
  );
  const update = async (item: Taxonomy) => {
    if (
      !window.confirm(
        `${item.is_active ? "Archiver" : "Réactiver"} cette ${singular} ?`,
      )
    )
      return;
    try {
      await api(`/${kind}/${item.id}`, {
        method: "PUT",
        body: JSON.stringify({ name: item.name, is_active: !item.is_active }),
      });
      setVersion((value) => value + 1);
      setNotice("Statut mis à jour.");
    } catch (err) {
      setError((err as Error).message);
    }
  };
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">ORGANISER LE CATALOGUE</div>
          <h1>{title}</h1>
          <p>
            {kind === "categories"
              ? "Un classement simple, sans hiérarchie imposée."
              : "Des noms cohérents pour retrouver vos références."}
          </p>
        </div>
        {write && (
          <button
            className="primary-button"
            onClick={() => {
              setEditing(null);
              setName("");
              setError("");
            }}
          >
            <Plus size={16} />
            Nouvelle {singular}
          </button>
        )}
      </div>
      {notice && (
        <div className="alert success" role="status">
          {notice}
        </div>
      )}
      <ErrorMessage
        message={editing === undefined ? error || result.error : result.error}
      />
      <section className="catalog-toolbar">
        <form
          className="catalog-search"
          onSubmit={(event) => {
            event.preventDefault();
            setQ(search);
            setPage(1);
          }}
        >
          <Search size={17} />
          <input
            aria-label={`Rechercher ${title.toLowerCase()}`}
            value={search}
            maxLength={120}
            onChange={(event) => setSearch(event.target.value)}
          />
          <button className="secondary-button">Rechercher</button>
        </form>
        {write && (
          <label>
            Statut
            <select
              value={status}
              onChange={(event) => {
                setStatus(event.target.value);
                setPage(1);
              }}
            >
              <option value="active">Actives</option>
              <option value="archived">Archivées</option>
              <option value="all">Toutes</option>
            </select>
          </label>
        )}
      </section>
      {result.loading ? (
        <Loading />
      ) : result.data?.items.length ? (
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>Nom</th>
                <th>Statut</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.map((item) => (
                <tr key={item.id}>
                  <td>
                    <Tags size={16} /> {item.name}
                  </td>
                  <td>
                    <span
                      className={`record-status ${item.is_active ? "active" : "archived"}`}
                    >
                      {item.is_active ? "Active" : "Archivée"}
                    </span>
                  </td>
                  <td>
                    {write ? (
                      <>
                        <button
                          className="secondary-button"
                          onClick={() => {
                            setEditing(item);
                            setName(item.name);
                            setError("");
                          }}
                        >
                          Modifier
                        </button>
                        <button
                          className="text-button"
                          onClick={() => void update(item)}
                        >
                          {item.is_active ? "Archiver" : "Réactiver"}
                        </button>
                      </>
                    ) : (
                      <span className="muted">Consultation</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="empty-state">
          <Tags size={35} />
          <h2>Aucune {singular}</h2>
          <p>Créez une référence ou modifiez la recherche.</p>
        </div>
      )}
      {result.data && (
        <Pagination
          page={page}
          pageSize={20}
          total={result.data.total}
          onPage={setPage}
        />
      )}{" "}
      {editing !== undefined && (
        <Modal
          title={`${editing ? "Modifier" : "Nouvelle"} ${singular}`}
          onClose={() => setEditing(undefined)}
        >
          <form
            onSubmit={(event) => {
              event.preventDefault();
              setBusy(true);
              setError("");
              void api(`/${kind}${editing ? `/${editing.id}` : ""}`, {
                method: editing ? "PUT" : "POST",
                body: JSON.stringify({
                  name,
                  is_active: editing?.is_active ?? true,
                }),
              })
                .then(() => {
                  setEditing(undefined);
                  setVersion((value) => value + 1);
                  setNotice("Enregistrement effectué.");
                })
                .catch((err) => setError(err.message))
                .finally(() => setBusy(false));
            }}
          >
            <ErrorMessage message={error} />
            <label>
              Nom
              <input
                autoFocus
                required
                minLength={2}
                maxLength={120}
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </label>
            <p className="muted">
              Les doublons sont contrôlés sans tenir compte des accents ou des
              majuscules.
            </p>
            <div className="form-actions">
              <button
                type="button"
                className="secondary-button"
                onClick={() => setEditing(undefined)}
              >
                Annuler
              </button>
              <button className="primary-button" disabled={busy}>
                {busy ? "Enregistrement…" : "Enregistrer"}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
