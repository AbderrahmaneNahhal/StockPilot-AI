import { useEffect, useRef, useState } from "react";
import { Printer } from "lucide-react";
import { Modal, ErrorMessage, Loading } from "../../components/feedback";
import { request } from "../../services/client";

export function LabelPreview({
  ids,
  onClose,
}: {
  ids: string[];
  onClose: () => void;
}) {
  const [html, setHtml] = useState("");
  const [error, setError] = useState("");
  const [layout, setLayout] = useState("A4");
  const [ready, setReady] = useState(false);
  const ref = useRef<HTMLIFrameElement>(null);
  useEffect(() => {
    const controller = new AbortController();
    setHtml("");
    setError("");
    setReady(false);
    void request("/labels", {
      method: "POST",
      body: JSON.stringify({ barcode_ids: ids, copies: 1, layout }),
      signal: controller.signal,
    })
      .then((response) => response.text())
      .then((result) => {
        if (!controller.signal.aborted) setHtml(result);
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(err.message);
      });
    return () => controller.abort();
  }, [ids, layout]);
  return (
    <Modal title="Étiquettes imprimables" onClose={onClose} wide>
      <label className="print-layout">
        Support d’impression
        <select
          value={layout}
          onChange={(event) => {
            setReady(false);
            setHtml("");
            setLayout(event.target.value);
          }}
        >
          <option value="A4">A4 · planche 80 × 45 mm</option>
          <option value="THERMAL_80X45">Thermique · 80 × 45 mm</option>
          <option value="THERMAL_100X50">Thermique · 100 × 50 mm</option>
        </select>
      </label>
      <p className="muted">
        Imprimer à 100 %, sans ajustement. Désactivez « En-têtes et pieds de
        page » dans les options du navigateur. Choisissez le même format papier
        dans le pilote. A4 : marges de 10 mm, jusqu’à 10 étiquettes par page ;
        codes longs sur 190 × 45 mm. Thermique : une étiquette par page, marge
        de page nulle et marge interne de 3 mm. Un code trop large est refusé,
        jamais réduit. Les codes internes SP- ne sont pas GS1.
      </p>
      <ErrorMessage message={error} />
      {!html && !error ? (
        <Loading />
      ) : html ? (
        <iframe
          ref={ref}
          className="label-preview"
          title="Prévisualisation des étiquettes"
          srcDoc={html}
          sandbox="allow-same-origin allow-modals"
          onLoad={() => setReady(true)}
        />
      ) : null}
      <div className="form-actions">
        <button className="secondary-button" onClick={onClose}>
          Fermer
        </button>
        <button
          className="primary-button"
          disabled={!html || !ready || !!error}
          onClick={() => {
            ref.current?.contentWindow?.focus();
            ref.current?.contentWindow?.print();
          }}
        >
          <Printer size={16} /> Imprimer
        </button>
      </div>
    </Modal>
  );
}
