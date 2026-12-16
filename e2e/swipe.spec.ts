import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";

// Two of the app's own pages a signed-out visitor can open; the second one stays on the login form.
const FIRST = "/login";
const SECOND = "/login?next=%2Flogbook";
const STEPS = 6;

test.use({ hasTouch: true });

async function opened(page: Page, path: string): Promise<void> {
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(TEXT.meta.title);
}

/** One finger from (x, y) across 50% of the screen's width, quickly, through Chrome's own touch input. */
async function swipe(page: Page, x: number, y: number, way: "back" | "forward"): Promise<void> {
  const width = page.viewportSize()?.width ?? 0;
  const dx = (way === "back" ? 1 : -1) * width * 0.5;
  const cdp = await page.context().newCDPSession(page);
  const touch = (type: "touchStart" | "touchMove" | "touchEnd", at: number) =>
    cdp.send("Input.dispatchTouchEvent", {
      type,
      touchPoints: type === "touchEnd" ? [] : [{ x: at, y }],
    });
  await touch("touchStart", x);
  for (let i = 1; i <= STEPS; i++) await touch("touchMove", x + (dx * i) / STEPS);
  await touch("touchEnd", x + dx);
  await cdp.detach();
}

/** A spot on the page's heading, where nothing owns a sideways drag. */
async function onHeading(page: Page, way: "back" | "forward"): Promise<[number, number]> {
  const box = await page.getByRole("heading", { level: 1 }).boundingBox();
  const width = page.viewportSize()?.width ?? 0;
  return [way === "back" ? width * 0.3 : width * 0.7, (box?.y ?? 0) + (box?.height ?? 0) / 2];
}

test("a swipe moves back and forward through the app's own history only", async ({ page }) => {
  await opened(page, FIRST);
  await swipe(page, ...(await onHeading(page, "back")), "back"); // the tab's first page: nowhere to go
  await expect(page).toHaveURL(/\/login$/);

  await opened(page, SECOND);
  await swipe(page, ...(await onHeading(page, "forward")), "forward"); // never went back: nothing ahead
  await expect(page).toHaveURL(/next=%2Flogbook$/);

  await swipe(page, ...(await onHeading(page, "back")), "back");
  await expect(page).toHaveURL(/\/login$/);
  await swipe(page, ...(await onHeading(page, "forward")), "forward");
  await expect(page).toHaveURL(/next=%2Flogbook$/);
});

test("a swipe that starts on a field or at the screen's edge stays on the page", async ({
  page,
}) => {
  await opened(page, FIRST);
  await opened(page, SECOND);
  const field = await page.getByRole("textbox", { name: TEXT.login.code }).boundingBox();
  await swipe(page, (field?.x ?? 0) + (field?.width ?? 0) / 2, (field?.y ?? 0) + 4, "back");
  await expect(page).toHaveURL(/next=%2Flogbook$/);

  const [, y] = await onHeading(page, "back");
  await swipe(page, 10, y, "back"); // Android's own edge gesture
  await expect(page).toHaveURL(/next=%2Flogbook$/);

  await swipe(page, ...(await onHeading(page, "back")), "back"); // the same page still swipes back
  await expect(page).toHaveURL(/\/login$/);
});
