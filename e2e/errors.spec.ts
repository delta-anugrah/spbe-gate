import { readFile } from "node:fs/promises";
import { LAYOUT_THROW_HEADER, TEST_CANARY } from "../apps/web/src/platform/test-switches.ts";
import { expect, test } from "./fixtures.ts";
import { DEFAULT_LOCALE, TEXT } from "./i18n.ts";
import { ERROR_PAGE_LOGS } from "./known-errors.ts";

const NOT_FOUND = 404;

/** The frontend reports in the web server's log that carry the canary. */
async function canaryReports(webLog: string): Promise<unknown[]> {
  const lines = (await readFile(webLog, "utf8")).split("\n");
  return lines
    .filter((line) => line.startsWith("{") && line.includes(TEST_CANARY))
    .map((line): unknown => JSON.parse(line))
    .filter((entry) => (entry as { source?: unknown }).source === "frontend");
}

test.describe("with the console errors of the error pages", () => {
  test.use({ allowedConsoleErrors: ERROR_PAGE_LOGS });

  test("error page hides the canary", async ({ page }) => {
    await page.goto("/test-only/throw");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(TEXT.errorNotice.title);
    await expect(page.getByText(TEXT.errorNotice.hint)).toBeVisible();
    await expect(page.getByText(TEXT.errorNotice.reference)).toBeVisible();
    await expect(page.getByRole("button", { name: TEXT.errorNotice.retry })).toBeVisible();
    expect(await page.content()).not.toContain(TEST_CANARY);
  });

  test("reported error reaches the log with source frontend", async ({ page, webLog }) => {
    await page.goto("/test-only/throw?in=browser");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(TEXT.errorNotice.title);
    await expect(page.locator("body")).not.toContainText(TEST_CANARY);
    await expect
      .poll(() => canaryReports(webLog))
      .toContainEqual(
        expect.objectContaining({
          source: "frontend",
          level: "error",
          err: expect.objectContaining({ message: TEST_CANARY }),
        }),
      );
  });

  test("an unknown page sends a signed-out visitor to the login", async ({ page }) => {
    await page.goto("/missing");
    await expect(page).toHaveURL(/\/login\?next=%2Fmissing$/);
  });

  test("not found page is translated", async ({ page }) => {
    // test-only is open without signing in, so a missing page under it reaches the not-found page
    const response = await page.goto("/test-only/missing");
    expect(response?.status()).toBe(NOT_FOUND);
    await expect(page.locator("html")).toHaveAttribute("lang", DEFAULT_LOCALE);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(TEXT.notFound.title);
    await expect(page.getByText(TEXT.notFound.description)).toBeVisible();
    await expect(page.getByRole("link", { name: TEXT.notFound.home })).toHaveAttribute("href", "/");
  });

  test("global error page is translated", async ({ page }) => {
    await page.setExtraHTTPHeaders({ [LAYOUT_THROW_HEADER]: "1" });
    await page.goto("/");
    await expect(page.locator("html")).toHaveAttribute("lang", DEFAULT_LOCALE);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(TEXT.errorNotice.title);
    await expect(page.getByRole("button", { name: TEXT.errorNotice.retry })).toBeVisible();
    expect(await page.content()).not.toContain(TEST_CANARY);
  });
});

test("test route is absent outside the test env", async ({ request, outsideTestURL }) => {
  const route = await request.get(`${outsideTestURL}/test-only/throw`);
  expect(route.status()).toBe(NOT_FOUND);
  expect(await route.text()).not.toContain(TEST_CANARY);
  const home = await request.get(`${outsideTestURL}/`, { headers: { [LAYOUT_THROW_HEADER]: "1" } });
  expect(home.ok()).toBe(true);
  expect(await home.text()).toContain(TEXT.meta.title);
});
