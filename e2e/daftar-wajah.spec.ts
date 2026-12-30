import type { Page } from "@playwright/test";

import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, seeSuccess, signIn } from "./session.ts";

const R = TEXT.register;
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

  // how to hold the tablet is there before the scan, not only once it failed
  await expect(page.getByText(TEXT.faceTips.steady)).toBeVisible();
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
