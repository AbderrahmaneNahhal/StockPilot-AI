export interface Location {
  id: string;
  code: string;
  name: string;
  type: "WAREHOUSE" | "VEHICLE";
  address: string;
  description: string;
  vehicle_plate: string;
  responsible_id: string | null;
  sales_agent_id: string | null;
  is_active: boolean;
}
export interface StockRow {
  product_id: string;
  sku: string;
  name: string;
  location_id?: string;
  location?: string;
  location_type?: string;
  reference_unit: string;
  physical: string;
  saleable: string;
  damaged: string;
  quarantine: string;
  reserved: string;
  available: string;
  minimum: string;
  state: string;
}
export interface Movement {
  entry_count?: number;
  id: string;
  reference: string;
  type: string;
  status: string;
  created_at: string;
  actor: string;
  reason: string;
  entries: {
    id: string;
    product_id: string;
    sku: string;
    product_name: string;
    location: string;
    packaging_name: string;
    quantity: string;
    factor: string;
    packaging_version: number;
    normalized_quantity: string;
    saleable_delta: string;
    damaged_delta: string;
    quarantine_delta: string;
  }[];
}
export interface Reservation {
  id: string;
  sku: string;
  product_id: string;
  location_id: string;
  remaining: string;
  quantity: string;
  factor: string;
  status: string;
  reason: string;
  expires_at: string | null;
  external_reference: string;
}
export interface Inventory {
  id: string;
  reference: string;
  location_id: string;
  status: string;
  reason: string;
  lines: {
    product_id: string;
    sku: string;
    name: string;
    theoretical: Record<string, string> | null;
    counted: Record<string, string> | null;
    differences: Record<string, string> | null;
    reason: string;
  }[];
}
export const stockTypes: Record<string, string> = {
  INITIAL_STOCK: "Stock initial",
  STOCK_IN: "Entrée",
  STOCK_OUT: "Sortie",
  TRANSFER: "Transfert interne",
  DAMAGE: "Produit endommagé",
  QUARANTINE: "Mise en quarantaine",
  RECOVERY: "Remise en état",
  DISPOSAL: "Sortie définitive",
  REVERSAL: "Contrepassation",
  INVENTORY_ADJUSTMENT: "Ajustement d’inventaire",
};
export const stockStates = {
  SALEABLE: "Commercialisable",
  DAMAGED: "Endommagé",
  QUARANTINE: "Quarantaine",
};
export const stockStatuses: Record<string, string> = {
  ACTIVE: "Active",
  RELEASED: "Libérée",
  EXPIRED: "Expirée",
  DRAFT: "Brouillon",
  IN_PROGRESS: "En cours",
  PENDING_VALIDATION: "À valider",
  VALIDATED: "Validé",
  CANCELLED: "Annulé",
  active: "Actifs",
  archived: "Archivés",
  all: "Tous",
};
