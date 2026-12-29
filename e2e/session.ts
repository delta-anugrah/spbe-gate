import type { Page } from "@playwright/test";
import { expect } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";

export type Account = { code: string; pin: string };

// includeHidden: on a tablet or phone the menu sits in a closed drawer
export const nav = (page: Page) =>
  page.getByRole("navigation", { name: TEXT.shell.pages, includeHidden: true });

/** The sidebar fills in once the page's script asked who signed in: its buttons work from then on. */
export async function hydrated(page: Page): Promise<void> {
  await expect(nav(page).getByRole("link", { includeHidden: true }).first()).toBeAttached();
}

/** A success's modal shows `text`; it is closed at once instead of after its 3 s. */
export async function seeSuccess(page: Page, text: string): Promise<void> {
  const done = page.getByRole("dialog", { name: TEXT.modal.success });
  await expect(done).toContainText(text);
  await done.getByRole("button", { name: TEXT.modal.close, exact: true }).last().click();
  await expect(done).toHaveCount(0);
}

/** Signs in on /login and lands on `next`. */
export async function signIn(page: Page, who: Account, next: string): Promise<void> {
  // the edge's processing service is not part of this test: its health answers as if it were up
  await page.route("**/api/v1/health", (route) =>
    route.fulfill({ json: { status: "ok", db: true, cameras: {} } }),
  );
  await page.route("**/api/v1/ping", (route) => route.fulfill({ status: 204 })); // a good WiFi
  await page.goto(`/login?next=${encodeURIComponent(next)}`);
  await page.getByLabel(TEXT.login.code).fill(who.code);
  await page.getByLabel(TEXT.login.pin, { exact: true }).fill(who.pin);
  await page.getByRole("button", { name: TEXT.login.signIn }).click();
  await expect(page).toHaveURL(new RegExp(`${next}$`));
  await hydrated(page);
}
