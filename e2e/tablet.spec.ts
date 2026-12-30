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
  "/?tab=uji",
  "/logbook",
  "/proses",
  "/skid-tank",
  "/truk-agen",
  "/kendaraan?tab=pasang",
  "/kendaraan?tab=tag",
  "/plat",
  "/kendaraan",
  "/perusahaan",
  "/dokumen",
  "/petugas",
  "/developer/peran-akses",
  "/developer/peran-akses?tab=hak-akses",
  "/developer/setelan-gate",
  "/developer/setelan-gate?tab=halaman",
  "/developer/uji-gate",
  "/developer/uji-gate?tab=keluar",
  "/developer/aktivasi-pc",
  "/developer/perangkat",
  "/developer/perangkat?tab=anpr",
  "/developer/perangkat?tab=cek-plat",
  "/developer/perangkat?tab=putus",
  "/akun",
  "/belajar",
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
  exit_plate_check: true,
  tag_check: true,
  sop: false,
  manager_hold: false,
  facility_ready: true,
  checklist: [],
};

// the same vehicle under SOP-OPS-002: the checklist in place of the step bar, a held facility the gate keeper answers
const SOP_LANE = {
  ...LANE,
  state: "HOLD",
  hold: "FACILITY_WAIT",
  can_allow: true,
  sop: true,
  manager_hold: false,
  facility_ready: false,
  checklist: [
    { key: "identity", mark: "manual", by: "GK-001 Marco Abel" },
    { key: "document", mark: "ok", by: null },
    { key: "face", mark: "ok", by: null },
    { key: "checklist", mark: "ok", by: null },
    { key: "facility", mark: "fail", by: null },
    { key: "barrier", mark: "wait", by: null },
  ],
};

async function fakeEdge(page: Page, lane: object = LANE): Promise<void> {
  await page.route(
    (url) => url.pathname === "/api/v1/lanes",
    (route) =>
      route.fulfill({
        json: [
          { id: "IN-1", direction: "IN", purpose: "MIXED", face_required: true },
          { id: "OUT-1", direction: "OUT", purpose: "MIXED", face_required: false },
        ],
      }),
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes/"),
    // the lane asked for: Gate Keluar Saja shows OUT-1 alone
    (route) => {
      const out = new URL(route.request().url()).pathname.endsWith("/OUT-1");
      return route.fulfill({ json: out ? { ...lane, lane: "OUT-1", direction: "OUT" } : lane });
    },
  );
  await page.route(
    (url) => url.pathname === "/api/v1/face/cameras",
    (route) => route.fulfill({ json: [] }),
  );
  // the edge's lists the other pages read: empty, no device or crew set up
  await page.route(
    (url) =>
      [
        "/api/v1/crews",
        "/api/v1/rfid/readers",
        "/api/v1/anpr/cameras",
        "/api/v1/anpr/sources",
      ].includes(url.pathname),
    (route) => route.fulfill({ json: [] }),
  );
  await page.route(
    (url) => url.pathname === "/api/v1/logbook",
    (route) => route.fulfill({ json: { visits: [], attempts: [], presses: [] } }),
  );
}

/** How far the page and each table reach past their box, in CSS pixels; zero when nothing scrolls sideways. */
const overflow = (page: Page) =>
  page.evaluate(() => {
    const boxes = [document.documentElement, ...document.querySelectorAll(".table-wrap")];
    // 0 at least: with Linux's classic scrollbars (CI) a box can measure narrower than its client, which is no overflow
    return Math.max(0, ...boxes.map((el) => el.scrollWidth - el.clientWidth));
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

test("the SOP checklist shows each step and who did it by hand; the gate keeper answers a hold itself", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "TABLET_UJI" } });
  expect(made.ok()).toBe(true);
  await fakeEdge(page, SOP_LANE);
  const sent: unknown[] = [];
  await page.route(
    (url) => url.pathname === "/api/v1/lanes/IN-1/override",
    async (route) => {
      sent.push(route.request().postDataJSON());
      await route.fulfill({ json: SOP_LANE });
    },
  );
  await page.setViewportSize(TABLET[1] ?? { width: 533, height: 837 });
  await signIn(page, (await made.json()) as Account, "/gate");
  await hydrated(page);

  const list = page.getByRole("list", { name: "Checklist SOP" });
  await expect(list.getByRole("listitem")).toHaveCount(6);
  await expect(list).toContainText("Manual · GK-001 Marco Abel");
  await expect(list).toContainText("Fasilitas siapGagal");
  await expect(page.getByText("Belum siap")).toBeVisible();
  expect(await overflow(page)).toBe(0);

  await page.getByRole("button", { name: "Izinkan" }).click();
  await page.getByRole("dialog").getByRole("textbox").fill("Tangki timbun sudah dikosongkan");
  await page.getByRole("dialog").getByRole("button", { name: "Izinkan" }).click();
  await expect.poll(() => sent).toHaveLength(1); // straight to the edge: no second code and PIN
  await expect(page.getByLabel("Kode petugas")).toHaveCount(0);
});

// lane OUT with "Cek plat di gate keluar" off (the default): the tag alone, so no plate row to sit red
const EXIT_LANE = {
  ...LANE,
  lane: "OUT-1",
  direction: "OUT",
  state: "VISIT_CHECK",
  plate: null,
  document: null,
  crew: null,
  face: null,
  exit_plate_check: false,
};

test("the exit lane without the plate check shows the RFID read alone", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "TABLET_UJI" } });
  expect(made.ok()).toBe(true);
  await fakeEdge(page, EXIT_LANE);
  await page.setViewportSize(TABLET[1] ?? { width: 533, height: 837 });
  await signIn(page, (await made.json()) as Account, "/gate");
  await hydrated(page);
  await page.getByRole("button", { name: "Gate keluar" }).click();

  const reads = page.getByRole("list", { name: "Hasil identifikasi" }).first();
  await expect(reads.getByRole("listitem")).toHaveCount(1);
  await expect(reads).toContainText("RFID");
  await expect(reads).not.toContainText("Kamera plat");
  await expect(page.getByText("Tidak terbaca")).toHaveCount(0);
  await expect(page.getByText("Identifikasi 1/1").first()).toBeVisible();
});

// lane IN with "Plat dari RFID" on: from the tag's first read not a word about the plate camera (Abel 2026-12-30)
for (const lane of [
  { state: "IDENTIFYING", hold: null, vehicle: null, plate: null },
  { state: "HOLD", hold: "TAG_CHOICE", vehicle: null, plate: null },
  { state: "DOC_CHECK", hold: null },
]) {
  test(`the entry lane says nothing of the plate camera once a tag is read: ${lane.hold ?? lane.state}`, async ({
    page,
    request,
  }) => {
    const made = await request.post("/test-only/developer", { data: { clearRole: "TABLET_UJI" } });
    expect(made.ok()).toBe(true);
    await fakeEdge(page, {
      ...LANE,
      crew: null,
      face: null,
      ...lane,
      plate_by_tag: true,
      plate_reading: true,
    });
    // DOC_CHECK reads the document list, refused where the Dokumen page is off (a new database)
    await page.route("**/api/v1/documents", (route) => route.fulfill({ json: [] }));
    await signIn(page, (await made.json()) as Account, "/gate");
    await hydrated(page);

    const reads = page.getByRole("list", { name: "Hasil identifikasi" }).first();
    await expect(reads.getByRole("listitem")).toHaveCount(1);
    await expect(reads).not.toContainText("Kamera plat");
    await expect(page.getByText(/Membaca plat|plat tidak terbaca|Tidak terbaca/i)).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Lihat kamera" })).toHaveCount(0);
  });
}

test("the header never cuts the page's name, even with a device down", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "TABLET_UJI" } });
  expect(made.ok()).toBe(true);
  await fakeEdge(page);
  await signIn(page, (await made.json()) as Account, "/gate");
  await page.route("**/api/v1/health", (route) =>
    route.fulfill({
      json: { status: "degraded", db: true, cameras: {}, rfid: { "RFID-001": false } },
    }),
  );
  await page.goto("/gate-langsung?lane=OUT-1");
  await hydrated(page);
  await page.getByRole("button", { name: "Gate keluar" }).click();
  const title = page.locator(".topbar h1");
  await expect(title).toHaveText("Gate Keluar", { ignoreCase: true });
  for (const width of [533, 600, 633, 725, 761, 893]) {
    await page.setViewportSize({ width, height: 837 });
    const cut = () => title.evaluate((h) => h.scrollWidth - h.clientWidth);
    await expect.poll(cut, { message: `${width} px` }).toBe(0);
  }
});
