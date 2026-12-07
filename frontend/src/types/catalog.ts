export type Role = "ADMIN" | "STOCK_MANAGER" | "SALES_AGENT" | "CUSTOMER";
export const productSortOptions = [
  { value: "name", label: "Nom : A à Z" },
  { value: "name_desc", label: "Nom : Z à A" },
  { value: "sku", label: "SKU : A à Z" },
  { value: "sku_desc", label: "SKU : Z à A" },
  { value: "newest", label: "Plus récents" },
];
export interface User {
  id: string;
  username: string;
  display_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}
export interface Taxonomy {
  id: string;
  name: string;
  is_active: boolean;
}
export interface Barcode {
  id: string;
  value: string;
  kind: "INTERNAL" | "MANUFACTURER";
  format: string;
}
export interface Packaging {
  id?: string;
  name: string;
  unit: string;
  factor: string;
  is_reference: boolean;
  is_saleable: boolean;
  is_active: boolean;
  version?: number;
  barcodes?: Barcode[];
  manufacturer_barcodes?: { value: string; format: string }[];
}
export interface Product {
  id: string;
  sku: string;
  name: string;
  description: string;
  category_id: string;
  brand_id: string | null;
  category: Taxonomy;
  brand: Taxonomy | null;
  supplier_reference: string | null;
  characteristics: Record<string, string>;
  pieces_per_box: number | null;
  is_active: boolean;
  is_demo: boolean;
  has_image: boolean;
  packagings: Packaging[];
  created_at: string;
  updated_at: string;
}
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}
export const roleLabels: Record<Role, string> = {
  ADMIN: "Administrateur",
  STOCK_MANAGER: "Gestionnaire de stock",
  SALES_AGENT: "Commercial",
  CUSTOMER: "Client",
};
export const canWrite = (role: Role) =>
  role === "ADMIN" || role === "STOCK_MANAGER";
