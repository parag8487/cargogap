/** The demonstration path, against the real server and database. */

import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

import {
  backToCase,
  exposure,
  figure,
  openFreshSample,
  openRecords,
  reviewOpenDocument,
  upload,
} from "./app";

test("the sample shows the golden figures and keeps them after a reload", async ({ page }) => {
  await openFreshSample(page);

  await expect(figure(page, "Charter demurrage owed")).toHaveText("USD145,000.00");
  await expect(figure(page, "Recoverable under the sale")).toHaveText("USD120,000.00");
  await expect(exposure(page)).toHaveText("USD25,000.00");
  await expect(page.getByText("Sale clock starts 30 h later", { exact: true })).toBeVisible();

  await page.reload();
  await expect(exposure(page)).toHaveText("USD25,000.00");
});

test("a mismatched term opens the clause it came from", async ({ page }) => {
  await openFreshSample(page);

  await page.getByRole("button", { name: /NOR \+ 6 h, or discharge if earlier/ }).click();

  const panel = page.getByRole("tabpanel", { name: "Evidence" });
  await expect(panel.getByText("Charterparty v1, page 1, paragraph p1.12")).toBeVisible();
  await expect(panel.locator("blockquote")).toContainText("earlier of 6 hours after a valid");
  await expect(panel.getByRole("img", { name: "Page 1 of Charterparty v1" })).toBeVisible();
});

test("the purchase is excluded with a reason and a clause", async ({ page }) => {
  await openFreshSample(page);

  await page.getByRole("button", { name: /Does not apply/ }).click();

  const panel = page.getByRole("tabpanel", { name: "Evidence" });
  await expect(panel).toContainText("left out of the subtraction because of the clause below");
  await expect(panel.locator("blockquote")).toContainText("no liability to the buyer");
});

test("what-if recalculates on the server, resets, and saves nothing", async ({ page }) => {
  await openFreshSample(page);
  await page.getByRole("switch", { name: "What-if" }).click();
  const offset = page.getByLabel("Discharge commenced, hours after NOR");

  await offset.fill("12");
  await offset.press("Enter");
  await expect(exposure(page)).toHaveText("USD5,000.00");

  await offset.fill("4");
  await offset.press("Enter");
  await expect(exposure(page)).toHaveText("USD0.00");
  await expect(page.getByText("Confirmed events give USD 25,000.00.")).toBeVisible();

  await page.getByRole("button", { name: "Reset events" }).click();
  await expect(exposure(page)).toHaveText("USD25,000.00");

  await page.getByRole("switch", { name: "What-if" }).click();
  await expect(page.getByText(/^Result 1, calculated/)).toBeVisible();
});

test("removing an event gives a specific request instead of a figure", async ({ page }) => {
  await openFreshSample(page);
  await page.getByRole("switch", { name: "What-if" }).click();

  await page.getByRole("button", { name: "Remove Hoses disconnected" }).click();

  await expect(page.getByText("Hoses disconnected: no time is recorded.")).toBeVisible();
  await expect(exposure(page)).toHaveText("No figure");
});

test("an impossible scenario shows the problem instead of a figure", async ({ page }) => {
  await openFreshSample(page);
  await page.getByRole("switch", { name: "What-if" }).click();
  const offset = page.getByLabel("Hoses disconnected, hours after NOR");

  await offset.fill("40");
  await offset.press("Enter");

  await expect(page.getByText(/disconnected at or before the start of discharge/)).toBeVisible();
  await expect(exposure(page)).toHaveText("No figure");
});

test("a draft amendment changes nothing; the executed one closes the gap", async ({ page }) => {
  await openFreshSample(page);
  await expect(page.getByText("Sales agreement amendment 1: not accepted")).toBeVisible();
  await openRecords(page);
  await page.getByRole("button", { name: /Sales agreement amendment 1/ }).click();
  await expect(page.getByText("This document says it is a draft")).toBeVisible();
  await expect(page.getByRole("button", { name: "Accept version" })).toBeDisabled();
  await backToCase(page);
  await expect(exposure(page)).toHaveText("USD25,000.00");

  await upload(page, "Sale", "Add amendment", "golden/sale-amendment-accepted.pdf");
  await reviewOpenDocument(page);
  await backToCase(page);

  await expect(page.getByText("This result is out of date")).toBeVisible();
  await page.getByRole("button", { name: "Recalculate" }).click();
  await expect(exposure(page)).toHaveText("USD0.00");

  await page.getByRole("tab", { name: "History" }).click();
  const results = page.getByRole("region", { name: "Results" });
  await expect(results.getByRole("listitem")).toHaveCount(2);
  await expect(results).toContainText("Result 1");
  await expect(results).toContainText("USD 25,000.00");
});

test("a decision is recorded and survives a reload", async ({ page }) => {
  await openFreshSample(page);
  await page.getByRole("tab", { name: "Decision" }).click();
  await page.getByLabel("Refer to contracts").check();
  await page.getByLabel("Reason").fill("Ask for the 6 hour rule in the next sale.");
  await page.getByRole("button", { name: "Record decision" }).click();

  await expect(page.getByRole("banner")).toContainText("Referred to contracts");
  await page.reload();
  await page.getByRole("tab", { name: "Decision" }).click();
  await expect(page.getByRole("region", { name: "Recorded decisions" })).toContainText(
    "Ask for the 6 hour rule in the next sale.",
  );
});

test("a scenario time is typed in ISO order and refused when it is not", async ({ page }) => {
  await openFreshSample(page);
  await page.getByRole("switch", { name: "What-if" }).click();
  const time = page.getByLabel("Discharge commenced, date and time in UTC");
  await expect(time).toHaveValue("2030-01-12 00:00");

  await time.fill("01/10/2030 12:00");
  await time.press("Enter");
  await expect(page.getByText("Type it as 2030-01-10 12:00.")).toBeVisible();
  await expect(exposure(page)).toHaveText("USD25,000.00");

  await time.fill("2030-01-10 12:00");
  await time.press("Enter");
  await expect(exposure(page)).toHaveText("USD5,000.00");
});

test("a result downloads as a statement", async ({ page }) => {
  await openFreshSample(page);
  await page.getByRole("tab", { name: "History" }).click();
  await page.getByText("Result 1", { exact: true }).click();
  const downloading = page.waitForEvent("download");
  await page.getByRole("button", { name: "CSV of result 1" }).click();

  const file = await downloading;
  expect(file.suggestedFilename()).toBe("cargogap-result-1.csv");
  const text = readFileSync(await file.path(), "utf8");
  expect(text).toContain("Potential uncovered exposure USD,25000.00");
});
