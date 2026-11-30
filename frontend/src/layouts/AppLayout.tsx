import { useState } from "react";
import type { ReactNode } from "react";
import {
  Box,
  ChevronDown,
  MapPin,
  Menu,
  PanelLeftClose,
  X,
} from "lucide-react";
import { navigation } from "../features/navigation";
import type { NavigationItem } from "../features/navigation";
import type { ServiceState } from "../types/system";
import { StatusBadge } from "../components/StatusBadge";

export function AppLayout({
  current,
  onNavigate,
  apiState,
  children,
}: {
  current: NavigationItem;
  onNavigate: (item: NavigationItem) => void;
  apiState: ServiceState;
  children: ReactNode;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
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
          {navigation.map((item, index) => (
            <div key={item.id}>
              {(index === 0 || navigation[index - 1].group !== item.group) && (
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
                {item.phase > 0 && (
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
          <span>PHASE 0 · INITIALISATION</span>
        </div>
        <div className="sidebar-footer">
          <span className="workspace-avatar">SP</span>
          <div>
            <strong>Environnement local</strong>
            <span>Version 0.1.0 · Développement</span>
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
        </header>
        <main id="main" tabIndex={-1}>
          {children}
        </main>
        <footer className="page-footer">
          <span>© {new Date().getFullYear()} StockPilot AI</span>
          <span>
            Pensé pour les grossistes de Derb Omar.
            <span className="footer-dot">·</span>Phase 0
          </span>
        </footer>
      </div>
    </div>
  );
}

function WarehouseIcon() {
  return <Box size={19} strokeWidth={1.6} />;
}
