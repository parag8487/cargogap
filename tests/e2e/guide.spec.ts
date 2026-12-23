/** What a visitor sees who knows nothing about shipping: introduction, tour, explanations. */

import { expect, test, type Page } from "@playwright/test";

import { backToCase, exposure, figure, openFreshSample } from "./app";
import { SERVERS } from "./servers";

const FIRST_LOAD = { timeout: 30_000 };

async function enter(page: Page): Promise<void> {
  await page.goto(SERVERS.guest.url);
  await page.getByRole("button", { name: "Open the sample case" }).click();
  await expect(page.getByRole("dialog", { name: "The question this answers" })).toBeVisible(
    FIRST_LOAD,
  );
}

test("the introduction promises the figures that the sample really has", async ({ page }) => {
  await page.goto(SERVERS.guest.url);
  const example = page.getByRole("figure");
  for (const amount of ["USD 145,000", "USD 120,000", "USD 25,000", "174 h", "144 h"]) {
    await expect(example.getByText(amount)).toBeVisible();
  }
  await expect(example.getByText("30 hours later")).toBeVisible();

  await enter(page);
  await page.getByRole("button", { name: "Skip tour" }).click();

  await expect(figure(page, "Charter demurrage owed")).toHaveText("USD145,000.00");
  await expect(figure(page, "Recoverable under the sale")).toHaveText("USD120,000.00");
  await expect(exposure(page)).toHaveText("USD25,000.00");
  await expect(page.getByText(/^The sale clock starts 30 h later than/).first()).toBeVisible();
  await expect(page.getByText("174 h chargeable at USD 20,000 a day")).toBeVisible();
  await expect(page.getByText("144 h chargeable at USD 20,000 a day")).toBeVisible();
});

for (const [width, height] of [
  [1440, 900],
  [768, 1024],
  [390, 844],
  [320, 640],
] as const) {
  test(`every step of the tour can be read and used at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await enter(page);

    for (let step = 1; step <= 7; step += 1) {
      const dialog = page.getByRole("dialog");
      await expect(dialog).toContainText(`${step} of 7`);
      const last = step === 7;
      const next = dialog.getByRole("button", { name: last ? "Finish" : "Next", exact: true });
      // Wholly inside the window, without scrolling.
      await expect(dialog.getByRole("heading")).toBeInViewport({ ratio: 1 });
      await expect(next).toBeInViewport({ ratio: 1 });
      if (!last) await expect(dialog.getByRole("button", { name: "Skip tour" })).toBeVisible();
      await next.click();
    }

    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByRole("tab", { name: "Evidence" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    // It is an offer for the first visit only.
    await page.reload();
    await expect(page.getByRole("heading", { name: "When each clock runs" })).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });
}

test("the tour can be left with Escape and started again", async ({ page }) => {
  await enter(page);
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("dialog", { name: "Two contracts, two clocks" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);

  await page.getByRole("tab", { name: "Agreements and port events" }).click();
  await page.getByRole("button", { name: "Tour" }).click();
  await expect(page.getByRole("dialog", { name: "The question this answers" })).toBeVisible();
});

test("a question mark explains a word and gets out of the way", async ({ page }) => {
  await openFreshSample(page);
  const explanation = page.getByText("The free hours for unloading. Charging starts");
  await expect(explanation).toBeHidden();

  await page.getByRole("button", { name: "What is this: Allowed time" }).click();
  await expect(explanation).toBeInViewport({ ratio: 1 });

  await page.keyboard.press("Escape");
  await expect(explanation).toBeHidden();
});

test("the suggestions on the sample lead through the whole story", async ({ page }) => {
  await openFreshSample(page);

  await page.getByRole("button", { name: "Unload sooner, after 12 hours" }).click();
  await expect(exposure(page)).toHaveText("USD5,000.00");
  await page.getByRole("button", { name: "Remove the finish time" }).click();
  await expect(exposure(page)).toHaveText("No figure");

  // From here on, only the line that names the next step is followed.
  const next = page.getByRole("status").filter({ hasText: "Next:" });
  await page.getByRole("button", { name: "Add the signed amendment" }).click();
  await page.getByRole("button", { name: "Use the signed amendment" }).click();
  await expect(next).toContainText("propose the terms");
  await page.getByRole("button", { name: "Match known wording" }).click();
  await expect(next).toContainText("approve them");
  await page.getByRole("button", { name: "Approve terms" }).click();
  await expect(next).toContainText("whether this version is in force");
  const version = page.getByRole("region", { name: "Is this version in force?" });
  await version.getByLabel("Reason").fill("Signed by both sides.");
  await version.getByRole("button", { name: "Accept version" }).click();
  await expect(next).toContainText("go back to the case");
  await backToCase(page);
  await page.getByRole("button", { name: "Recalculate" }).click();
  await expect(exposure(page)).toHaveText("USD0.00");
});
