import {
  Activity,
  BookOpen,
  Box,
  Check,
  CircleDashed,
  Database,
  FileCode2,
  Layers3,
  RefreshCw,
  Server,
  ShieldCheck,
  Sparkles,
  Truck,
  Warehouse,
} from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import { navigation } from "../features/navigation";
import type { NavigationItem } from "../features/navigation";
import type { SystemStatus } from "../types/system";
import { apiBaseUrl } from "../services/api";
import { StockDashboard } from "./Stocks";

const milestones = [
  {
    phase: "Phase 0 · Validée",
    title: "Les fondations",
    detail: "Architecture, infrastructure et interface",
    current: false,
  },
  {
    phase: "Phase 1C",
    title: "Le socle métier",
    detail: "Authentification, catalogue et codes-barres",
    current: true,
  },
  {
    phase: "Phases 2–4",
    title: "L’intelligence artificielle",
    detail: "Vision, assistant et agents",
    current: false,
  },
  {
    phase: "Phases 5–10",
    title: "Du prototype au terrain",
    detail: "Soutenance, commerce et distribution",
    current: false,
  },
];

export function Dashboard({
  status,
  refreshing,
  onRefresh,
  onNavigate,
}: {
  status: SystemStatus;
  refreshing: boolean;
  onRefresh: () => void;
  onNavigate: (item: NavigationItem) => void;
}) {
  const docsUrl = `${apiBaseUrl.replace(/\/api\/v1$/, "")}/docs`;
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">
            <span /> VOTRE ESPACE DE PILOTAGE
          </div>
          <h1>Tableau de bord</h1>
          <p>
            Bienvenue dans StockPilot AI. Construisons la suite de votre
            commerce.
          </p>
        </div>
        <span className="phase-pill">
          <Layers3 size={15} /> Phase 1C · Stocks
        </span>
      </div>
      <StockDashboard />
      <section className="welcome-banner" aria-labelledby="welcome-title">
        <div className="banner-content">
          <span className="banner-kicker">
            UNE NOUVELLE FAÇON DE PILOTER VOTRE ACTIVITÉ
          </span>
          <h2 id="welcome-title">
            Vos produits. Vos stocks.
            <br />
            <span>Une vision d’ensemble.</span>
          </h2>
          <p>
            Des dépôts à la tournée, un même espace pour accompagner
            <br className="desktop-break" /> votre activité de grossiste en
            fournitures scolaires et bureautiques.
          </p>
          <a className="banner-link" href="#roadmap">
            <BookOpen size={17} /> Découvrir les prochaines étapes
          </a>
        </div>
        <div className="stock-illustration" aria-hidden="true">
          <div className="orbit orbit-one" />
          <div className="orbit orbit-two" />
          <div className="illustration-label label-depot">
            <Warehouse size={16} /> Deux dépôts
          </div>
          <div className="illustration-box box-back">
            <Box size={64} strokeWidth={1} />
          </div>
          <div className="illustration-box box-front">
            <Box size={95} strokeWidth={1.1} />
            <span>STOCKPILOT</span>
          </div>
          <div className="illustration-label label-truck">
            <Truck size={17} /> Un stock mobile
          </div>
          <div className="sparkle-one">✦</div>
          <div className="sparkle-two">+</div>
        </div>
      </section>
      <section className="system-section" aria-labelledby="system-title">
        <div className="section-heading">
          <div>
            <h2 id="system-title">Votre environnement</h2>
            <p>État des services, vérifié en temps réel.</p>
          </div>
          <button
            className="refresh-button"
            disabled={refreshing}
            onClick={onRefresh}
          >
            <RefreshCw size={15} className={refreshing ? "spin" : ""} />
            {refreshing ? "Vérification…" : "Actualiser"}
          </button>
        </div>
        <div className="service-grid">
          <article className="service-card">
            <div className="service-card-top">
              <span className="service-icon green">
                <Server size={21} />
              </span>
              <StatusBadge state={status.api} />
            </div>
            <h3>API StockPilot</h3>
            <p>Le point de connexion de votre application.</p>
            <div className="service-card-bottom">
              <code>/api/v1/health</code>
              <Activity size={16} />
            </div>
          </article>
          <article className="service-card">
            <div className="service-card-top">
              <span className="service-icon blue">
                <Database size={21} />
              </span>
              <StatusBadge state={status.database} />
            </div>
            <h3>Base de données</h3>
            <p>
              {status.database === "up"
                ? "PostgreSQL répond à la vérification SQL."
                : status.database === "down"
                  ? "Connexion PostgreSQL non confirmée."
                  : "Vérification de la connexion PostgreSQL."}
            </p>
            <div className="service-card-bottom">
              <code>/api/v1/ready</code>
              <Database size={16} />
            </div>
          </article>
          <article className="service-card">
            <div className="service-card-top">
              <span className="service-icon violet">
                <ShieldCheck size={21} />
              </span>
              <span className="neutral-badge">Développement</span>
            </div>
            <h3>Un socle en construction</h3>
            <p>Les modules métier et l’IA seront ajoutés progressivement.</p>
            <div className="service-card-bottom">
              <span>Version 0.4.0</span>
              <Layers3 size={16} />
            </div>
          </article>
        </div>
        <p className="last-checked" aria-live="polite">
          {status.checkedAt
            ? `Dernière vérification à ${status.checkedAt.toLocaleTimeString("fr-MA")} · Actualisation automatique toutes les 30 secondes`
            : "Connexion aux services en cours…"}
        </p>
      </section>
      <div className="dashboard-columns">
        <section className="modules-section" aria-labelledby="modules-title">
          <div className="section-heading">
            <div>
              <h2 id="modules-title">Votre espace de travail</h2>
              <p>Des outils conçus pour votre quotidien.</p>
            </div>
            <span className="neutral-badge">Développement progressif</span>
          </div>
          <div className="module-grid">
            {[
              {
                id: "products",
                icon: Box,
                title: "Catalogue produits",
                text: "Références, boîtes, cartons et codes-barres.",
                color: "green",
              },
              {
                id: "stocks",
                icon: Warehouse,
                title: "Gestion des stocks",
                text: "Deux dépôts, des mouvements traçables.",
                color: "blue",
              },
              {
                id: "tours",
                icon: Truck,
                title: "Tournées commerciales",
                text: "Du chargement au retour du camion.",
                color: "orange",
              },
              {
                id: "assistant",
                icon: Sparkles,
                title: "Assistant intelligent",
                text: "Vos documents et données à portée de main.",
                color: "violet",
              },
            ].map((module) => (
              <button
                key={module.id}
                className="module-card"
                onClick={() =>
                  onNavigate(navigation.find((item) => item.id === module.id)!)
                }
              >
                <span className={`module-icon ${module.color}`}>
                  <module.icon size={22} strokeWidth={1.6} />
                </span>
                <strong>{module.title}</strong>
                <span className="module-description">{module.text}</span>
                <span className="module-phase">
                  {["products", "stocks"].includes(module.id)
                    ? "DISPONIBLE"
                    : `À VENIR · PHASE ${navigation.find((item) => item.id === module.id)!.phase}`}
                  <CircleDashed size={14} />
                </span>
              </button>
            ))}
          </div>
        </section>
        <section
          className="roadmap-panel"
          id="roadmap"
          aria-labelledby="roadmap-title"
        >
          <div className="section-heading">
            <div>
              <span className="eyebrow">NOTRE FEUILLE DE ROUTE</span>
              <h2 id="roadmap-title">Une étape à la fois.</h2>
            </div>
            <Layers3 size={21} />
          </div>
          <div className="milestones">
            {milestones.map((item) => (
              <div
                className={`milestone ${item.current ? "current" : ""}`}
                key={item.phase}
              >
                <span className="milestone-node">
                  {item.current ? <Check size={14} /> : <span />}
                </span>
                <div>
                  <span className="milestone-phase">
                    {item.phase}
                    {item.current && <b>EN COURS</b>}
                  </span>
                  <h3>{item.title}</h3>
                  <p>{item.detail}</p>
                </div>
              </div>
            ))}
          </div>
          <div className="roadmap-note">
            <span>✦</span>
            <p>
              Une IA utile, intégrée progressivement.
              <br />
              Chaque étape s’appuie sur un socle vérifié.
            </p>
          </div>
        </section>
      </div>
      <section className="empty-data-note">
        <span className="note-icon">
          <FileCode2 size={21} />
        </span>
        <div>
          <strong>Un catalogue prêt à accueillir vos références</strong>
          <p>
            Le catalogue et les stocks sont disponibles. Les ventes et
            indicateurs commerciaux seront ajoutés dans les phases suivantes.
          </p>
        </div>
      </section>
      <a
        className="api-doc-link"
        href={docsUrl}
        target="_blank"
        rel="noreferrer"
      >
        <BookOpen size={15} /> Consulter la documentation de l’API
      </a>
    </>
  );
}
