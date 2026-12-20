import {
  LayoutDashboard,
  Package,
  Warehouse,
  ShoppingCart,
  Receipt,
  ClipboardList,
  Users,
  Building2,
  Truck,
  Undo2,
  Sparkles,
  Files,
  Settings,
  Tags,
  Bookmark,
  UserCircle,
} from "lucide-react";

export const navigation = [
  {
    id: "dashboard",
    label: "Tableau de bord",
    icon: LayoutDashboard,
    group: "ESPACE DE TRAVAIL",
    phase: 0,
    description: "Vue d’ensemble de votre espace.",
  },
  {
    id: "products",
    label: "Produits",
    icon: Package,
    group: "ESPACE DE TRAVAIL",
    phase: 1,
    description:
      "Catalogue spécialisé, références SKU, conditionnements et codes-barres internes.",
  },
  {
    id: "stocks",
    label: "Stocks",
    icon: Warehouse,
    group: "ESPACE DE TRAVAIL",
    phase: 1,
    description:
      "Stocks des emplacements configurés, transferts et traçabilité des mouvements.",
  },
  {
    id: "purchases",
    label: "Achats",
    icon: ShoppingCart,
    group: "GESTION COMMERCIALE",
    phase: 6,
    description: "Commandes fournisseurs, réceptions et suivi des achats.",
  },
  {
    id: "sales",
    label: "Ventes",
    icon: Receipt,
    group: "GESTION COMMERCIALE",
    phase: 6,
    description: "Tarification négociée, facturation et encaissements en MAD.",
  },
  {
    id: "orders",
    label: "Commandes",
    icon: ClipboardList,
    group: "GESTION COMMERCIALE",
    phase: 6,
    description: "Suivi des commandes clients et réservation des marchandises.",
  },
  {
    id: "customers",
    label: "Clients",
    icon: Users,
    group: "GESTION COMMERCIALE",
    phase: 1,
    description: "Fiches clients et informations commerciales autorisées.",
  },
  {
    id: "suppliers",
    label: "Fournisseurs",
    icon: Building2,
    group: "GESTION COMMERCIALE",
    phase: 1,
    description:
      "Répertoire des fournisseurs de fournitures scolaires et bureautiques.",
  },
  {
    id: "tours",
    label: "Tournées",
    icon: Truck,
    group: "DISTRIBUTION",
    phase: 7,
    description:
      "Chargement du camion, livraisons, ventes directes et rapprochement de fin de tournée.",
  },
  {
    id: "returns",
    label: "Retours",
    icon: Undo2,
    group: "DISTRIBUTION",
    phase: 6,
    description:
      "Retours liés aux ventes, contrôle de l’état et remboursements.",
  },
  {
    id: "assistant",
    label: "Assistant IA",
    icon: Sparkles,
    group: "INTELLIGENCE",
    phase: 3,
    description:
      "Assistant fondé sur vos documents et les services métier, avec indication des sources.",
  },
  {
    id: "documents",
    label: "Documents intelligents",
    icon: Files,
    group: "INTELLIGENCE",
    phase: 2,
    description:
      "Extraction assistée des factures par OCR et validation humaine.",
  },
  {
    id: "settings",
    label: "Paramètres",
    icon: Settings,
    group: "CONFIGURATION",
    phase: 1,
    description: "Configuration métier avancée prévue ultérieurement.",
  },
  {
    id: "categories",
    label: "Catégories",
    icon: Tags,
    group: "CATALOGUE",
    phase: 1,
    description: "Classement des produits.",
  },
  {
    id: "brands",
    label: "Marques",
    icon: Bookmark,
    group: "CATALOGUE",
    phase: 1,
    description: "Référentiel des marques.",
  },
  {
    id: "users",
    label: "Utilisateurs",
    icon: Users,
    group: "ADMINISTRATION",
    phase: 1,
    description: "Comptes et permissions.",
  },
  {
    id: "profile",
    label: "Mon profil",
    icon: UserCircle,
    group: "MON COMPTE",
    phase: 1,
    description: "Informations et sécurité du compte.",
  },
  {
    id: "transfers",
    label: "Import / Export",
    icon: Files,
    group: "CATALOGUE",
    phase: 1,
    description: "Reprise contrôlée et échanges de données.",
  },
  ...[
    ["stock-locations", "Emplacements", Warehouse],
    ["movements", "Mouvements", ClipboardList],
    ["stock-transfers", "Transferts internes", Warehouse],
    ["reservations", "Réservations", Bookmark],
    ["inventories", "Inventaires", ClipboardList],
    ["vehicle-stock", "Stock camion", Truck],
  ].map(([id, label, icon]) => ({
    id: id as string,
    label: label as string,
    icon: icon as typeof Warehouse,
    group: "LOGISTIQUE",
    phase: 1,
    description: "Gestion logistique traçable.",
  })),
];

export type NavigationItem = (typeof navigation)[number];
export const implementedNavigation = new Set([
  ...(import.meta.env.VITE_RAG_RECIPE === "true" ? ["assistant"] : []),
  "stocks",
  "stock-locations",
  "movements",
  "stock-transfers",
  "reservations",
  "inventories",
  "vehicle-stock",
  "dashboard",
  "products",
  "categories",
  "brands",
  "users",
  "profile",
  "customers",
  "suppliers",
  "transfers",
  "documents",
]);
export function visibleNavigation(role: import("../types/catalog").Role) {
  return navigation.filter((item) =>
    role === "CUSTOMER"
      ? item.id === "profile"
      : item.id === "users"
        ? role === "ADMIN"
        : item.id === "customers"
          ? role === "ADMIN" || role === "SALES_AGENT"
          : [
                "inventories",
                "stock-transfers",
                "suppliers",
                "transfers",
                "documents",
              ].includes(item.id)
            ? role === "ADMIN" || role === "STOCK_MANAGER"
            : true,
  );
}
