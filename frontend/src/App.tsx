import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError, hasToken } from "./api/client";
import { useCapabilities, useCase, useCases } from "./api/queries";
import type { Capabilities, CaseSummary } from "./api/schema";
import { Button } from "./components/Button";
import { ErrorNotice, Notice } from "./components/Notice";
import { DocumentReview } from "./features/agreements/DocumentReview";
import { AppHeader } from "./features/cases/AppHeader";
import { StartScreen } from "./features/cases/StartScreen";
import { TokenGate } from "./features/cases/TokenGate";
import { Workspace } from "./features/cases/Workspace";
import { WorkspaceSkeleton } from "./features/cases/WorkspaceSkeleton";
import { remember, remembers } from "./lib/remembered";
import { useTitle } from "./lib/use-title";
import { useUrlState } from "./lib/use-url-state";

export function App() {
  const capabilities = useCapabilities();
  const cases = useCases();
  const client = useQueryClient();

  const unauthenticated = [capabilities.error, cases.error].some(
    (error) => error instanceof ApiError && error.status === 401,
  );
  if (unauthenticated) {
    return <TokenGate refused={hasToken()} onToken={() => void client.resetQueries()} />;
  }

  if (!capabilities.data || !cases.data) {
    const failure = capabilities.error ?? cases.error;
    if (!failure) return <WorkspaceSkeleton />;
    return (
      <main className="mx-auto max-w-xl p-6">
        <ErrorNotice
          error={failure}
          action={<Button onClick={() => void client.resetQueries()}>Retry</Button>}
        />
      </main>
    );
  }
  return <Shell capabilities={capabilities.data} cases={cases.data} />;
}

function Shell({ capabilities, cases }: { capabilities: Capabilities; cases: CaseSummary[] }) {
  const [url, navigate] = useUrlState();
  const open = (caseId: string) => {
    navigate({ caseId, documentId: null, view: "comparison" });
  };
  // Without a case in the address, hold on to the first one shown. The list is sorted by latest
  // change, so its first entry can become another case while someone is working.
  const latest = cases[0]?.id ?? null;
  const [home, setHome] = useState(latest);
  if (home === null && latest !== null) setHome(latest);
  const caseId = url.caseId ?? home;
  const [touring, setTouring] = useState(false);

  return (
    <div className="flex min-h-dvh flex-col">
      <AppHeader
        capabilities={capabilities}
        cases={cases}
        caseId={caseId}
        onOpen={open}
        onAbout={() => {
          navigate({ documentId: null, view: "about" });
        }}
        onTour={() => {
          navigate({ documentId: null, view: "comparison" });
          setTouring(true);
        }}
      />
      {caseId && url.view !== "about" ? (
        <CaseScreen
          key={caseId}
          caseId={caseId}
          capabilities={capabilities}
          touring={touring}
          onTourEnd={() => {
            setTouring(false);
          }}
        />
      ) : (
        <StartScreen
          capabilities={capabilities}
          onOpen={open}
          onSample={(id) => {
            open(id);
            // Once is an offer. Every time would be in the way.
            if (!remembers("tour-seen")) setTouring(true);
            remember("tour-seen");
          }}
        />
      )}
    </div>
  );
}

interface CaseScreenProps {
  caseId: string;
  capabilities: Capabilities;
  touring: boolean;
  onTourEnd: () => void;
}

function CaseScreen({ caseId, capabilities, touring, onTourEnd }: CaseScreenProps) {
  const [url, navigate] = useUrlState();
  const detail = useCase(caseId);

  if (detail.error instanceof ApiError && detail.error.status === 404) {
    return (
      <MissingCase
        onLeave={() => {
          navigate({ caseId: null, documentId: null, view: "comparison" });
        }}
      />
    );
  }
  if (detail.error && !detail.data) {
    return (
      <main className="mx-auto w-full max-w-xl p-6">
        <ErrorNotice
          error={detail.error}
          action={<Button onClick={() => void detail.refetch()}>Retry</Button>}
        />
      </main>
    );
  }
  if (!detail.data) return <WorkspaceSkeleton />;
  if (url.documentId) {
    return (
      <DocumentReview
        key={url.documentId}
        detail={detail.data}
        documentId={url.documentId}
        capabilities={capabilities}
        onClose={() => {
          navigate({ documentId: null });
        }}
      />
    );
  }
  return (
    <Workspace
      detail={detail.data}
      capabilities={capabilities}
      view={url.view === "records" ? "records" : "comparison"}
      touring={touring}
      onTourEnd={onTourEnd}
      onView={(view) => {
        navigate({ view });
      }}
      onDocument={(documentId) => {
        navigate({ documentId });
      }}
    />
  );
}

function MissingCase({ onLeave }: { onLeave: () => void }) {
  useTitle();
  return (
    <main className="mx-auto w-full max-w-xl p-6">
      <Notice
        tone="warn"
        title="This case does not exist"
        action={<Button onClick={onLeave}>Go to the latest case</Button>}
      >
        <p className="text-ink-2">The link may be old, or for another workspace.</p>
      </Notice>
    </main>
  );
}
