import { ArrowLeft } from "lucide-react";
import { useRef, useState } from "react";

import { useDocument } from "../../api/queries";
import type { Capabilities, CaseDetail, DocumentDetail, Span, TermField } from "../../api/schema";
import { Button } from "../../components/Button";
import { DownloadButton } from "../../components/DownloadButton";
import { ErrorNotice } from "../../components/Notice";
import { Pager } from "../../components/Pager";
import { StatusTag, Tag } from "../../components/Tag";
import { formatMoment } from "../../lib/format";
import { FIELD_LABELS } from "../../lib/labels";
import { useTitle } from "../../lib/use-title";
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
  if (document.error && !document.data) {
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
  useTitle(document.label, detail.cargo_ref);
  const [highlight, setHighlight] = useState<string | null>(null);
  const [request, setRequest] = useState(0);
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
    setRequest((count) => count + 1);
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
        <p className="min-w-0 flex-1 basis-64 truncate text-xs text-ink-3">
          {document.filename}, uploaded {formatMoment(document.uploaded_at)} by{" "}
          {document.uploaded_by}
        </p>
        <DownloadButton
          path={`/cases/${detail.id}/documents/${document.id}/file`}
          filename={document.filename}
        >
          Original PDF
        </DownloadButton>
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
                <p role="status" className="min-w-0 flex-1 font-medium text-accent-strong">
                  Choose the paragraph that{" "}
                  {picking.target === "acceptance"
                    ? "records acceptance"
                    : `states the ${FIELD_LABELS[picking.target].replace(" (hours)", "").toLowerCase()}`}
                  .
                </p>
              ) : (
                <p className="min-w-0 flex-1 text-ink-2">
                  Select a citation to find it on the page.
                </p>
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
                <Pager page={page} count={document.page_count} onPage={setPage} />
              )}
            </div>
            <PageView
              caseId={detail.id}
              documentId={document.id}
              label={document.label}
              page={page}
              spans={document.spans}
              highlight={highlight}
              request={request}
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
          {!capabilities.read_only && document.status !== "rejected" && (
            <p role="status" className="bg-accent-soft px-4 py-2.5 text-sm">
              <span className="font-semibold">Next:</span> {nextStep(document)}
            </p>
          )}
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

/** What a reviewer has to do before this document counts, one thing at a time. */
function nextStep(document: DocumentDetail): string {
  if (document.declared_status === "draft") {
    return "this is a draft and cannot be accepted. Go back and add the signed version.";
  }
  if (document.candidate) return "compare the proposed terms with the page, then approve them.";
  if (!document.approved) return "propose the terms with a button below, or fill them in yourself.";
  if (document.status !== "accepted") return "say at the bottom whether this version is in force.";
  return "go back to the case, and recalculate if its result is out of date.";
}
