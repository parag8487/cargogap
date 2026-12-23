import { ChevronRight, FlagTriangleRight, Upload } from "lucide-react";
import { useState } from "react";

import type { Agreement, Capabilities, CaseDetail, DocumentVersion } from "../../api/schema";
import { Button } from "../../components/Button";
import { StatusTag, Tag } from "../../components/Tag";
import { formatBytes, formatMoment } from "../../lib/format";
import { ROLE_LABELS } from "../../lib/labels";
import { PortEvents } from "../events/PortEvents";
import { UploadDialog, type UploadTarget } from "./UploadDialog";

interface RecordsProps {
  detail: CaseDetail;
  capabilities: Capabilities;
  onDocument: (documentId: string) => void;
}

export function Records({ detail, capabilities, onDocument }: RecordsProps) {
  const [target, setTarget] = useState<UploadTarget | null>(null);

  return (
    <>
      <section
        aria-labelledby="agreements-heading"
        data-tour="agreements"
        className="scroll-mt-4 border-b border-line px-4 py-4"
      >
        <h2 id="agreements-heading" className="text-base font-semibold">
          Agreements
        </h2>
        <p className="text-sm text-ink-2">
          Only accepted versions with approved terms take part in the calculation. Uploading a newer
          file changes nothing until you accept it.
        </p>
        {detail.agreements.map((agreement) => (
          <AgreementDocuments
            key={agreement.role}
            agreement={agreement}
            readOnly={capabilities.read_only}
            onUpload={setTarget}
            onDocument={onDocument}
          />
        ))}
      </section>
      <PortEvents detail={detail} readOnly={capabilities.read_only} />
      {target && (
        <UploadDialog
          caseId={detail.id}
          target={target}
          maxBytes={capabilities.max_upload_bytes}
          isDemo={capabilities.guest_days !== null}
          sampleAmendment={
            detail.mode === "sample" && target.role === "sale" && target.kind === "amendment"
          }
          onClose={() => {
            setTarget(null);
          }}
          onUploaded={onDocument}
        />
      )}
    </>
  );
}

interface AgreementDocumentsProps {
  agreement: Agreement;
  readOnly: boolean;
  onUpload: (target: UploadTarget) => void;
  onDocument: (documentId: string) => void;
}

function AgreementDocuments({
  agreement,
  readOnly,
  onUpload,
  onDocument,
}: AgreementDocumentsProps) {
  const { role, documents } = agreement;
  const hasBase = documents.some(
    (document) => document.kind === "agreement" && document.status !== "rejected",
  );
  return (
    <section aria-labelledby={`${role}-heading`} className="mt-4">
      <div className="flex flex-wrap items-center gap-2 border-b border-line-strong pb-1.5">
        <h3 id={`${role}-heading`} className="mr-auto text-sm font-semibold">
          {ROLE_LABELS[role]}
        </h3>
        {hasBase && (
          <Button
            tone="quiet"
            disabled={readOnly}
            onClick={() => {
              onUpload({ role, kind: "amendment" });
            }}
          >
            Add amendment
          </Button>
        )}
        <Button
          tone={hasBase ? "quiet" : "secondary"}
          icon={Upload}
          disabled={readOnly}
          onClick={() => {
            onUpload({ role, kind: "agreement" });
          }}
        >
          {hasBase ? "Add version" : "Upload agreement"}
        </Button>
      </div>
      {documents.length === 0 ? (
        <p className="py-3 text-sm text-ink-3">No document yet. A text PDF is needed.</p>
      ) : (
        <ul className="divide-y divide-line">
          {documents.map((document) => (
            <DocumentRow key={document.id} document={document} onOpen={onDocument} />
          ))}
        </ul>
      )}
    </section>
  );
}

function DocumentRow({
  document,
  onOpen,
}: {
  document: DocumentVersion;
  onOpen: (documentId: string) => void;
}) {
  const openFlags = document.flags.filter((flag) => flag.state === "open").length;
  return (
    <li>
      <button
        type="button"
        onClick={() => {
          onOpen(document.id);
        }}
        className="flex w-full items-center gap-3 px-1 py-2 text-left text-sm -outline-offset-2 hover:bg-sunken"
      >
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{document.label}</span>
            <StatusTag status={document.status} />
            {document.operative && <Tag>In force</Tag>}
            {!document.approved && <Tag tone="warn">Terms not reviewed</Tag>}
            {openFlags > 0 && (
              <Tag tone="warn" icon={FlagTriangleRight}>
                {openFlags} to settle
              </Tag>
            )}
          </span>
          <span className="block truncate text-xs text-ink-3">
            {document.filename}, {document.page_count}{" "}
            {document.page_count === 1 ? "page" : "pages"}, {formatBytes(document.byte_size)},
            uploaded {formatMoment(document.uploaded_at)} by {document.uploaded_by}
          </span>
        </span>
        <ChevronRight aria-hidden className="size-4 shrink-0 text-ink-3" />
      </button>
    </li>
  );
}
