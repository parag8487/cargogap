import { useEffect } from "react";

/** Name the browser tab after what is open, most specific part first. */
export function useTitle(...parts: string[]): void {
  const title = [...parts, "CargoGap"].join(" · ");
  useEffect(() => {
    document.title = title;
  }, [title]);
}
