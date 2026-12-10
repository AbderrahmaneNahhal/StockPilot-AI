import { useState } from "react";
import type { ReactNode } from "react";
import {
  Box,
  ChevronDown,
  MapPin,
  Menu,
  PanelLeftClose,
  X,
  LogOut,
  UserCircle,
} from "lucide-react";
import {
  navigation,
  implementedNavigation,
  visibleNavigation,
} from "../features/navigation";
import type { NavigationItem } from "../features/navigation";
import type { ServiceState } from "../types/system";
import { StatusBadge } from "../components/StatusBadge";
import { useSession } from "../features/auth/SessionContext";
import { logout } from "../services/client";
import { roleLabels } from "../types/catalog";

export function AppLayout({
  current,
  onNavigate,
  apiState,
  documentsVisible = false,
  children,
}: {
  current: NavigationItem;
  onNavigate: (item: NavigationItem) => void;
  apiState: ServiceState;
  documentsVisible?: boolean;
  children: ReactNode;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const { user } = useSession();
  const [logoutError, setLogoutError] = useState("");
  const [loggingOut, setLoggingOut] = useState(false);
  const navItems = user ? visibleNavigation(user.role).filter((item) => item.id !== "documents" || documentsVisible) : [];
  return (
    <div className="app-shell">
      <a href="#main" className="skip-link">
        Aller au contenu
      </a>
      {menuOpen && (
        <button
          className="mobile-scrim"
          aria-label="Fermer le menu"
          onClick={() => setMenuOpen(false)}
        />
      )}
      <aside
        className={`sidebar ${menuOpen ? "is-open" : ""}`}
        aria-label="Navigation principale"
      >
        <a
          className="brand"
          href="#dashboard"
          onClick={() => {
            onNavigate(navigation[0]);
            setMenuOpen(false);
          }}
        >
          <span className="brand-mark">
            <Box size={25} strokeWidth={1.7} />
          </span>
          <span>
            StockPilot <b>AI</b>
            <small>VOTRE COMMERCE, CONNECTÉ.</small>
          </span>
        </a>
        <button
          className="mobile-close icon-button"
          aria-label="Fermer le menu"
          onClick={() => setMenuOpen(false)}
        >
          <X size={22} />
        </button>
        <div className="workspace">
          <div className="workspace-icon">
            <WarehouseIcon />
          </div>
          <div>
            <strong>Espace grossiste</strong>
            <span>Fournitures scolaires & bureau</span>
          </div>
          <ChevronDown size={15} aria-hidden="true" />
        </div>
        <nav>
          {navItems.map((item, index) => (
            <div key={item.id}>
              {(index === 0 || navItems[index - 1].group !== item.group) && (
                <p className="nav-group">{item.group}</p>
              )}
              <a
                href={`#${item.id}`}
                className={`nav-item ${current.id === item.id ? "active" : ""}`}
                aria-current={current.id === item.id ? "page" : undefined}
                onClick={() => {
                  onNavigate(item);
                  setMenuOpen(false);
                }}
              >
                <item.icon size={18} strokeWidth={1.7} />
                <span>{item.label}</span>
                {!implementedNavigation.has(item.id) && (
                  <span className="nav-soon" aria-label="À venir">
                    À venir
                  </span>
                )}
              </a>
            </div>
          ))}
        </nav>
        <div className="sidebar-note">
          <span className="note-symbol">✦</span>
          <strong>Une gestion plus intelligente</strong>
          <p>
            Un socle solide aujourd’hui.
            <br />
            L’intelligence artificielle demain.
          </p>
          <span>PHASE 1A · CATALOGUE</span>
        </div>
        <div className="sidebar-footer">
          <span className="workspace-avatar">SP</span>
          <div>
            <strong>{user?.display_name || "Environnement local"}</strong>
            <span>{user ? roleLabels[user.role] : "Version 0.4.0"}</span>
          </div>
          <PanelLeftClose size={17} aria-hidden="true" />
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumb">
            <button
              className="mobile-menu icon-button"
              aria-label="Ouvrir le menu"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen(true)}
            >
              <Menu size={22} />
            </button>
            <span>Espace de travail</span>
            <span className="breadcrumb-divider">/</span>
            <strong>{current.label}</strong>
          </div>
          <div className="topbar-right">
            <span className="location">
              <MapPin size={15} /> Casablanca, Maroc
            </span>
            <span className="topbar-divider" />
            <StatusBadge
              state={apiState}
              label={
                apiState === "up"
                  ? "API connectée"
                  : apiState === "down"
                    ? "API déconnectée"
                    : "Connexion…"
              }
            />
          </div>
          <details className="profile-menu">
            <summary aria-label="Menu du profil">
              <UserCircle size={25} />
            </summary>
            <div>
              <strong>{user?.display_name}</strong>
              <small>{user && roleLabels[user.role]}</small>
              <button
                onClick={() =>
                  onNavigate(navigation.find((item) => item.id === "profile")!)
                }
              >
                Mon profil
              </button>
              <button
                disabled={loggingOut}
                onClick={() => {
                  setLoggingOut(true);
                  setLogoutError("");
                  void logout()
                    .catch((err) => setLogoutError(err.message))
                    .finally(() => setLoggingOut(false));
                }}
              >
                <LogOut size={15} />
                {loggingOut ? "Déconnexion…" : "Se déconnecter"}
              </button>
              {logoutError && <p role="alert">{logoutError}</p>}
            </div>
          </details>
        </header>
        <main id="main" tabIndex={-1}>
          {children}
        </main>
        <footer className="page-footer">
          <span>© {new Date().getFullYear()} StockPilot AI</span>
          <span>
            Pensé pour les grossistes de Derb Omar.
            <span className="footer-dot">·</span>Phase 1C
          </span>
        </footer>
      </div>
    </div>
  );
}

function WarehouseIcon() {
  return <Box size={19} strokeWidth={1.6} />;
}
