import { useState } from "react";
import { Printer, Pencil, Barcode as BarcodeIcon } from "lucide-react";
import type { Product } from "../../types/catalog";
import { canWrite } from "../../types/catalog";
import { useSession } from "../auth/SessionContext";
import { api } from "../../services/client";
import { Modal, ErrorMessage } from "../../components/feedback";
import { ProductImage } from "../../components/ProductImage";
import { SuppliersPanel } from "./SuppliersPanel";

export function ProductDetail({
  product,
  onClose,
  onEdit,
  onLabels,
  onChanged,
}: {
  product: Product;
  onClose: () => void;
  onEdit: () => void;
  onLabels: (ids: string[]) => void;
  onChanged: (product: Product) => void;
}) {
  const { user } = useSession();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [lines, setLines] = useState<Record<string, string>>({});
  const [converted, setConverted] = useState("");
  const perform = async (task: () => Promise<void>) => {
    setError("");
    setBusy(true);
    try {
      await task();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal title="Fiche produit" onClose={onClose} wide>
      <ErrorMessage message={error} />
      <div className="product-detail-intro">
        <ProductImage
          id={product.id}
          hasImage={product.has_image}
          version={product.updated_at}
          large
        />
        <div>
          <span className="eyebrow">{product.sku}</span>
          <h2>{product.name}</h2>
          <p>
            {product.category.name} · {product.brand?.name || "Sans marque"}
          </p>
          <span
            className={`record-status ${product.is_active ? "active" : "archived"}`}
          >
            {product.is_active ? "Actif" : "Archivé"}
          </span>
          {product.is_demo && <span className="demo-tag">Donnée fictive</span>}
        </div>
      </div>
      <p className="detail-description">
        {product.description || "Aucune description renseignée."}
      </p>
      <dl className="detail-grid">
        <div>
          <dt>Référence fournisseur</dt>
          <dd>{product.supplier_reference || "Non renseignée"}</dd>
        </div>
        <div>
          <dt>Pièces par boîte</dt>
          <dd>{product.pieces_per_box ?? "Non renseigné"}</dd>
        </div>
        {Object.entries(product.characteristics).map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <div className="section-heading">
        <h3>Conditionnements & codes-barres</h3>
        <button
          className="secondary-button"
          onClick={() =>
            onLabels(
              product.packagings
                .flatMap((item) => item.barcodes || [])
                .map((code) => code.id),
            )
          }
        >
          <Printer size={16} />
          Toutes les étiquettes
        </button>
      </div>
      {product.packagings.map((pack) => (
        <div className="packaging-detail" key={pack.id}>
          <div>
            <strong>{pack.name}</strong>
            <span>
              {pack.is_reference
                ? "Référence"
                : `${Number(pack.factor)} × l’unité de référence`}{" "}
              · Version {pack.version}
              {!pack.is_active ? " · Archivé" : ""}
              {!pack.is_saleable ? " · Non autorisé à la vente" : ""}
            </span>
          </div>
          <div className="barcode-list">
            {pack.barcodes?.map((code) => (
              <button
                className="barcode-chip"
                key={code.id}
                onClick={() => onLabels([code.id])}
              >
                <BarcodeIcon size={18} />
                <span>
                  <code>{code.value}</code>
                  <small>
                    {code.kind === "INTERNAL"
                      ? "Interne · Code 128 · non GS1"
                      : `Fabricant · ${code.format}`}
                  </small>
                </span>
                <Printer size={15} />
              </button>
            ))}
          </div>
          {user &&
            canWrite(user.role) &&
            !pack.barcodes?.some((code) => code.kind === "INTERNAL") && (
              <button
                disabled={busy}
                className="text-button"
                onClick={() =>
                  void perform(async () => {
                    await api(
                      `/products/${product.id}/packagings/${pack.id}/barcodes/internal`,
                      { method: "POST" },
                    );
                    onChanged(await api<Product>(`/products/${product.id}`));
                  })
                }
              >
                Générer un code interne
              </button>
            )}
        </div>
      ))}
      <section className="conversion-panel">
        <h3>Vérifier une conversion</h3>
        <p className="muted">
          Calcul informatif uniquement, sans mouvement de stock ni vente.
        </p>
        <div className="conversion-inputs">
          {product.packagings
            .filter((pack) => pack.is_active && pack.is_saleable)
            .map((pack) => (
              <label key={pack.id}>
                {pack.name}
                <input
                  type="number"
                  min={0}
                  step={1}
                  value={lines[pack.id!] || ""}
                  onChange={(event) =>
                    setLines({ ...lines, [pack.id!]: event.target.value })
                  }
                />
              </label>
            ))}
        </div>
        <button
          disabled={busy}
          className="secondary-button"
          onClick={() =>
            void perform(async () => {
              const result = await api<{
                quantity: string;
                reference_packaging: string;
              }>(`/products/${product.id}/convert`, {
                method: "POST",
                body: JSON.stringify({
                  lines: Object.entries(lines)
                    .filter(([, quantity]) => Number(quantity) > 0)
                    .map(([packaging_id, quantity]) => ({
                      packaging_id,
                      quantity: Number(quantity),
                    })),
                }),
              });
              setConverted(
                `${Number(result.quantity)} ${result.reference_packaging}(s)`,
              );
            })
          }
        >
          Calculer
        </button>
        {converted && (
          <strong className="conversion-result" role="status">
            {converted}
          </strong>
        )}
      </section>
      {user && canWrite(user.role) && <SuppliersPanel product={product} />}
      <div className="form-actions">
        <button className="secondary-button" onClick={onClose}>
          Fermer
        </button>
        {user && canWrite(user.role) && (
          <>
            <button
              className="secondary-button"
              disabled={busy}
              onClick={onEdit}
            >
              <Pencil size={16} />
              Modifier
            </button>
            {product.is_active && (
              <button
                className="secondary-button danger"
                disabled={busy}
                onClick={() => {
                  if (
                    window.confirm(
                      "Archiver ce produit ? Il sera masqué du catalogue actif.",
                    )
                  )
                    void perform(async () =>
                      onChanged(
                        await api<Product>(`/products/${product.id}/archive`, {
                          method: "POST",
                        }),
                      ),
                    );
                }}
              >
                Archiver
              </button>
            )}
            {product.has_image && (
              <button
                disabled={busy}
                className="text-button danger"
                onClick={() => {
                  if (
                    window.confirm("Retirer l’image principale de ce produit ?")
                  )
                    void perform(async () => {
                      await api(`/products/${product.id}/image`, {
                        method: "DELETE",
                      });
                      onChanged({ ...product, has_image: false });
                    });
                }}
              >
                Retirer l’image
              </button>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}
