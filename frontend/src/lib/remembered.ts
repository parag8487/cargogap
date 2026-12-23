/** Small choices this browser remembers. Without storage they are simply asked or shown again. */

type Choice = "tour-seen" | "try-list-hidden";

export function remembers(choice: Choice): boolean {
  try {
    return localStorage.getItem(`cargogap.${choice}`) !== null;
  } catch {
    return false;
  }
}

export function remember(choice: Choice): void {
  try {
    localStorage.setItem(`cargogap.${choice}`, "yes");
  } catch {
    // Private windows can refuse storage.
  }
}
