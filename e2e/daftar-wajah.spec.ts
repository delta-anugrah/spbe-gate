import type { Locator, Page } from "@playwright/test";

import { EMPTY_LANE, fakeGate } from "./fake-lane.ts";
import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, seeSuccess, signIn } from "./session.ts";

const R = TEXT.register;
// eslint-disable-next-line no-restricted-properties -- a folder for the screenshots, only when asked
const SHOTS = process.env.FACE_TIPS_SHOTS;
// the gate's tablet (Tab A11) in Chrome, on its side and upright
const TABLETS = [
  { name: "side", width: 893, height: 477 },
  { name: "upright", width: 533, height: 837 },
];
// two AMT of the same name, as agents really send them: only the company tells them apart
const crew = (n: number, company: string) => ({
  id: `c${n}`,
  code: `DRV-00${n}`,
  name: "DEDE",
  role: "DRIVER",
  company_code: `AGN-00${n}`,
  company_name: company,
  consent: true,
  templates: 0,
  created_at: "2026-12-28T02:00:00Z",
});
const PICKED = crew(2, "PT Kharisma Radja");
const CREWS = [crew(1, "PT Appia Mandiri"), PICKED];
const CAPTURE = { needed: 5, photos: 1, hint: null };

const say = (text: string) =>
  text.replace("{name}", PICKED.name).replace("{company}", PICKED.company_name);

/** The edge's answers, fixed; the enrolment runs until the returned function ends it. */
async function fakeEdge(page: Page): Promise<() => void> {
  let running = false;
  let finish = () => {};
  const finished = new Promise<void>((resolve) => (finish = resolve));
  const answer = (path: string, json: () => unknown) =>
    page.route(
      (url) => url.pathname === path,
      (route) => route.fulfill({ json: json() }),
    );
  await answer("/api/v1/crews", () => CREWS);
  await answer("/api/v1/companies", () => []);
  await answer("/api/v1/face/cameras", () => [{ lane: "IN-1", on: true, tablet: false }]);
  await answer("/api/v1/face/cameras/IN-1/capture", () => (running ? CAPTURE : null));
  await page.route(
    (url) => url.pathname === "/api/v1/cameras/IN-1/face.mjpg",
    (route) =>
      route.fulfill({
        contentType: "image/svg+xml",
        body: '<svg xmlns="http://www.w3.org/2000/svg"/>',
      }),
  );
  await page.route(
    (url) => url.pathname === `/api/v1/crews/${PICKED.id}/enroll`,
    async (route) => {
      running = true;
      await finished;
      running = false;
      await route.fulfill({ json: { templates: 5 } });
    },
  );
  return finish;
}

test("a face is registered with the AMT's company in view, so two of the same name are told apart", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "WAJAH_UJI" } });
  expect(made.ok()).toBe(true);
  const finish = await fakeEdge(page);
  await page.setViewportSize({ width: 1280, height: 800 }); // the gate's tablet
  await signIn(page, (await made.json()) as Account, "/");

  // what to do and what not to do is there before the scan, not only once it failed
  for (const tip of [TEXT.faceTips.steady, TEXT.faceTips.shake])
    await expect(page.getByText(tip, { exact: true })).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/tips-amt.png`, fullPage: true });
  const row = page.getByRole("row", { name: new RegExp(PICKED.company_name) });
  await row.getByRole("button").first().click();
  await row.getByRole("button", { name: R.enroll }).click();

  await expect(page.getByText(R.guide.FRONT)).toBeInViewport();
  const who = page.getByText(say(R.enrollLook));
  await expect(who).toBeInViewport({ ratio: 1 });
  // in the viewport is not enough: the sticky header must not cover it
  const header = await page.locator(".topbar").boundingBox();
  const line = await who.boundingBox();
  expect(line?.y).toBeGreaterThanOrEqual((header?.y ?? 0) + (header?.height ?? 0));

  finish();
  await seeSuccess(page, say(R.enrolled));
});

test("the Gate page says what to do and not to do beside the face camera, both in view on the tablet", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "WAJAH_UJI" } });
  expect(made.ok()).toBe(true);
  await fakeGate(page);
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes/"),
    (route) => route.fulfill({ json: { ...EMPTY_LANE, state: "FACE_CHECK", attempt_id: "a1" } }),
  );
  await signIn(page, (await made.json()) as Account, "/gate");
  for (const { name, ...size } of TABLETS) {
    await page.setViewportSize(size);
    await page.reload();
    const tips = page.locator(".gate-face .face-tips");
    await page.locator(".gate-face .viewer").scrollIntoViewIfNeeded();
    await expect(tips.getByText(TEXT.faceTips.shortDo)).toBeVisible();
    await expect(tips.getByText(TEXT.faceTips.shortDont)).toBeVisible();
    // the tips and the camera fit under the header together: reading them must not hide the camera
    const heights = await page.evaluate(() =>
      [".topbar", ".gate-face .face-tips", ".gate-face .viewer"].map(
        (s) => document.querySelector(s)?.getBoundingClientRect().height ?? Infinity,
      ),
    );
    expect(
      heights.reduce((a, b) => a + b),
      name,
    ).toBeLessThanOrEqual(size.height);
    const sideways = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(sideways, name).toBeLessThanOrEqual(0);
    if (SHOTS) {
      await page.screenshot({ path: `${SHOTS}/tips-gate-${name}.png` });
      await page.screenshot({ path: `${SHOTS}/tips-gate-${name}-full.png`, fullPage: true });
    }
  }
});

/** In sight, clear of the sticky header. */
async function inSight(page: Page, what: Locator): Promise<void> {
  await expect(what).toBeInViewport({ ratio: 1 });
  const [header, box] = await Promise.all([
    page.locator(".topbar").boundingBox(),
    what.boundingBox(),
  ]);
  expect(box?.y).toBeGreaterThanOrEqual((header?.y ?? 0) + (header?.height ?? 0));
}

for (const { name, ...size } of TABLETS) {
  test(`once the face is taken the camera makes room for the AMT's name, the tablet ${name}`, async ({
    page,
    request,
  }) => {
    const made = await request.post("/test-only/developer", { data: { clearRole: "WAJAH_UJI" } });
    expect(made.ok()).toBe(true);
    await fakeEdge(page);
    let running = false;
    await page.route(
      (url) => url.pathname === "/api/v1/face/drafts",
      async (route) => {
        running = true;
        await expect(page.locator(".face-ring .on").first()).toBeAttached();
        running = false; // the page learns it on its next poll, after the face itself
        await route.fulfill({ json: { token: "t1", templates: 5 } });
      },
    );
    await page.route(
      (url) => url.pathname === "/api/v1/face/cameras/IN-1/capture",
      (route) => route.fulfill({ json: running ? CAPTURE : null }),
    );
    await page.setViewportSize(size);
    await signIn(page, (await made.json()) as Account, "/");
    await page.getByLabel(R.consent).check();
    await page.getByRole("button", { name: R.capture }).click();
    await seeSuccess(page, R.faceReady);

    await expect(page.locator(".face-ring")).toHaveCount(0);
    const field = page.getByRole("textbox", { name: R.name, exact: true });
    await expect(field).toBeEnabled();
    await inSight(page, field);
    await expect(page.locator(".face-done")).toContainText(R.faceReadyChip);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/done-${name}.png` });

    await page.getByRole("button", { name: R.retake }).click(); // the camera comes back
    await expect(page.locator(".face-ring")).toBeVisible();
  });
}
