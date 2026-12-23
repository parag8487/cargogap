/** Things every screen must get right: accessibility, narrow widths and a quiet console. */

import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { openFreshSample, openRecords } from "./app";

const SCREENS: { name: string; open: (page: Page) => Promise<void> }[] = [
  { name: "comparison", open: async () => {} },
  {
    name: "introduction",
    open: async (page) => {
      await page.getByRole("button", { name: "About" }).click();
      await expect(page.getByRole("heading", { name: "Who does what" })).toBeVisible();
    },
  },
  {
    name: "tour",
    open: async (page) => {
      await page.getByRole("button", { name: "Tour" }).click();
      await page.getByRole("button", { name: "Next" }).click();
      await expect(page.getByRole("dialog", { name: "Two contracts, two clocks" })).toBeVisible();
    },
  },
  {
    name: "explanation",
    open: async (page) => {
      await page.getByRole("button", { name: "What is this: The two clocks" }).click();
      await expect(page.getByText("Hatched means it has not started")).toBeVisible();
    },
  },
  {
    name: "what-if",
    open: async (page) => {
      await page.getByRole("switch", { name: "What-if" }).click();
      await page.getByRole("button", { name: "Remove Hoses disconnected" }).click();
      await expect(page.getByText("This scenario cannot be calculated")).toBeVisible();
    },
  },
  {
    name: "clock table",
    open: async (page) => {
      await page.getByRole("button", { name: "Show as table" }).click();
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
  for (const width of [1440, 390, 320]) {
    test(`${screen.name}: accessible at ${width}px with a quiet console`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      const problems: string[] = [];
      page.on("console", (message) => {
        if (message.type() === "error" || message.type() === "warning")
          problems.push(message.text());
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
  }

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

test("a page that is still loading says so inside the visible area", async ({ page }) => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/pages/*", async (route) => {
    await held;
    await route.continue();
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await openFreshSample(page);

  const viewer = page.getByRole("region", { name: "Sales agreement v1, page 1" });
  await viewer.scrollIntoViewIfNeeded();
  await expect(viewer.getByText("Loading page 1")).toBeInViewport({ ratio: 1 });

  release();
  await expect(viewer.getByRole("img", { name: /^Page 1/ })).toBeVisible();
  await expect.poll(() => viewer.evaluate((element) => element.scrollTop)).toBeGreaterThan(0);
});

test("the document stays where the reviewer scrolled it until a citation is chosen", async ({
  page,
}) => {
  await openFreshSample(page);
  await page.getByRole("button", { name: "Open Sales agreement v1 to correct it" }).click();
  const viewer = page.getByRole("region", { name: "Sales agreement v1, page 1" });
  await expect(viewer.getByRole("img", { name: /^Page 1/ })).toBeVisible();
  const position = () => viewer.evaluate((element) => element.scrollTop);
  const citation = page.getByRole("button", { name: /p1\.19/ }).first();

  await citation.click();
  await expect.poll(position).toBeGreaterThan(0);
  await viewer.evaluate((element) => {
    element.scrollTop = 0;
  });
  await page.getByRole("button", { name: /evidence for Allowed time/ }).click();
  await expect(page.getByText("Choose the paragraph that states the allowed time.")).toBeVisible();
  expect(await position()).toBe(0);

  await page.getByRole("button", { name: "Cancel" }).click();
  await citation.click();
  await expect.poll(position).toBeGreaterThan(0);
});

test("the cited paragraph stays in view when a phone is turned", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openFreshSample(page);
  const viewer = page.getByRole("region", { name: "Sales agreement v1, page 1" });
  await expect(viewer.getByRole("img", { name: /^Page 1/ })).toBeVisible();
  const mark = viewer.getByTestId("cited-paragraph");
  const offCentre = async () => {
    const [frame, cited] = [await viewer.boundingBox(), await mark.boundingBox()];
    if (!frame || !cited) return Infinity;
    return Math.abs(cited.y + cited.height / 2 - (frame.y + frame.height / 2));
  };
  await expect.poll(offCentre).toBeLessThan(5);

  await page.setViewportSize({ width: 844, height: 390 });

  await expect.poll(offCentre).toBeLessThan(5);
});

for (const width of [1440, 320]) {
  test(`long unbroken names fit ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    const word = "Haldencrestmeridian".repeat(4);
    const response = await page.request.post("/api/cases", {
      data: {
        label: `${word} ${width}`.slice(-80),
        cargo_ref: word.slice(0, 40),
        vessel: word,
        discharge_port: word,
        commodity: word,
      },
    });
    const { id } = (await response.json()) as { id: string };
    await page.goto(`/?case=${id}`);
    await expect(page.getByRole("heading", { name: "When each clock runs" })).toBeVisible();

    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
  });
}
