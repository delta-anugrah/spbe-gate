import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, seeSuccess, signIn } from "./session.ts";

const L = TEXT.logbook;
// a 1x1 JPEG
const JPEG =
  "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA=";
const IN_AT = "2026-12-14T01:00:00Z"; // 08.00 WIB
const OUT_AT = "2026-12-14T02:30:00Z"; // 09.30 WIB

/** A visit as GET /api/v1/logbook gives it. */
function visit(plate: string, extra: Record<string, unknown>) {
  return {
    id: `visit-${plate}`,
    flow: "RECEIVING",
    state: "IN_SITE",
    plate,
    vehicle_type: "SKID_TANK",
    company: "PT Transportir Uji",
    document: null,
    document_qty: null,
    uom: null,
    crew: "Budi Santoso",
    gate_in_at: IN_AT,
    gate_out_at: null,
    flags: [],
    unloading: [],
    qc: null,
    transaction: null,
    in_attempt_id: `in-${plate}`,
    out_attempt_id: null,
    lane_in: "IN-1",
    lane_out: null,
    passing: false,
    manual: false,
    ...extra,
  };
}

const BOOK = {
  visits: [
    visit("B 1001 AA", { crew: null, manual: true }),
    visit("B 1002 AA", {
      state: "COMPLETED",
      gate_out_at: OUT_AT,
      out_attempt_id: "out-B 1002 AA",
      lane_out: "OUT-1",
    }),
    visit("B 1003 AA", { passing: true }),
  ],
  attempts: [
    {
      id: "turned-away",
      lane: "IN-1",
      direction: "IN",
      started_at: IN_AT,
      ended_at: IN_AT,
      outcome: "REJECTED",
      flags: ["VEHICLE_UNKNOWN"],
      plate: null,
      vehicle_type: null,
    },
  ],
  presses: [
    {
      id: "press-1",
      ts: IN_AT,
      lane: "IN-1",
      payload: {
        source: "EMERGENCY",
        action: "close",
        which: "both",
        result: "LOOP_OCCUPIED",
        reason: "Evakuasi / kebakaran",
        staff_id: null,
      },
      staff: "Budi Santoso",
    },
  ],
};

const STEPS: Record<string, unknown[]> = {
  "in-B 1002 AA": [{ type: "BARRIER", payload: { action: "open" }, ts: IN_AT }],
  "out-B 1002 AA": [{ type: "BARRIER", payload: { action: "close" }, ts: OUT_AT }],
};

function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{(\w+)\}/g, (_, key: string) => String(values[key]));
}

test("the logbook shows one row per visit and the passes that did not get in apart", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "LOGBOOK_UJI" } });
  expect(made.ok()).toBe(true);
  // the day's data is the edge's; here the answer is fixed, so the page is what is tested
  const orders: (string | null)[] = [];
  await page.route(
    (url) => url.pathname === "/api/v1/logbook",
    (route) => {
      orders.push(new URL(route.request().url()).searchParams.get("order"));
      return route.fulfill({ json: BOOK });
    },
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/logbook/"),
    (route) => {
      const id = decodeURIComponent(new URL(route.request().url()).pathname.split("/").pop() ?? "");
      return route.fulfill({ json: STEPS[id] ?? [] });
    },
  );

  // the evidence photos are the edge's too: a tiny JPEG stands in for each one
  await page.route(
    (url) => /^\/api\/v1\/lanes\/[^/]+\/photo\//.test(url.pathname),
    (route) => route.fulfill({ contentType: "image/jpeg", body: Buffer.from(JPEG, "base64") }),
  );

  await signIn(page, (await made.json()) as Account, "/logbook");

  await expect(
    page.getByRole("heading", { name: fill(L.summary, { visits: 3, inside: 2, done: 1 }) }),
  ).toBeVisible();
  const inside = page.getByRole("row", { name: /B 1001 AA/ });
  await expect(inside).toContainText(L.status.IN_SITE);
  await expect(inside).toContainText(L.manual);
  await expect(inside).toContainText(L.noCrew);
  const done = page.getByRole("row", { name: /B 1002 AA/ });
  await expect(done).toContainText(L.status.COMPLETED);
  await expect(done).toContainText(fill(L.hours, { h: 1, m: 30 }));
  await expect(page.getByRole("row", { name: /B 1003 AA/ })).toContainText(L.status.PASSING);

  const away = page.getByRole("row", { name: new RegExp(L.unknownVehicle) });
  await expect(away).toContainText(L.outcome.REJECTED);
  await expect(away).toContainText(fill(L.laneIn, { lane: "IN-1" }));

  // a refused Palang Darurat lowering is said as refused, with its reason and who pressed
  const press = page.getByRole("row", { name: /Evakuasi/ });
  const P = L.press;
  const refused = fill(P.refused, {
    source: P.source.EMERGENCY,
    action: P.action.close,
    why: P.why.LOOP_OCCUPIED,
  });
  const said = fill(P.by, {
    text: fill(P.withReason, { text: refused, reason: "Evakuasi / kebakaran" }),
    staff: "Budi Santoso",
  });
  await expect(press).toContainText(said);

  await done.getByRole("button", { name: L.steps }).click();
  const dialog = page.getByRole("dialog", { name: fill(L.stepsOf, { plate: "B 1002 AA" }) });
  await expect(
    dialog.getByRole("heading", { name: fill(L.laneIn, { lane: "IN-1" }) }),
  ).toBeVisible();
  await expect(
    dialog.getByRole("heading", { name: fill(L.laneOut, { lane: "OUT-1" }) }),
  ).toBeVisible();
  await expect(dialog).toContainText(L.barrierOpen);
  await expect(dialog).toContainText(L.barrierClose);

  // a press on an evidence photo opens it large; it zooms, and closing it keeps the steps open
  const Z = TEXT.photoZoom;
  await dialog
    .getByRole("button", { name: `${Z.open}: ${L.photoPlate}` })
    .first()
    .click();
  const large = page.getByRole("dialog", { name: L.photoPlate });
  // offsetWidth: the opening animation scales what boundingBox measures
  const width = () =>
    large.getByRole("img").evaluate((img) => (img as HTMLImageElement).offsetWidth);
  const fitted = await width();
  await expect(large.getByRole("button", { name: Z.out })).toBeDisabled();
  await large.getByRole("button", { name: Z.in }).click();
  await expect.poll(width).toBeCloseTo(fitted * 2, -1);
  await large.getByRole("img").click();
  await expect.poll(width).toBeCloseTo(fitted, -1);
  await page.keyboard.press("Escape");
  await expect(large).toHaveCount(0);

  await dialog.getByRole("button", { name: TEXT.modal.close }).click();
  await expect(dialog).toHaveCount(0);

  // a Developer deletes the visit after a confirmation, and its notice outlives the reload
  const deleted: string[] = [];
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/visits/"),
    (route) => {
      deleted.push(`${route.request().method()} ${decodeURIComponent(route.request().url())}`);
      return route.fulfill({ status: 204 });
    },
  );
  await done.getByRole("button", { name: L.remove }).click();
  const ask = page.getByRole("dialog", { name: fill(L.confirmRemove, { plate: "B 1002 AA" }) });
  await ask.getByRole("button", { name: L.remove }).click();
  await seeSuccess(page, fill(L.removed, { plate: "B 1002 AA" }));
  expect(deleted).toEqual([expect.stringMatching(/^DELETE .*\/visits\/visit-B 1002 AA$/)]);

  // newest first by default; Terlama asks the server for the day oldest first
  expect(orders).toContain("newest");
  await page.getByRole("combobox", { name: L.order }).click();
  await page.getByRole("option", { name: L.orderLabel.oldest }).click();
  await expect.poll(() => orders).toContain("oldest");
});
