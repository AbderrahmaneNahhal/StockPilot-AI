import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import type { Packaging, Product, Taxonomy } from "../../types/catalog";
import { api } from "../../services/client";
import { Modal, ErrorMessage } from "../../components/feedback";
import { SKU_HELP, SKU_PATTERN } from "./validation";

const referenceBox: Packaging = {
  name: "Boîte",
  unit: "BOX",
  factor: "1",
  is_reference: true,
  is_saleable: true,
  is_active: true,
  manufacturer_barcodes: [],
};
const unitLabels: Record<string, string> = {
  BOX: "Boîte",
  CARTON: "Carton",
  PACK: "Paquet",
  REAM: "Ramette",
  OTHER: "Autre",
};

export function ProductForm({
  product,
  categories,
  brands,
  onClose,
  onSaved,
}: {
  product?: Product;
  categories: Taxonomy[];
  brands: Taxonomy[];
  onClose: () => void;
  onSaved: (product: Product) => void;
}) {
  const [name, setName] = useState(product?.name || "");
  const [sku, setSku] = useState(product?.sku || "");
  const [description, setDescription] = useState(product?.description || "");
  const [category, setCategory] = useState(product?.category_id || "");
  const [brand, setBrand] = useState(product?.brand_id || "");
  const [supplier, setSupplier] = useState(product?.supplier_reference || "");
  const [pieces, setPieces] = useState(
    product?.pieces_per_box?.toString() || "",
  );
  const [active, setActive] = useState(product?.is_active ?? true);
  const [characteristics, setCharacteristics] = useState(
    Object.entries(product?.characteristics || {})
      .map(([key, value]) => `${key}: ${value}`)
      .join("\n"),
  );
  const [packages, setPackages] = useState<Packaging[]>(
    product?.packagings.map((item) => ({
      ...item,
      manufacturer_barcodes: [],
    })) || [
      { ...referenceBox },
      {
        name: "Carton",
        unit: "CARTON",
        factor: "",
        is_reference: false,
        is_saleable: true,
        is_active: true,
        manufacturer_barcodes: [],
      },
    ],
  );
  const [image, setImage] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [partiallySaved, setPartiallySaved] = useState(false);
  const categoryOptions =
    product && !categories.some((item) => item.id === product.category_id)
      ? [...categories, product.category]
      : categories;
  const brandOptions =
    product?.brand && !brands.some((item) => item.id === product.brand_id)
      ? [...brands, product.brand]
      : brands;
  const updatePackage = (index: number, values: Partial<Packaging>) =>
    setPackages((items) =>
      items.map((item, i) => (i === index ? { ...item, ...values } : item)),
    );
  const save = async () => {
    setError("");
    setBusy(true);
    try {
      if (packages.filter((item) => item.is_reference).length !== 1)
        throw new Error("Choisissez un seul conditionnement de référence.");
      if (
        packages.some(
          (item) =>
            !Number.isFinite(Number(item.factor)) || Number(item.factor) <= 0,
        )
      )
        throw new Error("Chaque facteur doit être strictement positif.");
      if (!product && !new RegExp(`^(?:${SKU_PATTERN})$`, "v").test(sku.trim()))
        throw new Error(SKU_HELP);
      const attributes: Record<string, string> = {};
      for (const line of characteristics
        .split("\n")
        .filter((line) => line.trim())) {
        const index = line.indexOf(":");
        if (index < 1)
          throw new Error(
            "Caractéristiques : une ligne « Nom: Valeur » par attribut.",
          );
        attributes[line.slice(0, index).trim()] = line.slice(index + 1).trim();
      }
      if (image && image.size > 5 * 1024 * 1024)
        throw new Error("Image limitée à 5 Mo.");
      const payload = {
        name,
        description,
        category_id: category,
        brand_id: brand || null,
        supplier_reference: supplier || null,
        characteristics: attributes,
        pieces_per_box: pieces ? Number(pieces) : null,
        is_active: active,
        packagings: packages.map(
          ({
            id,
            name,
            unit,
            factor,
            is_reference,
            is_saleable,
            is_active,
            manufacturer_barcodes,
          }) => ({
            id,
            name,
            unit,
            factor,
            is_reference,
            is_saleable,
            is_active,
            manufacturer_barcodes: (manufacturer_barcodes || []).filter(
              (code) => code.value.trim(),
            ),
          }),
        ),
        ...(!product ? { sku: sku.trim().toUpperCase() } : {}),
      };
      let result = await api<Product>(
        product ? `/products/${product.id}` : "/products",
        { method: product ? "PUT" : "POST", body: JSON.stringify(payload) },
      );
      if (image) {
        const form = new FormData();
        form.append("file", image);
        try {
          result = await api<Product>(`/products/${result.id}/image`, {
            method: "POST",
            body: form,
          });
        } catch (err) {
          setPartiallySaved(true);
          setError(
            `Le produit a été enregistré, mais l’image a échoué : ${(err as Error).message}. Fermez puis rouvrez sa fiche pour réessayer.`,
          );
          return;
        }
      }
      onSaved(result);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal
      title={product ? "Modifier le produit" : "Nouveau produit"}
      onClose={onClose}
      wide
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <ErrorMessage message={error} />
        <div className="form-section">
          <h3>Informations générales</h3>
          <p>Une référence distincte pour chaque variante commercialisée.</p>
          <div className="form-grid">
            <label>
              Nom commercial
              <input
                required
                minLength={2}
                maxLength={200}
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </label>
            <label>
              SKU interne {product && <small>· stable</small>}
              <input
                required
                disabled={!!product}
                minLength={2}
                maxLength={64}
                pattern={SKU_PATTERN}
                title={SKU_HELP}
                aria-describedby="sku-help"
                placeholder="Ex. STY-BLEU-001"
                value={sku}
                onChange={(event) =>
                  setSku(event.target.value.trim().toUpperCase())
                }
                onBlur={() => setSku((value) => value.trim())}
              />
              <small id="sku-help">{SKU_HELP}</small>
            </label>
            <label>
              Catégorie
              <select
                required
                value={category}
                onChange={(event) => setCategory(event.target.value)}
              >
                <option value="">Sélectionner une catégorie</option>
                {categoryOptions
                  .filter(
                    (item) =>
                      item.is_active || item.id === product?.category_id,
                  )
                  .map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                      {!item.is_active ? " (archivée)" : ""}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Marque <small>· facultative</small>
              <select
                value={brand}
                onChange={(event) => setBrand(event.target.value)}
              >
                <option value="">Sans marque</option>
                {brandOptions
                  .filter(
                    (item) => item.is_active || item.id === product?.brand_id,
                  )
                  .map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                      {!item.is_active ? " (archivée)" : ""}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Référence fournisseur <small>· provisoire</small>
              <input
                maxLength={120}
                value={supplier}
                onChange={(event) => setSupplier(event.target.value)}
              />
            </label>
            <label>
              Pièces par boîte <small>· si connu</small>
              <input
                type="number"
                min={1}
                max={1000000}
                step={1}
                value={pieces}
                onChange={(event) => setPieces(event.target.value)}
              />
            </label>
          </div>
          <label>
            Description
            <textarea
              maxLength={5000}
              rows={3}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </label>
          <label>
            Caractéristiques / variante
            <textarea
              maxLength={5000}
              rows={2}
              placeholder={"Couleur: Bleu\nFormat: A4"}
              value={characteristics}
              onChange={(event) => setCharacteristics(event.target.value)}
            />
          </label>
        </div>
        <div className="form-section">
          <h3>Conditionnements & conversions</h3>
          <p>
            Le facteur exprime une quantité dans le conditionnement de référence
            (facteur 1). Les nombres ci-dessous sont à adapter à chaque produit.
          </p>
          {packages.map((item, index) => (
            <fieldset
              className="packaging-editor"
              key={item.id || `new-${index}`}
            >
              <legend>
                Conditionnement {index + 1}
                {item.is_reference ? " · Référence" : ""}
              </legend>
              <div className="form-grid">
                <label>
                  Nom
                  <input
                    required
                    maxLength={80}
                    minLength={2}
                    value={item.name}
                    onChange={(event) =>
                      updatePackage(index, { name: event.target.value })
                    }
                  />
                </label>
                <label>
                  Unité
                  <select
                    value={item.unit}
                    disabled={!!item.id}
                    onChange={(event) =>
                      updatePackage(index, { unit: event.target.value })
                    }
                  >
                    {Object.entries(unitLabels).map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Facteur de conversion
                  <input
                    aria-label={`Facteur ${index + 1}`}
                    type="number"
                    required
                    min="0.000001"
                    max="1000000000"
                    step="0.000001"
                    readOnly={item.is_reference}
                    value={item.factor}
                    onChange={(event) =>
                      updatePackage(index, { factor: event.target.value })
                    }
                  />
                </label>
                <div className="packaging-checks">
                  <label className="checkbox-label">
                    <input
                      type="radio"
                      name="reference"
                      checked={item.is_reference}
                      disabled={!!product}
                      onChange={() =>
                        setPackages((items) =>
                          items.map((pack, i) => ({
                            ...pack,
                            is_reference: i === index,
                            factor: i === index ? "1" : pack.factor,
                          })),
                        )
                      }
                    />
                    Unité de référence
                  </label>
                  <label className="checkbox-label">
                    <input
                      type="checkbox"
                      checked={item.is_saleable}
                      onChange={(event) =>
                        updatePackage(index, {
                          is_saleable: event.target.checked,
                        })
                      }
                    />
                    Autorisé à la vente
                  </label>
                  <label className="checkbox-label">
                    <input
                      type="checkbox"
                      checked={item.is_active}
                      disabled={item.is_reference}
                      onChange={(event) =>
                        updatePackage(index, {
                          is_active: event.target.checked,
                        })
                      }
                    />
                    Actif
                  </label>
                </div>
              </div>
              {item.barcodes && item.barcodes.length > 0 && (
                <p className="muted">
                  Codes existants :{" "}
                  {item.barcodes.map((code) => code.value).join(" · ")}
                </p>
              )}
              <div className="form-grid">
                <label>
                  Nouveau code fabricant <small>· facultatif</small>
                  <input
                    aria-label={`Code fabricant ${index + 1}`}
                    maxLength={48}
                    value={item.manufacturer_barcodes?.[0]?.value || ""}
                    placeholder="Sinon, code interne automatique"
                    onChange={(event) =>
                      updatePackage(index, {
                        manufacturer_barcodes: event.target.value
                          ? [
                              {
                                value: event.target.value,
                                format:
                                  item.manufacturer_barcodes?.[0]?.format ||
                                  "CODE128",
                              },
                            ]
                          : [],
                      })
                    }
                  />
                </label>
                <label>
                  Format fabricant
                  <select
                    value={item.manufacturer_barcodes?.[0]?.format || "CODE128"}
                    onChange={(event) => {
                      updatePackage(index, {
                        manufacturer_barcodes: [
                          {
                            value: item.manufacturer_barcodes?.[0]?.value || "",
                            format: event.target.value,
                          },
                        ],
                      });
                    }}
                  >
                    {["CODE128", "EAN13", "EAN8", "UPCA", "ITF14"].map(
                      (format) => (
                        <option key={format}>{format}</option>
                      ),
                    )}
                  </select>
                </label>
              </div>
              {!item.id && !item.is_reference && (
                <button
                  type="button"
                  className="text-button danger"
                  onClick={() =>
                    setPackages((items) => items.filter((_, i) => i !== index))
                  }
                >
                  <Trash2 size={14} />
                  Retirer ce nouveau conditionnement
                </button>
              )}
            </fieldset>
          ))}
          <button
            type="button"
            className="secondary-button"
            disabled={packages.length >= 12}
            onClick={() =>
              setPackages((items) => [
                ...items,
                {
                  name: "Nouveau paquet",
                  unit: "PACK",
                  factor: "1",
                  is_reference: false,
                  is_saleable: true,
                  is_active: true,
                  manufacturer_barcodes: [],
                },
              ])
            }
          >
            <Plus size={16} />
            Ajouter un conditionnement
          </button>
        </div>
        <div className="form-section">
          <h3>Image & statut</h3>
          <label>
            Image principale <small>· JPEG, PNG, WebP · 5 Mo maximum</small>
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={(event) => setImage(event.target.files?.[0] || null)}
            />
          </label>
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={active}
              onChange={(event) => setActive(event.target.checked)}
            />
            Produit actif
          </label>
        </div>
        <div className="form-actions">
          <button
            type="button"
            className="secondary-button"
            disabled={busy}
            onClick={onClose}
          >
            Annuler
          </button>
          <button
            className="primary-button"
            disabled={busy || partiallySaved || !categoryOptions.length}
          >
            {busy ? "Enregistrement…" : "Enregistrer le produit"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
