import { Download } from "lucide-react";
import { useState, type ReactNode } from "react";

import { saveFile } from "../lib/save-file";
import { Button } from "./Button";

interface DownloadButtonProps {
  path: string;
  filename: string;
  className?: string;
  children: ReactNode;
}

export function DownloadButton({ path, filename, className, children }: DownloadButtonProps) {
  const [state, setState] = useState<"idle" | "busy" | "failed">("idle");

  async function download() {
    setState("busy");
    try {
      await saveFile(path, filename);
      setState("idle");
    } catch {
      setState("failed");
    }
  }

  return (
    <span className={className}>
      <Button tone="quiet" icon={Download} busy={state === "busy"} onClick={() => void download()}>
        {children}
      </Button>
      {state === "failed" && (
        <span role="alert" className="block px-3 text-xs text-bad">
          The download failed. Try again.
        </span>
      )}
    </span>
  );
}
