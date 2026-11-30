import { CircleDashed, Layers3 } from "lucide-react";
import type { NavigationItem } from "../features/navigation";

export function ComingSoon({
  item,
  onBack,
}: {
  item: NavigationItem;
  onBack: () => void;
}) {
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">ÉVOLUTION DE LA PLATEFORME</div>
          <h1>{item.label}</h1>
          <p>Un module prévu dans la feuille de route StockPilot AI.</p>
        </div>
        <span className="phase-pill">
          <Layers3 size={15} /> Phase {item.phase}
        </span>
      </div>
      <section className="coming-soon">
        <span className="coming-icon">
          <item.icon size={42} strokeWidth={1.3} />
        </span>
        <span className="neutral-badge">
          <CircleDashed size={14} /> À venir
        </span>
        <h2>{item.label}</h2>
        <p>{item.description}</p>
        <p className="coming-detail">
          Ce module n’est pas encore implémenté. La Phase 0 prépare
          l’architecture et la connexion aux services.
        </p>
        <button className="primary-button" onClick={onBack}>
          Revenir au tableau de bord
        </button>
      </section>
    </>
  );
}
