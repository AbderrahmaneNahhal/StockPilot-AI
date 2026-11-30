import { useState } from "react";
import { Box, Eye, EyeOff, ShieldCheck } from "lucide-react";
import { login } from "../services/client";

export function Login() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <div className="login-shell">
      <section className="login-story">
        <a className="brand" href="#">
          <span className="brand-mark">
            <Box size={28} />
          </span>
          <span>
            StockPilot <b>AI</b>
          </span>
        </a>
        <div>
          <span className="eyebrow">FOURNITURES SCOLAIRES & BUREAUTIQUES</span>
          <h1>
            Votre catalogue.
            <br />
            Votre équipe.
            <br />
            <em>Un même cap.</em>
          </h1>
          <p>
            Retrouvez vos références, vos conditionnements et les outils de
            votre quotidien dans un espace sécurisé.
          </p>
        </div>
        <span className="login-location">
          Pensé pour les grossistes de Derb Omar · Casablanca
        </span>
      </section>
      <main className="login-main">
        <form
          className="login-card"
          onSubmit={(event) => {
            event.preventDefault();
            setBusy(true);
            setError("");
            void login(username, password)
              .catch((err) => setError(err.message))
              .finally(() => {
                setBusy(false);
                setPassword("");
              });
          }}
        >
          <span className="form-emblem">
            <ShieldCheck size={25} />
          </span>
          <span className="eyebrow">VOTRE ESPACE DE TRAVAIL</span>
          <h2>Heureux de vous retrouver.</h2>
          <p>Connectez-vous avec le compte fourni par votre administrateur.</p>
          {error && (
            <div className="alert error" role="alert">
              {error}
            </div>
          )}
          <label>
            Identifiant
            <input
              autoComplete="username"
              autoFocus
              required
              minLength={3}
              maxLength={120}
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              placeholder="Votre identifiant"
            />
          </label>
          <label>
            Mot de passe
            <div className="password-field">
              <input
                autoComplete="current-password"
                required
                maxLength={128}
                type={visible ? "text" : "password"}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="Votre mot de passe"
              />
              <button
                type="button"
                aria-label={
                  visible
                    ? "Masquer le mot de passe"
                    : "Afficher le mot de passe"
                }
                onClick={() => setVisible(!visible)}
              >
                {visible ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </label>
          <button className="primary-button wide" disabled={busy}>
            {busy ? "Connexion…" : "Se connecter"}
          </button>
          <p className="login-help">
            Besoin d’un accès ? Contactez votre administrateur.
            <br />
            Aucun compte public n’est créé automatiquement.
          </p>
        </form>
        <small>StockPilot AI · Authentification et catalogue · Phase 1A</small>
      </main>
    </div>
  );
}
