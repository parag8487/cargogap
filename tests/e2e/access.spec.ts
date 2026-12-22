/** The two ways to run CargoGap where other people can reach it. */

import { expect, test } from "@playwright/test";

import { exposure } from "./app";
import { SERVERS } from "./servers";

test("token mode asks for a token, explains a wrong one, and names the reviewer", async ({
  page,
}) => {
  await page.goto(SERVERS.token.url);
  await page.getByLabel("Access token").fill("wrong");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("The server did not accept that token.")).toBeVisible();

  await page.getByLabel("Access token").fill("e2e-token");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { name: "No cargo cases yet" })).toBeVisible();
  await page.getByRole("main").getByRole("button", { name: "Load sample cargo" }).click();
  await expect(exposure(page)).toHaveText("USD25,000.00");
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
