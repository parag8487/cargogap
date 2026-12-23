import type { Agreement, Blocker, DocumentVersion } from "../../api/schema";

/** The document in which a blocker is settled, or null when that is done among the records. */
export function documentToOpen(blocker: Blocker, agreements: Agreement[]): string | null {
  const documents = agreements.find((item) => item.role === blocker.role)?.documents ?? [];
  // Several versions are involved, and the records show them side by side.
  if (blocker.code === "conflicting_versions") return null;
  const found = candidates(blocker.code, documents);
  const named = found.find(({ label }) =>
    [`${label}:`, `${label} `].some((start) => blocker.message.startsWith(start)),
  );
  const base = documents.find((item) => item.operative && item.kind === "agreement");
  return (named ?? found[0] ?? base)?.id ?? null;
}

/** The documents that can cause this kind of blocker, the likeliest first. */
function candidates(code: string, documents: DocumentVersion[]): DocumentVersion[] {
  const inForce = documents.filter((item) => item.operative);
  switch (code) {
    case "unsupported_clause":
      return inForce.filter((item) => item.flags.some((flag) => flag.state === "open"));
    case "terms_not_reviewed":
      return [...inForce, ...documents].filter(
        (item) => item.status === "accepted" && !item.approved,
      );
    case "agreement_not_accepted":
      // An amendment cannot settle this: it changes an agreement that is already accepted.
      return documents
        .filter((item) => item.kind === "agreement" && item.status === "draft")
        .toSorted((a, b) => b.version_no - a.version_no);
    case "amendment_without_base":
      return documents.filter(
        (item) => item.kind === "amendment" && item.status === "accepted" && !item.operative,
      );
    default:
      return [];
  }
}
