import { useEffect, useRef, useState } from "react";

import { useLoadSample } from "../../api/queries";
import type { Capabilities } from "../../api/schema";
import { Button } from "../../components/Button";
import { ErrorNotice } from "../../components/Notice";
import { useTitle } from "../../lib/use-title";
import { Introduction } from "./Introduction";
import { NewCaseDialog } from "./NewCaseDialog";

interface StartScreenProps {
  capabilities: Capabilities;
  onOpen: (caseId: string) => void;
  onSample: (caseId: string) => void;
}

export function StartScreen({ capabilities, onOpen, onSample }: StartScreenProps) {
  useTitle();
  const loadSample = useLoadSample();
  const [creating, setCreating] = useState(false);
  const request = useRef(new URLSearchParams(window.location.search));

  function open() {
    loadSample.mutate(false, {
      onSuccess: (created) => {
        onSample(created.id);
      },
    });
  }

  // A visitor of the front page has already asked for the sample there. The request leaves the
  // address before it is served, so that going back shows this page and does not serve it again.
  useEffect(() => {
    const { current: params } = request;
    if (params.get("open") !== "sample") return;
    params.delete("open");
    window.history.replaceState(null, "", `?${params.toString()}`);
    if (!capabilities.read_only) open();
  });

  return (
    <Introduction
      agents={capabilities}
      note={
        capabilities.guest_days !== null && (
          <p>
            Only this browser can open your cases. They are deleted {capabilities.guest_days} days
            after their last change. Use made-up documents only.
          </p>
        )
      }
    >
      {capabilities.read_only ? (
        <p className="mt-6 text-ink-2">
          This instance is read-only and has no sample loaded. Ask its operator to run the seed
          command.
        </p>
      ) : (
        <>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <Button
              tone="primary"
              className="h-11 px-5 text-base"
              busy={loadSample.isPending}
              onClick={open}
            >
              Open the sample case
            </Button>
            <Button
              className="h-11 px-5 text-base"
              onClick={() => {
                setCreating(true);
              }}
            >
              Start an empty case
            </Button>
          </div>
          <p className="mt-3 text-sm text-ink-3">
            The sample opens with a one-minute tour that you can skip.
          </p>
        </>
      )}
      <div className="mt-4 max-w-lg empty:hidden">
        <ErrorNotice error={loadSample.error} />
      </div>
      {creating && (
        <NewCaseDialog
          onClose={() => {
            setCreating(false);
          }}
          onCreated={onOpen}
        />
      )}
    </Introduction>
  );
}
