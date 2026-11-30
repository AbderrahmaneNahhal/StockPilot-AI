import { useState } from "react";
import { Plus, Search, Users as UsersIcon } from "lucide-react";
import type { Page, Role, User } from "../types/catalog";
import { roleLabels } from "../types/catalog";
import { api } from "../services/client";
import { usePage } from "../hooks/usePage";
import {
  ErrorMessage,
  Loading,
  Modal,
  Pagination,
} from "../components/feedback";

export function Users() {
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [version, setVersion] = useState(0);
  const [editing, setEditing] = useState<User | null | undefined>();
  const [username, setUsername] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState<Role>("SALES_AGENT");
  const [active, setActive] = useState(true);
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const result = usePage<Page<User>>(
    `/users?${new URLSearchParams({ q, page: String(page), page_size: "20" })}`,
    version,
  );
  const edit = (user: User | null) => {
    setEditing(user);
    setUsername(user?.username || "");
    setName(user?.display_name || "");
    setRole(user?.role || "SALES_AGENT");
    setActive(user?.is_active ?? true);
    setPassword("");
    setError("");
  };
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">ADMINISTRATION</div>
          <h1>Utilisateurs</h1>
          <p>Des accès nominatifs et des permissions adaptées à chaque rôle.</p>
        </div>
        <button className="primary-button" onClick={() => edit(null)}>
          <Plus size={17} />
          Nouvel utilisateur
        </button>
      </div>
      {notice && (
        <div className="alert success" role="status">
          {notice}
        </div>
      )}
      <ErrorMessage
        message={editing === undefined ? error || result.error : result.error}
      />
      <form
        className="catalog-search user-search"
        onSubmit={(event) => {
          event.preventDefault();
          setQ(search);
          setPage(1);
        }}
      >
        <Search size={17} />
        <input
          aria-label="Rechercher un utilisateur"
          maxLength={120}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <button className="secondary-button">Rechercher</button>
      </form>
      {result.loading ? (
        <Loading />
      ) : result.data?.items.length ? (
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>Utilisateur</th>
                <th>Rôle</th>
                <th>Statut</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.map((user) => (
                <tr key={user.id}>
                  <td>
                    <strong>{user.display_name}</strong>
                    <small>{user.username}</small>
                  </td>
                  <td>{roleLabels[user.role]}</td>
                  <td>
                    <span
                      className={`record-status ${user.is_active ? "active" : "archived"}`}
                    >
                      {user.is_active ? "Actif" : "Désactivé"}
                    </span>
                  </td>
                  <td>
                    <button
                      className="secondary-button"
                      onClick={() => edit(user)}
                    >
                      Gérer l’accès
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="empty-state">
          <UsersIcon size={36} />
          <p>Aucun utilisateur trouvé.</p>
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
          title={editing ? "Modifier l’utilisateur" : "Créer un utilisateur"}
          onClose={() => setEditing(undefined)}
        >
          <form
            onSubmit={(event) => {
              event.preventDefault();
              if (
                editing &&
                (role !== editing.role ||
                  active !== editing.is_active ||
                  password) &&
                !window.confirm(
                  "Cette modification révoquera les sessions de cet utilisateur. Confirmer ?",
                )
              )
                return;
              setBusy(true);
              setError("");
              const payload = {
                display_name: name,
                role,
                is_active: active,
                ...(!editing ? { username } : {}),
                ...(password ? { password } : {}),
              };
              void api(`/users${editing ? `/${editing.id}` : ""}`, {
                method: editing ? "PATCH" : "POST",
                body: JSON.stringify(payload),
              })
                .then(() => {
                  setEditing(undefined);
                  setPassword("");
                  setVersion((value) => value + 1);
                  setNotice("Utilisateur enregistré.");
                })
                .catch((err) => setError(err.message))
                .finally(() => setBusy(false));
            }}
          >
            <ErrorMessage message={error} />
            <label>
              Nom affiché
              <input
                autoFocus
                required
                minLength={2}
                maxLength={120}
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </label>
            <label>
              Identifiant
              <input
                autoComplete="off"
                required
                disabled={!!editing}
                pattern="[a-zA-Z0-9_.@+\-]+"
                minLength={3}
                maxLength={120}
                value={username}
                onChange={(event) => setUsername(event.target.value)}
              />
            </label>
            <label>
              Rôle
              <select
                value={role}
                onChange={(event) => setRole(event.target.value as Role)}
              >
                {Object.entries(roleLabels).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {editing
                ? "Nouveau mot de passe (facultatif)"
                : "Mot de passe initial"}
              <input
                type="password"
                autoComplete="new-password"
                required={!editing}
                minLength={12}
                maxLength={128}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </label>
            <label className="checkbox-label">
              <input
                type="checkbox"
                checked={active}
                onChange={(event) => setActive(event.target.checked)}
              />
              Compte actif
            </label>
            <p className="muted">
              Un compte désactivé perd immédiatement l’accès. Le dernier
              administrateur actif est protégé.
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
