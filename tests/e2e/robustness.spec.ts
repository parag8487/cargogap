/** Mistakes, bad links and failures: the interface has to survive them and say what to do. */

import { expect, test, type Page } from "@playwright/test";

import { exposure, figure, openFreshSample, openRecords, upload } from "./app";
import { SERVERS } from "./servers";

const hoses = (page: Page) => page.getByLabel("Hoses disconnected, hours after NOR");

test("turning What-if on never shows a missing figure", async ({ page }) => {
  await openFreshSample(page);
  await page.evaluate(() => {
    const overview = document.querySelector("section[aria-label='Case overview']");
    if (!overview) throw new Error("no overview");
    new MutationObserver(() => {
      if (overview.textContent.includes("No figure")) document.body.dataset["flashed"] = "yes";
    }).observe(overview, { subtree: true, childList: true, characterData: true });
  });

  await page.getByRole("switch", { name: "What-if" }).click();
  await expect(page.getByText("Confirmed events give USD 25,000.00.")).toBeVisible();

  await expect(exposure(page)).toHaveText("USD25,000.00");
  expect(await page.evaluate(() => document.body.dataset["flashed"])).toBeUndefined();
});

test("an impossible hour offset is refused beside the box", async ({ page }) => {
  await openFreshSample(page);
  await page.getByRole("switch", { name: "What-if" }).click();
  await expect(page.getByText("Confirmed events give")).toBeVisible();

  for (const hours of ["100000000", "1e99"]) {
    await hoses(page).fill(hours);
    await hoses(page).press("Enter");
    await expect(page.getByText("Use up to 10,000 hours.")).toBeVisible();
    await expect(exposure(page)).toHaveText("USD25,000.00");
  }
  await hoses(page).fill("50");
  await hoses(page).press("Enter");
  await expect(exposure(page)).toHaveText("USD6,666.67");
});

test("a mistyped event time is never saved as the old time", async ({ page }) => {
  await openFreshSample(page);
  await openRecords(page);
  await page.getByRole("button", { name: "Correct events" }).click();
  await page.getByLabel("Notice of readiness").selectOption("Valid");
  await page.getByLabel("Basis").fill("Checked against the signed copy.");
  const time = page.getByLabel("Discharge commenced", { exact: true });
  const save = page.getByRole("button", { name: "Save as a new version" });

  await time.fill("12/01/2030 5pm");
  await save.click();
  await save.click();
  await expect(page.getByText("Type it as 2030-01-10 12:00.")).toBeVisible();
  await expect(page.getByText("Version 1", { exact: true })).toBeVisible();

  await time.fill("2030-01-12 05:00");
  await save.click();
  await expect(page.getByText("Version 2", { exact: true })).toBeVisible();
});

for (const link of ["garbage", "00000000-0000-4000-8000-000000000000"]) {
  test(`a link to case ${link} explains itself and leads back`, async ({ page }) => {
    await openFreshSample(page);
    await page.goto(`/?case=${link}`);

    await expect(page.getByText("This case does not exist")).toBeVisible();
    await expect(page.getByLabel("Cargo case")).toHaveText(/^Choose a case/);
    await page.getByRole("button", { name: "Go to the latest case" }).click();
    await expect(page.getByRole("heading", { name: "When each clock runs" })).toBeVisible();
  });
}

test("a token that cannot be sent is refused like any other wrong token", async ({ page }) => {
  await page.goto(SERVERS.token.url);
  await page.getByLabel("Access token").fill("clé🔑");
  await page.getByRole("button", { name: "Continue" }).click();

  await expect(page.getByText("The server did not accept that token.")).toBeVisible();
});

for (const width of [1440, 390]) {
  test(`a long document can be paged at ${width}px without breaking the layout`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 844 });
    await openFreshSample(page);
    await openRecords(page);
    await upload(page, "Sale", "Add version", "alternates/sale-long.pdf");
    await expect(page.getByRole("img", { name: /^Page 1 / })).toBeVisible();

    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    await expect(page.getByRole("button", { name: "Previous page" })).toBeDisabled();
    await page.getByRole("button", { name: "Next page" }).click();
    await expect(page.getByRole("img", { name: /^Page 2 / })).toBeVisible();
    await page.getByRole("combobox", { name: "Page", exact: true }).selectOption("20");
    await expect(page.getByRole("img", { name: /^Page 20 / })).toBeVisible();
  });
}

test("a dialog takes focus into its first field and gives it back", async ({ page }) => {
  await openFreshSample(page);
  const opener = page.getByRole("button", { name: "New case" });
  await opener.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Case name")).toBeFocused();

  await page.keyboard.press("Escape");
  await expect(opener).toBeFocused();
});

test("a failed download says so", async ({ page }) => {
  await openFreshSample(page);
  await page.route("**/export**", (route) => route.fulfill({ status: 500, body: "" }));
  await page.getByRole("tab", { name: "History" }).click();
  await page.getByText("Result 1", { exact: true }).click();
  await page.getByRole("button", { name: /^CSV/ }).click();

  await expect(page.getByRole("alert")).toContainText("The download failed");
});

test("recording a decision is confirmed in view and keeps keyboard focus", async ({ page }) => {
  await openFreshSample(page);
  await page.getByRole("tab", { name: "Decision" }).click();
  const button = page.getByRole("button", { name: "Record decision" });

  await button.click();
  await expect(page.getByRole("region", { name: "Recorded decisions" })).toHaveCount(0);

  await page.getByLabel("Refer to contracts").check();
  await page.getByLabel("Reason").fill("Align the start rule.");
  await button.click();
  await expect(page.getByText("Decision recorded.")).toBeInViewport();
  await expect(page.getByLabel("Reason")).toHaveValue("");
  await expect(button).toBeFocused();
});

test("typed terms survive leaving the document and coming back", async ({ page }) => {
  await openFreshSample(page);
  await openRecords(page);
  await upload(page, "Sale", "Add version", "alternates/sale-lower-rate.pdf");
  await page.getByLabel("Discharge port").fill("Port Meridian, berth 4");
  await page.getByRole("button", { name: /^Back to/ }).click();
  await page.getByRole("button", { name: /^Sales agreement v2/ }).click();

  await expect(page.getByLabel("Discharge port")).toHaveValue("Port Meridian, berth 4");
});

test("the tab title names what is open", async ({ page }) => {
  await openFreshSample(page);
  await expect(page).toHaveTitle("CG-001 · CargoGap");
  await page.getByRole("button", { name: "Open Sales agreement v1 to correct it" }).click();
  await expect(page).toHaveTitle("Sales agreement v1 · CG-001 · CargoGap");
});

test("a sale that recovers more than the charter costs is not called equal", async ({ page }) => {
  await openFreshSample(page);
  await page.getByRole("button", { name: "Open Sales agreement v1 to correct it" }).click();
  await page.getByLabel("Demurrage rate per day").fill("30000");
  await page.getByLabel("Reason for your entries").fill("Agreed uplift.");
  await page.getByRole("button", { name: "Approve changes" }).click();
  await expect(page.getByText("Approved by Local reviewer.")).toBeVisible();
  await page.getByRole("button", { name: /^Back to/ }).click();
  await page.getByRole("button", { name: "Recalculate" }).click();
  await expect(figure(page, "Recoverable under the sale")).toHaveText("USD180,000.00");

  await page.getByRole("tab", { name: "Decision" }).click();
  await expect(page.getByRole("heading", { name: "Why nothing is uncovered" })).toBeVisible();
});

test("the open case stays open when a newer one appears", async ({ page }) => {
  await openFreshSample(page);
  await page.goto("/");
  const picker = page.getByLabel("Cargo case");
  await expect(exposure(page)).toBeVisible();
  const opened = await picker.inputValue();

  await page.request.post("/api/samples/golden?fresh=true");
  await page.getByRole("tab", { name: "Decision" }).click();
  await page.getByLabel("Refer to claims").check();
  await page.getByLabel("Reason").fill("Claims should see this.");
  await page.getByRole("button", { name: "Record decision" }).click();

  await expect(page.getByText("Decision recorded.")).toBeVisible();
  await expect(picker).toHaveValue(opened);
});
