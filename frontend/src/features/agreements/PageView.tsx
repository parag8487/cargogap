import { useEffect, useRef, useState } from "react";

import { usePageImage } from "../../api/queries";
import type { Span } from "../../api/schema";
import { ErrorNotice } from "../../components/Notice";
import { cx } from "../../lib/cx";
import { useWidth } from "../../lib/use-width";

interface PageViewProps {
  caseId: string;
  documentId: string;
  label: string;
  page: number;
  spans: Span[];
  /** Paragraph to mark and scroll to. */
  highlight: string | null;
  /** Counts the times a paragraph was asked for, so asking again scrolls back to it. */
  request?: number;
  /** When given, every paragraph can be chosen as evidence. */
  onPick?: ((span: Span) => void) | undefined;
  zoom?: number;
  className?: string;
}

/** The original page as rendered from the stored PDF, with paragraphs marked in place. */
export function PageView({
  caseId,
  documentId,
  label,
  page,
  spans,
  highlight,
  request = 0,
  onPick,
  zoom = 1,
  className,
}: PageViewProps) {
  const image = usePageImage(caseId, documentId, page);
  const url = useObjectUrl(image.data);
  const frame = useRef<HTMLDivElement>(null);
  const onPage = spans.filter((span) => span.page === page);
  const target = onPage.find((span) => span.id === highlight);

  const width = useWidth(frame);
  // Only a new target, request or page size scrolls. Otherwise it stays where the reviewer left it.
  useEffect(() => {
    centre(frame.current, target);
  }, [target, request, width]);

  if (image.error) return <ErrorNotice error={image.error} />;
  return (
    <div
      ref={frame}
      // A scrollable region must be reachable by keyboard.
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
      tabIndex={0}
      role="region"
      aria-label={`${label}, page ${page}`}
      className={cx("relative overflow-auto rounded-sm border border-line-strong", className)}
    >
      <div className="relative" style={url ? { width: `${zoom * 100}%` } : undefined}>
        {url ? (
          <img
            src={url}
            alt={`Page ${page} of ${label}`}
            onLoad={() => {
              centre(frame.current, target);
            }}
            className="block w-full"
          />
        ) : (
          <p role="status" className="p-3 text-sm text-ink-3">
            Loading page {page}
          </p>
        )}
        {url &&
          onPage.map((span) => {
            const marked = span.id === highlight;
            const box = {
              left: `${span.x0 * 100 - 0.6}%`,
              top: `${span.y0 * 100 - 0.2}%`,
              width: `${(span.x1 - span.x0) * 100 + 1.2}%`,
              height: `${(span.y1 - span.y0) * 100 + 0.4}%`,
            };
            if (onPick) {
              return (
                <button
                  key={span.id}
                  type="button"
                  aria-label={`Use ${span.ref}: ${span.text}`}
                  style={box}
                  onClick={() => {
                    onPick(span);
                  }}
                  className={cx(
                    "absolute rounded-[2px] border mix-blend-multiply hover:border-accent hover:bg-accent-soft",
                    marked ? "border-accent bg-accent-mid/70" : "border-accent-mid",
                  )}
                />
              );
            }
            return (
              marked && (
                <span
                  key={span.id}
                  aria-hidden
                  data-testid="cited-paragraph"
                  style={box}
                  className="absolute rounded-[2px] border border-accent bg-accent-mid/60 mix-blend-multiply"
                />
              )
            );
          })}
      </div>
    </div>
  );
}

function centre(frame: HTMLElement | null, span: Span | undefined) {
  if (!frame || !span) return;
  const middle = ((span.y0 + span.y1) / 2) * frame.scrollHeight;
  frame.scrollTop = middle - frame.clientHeight / 2;
  frame.scrollLeft = span.x0 * frame.scrollWidth - 10;
}

function useObjectUrl(blob: Blob | undefined): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!blob) return;
    const created = URL.createObjectURL(blob);
    // The URL is an external resource with a lifetime, so it is created and revoked together.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setUrl(created);
    return () => {
      URL.revokeObjectURL(created);
      setUrl(null);
    };
  }, [blob]);
  return url;
}
