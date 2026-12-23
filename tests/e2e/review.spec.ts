/** Work with files from disk: a whole case by hand, and the ways uploads fail. */

import { expect, test, type Page } from "@playwright/test";

import {
  backToCase,
  confirmEvents,
  exposure,
  importEvents,
  openFreshSample,
  openRecords,
  reviewOpenDocument,
  upload,
} from "./app";

async function createCase(page: Page, name: string): Promise<void> {
  await page.goto("/");
  await page.getByRole("banner").getByRole("button", { name: "New case" }).click();
  await page.getByLabel("Case name").fill(name);
  await page.getByLabel("Cargo reference").fill("CG-001");
  await page.getByLabel("Vessel").fill("MT Halden Crest");
  await page.getByLabel("Discharge port").fill("Port Meridian");
  await page.getByLabel("Commodity").fill("Crude oil");
  await page.getByRole("button", { name: "Create case" }).click();
  await expect(page.getByRole("dialog")).toBeHidden();
  await openRecords(page);
}

test("a case built from raw files reaches the golden figure", async ({ page }) => {
  await createCase(page, `Built by hand ${Date.now()}`);
  await expect(page.getByText("No purchase agreement has been uploaded.")).toBeVisible();

  const files = [
    ["Purchase", "golden/purchase-agreement-v1.pdf"],
    ["Charterparty", "golden/charterparty-v1.pdf"],
    ["Sale", "golden/sales-agreement-v1.pdf"],
  ] as const;
  for (const [role, path] of files) {
    await upload(page, role, "Upload agreement", path);
    await reviewOpenDocument(page);
    await backToCase(page);
  }
  await importEvents(page, "golden/statement-of-facts.csv");
  await expect(page.getByText("It has no effect until you confirm it.")).toBeVisible();
  await confirmEvents(page);

  await page.getByRole("button", { name: "Calculate", exact: true }).click();
  await expect(exposure(page)).toHaveText("USD25,000.00");
});

test("unusable files are refused with a reason and nothing is filed", async ({ page }) => {
  await openFreshSample(page);
  await openRecords(page);

  await upload(page, "Sale", "Add version", "alternates/sale-scanned.pdf");
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("alert")).toContainText("no text layer");

  await page.getByLabel("PDF file").setInputFiles({
    name: "contract.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("not a pdf"),
  });
  await dialog.getByRole("button", { name: "Upload" }).click();
  await expect(dialog.getByRole("alert")).toContainText("not a PDF");

  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("button", { name: /Sales agreement v2/ })).toHaveCount(0);
});

test("an unsupported clause blocks until the reviewer settles it", async ({ page }) => {
  await openFreshSample(page);
  await openRecords(page);
  await upload(page, "Sale", "Add version", "alternates/sale-weather-exception.pdf");
  await reviewOpenDocument(page);
  await backToCase(page);

  await expect(page.getByText(/excluded or charged at a reduced rate/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Recalculate" })).toHaveCount(0);

  await page
    .getByRole("listitem")
    .filter({ hasText: "reduced rate" })
    .getByRole("button", { name: "Open" })
    .click();
  await page.getByLabel("Why this does not apply").fill("No weather time is recorded.");
  await page.getByRole("button", { name: "Approve changes" }).click();
  await expect(page.getByText("Cleared by Local reviewer: No weather time")).toBeVisible();
  await backToCase(page);

  await page.getByRole("button", { name: "Recalculate" }).click();
  await expect(exposure(page)).toHaveText("USD25,000.00");
});

test("a reviewer can cite another paragraph from the page itself", async ({ page }) => {
  await openFreshSample(page);
  await page.getByRole("button", { name: "Open Sales agreement v1 to correct it" }).click();
  await page.getByLabel("Allowed time (hours)").fill("48");
  await page.getByRole("button", { name: "Change evidence for Allowed time (hours)" }).click();
  await page.getByRole("button", { name: /^Use p1\.17/ }).click();
  await page.getByLabel("Reason for your entries").fill("Side letter agreed 48 hours.");
  await page.getByRole("button", { name: "Approve changes" }).click();
  await expect(page.getByText("Approved by Local reviewer.")).toBeVisible();
  await backToCase(page);

  await page.getByRole("button", { name: "Recalculate" }).click();
  await expect(exposure(page)).toHaveText("USD35,000.00");
  await page.getByRole("cell", { name: /^48 h/ }).getByRole("button").click();
  const panel = page.getByRole("tabpanel", { name: "Evidence" });
  await expect(panel).toContainText("The value does not appear in this paragraph.");
  await expect(panel).toContainText("Entered by reviewer");
});

test("ambiguous dates are refused field by field", async ({ page }) => {
  await openFreshSample(page);
  await openRecords(page);

  await importEvents(page, "alternates/sof-ambiguous-dates.csv");

  const alert = page.getByRole("dialog").getByRole("alert");
  await expect(alert).toContainText("NOR tendered");
  await expect(alert).toContainText("must be an ISO 8601 date and time with a UTC offset");
});

test("without a model the option is off and says why", async ({ page }) => {
  await openFreshSample(page);
  await page.getByRole("button", { name: "Open Sales agreement v1 to correct it" }).click();

  await expect(page.getByRole("button", { name: "Ask the reader agent" })).toBeDisabled();
  await expect(page.getByText(/No model is configured on this server/)).toBeVisible();
});

test("on a phone, choosing a citation brings the page back into view", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openFreshSample(page);
  await page.getByRole("button", { name: "Open Sales agreement v1 to correct it" }).click();
  const viewer = page.getByRole("region", { name: "Sales agreement v1, page 1" });
  await expect(viewer.getByRole("img")).toBeVisible();

  await page.getByRole("button", { name: /^p1\.12/ }).click();

  await expect(viewer).toBeInViewport({ ratio: 0.5 });
});

test("a proposal replaces typed terms only after the reviewer agrees", async ({ page }) => {
  await openFreshSample(page);
  await openRecords(page);
  await upload(page, "Sale", "Add version", "alternates/sale-lower-rate.pdf");
  const port = page.getByLabel("Discharge port");
  const match = page.getByRole("button", { name: "Match known wording" });
  const question = page.getByRole("dialog", { name: "Replace what you typed?" });
  await port.fill("Port Meridian, berth 4");

  await match.click();
  await question.getByRole("button", { name: "Keep my entries" }).click();
  await expect(question).toBeHidden();
  await expect(match).toBeFocused();
  await expect(port).toHaveValue("Port Meridian, berth 4");

  await match.click();
  await question.getByRole("button", { name: "Replace them" }).click();
  await expect(page.getByText(/Last proposal: Wording rules/)).toBeVisible();
  await expect(port).toHaveValue("Port Meridian");
});
