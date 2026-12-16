import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures.ts";
import { type Account, hydrated, signIn } from "./session.ts";

// The gate keeper's Samsung Galaxy Tab A11 in Chrome: CSS viewports at its larger pixel ratio, browser bar left out
const TABLET = [
  { name: "landscape", width: 893, height: 477 },
  { name: "portrait", width: 533, height: 837 },
];
const PAGES = [
  "/gate",
  "/gate-langsung",
  "/",
  "/?tab=daftar",
  "/logbook",
  "/proses",
  "/skid-tank",
  "/truk-agen",
  "/kendaraan?tab=tag",
  "/plat",
  "/kendaraan",
  "/perusahaan",
  "/dokumen",
  "/petugas",
  "/developer/peran-akses",
  "/developer/peran-akses?tab=hak-akses",
  "/developer/peran-akses?tab=halaman",
  "/developer/setelan-gate",
  "/developer/aktivasi-pc",
  "/developer/perangkat",
  "/developer/perangkat?tab=anpr",
  "/akun",
];

// the edge's processing service is not part of this test: the gate answers with a vehicle at its checklist
const LANE = {
  lane: "IN-1",
  direction: "IN",
  state: "CHECKLIST",
  since: "2026-12-14T01:00:00Z",
  flow: "RECEIVING",
  vehicle: { id: "v1", plate: "B 9123 KXA", type: "SKID_TANK" },
  rfid_epc: "E28011700000020A1B2C3D01",
  plate: "B 9123 KXA",
  document: { type: "SPA", number: "SPA-2026-00123", qty: 15000, uom: "KG" },
  crew: { code: "AMT-001", name: "Budi Santoso" },
  face: { reason: "MATCH", score: 0.82, live: 0.97 },
  hold: null,
  can_allow: false,
  flags: [],
  barrier: "closed",
  visit_id: null,
  doc_check: true,
  cargo_check: true,
  exit_check: false,
  kir_check: false,
  tag_check: true,
};

async function fakeEdge(page: Page): Promise<void> {
  await page.route(
    (url) => url.pathname === "/api/lanes",
    (route) =>
      route.fulfill({
        json: [
          { id: "IN-1", direction: "IN", purpose: "MIXED", face_required: true },
          { id: "OUT-1", direction: "OUT", purpose: "MIXED", face_required: false },
        ],
      }),
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/lanes/"),
    (route) => route.fulfill({ json: LANE }),
  );
  await page.route(
    (url) => url.pathname === "/api/face/cameras",
    (route) => route.fulfill({ json: [] }),
  );
  // the edge's lists the other pages read: empty, no device or crew set up
  await page.route(
    (url) =>
      ["/api/crews", "/api/rfid/readers", "/api/anpr/cameras", "/api/anpr/sources"].includes(
        url.pathname,
      ),
    (route) => route.fulfill({ json: [] }),
  );
  await page.route(
    (url) => url.pathname === "/api/logbook",
    (route) => route.fulfill({ json: { visits: [], attempts: [] } }),
  );
}

/** How far the page and each table reach past their box, in CSS pixels; zero when nothing scrolls sideways. */
const overflow = (page: Page) =>
  page.evaluate(() => {
    const boxes = [document.documentElement, ...document.querySelectorAll(".table-wrap")];
    return Math.max(...boxes.map((el) => el.scrollWidth - el.clientWidth));
  });

test.use({ hasTouch: true, deviceScaleFactor: 1.5 });

test("every page fits the gate tablet without sideways scrolling", async ({ page, request }) => {
  test.setTimeout(120_000); // every page, in both orientations
  const made = await request.post("/test-only/developer", { data: { clearRole: "TABLET_UJI" } });
  expect(made.ok()).toBe(true);
  await fakeEdge(page);
  for (const size of TABLET) {
    await page.setViewportSize(size);
    await page.goto("/login");
    expect(await overflow(page), `${size.name} /login`).toBe(0);
  }
  await signIn(page, (await made.json()) as Account, "/gate");
  for (const size of TABLET) {
    await page.setViewportSize(size);
    for (const path of PAGES) {
      await page.goto(path);
      await hydrated(page);
      await page.waitForLoadState("networkidle"); // its data is in: the widest the page gets
      await expect(page.locator(".memuat")).toHaveCount(0);
      expect(await overflow(page), `${size.name} ${path}`).toBe(0);
    }
  }
});
