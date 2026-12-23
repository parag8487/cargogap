import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { CASE_ID, caseDetail, agreementDocument, renderApp, serve } from "../../test-tools";
import { PortEvents } from "../events/PortEvents";
import { UploadDialog } from "./UploadDialog";

const UPLOAD = `POST /cases/${CASE_ID}/documents`;
const IMPORT = `POST /cases/${CASE_ID}/events/import`;
const UNREADABLE = "This file changed or cannot be read. Choose it again.";

/** What a browser does with a file that was changed on disk after it was chosen. */
function changedOnDisk(name: string): File {
  const file = new File(["old"], name);
  file.arrayBuffer = () => Promise.reject(new DOMException("gone", "NotReadableError"));
  return file;
}

function startUpload(onUploaded: (id: string) => void, sampleAmendment = false) {
  renderApp(
    <UploadDialog
      caseId={CASE_ID}
      target={{ role: "sale", kind: sampleAmendment ? "amendment" : "agreement" }}
      maxBytes={1024}
      isDemo={false}
      sampleAmendment={sampleAmendment}
      onClose={() => undefined}
      onUploaded={onUploaded}
    />,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("asks for an agreement again when it can no longer be read, and sends the new one", async () => {
  const calls = serve({ [UPLOAD]: () => ({ json: agreementDocument() }) });
  const onUploaded = vi.fn();
  startUpload(onUploaded);
  const chooser = screen.getByLabelText<HTMLInputElement>("PDF file");

  await userEvent.upload(chooser, changedOnDisk("sale.pdf"));
  await userEvent.click(screen.getByRole("button", { name: "Upload" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(UNREADABLE);
  expect(calls).toEqual([]);
  // Otherwise choosing the same file again would change nothing and go unnoticed.
  expect(chooser.files).toHaveLength(0);
  expect(screen.getByRole("button", { name: "Upload" })).toBeDisabled();

  await userEvent.upload(chooser, new File(["new"], "sale.pdf", { type: "application/pdf" }));
  await userEvent.click(screen.getByRole("button", { name: "Upload" }));

  await vi.waitFor(() => {
    expect(onUploaded).toHaveBeenCalled();
  });
  const sent = (calls[0]?.body as FormData).get("file") as File;
  expect([sent.name, sent.type, await sent.text()]).toEqual(["sale.pdf", "application/pdf", "new"]);
});

it("asks for a statement of facts again when it can no longer be read", async () => {
  const calls = serve({ [IMPORT]: () => ({ json: null }) });
  renderApp(<PortEvents detail={caseDetail()} readOnly={false} />);
  await userEvent.click(screen.getByRole("button", { name: "Import statement of facts" }));
  const chooser = screen.getByLabelText<HTMLInputElement>("CSV or JSON file");

  await userEvent.upload(chooser, changedOnDisk("facts.csv"));
  await userEvent.click(screen.getByRole("button", { name: "Import" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(UNREADABLE);
  expect(chooser.files).toHaveLength(0);
  expect(calls).toEqual([]);
});

it("uploads the sample's signed amendment for visitors who do not have the file", async () => {
  const calls = serve({
    "GET /samples/golden/amendment": () => ({ json: "%PDF" }),
    [UPLOAD]: () => ({ json: agreementDocument() }),
  });
  const onUploaded = vi.fn();
  startUpload(onUploaded, true);

  await userEvent.click(screen.getByRole("button", { name: "Use the signed amendment" }));

  await vi.waitFor(() => {
    expect(onUploaded).toHaveBeenCalled();
  });
  const form = calls[1]?.body as FormData;
  expect([form.get("role"), form.get("kind")]).toEqual(["sale", "amendment"]);
  expect((form.get("file") as File).name).toBe("sale-amendment-accepted.pdf");
});
