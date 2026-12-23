import { useMutation } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";

import { isUnreadableFile, requestBlob } from "../../api/client";
import { useUpload } from "../../api/queries";
import type { DocumentKind, Role } from "../../api/schema";
import { Button } from "../../components/Button";
import { Dialog } from "../../components/Dialog";
import { FileField } from "../../components/FileField";
import { ErrorNotice, Notice } from "../../components/Notice";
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
  /** On a public demo, remind people not to upload real contracts. */
  isDemo: boolean;
  /** Offer the amendment that belongs to the sample, which a visitor has no copy of. */
  sampleAmendment?: boolean;
  onClose: () => void;
  onUploaded: (documentId: string) => void;
}

export function UploadDialog({
  caseId,
  target,
  maxBytes,
  isDemo,
  sampleAmendment = false,
  onClose,
  onUploaded,
}: UploadDialogProps) {
  const [file, setFile] = useState<File | null>(null);
  const upload = useUpload(caseId);
  const tooLarge = file !== null && file.size > maxBytes;
  const subject = `${ROLE_LABELS[target.role].toLowerCase()} ${target.kind}`;

  const fetchAmendment = useMutation({
    mutationFn: async () =>
      new File([await requestBlob("/samples/golden/amendment")], "sale-amendment-accepted.pdf", {
        type: "application/pdf",
      }),
    onSuccess: send,
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (file) send(file);
  }

  function send(chosen: File) {
    upload.mutate(
      { ...target, file: chosen },
      {
        onSuccess: (document) => {
          onClose();
          onUploaded(document.id);
        },
        onError: (error) => {
          if (isUnreadableFile(error)) setFile(null);
        },
      },
    );
  }

  return (
    <Dialog title={`Upload ${subject}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        {sampleAmendment && (
          <Notice tone="info" title="The sample comes with a signed amendment">
            <p className="text-ink-2">
              It makes both clocks start together, which closes the gap. Afterwards the page tells
              you what to do next.
            </p>
            <Button
              tone="primary"
              className="mt-2"
              busy={fetchAmendment.isPending || upload.isPending}
              onClick={() => {
                fetchAmendment.mutate();
              }}
            >
              Use the signed amendment
            </Button>
          </Notice>
        )}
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
        {isDemo && (
          <Notice tone="warn" title="Do not upload a real contract">
            <p className="text-ink-2">
              This is a public demo. Use the sample files or made-up text.
            </p>
          </Notice>
        )}
        <ErrorNotice error={upload.error ?? fetchAmendment.error} />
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
