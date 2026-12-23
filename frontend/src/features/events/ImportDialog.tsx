import { useState, type SubmitEvent } from "react";

import { isUnreadableFile } from "../../api/client";
import type { useImportEvents } from "../../api/queries";
import { Button } from "../../components/Button";
import { Dialog } from "../../components/Dialog";
import { FileField } from "../../components/FileField";
import { ErrorNotice } from "../../components/Notice";

interface ImportDialogProps {
  /** Owned by the page, which still has to show a failure after this dialog was closed. */
  importEvents: ReturnType<typeof useImportEvents>;
  onClose: () => void;
}

export function ImportDialog({ importEvents, onClose }: ImportDialogProps) {
  const [file, setFile] = useState<File | null>(null);

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    importEvents.mutate(file, {
      onSuccess: onClose,
      onError: (error) => {
        if (isUnreadableFile(error)) setFile(null);
      },
    });
  }

  return (
    <Dialog title="Import statement of facts" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <FileField
          label="CSV or JSON file"
          accept=".csv,.json,text/csv,application/json"
          file={file}
          onFile={(next) => {
            // Not while a file is being sent, because the dialog closes on its answer.
            if (importEvents.isError) importEvents.reset();
            setFile(next);
          }}
          hint="Columns: cargo_ref, discharge_port, event, timestamp, remark."
        />
        <p className="text-sm text-ink-2">
          Times need a UTC offset, such as 2030-01-10T04:00+04:00. Rows without one are refused
          instead of guessed.
        </p>
        <ErrorNotice error={importEvents.error} />
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" tone="primary" busy={importEvents.isPending} disabled={!file}>
            Import
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
