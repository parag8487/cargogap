import { useState, type SubmitEvent } from "react";

import { useUpload } from "../../api/queries";
import type { DocumentKind, Role } from "../../api/schema";
import { Button } from "../../components/Button";
import { Dialog } from "../../components/Dialog";
import { FileField } from "../../components/FileField";
import { ErrorNotice } from "../../components/Notice";
import { formatBytes } from "../../lib/format";
import { ROLE_LABELS } from "../../lib/labels";

export interface UploadTarget {
  role: Role;
  kind: DocumentKind;
}

interface UploadDialogProps {
  caseId: string;
  target: UploadTarget;
  maxBytes: number;
  onClose: () => void;
  onUploaded: (documentId: string) => void;
}

export function UploadDialog({ caseId, target, maxBytes, onClose, onUploaded }: UploadDialogProps) {
  const [file, setFile] = useState<File | null>(null);
  const upload = useUpload(caseId);
  const tooLarge = file !== null && file.size > maxBytes;
  const subject = `${ROLE_LABELS[target.role].toLowerCase()} ${target.kind}`;

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    upload.mutate(
      { ...target, file },
      {
        onSuccess: (document) => {
          onClose();
          onUploaded(document.id);
        },
      },
    );
  }

  return (
    <Dialog title={`Upload ${subject}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <FileField
          label="PDF file"
          accept="application/pdf,.pdf"
          file={file}
          onFile={(next) => {
            upload.reset();
            setFile(next);
          }}
          error={tooLarge ? `This file is larger than ${formatBytes(maxBytes)}.` : undefined}
          hint={`A text PDF up to ${formatBytes(maxBytes)}. Scanned and protected files are refused.`}
        />
        <p className="text-sm text-ink-2">
          It is filed as not accepted. Next you check its terms and decide whether it is in force.
        </p>
        <ErrorNotice error={upload.error} />
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" tone="primary" busy={upload.isPending} disabled={!file || tooLarge}>
            {upload.isPending ? "Reading pages" : "Upload"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
