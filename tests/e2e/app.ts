/** Steps shared by the browser tests. Each drives the interface the way a reviewer would. */

import { expect, type Locator, type Page } from "@playwright/test";
import { fileURLToPath } from "node:url";

export const fixture = (path: string) =>
  fileURLToPath(new URL(`../../fixtures/${path}`, import.meta.url));

/** Open a new copy of the seeded sample, so tests never share a case. */
export async function openFreshSample(page: Page): Promise<void> {
  const response = await page.request.post("/api/samples/golden?fresh=true");
  expect(response.status()).toBe(201);
  const { id } = (await response.json()) as { id: string };
  await page.goto(`/?case=${id}`);
  await expect(page.getByRole("heading", { name: "When each clock runs" })).toBeVisible();
}

export function figure(page: Page, label: string): Locator {
  return page
    .getByRole("region", { name: "Case overview" })
    .locator("div", { has: page.locator("dt", { hasText: label }) })
    .last()
    .getByRole("definition");
}

export const exposure = (page: Page) => figure(page, "Potential uncovered exposure");

export async function openRecords(page: Page): Promise<void> {
  await page.getByRole("tab", { name: "Agreements and port events" }).click();
}

export async function upload(
  page: Page,
  role: "Purchase" | "Charterparty" | "Sale",
  button: string,
  path: string,
): Promise<void> {
  await page
    .getByRole("region", { name: role, exact: true })
    .getByRole("button", { name: button })
    .click();
  await page.getByLabel("PDF file").setInputFiles(fixture(path));
  await page.getByRole("dialog").getByRole("button", { name: "Upload" }).click();
}

/** Propose terms by wording, approve them unchanged, then accept the version. */
export async function reviewOpenDocument(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Match known wording" }).click();
  await expect(page.getByText(/Last proposal: Wording rules/)).toBeVisible();
  await page.getByRole("button", { name: "Approve terms" }).click();
  await expect(page.getByText("Approved by Local reviewer.")).toBeVisible();
  const version = page.getByRole("region", {
    name: "Is this version in force?",
  });
  await version.getByLabel("Reason").fill("Matches the executed copy.");
  await version.getByRole("button", { name: "Accept version" }).click();
  await expect(version.getByText(/^Accepted by/)).toBeVisible();
}

export async function backToCase(page: Page): Promise<void> {
  await page.getByRole("button", { name: /^Back to/ }).click();
}

export async function importEvents(page: Page, path: string): Promise<void> {
  await page.getByRole("button", { name: "Import statement of facts" }).click();
  await page.getByLabel("CSV or JSON file").setInputFiles(fixture(path));
  await page.getByRole("dialog").getByRole("button", { name: "Import" }).click();
}

export async function confirmEvents(page: Page): Promise<void> {
  await page.getByLabel("Notice of readiness").selectOption("Valid");
  await page.getByLabel("The vessel discharged one full cargo parcel").check();
  await page.getByLabel("Time counted continuously, with no deductions").check();
  await page.getByLabel("No delay is claimed after the hoses were disconnected").check();
  await page.getByLabel("Basis").fill("Stipulated in the statement of facts.");
  await page.getByRole("button", { name: "Confirm events" }).click();
}
