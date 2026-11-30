import { useEffect, useState } from "react";
import { Package } from "lucide-react";
import { request } from "../services/client";

export function ProductImage({
  id,
  hasImage,
  large = false,
  version,
}: {
  id: string;
  hasImage: boolean;
  large?: boolean;
  version?: string;
}) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    if (!hasImage) {
      setUrl("");
      return;
    }
    let objectUrl = "";
    const controller = new AbortController();
    void request(`/products/${id}/image`, { signal: controller.signal })
      .then((response) => response.blob())
      .then((blob) => {
        if (!controller.signal.aborted) {
          objectUrl = URL.createObjectURL(blob);
          setUrl(objectUrl);
        }
      })
      .catch(() => {});
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [id, hasImage, version]);
  return (
    <span className={`product-image ${large ? "large" : ""}`}>
      {url ? (
        <img src={url} alt="Produit" />
      ) : (
        <Package size={large ? 45 : 23} strokeWidth={1.4} />
      )}
    </span>
  );
}
