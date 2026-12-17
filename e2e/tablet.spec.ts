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
  exit_plate_check: true,
  tag_check: true,
  sop: false,
  manager_hold: false,
  facility_ready: true,
  checklist: [],
};

// the same vehicle under SOP-OPS-002: the checklist in place of the step bar, a held facility the Manager answers
const SOP_LANE = {
  ...LANE,
  state: "HOLD",
  hold: "FACILITY_WAIT",
  can_allow: true,
  sop: true,
  manager_hold: true,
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
    (route) => route.fulfill({ json: lane }),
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

test.describe("with the code's refusal", () => {
  test.use({ allowedConsoleErrors: /status of 403/ });

  test("the SOP checklist shows each step, who did it by hand, and asks the Manager's PIN for a hold", async ({
    page,
    request,
  }) => {
    const made = await request.post("/test-only/developer", { data: { clearRole: "TABLET_UJI" } });
    expect(made.ok()).toBe(true);
    await fakeEdge(page, SOP_LANE);
    // the picker offers a staff whose code the server then refuses: not a Manager, so the text names who may decide
    await page.route(
      (url) => url.pathname === "/api/sop/staff",
      (route) =>
        route.fulfill({
          json: [{ code: "MGR-001", name: "Sari Manager", role: "SITE_SUPERVISOR" }],
        }),
    );
    await page.route(
      (url) => url.pathname === "/api/sop/lanes/IN-1/decide",
      (route) =>
        route.fulfill({
          status: 403,
          json: { detail: { reason: "ROLE_NOT_ALLOWED", roles: ["SITE_SUPERVISOR"] } },
        }),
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
    await expect(page.getByText("Hanya Manager SPBE yang memutuskan.")).toBeVisible();
    await expect(page.getByLabel("Kode petugas")).toBeVisible();

    await page.getByRole("button", { name: "Sari Manager · MGR-001" }).click();
    await expect(page.getByLabel("Kode petugas")).toHaveValue("MGR-001");
    await page.getByRole("textbox", { name: "PIN", exact: false }).fill("135792");
    await page.getByRole("dialog").getByRole("button", { name: "Izinkan" }).click();
    await expect(
      page.getByText(
        "Kode ini tidak berhak melakukan ini. Yang boleh: Manager SPBE. Hubungi Manager SPBE.",
      ),
    ).toBeVisible();
  });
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
  await page.getByRole("button", { name: "OUT-1 · keluar" }).click();

  const reads = page.getByRole("list", { name: "Hasil identifikasi" }).first();
  await expect(reads.getByRole("listitem")).toHaveCount(1);
  await expect(reads).toContainText("RFID");
  await expect(reads).not.toContainText("Kamera plat");
  await expect(page.getByText("Tidak terbaca")).toHaveCount(0);
  await expect(page.getByText("Identifikasi 1/1").first()).toBeVisible();
});

// one lane both ways: the exit's truck read while the skid tank goes in through the shared barriers
const WAITING_LANE = {
  ...EXIT_LANE,
  state: "IDLE",
  since: null,
  flow: null,
  vehicle: null,
  rfid_epc: null,
  waiting: {
    epc: "E28011700000020A1B2C3D11",
    plate: "D 8123 ABC",
    since: "2026-12-14T01:00:00Z",
  },
};

test("a truck read while the other direction uses the barriers waits for the lane", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "TABLET_UJI" } });
  expect(made.ok()).toBe(true);
  await fakeEdge(page, WAITING_LANE);
  await page.setViewportSize(TABLET[1] ?? { width: 533, height: 837 });
  await signIn(page, (await made.json()) as Account, "/gate");
  await hydrated(page);
  await page.getByRole("button", { name: "OUT-1 · keluar" }).click();

  await expect(page.getByText("Menunggu lajur kosong: D 8123 ABC")).toBeVisible();
  await expect(page.getByText("Proses mulai sendiri begitu lajur kosong.")).toBeVisible();
  expect(await overflow(page)).toBe(0);
});
