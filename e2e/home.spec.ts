import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "./fixtures.ts";
import { DEFAULT_LOCALE, TEXT } from "./i18n.ts";
import { ERROR_PAGE_LOGS } from "./known-errors.ts";

const ERROR_PAGES = [
  { path: "/missing", heading: TEXT.notFound.title },
  { path: "/test-only/throw", heading: TEXT.errorNotice.title },
];

test("home page shows translated text", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("lang", DEFAULT_LOCALE);
  await expect(page).toHaveTitle(TEXT.meta.title);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(TEXT.check.title);
  await expect(page.getByText(TEXT.check.subtitle)).toBeVisible();
  await expect(page.getByRole("button", { name: TEXT.check.check })).toBeVisible();
});

test("key pages pass axe", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(TEXT.check.title);
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations).toEqual([]);
});

test.describe("with the console errors of the error pages", () => {
  test.use({ allowedConsoleErrors: ERROR_PAGE_LOGS });

  test("error pages pass axe", async ({ page }) => {
    for (const { path, heading } of ERROR_PAGES) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations, path).toEqual([]);
    }
  });
});
