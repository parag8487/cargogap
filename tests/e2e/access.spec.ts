/** The ways to run CargoGap where other people can reach it. */

import { expect, test } from "@playwright/test";

import { exposure, fixture, openRecords } from "./app";
import { SERVERS } from "./servers";

/** The first sample on a fresh server starts the PDF worker once for every document. */
const FIRST_LOAD = { timeout: 30_000 };

test("token mode asks for a token, explains a wrong one, and names the reviewer", async ({
  page,
}) => {
  await page.goto(SERVERS.token.url);
  await page.getByLabel("Access token").fill("wrong");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("The server did not accept that token.")).toBeVisible();

  await page.getByLabel("Access token").fill("e2e-token");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(
    page.getByRole("heading", { name: "Who pays when an oil tanker waits?" }),
  ).toBeVisible();
  await page.getByRole("main").getByRole("button", { name: "Open the sample case" }).click();
  await page.getByRole("button", { name: "Skip tour" }).click();
  await expect(exposure(page)).toHaveText("USD25,000.00", FIRST_LOAD);
  await expect(page.getByRole("img", { name: /^Page 1/ })).toBeVisible();

  await page.getByRole("tab", { name: "Decision" }).click();
  await page.getByLabel("Refer to claims").check();
  await page.getByLabel("Reason").fill("Claims should see this first.");
  await page.getByRole("button", { name: "Record decision" }).click();
  await expect(page.getByRole("region", { name: "Recorded decisions" })).toContainText(
    "Dana Reviewer",
  );
});

test("read-only mode allows scenarios and switches every change off", async ({ page }) => {
  await page.goto(SERVERS.readOnly.url);
  await expect(page.getByRole("banner")).toContainText("Read-only sample");
  await expect(page.getByRole("button", { name: "New case" })).toHaveCount(0);

  await page.getByRole("switch", { name: "What-if" }).click();
  const offset = page.getByLabel("Discharge commenced, hours after NOR");
  await offset.fill("12");
  await offset.press("Enter");
  await expect(exposure(page)).toHaveText("USD5,000.00");

  await page.getByRole("tab", { name: "Agreements and port events" }).click();
  for (const button of await page.getByRole("button", { name: /^(Add|Import|Correct)/ }).all()) {
    await expect(button).toBeDisabled();
  }
  await page.getByRole("tab", { name: "Decision" }).click();
  await expect(page.getByText("This sample is read-only.")).toBeVisible();
});

test("guest mode gives every browser its own complete workspace", async ({ browser }) => {
  const [first, second] = await Promise.all([browser.newContext(), browser.newContext()]);
  const page = await first.newPage();
  await page.goto(SERVERS.guest.url);
  await expect(page.getByText("Only this browser can open your cases.")).toContainText("7 days");
  await page.getByRole("button", { name: "Open the sample case" }).click();
  await page.getByRole("button", { name: "Skip tour" }).click();
  await expect(exposure(page)).toHaveText("USD25,000.00", FIRST_LOAD);
  await expect(page.getByRole("img", { name: /^Page 1/ })).toBeVisible();

  await openRecords(page);
  await page.getByRole("region", { name: "Sale", exact: true }).getByText("Add amendment").click();
  await expect(page.getByText("Do not upload a real contract")).toBeVisible();
  await page.getByLabel("PDF file").setInputFiles(fixture("golden/sale-amendment-accepted.pdf"));
  await page.getByRole("dialog").getByRole("button", { name: "Upload" }).click();
  await expect(page.getByRole("img", { name: /^Page 1/ })).toBeVisible();

  const stranger = await second.newPage();
  await stranger.goto(page.url());
  await expect(stranger.getByText("This case does not exist")).toBeVisible();
  await stranger.goto(SERVERS.guest.url);
  await expect(
    stranger.getByRole("heading", { name: "Who pays when an oil tanker waits?" }),
  ).toBeVisible();

  await page.goto(SERVERS.guest.url);
  await expect(exposure(page)).toHaveText("USD25,000.00");
  await Promise.all([first.close(), second.close()]);
});
