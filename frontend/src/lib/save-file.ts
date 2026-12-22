import { requestBlob } from "../api/client";

/** Download through the API client, so the access token is sent when one is needed. */
export async function saveFile(path: string, filename: string): Promise<void> {
  const url = URL.createObjectURL(await requestBlob(path));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
