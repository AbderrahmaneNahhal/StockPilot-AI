import { request } from "./client";

export async function download(path: string, filename: string) {
  const response = await request(path, { signal: AbortSignal.timeout(300000) });
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
