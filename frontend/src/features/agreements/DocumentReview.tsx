import { ArrowLeft, Download } from "lucide-react";
import { useRef, useState } from "react";

import { requestBlob } from "../../api/client";
import { useDocument } from "../../api/queries";
import type { Capabilities, CaseDetail, DocumentDetail, Span, TermField } from "../../api/schema";
import { Button } from "../../components/Button";
import { ErrorNotice } from "../../components/Notice";
import { StatusTag, Tag } from "../../components/Tag";
import { cx } from "../../lib/cx";
import { formatMoment } from "../../lib/format";
import { FIELD_LABELS } from "../../lib/labels";
import { WorkspaceSkeleton } from "../cases/WorkspaceSkeleton";
import { ExtractionBar } from "./ExtractionBar";
import { PageView } from "./PageView";
import { TermsForm } from "./TermsForm";
import { VersionDecision } from "./VersionDecision";

interface DocumentReviewProps {
  detail: CaseDetail;
  documentId: string;
  capabilities: Capabilities;
  onClose: () => void;
}

export function DocumentReview({ detail, documentId, capabilities, onClose }: DocumentReviewProps) {
  const document = useDocument(detail.id, documentId);
  if (document.error) {
    return (
      <main className="mx-auto w-full max-w-xl p-6">
        <ErrorNotice
          error={document.error}
          action={<Button onClick={onClose}>Back to the case</Button>}
        />
      </main>
    );
  }
  if (!document.data) return <WorkspaceSkeleton />;
  return (
    <Review
      detail={detail}
      document={document.data}
      capabilities={capabilities}
      onClose={onClose}
    />
  );
}

export interface Picking {
  target: TermField | "acceptance";
  apply: (span: Span) => void;
}

function Review({
  detail,
  document,
  capabilities,
  onClose,
}: Omit<DocumentReviewProps, "documentId"> & { document: DocumentDetail }) {
  const [highlight, setHighlight] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [picking, setPicking] = useState<Picking | null>(null);

  const viewer = useRef<HTMLElement>(null);

  /** On a narrow screen the page sits above the form, so bring it back into view. */
  function reveal() {
    viewer.current?.scrollIntoView({ block: "nearest" });
  }

  function show(spanId: string) {
    const span = document.spans.find((item) => item.id === spanId);
    if (!span) return;
    setPage(span.page);
    setHighlight(span.id);
    reveal();
  }

  function pick(next: Picking | null) {
    setPicking(next);
    if (next) reveal();
  }

  return (
    <main className="flex flex-1 flex-col bg-surface">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line px-4 py-2.5">
        <Button tone="quiet" icon={ArrowLeft} onClick={onClose} className="-ml-2">
          Back to {detail.cargo_ref}
        </Button>
        <h1 className="text-lg font-semibold">{document.label}</h1>
        <StatusTag status={document.status} />
        {document.operative && <Tag>In force</Tag>}
        <p className="min-w-0 truncate text-xs text-ink-3">
          {document.filename}, uploaded {formatMoment(document.uploaded_at)} by{" "}
          {document.uploaded_by}
        </p>
        <Button
          tone="quiet"
          icon={Download}
          className="ml-auto max-sm:ml-0"
          onClick={() => void download(detail.id, document)}
        >
          Original PDF
        </Button>
      </div>
      <div className="grid flex-1 lg:grid-cols-[minmax(0,1fr)_29rem]">
        <section
          ref={viewer}
          aria-label="Document"
          className="min-w-0 bg-canvas p-4 lg:sticky lg:top-0 lg:h-dvh"
        >
          <div className="mx-auto flex h-full max-w-4xl flex-col gap-2">
            <div className="flex min-h-8 items-center gap-3 text-sm">
              {picking ? (
                <p role="status" className="font-medium text-accent-strong">
                  Choose the paragraph that{" "}
                  {picking.target === "acceptance"
                    ? "records acceptance"
                    : `states the ${FIELD_LABELS[picking.target].replace(" (hours)", "").toLowerCase()}`}
                  .
                </p>
              ) : (
                <p className="text-ink-2">Select a citation to find it on the page.</p>
              )}
              {picking && (
                <Button
                  tone="quiet"
                  onClick={() => {
                    setPicking(null);
                  }}
                >
                  Cancel
                </Button>
              )}
              {document.page_count > 1 && (
                <nav aria-label="Pages" className="ml-auto flex gap-1">
                  {Array.from({ length: document.page_count }, (_, index) => index + 1).map(
                    (number) => (
                      <button
                        key={number}
                        type="button"
                        aria-current={number === page ? "page" : undefined}
                        onClick={() => {
                          setPage(number);
                        }}
                        className={cx(
                          "h-7 min-w-7 rounded-sm px-1.5",
                          number === page ? "bg-accent text-white" : "hover:bg-sunken",
                        )}
                      >
                        {number}
                      </button>
                    ),
                  )}
                </nav>
              )}
            </div>
            <PageView
              caseId={detail.id}
              documentId={document.id}
              label={document.label}
              page={page}
              spans={document.spans}
              highlight={highlight}
              onPick={
                picking
                  ? (span) => {
                      picking.apply(span);
                      setHighlight(span.id);
                      setPicking(null);
                    }
                  : undefined
              }
              className="min-h-0 flex-1 bg-surface max-lg:h-[70dvh] max-lg:flex-none"
            />
          </div>
        </section>
        <div className="min-w-0 divide-y divide-line border-line max-lg:border-t lg:border-l">
          <ExtractionBar caseId={detail.id} document={document} capabilities={capabilities} />
          <TermsForm
            // A new proposal or approval starts the form again from what the server holds.
            key={document.candidate?.id ?? document.approved?.id ?? "blank"}
            detail={detail}
            document={document}
            readOnly={capabilities.read_only}
            onShow={show}
            onPick={pick}
          />
          <VersionDecision
            key={`${document.id}-${document.status}`}
            detail={detail}
            document={document}
            readOnly={capabilities.read_only}
            onShow={show}
            onPick={pick}
          />
        </div>
      </div>
    </main>
  );
}

async function download(caseId: string, target: DocumentDetail): Promise<void> {
  const blob = await requestBlob(
    `/cases/${caseId}/documents/${target.id}/file`,
    new AbortController().signal,
  );
  const url = URL.createObjectURL(blob);
  const link = window.document.createElement("a");
  link.href = url;
  link.download = target.filename;
  link.click();
  URL.revokeObjectURL(url);
}
