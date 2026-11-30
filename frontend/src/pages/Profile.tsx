import { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { useSession } from "../features/auth/SessionContext";
import { api, logout, restoreSession } from "../services/client";
import { roleLabels } from "../types/catalog";
import { ErrorMessage } from "../components/feedback";

export function Profile() {
  const { user } = useSession();
  const [name, setName] = useState(user?.display_name || "");
  const [oldPassword, setOldPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">COMPTE PERSONNEL</div>
          <h1>Mon profil</h1>
          <p>Vos informations et la sécurité de votre compte.</p>
        </div>
        <span className="phase-pill">
          <ShieldCheck size={16} />
          {user && roleLabels[user.role]}
        </span>
      </div>
      {user?.role === "CUSTOMER" && (
        <div className="alert info">
          L’espace client B2B est prévu en Phase 8. Votre compte donne
          actuellement accès à votre profil uniquement.
        </div>
      )}
      <ErrorMessage message={error} />
      {notice && (
        <div className="alert success" role="status">
          {notice}
        </div>
      )}
      <div className="profile-grid">
        <form
          className="surface form-section"
          onSubmit={(event) => {
            event.preventDefault();
            setBusy(true);
            setError("");
            void api("/auth/me", {
              method: "PATCH",
              body: JSON.stringify({ display_name: name }),
            })
              .then(() => restoreSession())
              .then(() => setNotice("Profil mis à jour."))
              .catch((err) => setError(err.message))
              .finally(() => setBusy(false));
          }}
        >
          <h2>Informations personnelles</h2>
          <label>
            Identifiant
            <input disabled value={user?.username || ""} />
          </label>
          <label>
            Nom affiché
            <input
              required
              minLength={2}
              maxLength={120}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </label>
          <button className="primary-button" disabled={busy}>
            Enregistrer
          </button>
        </form>
        <form
          className="surface form-section"
          onSubmit={(event) => {
            event.preventDefault();
            if (
              !window.confirm(
                "Changer le mot de passe et fermer toutes vos sessions ?",
              )
            )
              return;
            setBusy(true);
            setError("");
            void api("/auth/password", {
              method: "POST",
              body: JSON.stringify({
                current_password: oldPassword,
                new_password: newPassword,
              }),
            })
              .then(() => logout())
              .catch((err) => setError(err.message))
              .finally(() => {
                setBusy(false);
                setOldPassword("");
                setNewPassword("");
              });
          }}
        >
          <h2>Changer le mot de passe</h2>
          <p>Les sessions seront révoquées. Vous devrez vous reconnecter.</p>
          <label>
            Mot de passe actuel
            <input
              type="password"
              autoComplete="current-password"
              required
              maxLength={128}
              value={oldPassword}
              onChange={(event) => setOldPassword(event.target.value)}
            />
          </label>
          <label>
            Nouveau mot de passe
            <input
              type="password"
              autoComplete="new-password"
              required
              minLength={12}
              maxLength={128}
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
            />
          </label>
          <button className="primary-button" disabled={busy}>
            Changer le mot de passe
          </button>
        </form>
      </div>
    </>
  );
}
