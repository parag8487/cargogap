import { Component, type ReactNode } from "react";

import { Button } from "./Button";
import { Notice } from "./Notice";

/** Shown in place of a blank page when the interface itself fails. Saved work is on the server. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  override render() {
    if (!this.state.failed) return this.props.children;
    return (
      <main className="mx-auto w-full max-w-xl p-6">
        <Notice
          tone="bad"
          title="This page ran into a problem"
          action={
            <Button
              onClick={() => {
                window.location.reload();
              }}
            >
              Reload
            </Button>
          }
        >
          <p className="text-ink-2">Everything you saved is still on the server.</p>
        </Notice>
      </main>
    );
  }
}
