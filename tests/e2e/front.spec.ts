/** The front page on another host, and the way from there into the application. */

import { expect, test } from "@playwright/test";

import { exposure } from "./app";
import { FRONT, SERVERS } from "./servers";

const DEMO = "https://cargogap-production.up.railway.app";

test("the front page wakes the demo and opens it when it answers", async ({ page }) => {
  let awake = false;
  await page.route(`${DEMO}/**`, async (route) => {
    if (!awake) return route.abort();
    // The front page may only read the answer because the server allows it.
    const answer = await page.request.get(`${SERVERS.guest.url}/api/health`);
    return route.request().url().endsWith("/api/health")
      ? route.fulfill({ response: answer })
      : route.fulfill({ contentType: "text/html", body: "<h1>The demo</h1>" });
  });
  await page.goto(FRONT);
  const open = page.getByRole("button", { name: "Open the sample case" });
  await expect(page.getByRole("status")).toContainText("It is starting now");
  // The page is built separately, so it could lose the styles that the application has.
  await expect(open).toHaveCSS("height", "44px");
  await expect(page.getByRole("list", { name: "Who does what" })).toHaveCSS("display", "grid");

  await open.click();
  await expect(open).toHaveAttribute("aria-busy", "true");
  awake = true;

  await expect(page.getByRole("heading", { name: "The demo" })).toBeVisible();
  expect(page.url()).toBe(`${DEMO}/?view=about&open=sample`);
});

test("a visitor of the front page lands in the sample and can go back", async ({ page }) => {
  await page.goto(`${SERVERS.guest.url}/?view=about&open=sample`);

  await page.getByRole("button", { name: "Skip tour" }).click({ timeout: 30_000 });
  await expect(exposure(page)).toHaveText("USD25,000.00");

  await page.goBack();
  await expect(page.getByRole("heading", { name: "Who does what" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Open the sample case" })).toBeVisible();
  await expect(page).toHaveURL(/\?view=about$/);
});
