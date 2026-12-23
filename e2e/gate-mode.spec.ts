import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, signIn } from "./session.ts";

const M = TEXT.gate.mode;
// the tablet in landscape and portrait, and a phone: the banner and its buttons fit each without sideways scrolling
const SIZES = [
  { name: "1280x800", width: 1280, height: 800 },
  { name: "800x1280", width: 800, height: 1280 },
  { name: "390x844", width: 390, height: 844 },
];
// eslint-disable-next-line no-restricted-properties -- a folder for the screenshots, only when asked
const SHOTS = process.env.GATE_MODE_SHOTS;

/** An empty lane IN-1 whose mode and "Mulai scan" window answer as the edge's would (docs/SPEC-EDGE.md §4.4). */
async function fakeLane(page: Page): Promise<void> {
  let lane = {
    lane: "IN-1",
    direction: "IN",
    state: "IDLE",
    since: "2026-12-23T01:00:00Z",
    flow: null,
    vehicle: null,
    rfid_epc: null,
    plate: null,
    document: null,
    crew: null,
    face: null,
    hold: null,
    can_allow: false,
    flags: [],
    barrier: "closed",
    visit_id: null,
    doc_check: false,
    cargo_check: false,
    exit_check: false,
    kir_check: false,
    exit_plate_check: true,
    tag_check: true,
    sop: false,
    manager_hold: false,
    facility_ready: true,
    checklist: [],
    mode: "AUTO",
    scan_left_s: null as number | null,
  };
  await page.route(
    (url) => url.pathname === "/api/lanes",
    (route) => route.fulfill({ json: [{ id: "IN-1", direction: "IN", purpose: "MIXED" }] }),
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/lanes/"),
    (route) => {
      const { method, url } = { method: route.request().method(), url: route.request().url() };
      if (url.endsWith("/mode")) {
        const { mode } = route.request().postDataJSON() as { mode: string };
        lane = { ...lane, mode, scan_left_s: null };
      } else if (url.endsWith("/scan"))
        lane = { ...lane, scan_left_s: method === "POST" ? 12 : null };
      return route.fulfill({ json: lane });
    },
  );
  await page.route(
    (url) =>
      [
        "/api/face/cameras",
        "/api/crews",
        "/api/rfid/readers",
        "/api/anpr/cameras",
        "/api/anpr/sources",
      ].includes(url.pathname),
    (route) => route.fulfill({ json: [] }),
  );
}

/** How far the page reaches past its box, in CSS pixels; zero when nothing scrolls sideways. */
const overflow = (page: Page) =>
  page.evaluate(() =>
    Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth),
  );

test("a manual lane shows a red banner that stays, and Mulai scan counts down until Batal", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "MODE_UJI" } });
  expect(made.ok()).toBe(true);
  await fakeLane(page);
  await signIn(page, (await made.json()) as Account, "/gate");
  const modes = page.getByRole("group", { name: M.label });
  const banner = page.getByRole("status").filter({ hasText: M.banner });

  await expect(modes.getByRole("button", { name: M.AUTO, exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(banner).toHaveCount(0);
  await modes.getByRole("button", { name: M.MANUAL, exact: true }).click();
  await expect(banner).toBeVisible();
  await expect(
    page.locator(".manual-banner").getByRole("button", { name: /tutup|close/i }),
  ).toHaveCount(0);

  await page.getByRole("button", { name: M.start, exact: true }).click();
  await expect(page.getByText(M.scanning.replace("{s}", "12"), { exact: true })).toBeVisible();
  for (const size of SIZES) {
    await page.setViewportSize(size);
    await page.reload(); // the page as it opens at that size, the menu drawer settled
    await expect(banner).toBeVisible();
    expect(await overflow(page), size.name).toBe(0);
    if (SHOTS)
      await page.screenshot({ path: `${SHOTS}/gate-manual-${size.name}.png`, fullPage: true });
  }
  await page.getByRole("button", { name: M.cancel, exact: true }).click();
  await expect(page.getByRole("button", { name: M.start, exact: true })).toBeVisible();
  await expect(banner).toBeVisible(); // still Manual: the banner stays

  await modes.getByRole("button", { name: M.AUTO, exact: true }).click();
  await expect(banner).toHaveCount(0);
});
