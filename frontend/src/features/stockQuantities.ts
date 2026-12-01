/** Quantités décimales textuelles : conserver les chiffres au-delà de 2^53. */
export function formatQuantity(value: string | number): string {
  const text = String(value);
  if (!/^-?\d+(\.\d+)?$/.test(text)) return "—";
  const [integer, decimals = ""] = text.split(".");
  const fraction = decimals.replace(/0+$/, "");
  const absolute = BigInt(integer.replace('-', ''));
  const sign = text.startsWith('-') && (absolute !== 0n || fraction) ? '-' : '';
  return sign + absolute.toLocaleString('fr-MA') + (fraction ? ',' + fraction : '');
}

export function convertQuantity(
  quantity: string,
  factor: string,
): string | null {
  if (!/^\d+(\.\d{1,6})?$/.test(quantity) || !/^\d+(\.\d{1,6})?$/.test(factor))
    return null;
  const [qi, qf = ""] = quantity.split(".");
  const [fi, ff = ""] = factor.split(".");
  const scale = qf.length + ff.length;
  const product = (BigInt(qi + qf) * BigInt(fi + ff))
    .toString()
    .padStart(scale + 1, "0");
  if (!scale) return product;
  const fraction = product.slice(-scale).replace(/0+$/, "");
  return product.slice(0, -scale) + (fraction ? "." + fraction : "");
}
