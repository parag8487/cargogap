import { useState } from "react";

import { useLoadSample } from "../../api/queries";
import type { Capabilities } from "../../api/schema";
import { Button } from "../../components/Button";
import { ErrorNotice, Notice } from "../../components/Notice";
import { useTitle } from "../../lib/use-title";
import { NewCaseDialog } from "./NewCaseDialog";

interface StartScreenProps {
  capabilities: Capabilities;
  onOpen: (caseId: string) => void;
}

export function StartScreen({ capabilities, onOpen }: StartScreenProps) {
  useTitle();
  const loadSample = useLoadSample();
  const [creating, setCreating] = useState(false);

  return (
    <main className="mx-auto w-full max-w-2xl px-4 py-12">
      <h1 className="text-lg font-semibold">No cargo cases yet</h1>
      <p className="mt-2 text-ink-2">
        A case compares the discharge demurrage terms in one cargo&rsquo;s purchase agreement,
        charterparty and sale. It shows how much of the charter cost the sale would not recover, and
        which clause causes it.
      </p>
      {capabilities.read_only ? (
        <p className="mt-6 text-ink-2">
          This instance is read-only and has no sample loaded. Ask its operator to run the seed
          command.
        </p>
      ) : (
        <div className="mt-6 flex flex-wrap items-center gap-2">
          <Button
            tone="primary"
            busy={loadSample.isPending}
            onClick={() => {
              loadSample.mutate(false, {
                onSuccess: (created) => {
                  onOpen(created.id);
                },
              });
            }}
          >
            Load sample cargo
          </Button>
          <Button
            onClick={() => {
              setCreating(true);
            }}
          >
            New case
          </Button>
        </div>
      )}
      {capabilities.guest_days !== null && (
        <Notice
          tone="info"
          className="mt-6"
          title="This is a public demo with a private space for you"
        >
          <p className="text-ink-2">
            Only this browser can open your cases. They are deleted {capabilities.guest_days} days
            after their last change. Use made-up documents only.
          </p>
        </Notice>
      )}
      <p className="mt-3 text-sm text-ink-3">
        The sample uses fictional parties. Its PDFs are parsed and calculated the same way as your
        own files.
      </p>
      <div className="mt-4">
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
    </main>
  );
}
