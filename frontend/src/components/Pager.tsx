import { ChevronLeft, ChevronRight } from "lucide-react";

interface PagerProps {
  page: number;
  count: number;
  onPage: (page: number) => void;
}

const STEP =
  "grid size-8 place-items-center rounded-sm hover:bg-sunken disabled:cursor-not-allowed disabled:text-ink-3 disabled:hover:bg-transparent";

export function Pager({ page, count, onPage }: PagerProps) {
  return (
    <nav aria-label="Pages" className="flex shrink-0 items-center gap-1">
      <button
        type="button"
        aria-label="Previous page"
        disabled={page === 1}
        onClick={() => {
          onPage(page - 1);
        }}
        className={STEP}
      >
        <ChevronLeft aria-hidden className="size-4" />
      </button>
      <select
        aria-label="Page"
        value={page}
        onChange={(event) => {
          onPage(Number(event.target.value));
        }}
        className="h-8 rounded-sm border border-line-strong bg-surface px-1.5 hover:border-ink-3"
      >
        {Array.from({ length: count }, (_, index) => (
          <option key={index} value={index + 1}>
            {index + 1}
          </option>
        ))}
      </select>
      <span className="text-ink-2">of {count}</span>
      <button
        type="button"
        aria-label="Next page"
        disabled={page === count}
        onClick={() => {
          onPage(page + 1);
        }}
        className={STEP}
      >
        <ChevronRight aria-hidden className="size-4" />
      </button>
    </nav>
  );
}
