export interface Contact {
  id: string;
  code: string;
  name: string;
  contact_name: string;
  phone: string;
  whatsapp: string;
  email: string;
  address: string;
  city: string;
  classification: string;
  is_active: boolean;
  version?: number;
  customer_type?: string;
  country?: string;
  tax_identifier?: string;
  ice?: string;
  internal_notes?: string;
  user_id?: string | null;
  payment_methods?: string[];
  credit_limit?: string | null;
  payment_days?: number | null;
  currency?: string;
  commercial_notes?: string;
  created_at?: string;
  updated_at?: string;
}
export const contactFields: Record<string, string> = {
  name: "Nom ou raison sociale",
  contact_name: "Contact principal",
  phone: "Téléphone",
  whatsapp: "WhatsApp",
  email: "E-mail",
  address: "Adresse",
  city: "Ville",
  classification: "Classification",
  country: "Pays",
  tax_identifier: "Identifiant fiscal",
  ice: "ICE / autre identifiant",
  internal_notes: "Notes internes",
  commercial_notes: "Accords commerciaux",
};
