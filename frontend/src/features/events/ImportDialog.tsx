import { useState, type SubmitEvent } from "react";

import { Button } from "../../components/Button";
import { Dialog } from "../../components/Dialog";
import { FileField } from "../../components/FileField";
import { ErrorNotice } from "../../components/Notice";

interface ImportDialogProps {
  busy: boolean;
  error: Error | null;
  onClose: () => void;
  onFile: (file: File) => void;
}

export function ImportDialog({ busy, error, onClose, onFile }: ImportDialogProps) {
  const [file, setFile] = useState<File | null>(null);

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (file) onFile(file);
  }

  return (
    <Dialog title="Import statement of facts" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <FileField
          label="CSV or JSON file"
          accept=".csv,.json,text/csv,application/json"
          file={file}
          onFile={setFile}
          hint="Columns: cargo_ref, discharge_port, event, timestamp, remark."
        />
        <p className="text-sm text-ink-2">
          Times need a UTC offset, such as 2030-01-10T04:00+04:00. Rows without one are refused
          instead of guessed.
        </p>
        <ErrorNotice error={error} />
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" tone="primary" busy={busy} disabled={!file}>
            Import
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
