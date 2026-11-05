import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "./fixtures.ts";
import { DEFAULT_LOCALE, TEXT } from "./i18n.ts";
import { ERROR_PAGE_LOGS } from "./known-errors.ts";

// Every page needs a signed-in staff member; what a visitor sees first is the login.
const ERROR_PAGES = [
  { path: "/test-only/missing", heading: TEXT.notFound.title },
  { path: "/test-only/throw", heading: TEXT.errorNotice.title },
];

test("a signed-out visitor lands on the translated login page", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/login\?next=%2F$/);
  await expect(page.locator("html")).toHaveAttribute("lang", DEFAULT_LOCALE);
  await expect(page).toHaveTitle(TEXT.meta.title);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(TEXT.meta.title);
  await expect(page.getByRole("heading", { level: 2 })).toHaveText(TEXT.login.title);
  await expect(page.getByRole("button", { name: TEXT.login.signIn })).toBeVisible();
});

test("key pages pass axe", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(TEXT.meta.title);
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
