/** Things every screen must get right: accessibility, narrow widths and a quiet console. */

import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { openFreshSample, openRecords } from "./app";

const SCREENS: { name: string; open: (page: Page) => Promise<void> }[] = [
  { name: "comparison", open: async () => {} },
  {
    name: "what-if",
    open: async (page) => {
      await page.getByRole("switch", { name: "What-if" }).click();
      await page.getByRole("button", { name: "Remove Hoses disconnected" }).click();
      await expect(page.getByText("This scenario cannot be calculated")).toBeVisible();
    },
  },
  { name: "records", open: openRecords },
  {
    name: "decision",
    open: async (page) => {
      await page.getByRole("tab", { name: "Decision" }).click();
    },
  },
  {
    name: "history",
    open: async (page) => {
      await page.getByRole("tab", { name: "History" }).click();
      await expect(page.getByText("Result 1", { exact: true })).toBeVisible();
    },
  },
  {
    name: "document",
    open: async (page) => {
      await page.getByRole("button", { name: "Open Sales agreement v1 to correct it" }).click();
      await expect(page.getByRole("img", { name: /^Page 1/ })).toBeVisible();
    },
  },
];

for (const screen of SCREENS) {
  test(`${screen.name}: no accessibility violations or console errors`, async ({ page }) => {
    const problems: string[] = [];
    page.on("console", (message) => {
      if (message.type() === "error" || message.type() === "warning") problems.push(message.text());
    });
    page.on("pageerror", (error) => problems.push(error.message));
    await openFreshSample(page);
    await screen.open(page);

    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();

    expect(
      results.violations.map((violation) => ({
        rule: violation.id,
        nodes: violation.nodes.map((node) => node.target.join(" ")),
      })),
    ).toEqual([]);
    expect(problems).toEqual([]);
  });

  for (const width of [320, 390, 768]) {
    test(`${screen.name}: fits ${width}px without page scroll`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await openFreshSample(page);
      await screen.open(page);

      const overflow = await page.evaluate(() => {
        const limit = document.documentElement.clientWidth;
        const scrolls = (element: Element | null): boolean =>
          element !== null &&
          (["auto", "scroll"].includes(getComputedStyle(element).overflowX) ||
            scrolls(element.parentElement));
        return [...document.querySelectorAll("body *")]
          .filter((element) => {
            const box = element.getBoundingClientRect();
            return box.width > 0 && box.right > limit + 1 && !scrolls(element.parentElement);
          })
          .map((element) => `${element.tagName} ${element.textContent?.slice(0, 40) ?? ""}`);
      });
      expect(overflow).toEqual([]);
      // Catches what the element check cannot see, such as hidden text outside a scrolling table.
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    });
  }
}

test("the main views can be reached and changed by keyboard", async ({ page }) => {
  await openFreshSample(page);

  await page.getByRole("tab", { name: "Evidence" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: "Decision" })).toBeFocused();
  await expect(page.getByRole("heading", { name: "Record a decision" })).toBeVisible();

  await page.getByRole("button", { name: /Sale, clock not started/ }).focus();
  await expect(page.getByRole("tooltip")).toContainText("T+0 h to T+36 h");
});
